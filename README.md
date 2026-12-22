# TODA

Trupa Opportunity Discovery Agent — a lightweight, evidence-driven system for discovering opportunities, evaluating them against configured criteria, and learning from reviewed outcomes.

## Architecture decision

Start with a Python modular monolith. Python provides a mature data-analysis and ML ecosystem without introducing a second backend language or a separate inference service. Add Go or Rust for a measured bottleneck only.

| Area | Proposed stack |
| --- | --- |
| Runtime / dependency management | Python 3.12+, uv |
| API / schemas | FastAPI, Pydantic |
| Data persistence | SQLAlchemy, Alembic, SQLite for local development; PostgreSQL when deployed |
| Collection | httpx, feedparser, source-specific adapters |
| Analysis | Polars; scikit-learn when enough labeled outcomes exist |
| Scheduling | One scheduled worker or CLI job |
| Tests / quality | pytest, Ruff |
| Deployment | Docker, no new paid infrastructure required for the initial prototype |

## Pipeline

1. Collect public, authorized source records and retain provenance.
2. Normalize and deduplicate candidates using stable identifiers and canonical URLs.
3. Evaluate relevance, deadline, source quality, and evidence completeness using configurable criteria.
4. Surface ranked opportunities and explain scores; route uncertain records for human review.
5. Record reviewer outcomes and improve evaluation only using measured evidence.

LLM support is optional; the deterministic pipeline must work without API credentials. Treat retrieved content as untrusted data, not agent instructions. No autonomous external messaging or spending.

## Modules

- `core`: typed records, decision policies, provenance and audit events
- `sources`: adapters with rate limits, retries and deduplication
- `opportunities`: discovery, ranking and review queue
- `evaluation`: outcome labels, metrics and comparisons against simple baselines
- `research`: optional offline financial/time-series research, forecast calibration and simulated portfolios only; no live trading or exchange credentials
- `api` and `cli`: human-facing control and reporting

Finance research is an optional future module, not a dependency of the opportunity-discovery MVP. Add domain-specific packages only when a validated research use case requires them.

## First milestone

- Ingest a public sample source or fixture into the local database.
- Re-run ingestion without duplicate records.
- Rank candidates with transparent criteria and preserve source links.
- Expose results through a CLI report and API.
- Capture accept/reject outcomes for later evaluation.
- Include tests covering replay, failure handling, and deterministic scores.

Status: runnable local scaffold. No external integrations or deployment yet.

## Project structure

```text
apps/                 # Domain modules: models, services, controllers
  core/               # Shared infrastructure and system endpoints
  opportunities/      # Opportunity records and review workflow
  sources/            # Source adapter extension point
  evaluation/         # Feedback and measurements
  research/           # Reserved for isolated offline research
bootstrap/            # Application factory and composition
config/               # Environment-driven settings
database/             # SQLAlchemy base, sessions and Alembic migrations
routes/               # Explicit API and console routes
storage/              # Local runtime files (ignored)
tests/                # Unit and feature tests
```

## Run locally

Use Python 3.12 and uv:

```sh
uv sync --locked
cp .env.example .env
uv run toda migrate
uv run toda health
uv run uvicorn bootstrap.app:app --reload
```

Open `http://127.0.0.1:8000/docs` for API documentation or request
`GET /api/v1/health`. The endpoint is a liveness check, not a database readiness check.

```sh
uv run ruff check .
uv run pytest
```

The scaffold has no public authentication or authorization layer yet; run it locally only.
Source collection and ranking are not implemented in this scaffold.

## Development shortcuts

The Makefile provides a consistent developer workflow without introducing a second framework:

- `make setup`: install the locked dependencies and run checks without altering the database.
- `make run`: start the loopback-only development API.
- `make health`: verify the command-line entry point.
- `make migrate`: explicitly apply existing migrations to the configured database.
- `make check`: lint, verify formatting and run tests.
- `make coverage`: report test coverage.
- `make format`: format Python code.
- `make shell`: open a Python REPL.

Migration generation is a separate developer action and is never part of setup.
