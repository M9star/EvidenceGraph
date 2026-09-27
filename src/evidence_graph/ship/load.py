"""Offline load test against the in-process fixture app.

uv run python -m evidence_graph.ship.load
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from collections import Counter
from dataclasses import dataclass, field

from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from evidence_graph.api.main import create_app
from evidence_graph.auth import mint_access_token
from evidence_graph.config import Settings
from evidence_graph.tools.fixture import FixtureToolkit

SHIP_JWT = "example-local-jwt-secret-for-ship-gate"


@dataclass
class LoadReport:
    requests: int
    concurrency: int
    ok_count: int
    error_count: int
    latencies_s: list[float]
    elapsed_s: float
    statuses: dict[int, int] = field(default_factory=dict)

    @property
    def error_rate(self) -> float:
        if self.requests == 0:
            return 1.0
        return self.error_count / self.requests

    @property
    def p50_s(self) -> float:
        return percentile(self.latencies_s, 0.50)

    @property
    def p95_s(self) -> float:
        return percentile(self.latencies_s, 0.95)

    @property
    def rps(self) -> float:
        if self.elapsed_s <= 0:
            return 0.0
        return self.requests / self.elapsed_s

    def as_dict(self) -> dict:
        return {
            "requests": self.requests,
            "concurrency": self.concurrency,
            "ok": self.ok_count,
            "errors": self.error_count,
            "error_rate": self.error_rate,
            "p50_s": self.p50_s,
            "p95_s": self.p95_s,
            "rps": self.rps,
            "elapsed_s": self.elapsed_s,
            "statuses": {str(code): count for code, count in sorted(self.statuses.items())},
        }


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank percentile. Empty list is 0."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(q * len(ordered)))
    return ordered[rank - 1]


def meets_budget(report: LoadReport, *, p95_s: float, error_rate_max: float) -> bool:
    return report.error_rate <= error_rate_max + 1e-12 and report.p95_s <= p95_s


def load_settings(base: Settings | None = None) -> Settings:
    """Force fixture mode so a local .env cannot point the gate at the live web."""
    values = {
        "tool_mode": "fixture",
        "tavily_api_key": None,
        "jwt_secret": SecretStr(SHIP_JWT),
        "daily_run_quota": 1000,
    }
    if base is None:
        return Settings(_env_file=None, **values)
    return base.model_copy(update=values)


def run_load(
    settings: Settings | None = None,
    *,
    requests: int | None = None,
    concurrency: int | None = None,
) -> LoadReport:
    settings = load_settings(settings)
    n = requests if requests is not None else settings.load_requests
    width = concurrency if concurrency is not None else settings.load_concurrency
    return asyncio.run(_run_load(settings, n, width))


async def _run_load(settings: Settings, requests: int, concurrency: int) -> LoadReport:
    app = create_app(settings=settings, toolkit=FixtureToolkit())
    token = mint_access_token(settings, "load", "researcher", ttl_s=3600)
    headers = {"Authorization": f"Bearer {token}", "content-type": "application/json"}
    sem = asyncio.Semaphore(max(1, concurrency))
    statuses: Counter[int] = Counter()
    latencies: list[float] = []

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:

        async def one() -> tuple[int, float]:
            async with sem:
                started = time.perf_counter()
                try:
                    response = await client.post("/v1/comparisons", json={}, headers=headers)
                    return response.status_code, time.perf_counter() - started
                except Exception:
                    return 0, time.perf_counter() - started

        started = time.perf_counter()
        results = await asyncio.gather(*[one() for _ in range(requests)])
        elapsed = time.perf_counter() - started

    ok = 0
    errors = 0
    for status, latency in results:
        statuses[status] += 1
        latencies.append(latency)
        if status == 200:
            ok += 1
        else:
            errors += 1

    return LoadReport(
        requests=requests,
        concurrency=concurrency,
        ok_count=ok,
        error_count=errors,
        latencies_s=latencies,
        elapsed_s=elapsed,
        statuses=dict(statuses),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=None)
    args = parser.parse_args(argv)

    settings = load_settings()
    report = run_load(settings, requests=args.requests, concurrency=args.concurrency)
    ok = meets_budget(
        report, p95_s=settings.load_p95_s, error_rate_max=settings.load_error_rate_max
    )
    payload = {"ok": ok, **report.as_dict()}
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    if not ok:
        sys.stderr.write(
            f"load gate failed: p95 {report.p95_s:.3f}s "
            f"(max {settings.load_p95_s:.3f}s), "
            f"errors {report.error_rate:.2%} "
            f"(max {settings.load_error_rate_max:.2%})\n"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
