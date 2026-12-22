# EvidenceGraph

**Cited, fault-tolerant multi-agent research with LangGraph.**

EvidenceGraph answers research questions by fanning out to isolated agents, collecting
evidence only from trusted sources, and returning one structured answer where every claim
carries a citation.

The first use case:

> Compare the latest EV incentives available in France, Germany, the UK, and India.
> Search official government or trusted sources for each country, extract the eligibility
> rules and benefits, and return one consolidated comparison with citations.

This is a learning project with a production bar: the goal is not a demo, but working
code, automated tests, evaluation gates, and observable behavior.

## Status

The project includes a Docker image, a thin comparison desk at `/`, an offline load test,
and a go / no-go ship gate (`make ship`). Every run is traced and billed. Golden evals
run alongside unit tests, while LangSmith and OTLP export remain opt-in.

## Quick start

```bash
uv sync
make install                # also installs git hooks that block secrets on commit/push
uv run pytest -q
make eval                   # golden dataset + CI score gate
make load                   # offline concurrent fixture load
make ship                   # pytest + readiness + load + evals + Docker checks
make run                    # offline placeholder tools
EVIDENCEGRAPH_TOOL_MODE=replay make run   # offline, recorded real pages
make run-live               # live web + local model (needs `ollama pull llama3.1:8b`)
```

Copy `.env.example` to `.env` and put API keys only in `.env`. That file is gitignored.
`make install` installs hooks that refuse to commit or push `.env`, key files, or strings
that look like API keys. `make secrets-check` scans every tracked file the same way.

| `EVIDENCEGRAPH_TOOL_MODE` | Search | Fetch | Extract |
|---|---|---|---|
| `fixture` (default) | canned | canned | canned placeholders |
| `replay` | recorded | recorded | recorded |
| `live` | Tavily, or seed URLs without a key | HTTP | Ollama |
| `record` | as `live`, and writes `tests/fixtures/recorded/` | | |

```bash
# .env must set EVIDENCEGRAPH_JWT_SECRET (see .env.example). Then:
TOKEN=$(uv run python -m evidence_graph.auth --user local --role researcher)
open http://localhost:8000          # paste the token, run a comparison
curl -s -X POST localhost:8000/v1/comparisons \
  -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' -d '{}'
```

```bash
cp .env.example .env
# Put a strong random value in EVIDENCEGRAPH_JWT_SECRET, for example:
openssl rand -hex 32
# Add that value to .env (the file is gitignored), then:
docker compose up --build
docker compose exec api python -m evidence_graph.auth --user local --role researcher
```

## How it works

```mermaid
flowchart TD
  api[POST /v1/comparisons] --> planner[Planner]
  planner -->|Send| fr[Researcher: FR]
  planner -->|Send| de[Researcher: DE]
  planner -->|Send| uk[Researcher: UK]
  planner -->|Send| in[Researcher: IN]
  fr --> comparator[Comparator]
  de --> comparator
  uk --> comparator
  in --> comparator
  comparator --> response[Comparison with citations]
```

Each researcher can only reach its own country's official domains. If one researcher fails,
that country is marked `insufficient_evidence` and the rest of the comparison still ships.

## Layout

```text
src/evidence_graph/
  api/          HTTP edge: routes, dependencies. Auth and thread ownership live here.
  auth/         JWT verify, roles, quotas. No FastAPI.
  memory/       Checkpointer, thread store, last-good reports, history summarizer.
  artifacts/    Full page text by hash. Graph and models see an excerpt.
  graph/        LangGraph: builder + nodes. Owns reasoning. policies.py = deadlines and budgets.
  obs/          OpenTelemetry spans, cost ledger, optional LangSmith.
  evals/        Golden cases, graders, CI gate. `python -m evidence_graph.evals`.
  ship/         Offline load test + go / no-go. `python -m evidence_graph.ship`.
  ui/           Thin comparison desk, served at `/`.
  tools/        Tool contract, allowlist, registry, search, fetch, extract. Owns the web.
  llm/          Model interface + Ollama. Used only by tools.
  state/        Pydantic models + graph state. The shared contract.
  use_cases/    Domain config. ev_incentives/ = countries, allowlists, fixtures.
  config.py     Settings from environment.
tests/          Offline tests. Never hit the live web. fixtures/recorded/ = replayed live run.
docs/           Learning notebook + roadmap.
```

The dependency direction is one way: `api → graph → tools → (llm, state)`. `obs` is used by
api and graph. `evals` consume the graph; they are not imported by it. The graph never
imports FastAPI or parses JWTs. Tools never decide the final answer.

## Public documentation

The repository is designed to be understandable from the source and this README. Local
personal learning notebooks under `docs/` and `notes/` are intentionally excluded from
public clones and may contain machine-specific or incident context.

Contributing, security, and conduct policies are in `CONTRIBUTING.md`, `SECURITY.md`, and
`CODE_OF_CONDUCT.md`.

### Data and fixture policy

- `.env` and private keys stay local and must never be committed.
- The default fixture and replay modes do not require live API credentials.
- Recorded fixtures are dated replay snapshots, not live or guaranteed-current legal advice.
- Thread and comparison data may contain user IDs, prompts, citations, and generated output.
  Operators should provide an appropriate retention and deletion policy before exposing persistence.
- LangSmith and OTLP export are opt-in; enable them only with the required privacy and telemetry controls.
