"""Go / no-go gate: readiness, load, evals.

uv run python -m evidence_graph.ship
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from fastapi.testclient import TestClient

from evidence_graph.api.main import create_app
from evidence_graph.config import Settings
from evidence_graph.evals.gate import gate as eval_gate
from evidence_graph.evals.gate import thresholds_from_settings
from evidence_graph.evals.runner import run_cases
from evidence_graph.ship.load import load_settings, meets_budget, run_load
from evidence_graph.tools.fixture import FixtureToolkit
from evidence_graph.ui import INDEX


@dataclass
class Check:
    name: str
    ok: bool
    detail: str

    def as_dict(self) -> dict:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass
class ShipReport:
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)

    @property
    def decision(self) -> str:
        return "go" if self.ok else "no-go"

    def summary(self) -> str:
        if self.ok:
            return "ship gate: go"
        lines = ["ship gate: no-go"]
        for check in self.checks:
            if not check.ok:
                lines.append(f"  {check.name}: {check.detail}")
        return "\n".join(lines)

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "decision": self.decision,
            "checks": [check.as_dict() for check in self.checks],
        }


def check_health(client: TestClient) -> Check:
    response = client.get("/health")
    ok = response.status_code == 200 and response.json() == {"status": "ok"}
    return Check("health", ok, f"{response.status_code} {response.text[:80]}")


def check_ready(client: TestClient) -> Check:
    response = client.get("/ready")
    content_type = response.headers.get("content-type", "")
    body = response.json() if content_type.startswith("application/json") else {}
    ok = (
        response.status_code == 200
        and body.get("status") == "ok"
        and body.get("tool_mode") == "fixture"
        and bool(body.get("version"))
    )
    return Check("ready", ok, f"tool_mode={body.get('tool_mode')} version={body.get('version')}")


def check_auth_required(client: TestClient) -> Check:
    response = client.post("/v1/comparisons", json={})
    ok = response.status_code == 401
    return Check("auth", ok, f"unauthenticated POST /v1/comparisons -> {response.status_code}")


def check_ui(client: TestClient) -> Check:
    response = client.get("/")
    text = response.text
    ok = (
        response.status_code == 200
        and "text/html" in response.headers.get("content-type", "")
        and "EvidenceGraph" in text
        and "/v1/comparisons" in text
        and INDEX.is_file()
    )
    return Check("ui", ok, f"{response.status_code} html={ok}")


def check_load(
    settings: Settings,
    *,
    requests: int | None = None,
    concurrency: int | None = None,
) -> Check:
    report = run_load(settings, requests=requests, concurrency=concurrency)
    ok = meets_budget(
        report, p95_s=settings.load_p95_s, error_rate_max=settings.load_error_rate_max
    )
    detail = (
        f"p95={report.p95_s:.3f}s/{settings.load_p95_s:.3f}s "
        f"errors={report.error_rate:.2%} n={report.requests}"
    )
    return Check("load", ok, detail)


def check_evals(settings: Settings) -> Check:
    results = run_cases(settings)
    report = eval_gate(results, thresholds_from_settings(settings))
    return Check("evals", report.ok, report.summary())


def check_docker_artifacts(root: Path | None = None) -> Check:
    root = root or _repo_root()
    dockerfile_path = root / "Dockerfile"
    dockerfile = dockerfile_path.read_text(encoding="utf-8") if dockerfile_path.is_file() else ""
    compose = (
        (root / "docker-compose.yml").read_text(encoding="utf-8")
        if (root / "docker-compose.yml").is_file()
        else ""
    )
    problems: list[str] = []
    if not dockerfile:
        problems.append("Dockerfile missing")
    else:
        if "HEALTHCHECK" not in dockerfile:
            problems.append("Dockerfile has no HEALTHCHECK")
        if "USER" not in dockerfile:
            problems.append("Dockerfile does not drop root")
        if "COPY .env" in dockerfile or "COPY ./.env" in dockerfile:
            problems.append("Dockerfile copies .env")
    if not compose:
        problems.append("docker-compose.yml missing")
    else:
        if "EVIDENCEGRAPH_JWT_SECRET:-" in compose or "changeme" in compose:
            problems.append("Compose has a weak JWT secret default")
        if "POSTGRES_PASSWORD: evidencegraph" in compose:
            problems.append("Compose has a fixed PostgreSQL password")
        if '"5432:5432"' in compose:
            problems.append("Compose exposes PostgreSQL on the host")
        if "tvly-" in compose or "lsv2_" in compose:
            problems.append("Compose contains a real-looking API key")
    return Check("docker", not problems, "; ".join(problems) or "Dockerfile and compose present")


def run_ship(
    settings: Settings | None = None,
    *,
    include_evals: bool = True,
    include_docker: bool = True,
    load_requests: int | None = None,
    load_concurrency: int | None = None,
) -> ShipReport:
    settings = load_settings(settings)
    client = TestClient(create_app(settings=settings, toolkit=FixtureToolkit()))
    checks = [
        check_health(client),
        check_ready(client),
        check_auth_required(client),
        check_ui(client),
        check_load(settings, requests=load_requests, concurrency=load_concurrency),
    ]
    if include_evals:
        checks.append(check_evals(settings))
    if include_docker:
        checks.append(check_docker_artifacts())
    return ShipReport(checks=checks)


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "Dockerfile").is_file():
            return parent
    return Path.cwd()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-evals", action="store_true")
    parser.add_argument("--skip-docker", action="store_true")
    parser.add_argument("--requests", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=None)
    args = parser.parse_args(argv)

    report = run_ship(
        include_evals=not args.skip_evals,
        include_docker=not args.skip_docker,
        load_requests=args.requests,
        load_concurrency=args.concurrency,
    )
    sys.stdout.write(json.dumps(report.as_dict(), indent=2) + "\n")
    if not report.ok:
        sys.stderr.write(report.summary() + "\n")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
