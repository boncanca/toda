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

Finance research is an optional offline module, independent of opportunity discovery. Add domain-specific packages only when a validated research use case requires them.

## First milestone

- Ingest a public sample source or fixture into the local database.
- Re-run ingestion without duplicate records.
- Rank candidates with transparent criteria and preserve source links.
- Expose results through a CLI report and API.
- Capture accept/reject outcomes for later evaluation.
- Include tests covering replay, failure handling, and deterministic scores.

Status: local decision-intelligence engine with opt-in collection, evaluation, evidence search, feedback, scheduler ticks, learning proposals and offline research. No deployment or automatic schedule has been enabled.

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
Source configuration, manual previews and bounded persistent collection are available; deterministic procurement ranking is available.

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

## Select sources during setup

After installing the core, run the interactive wizard (no network or database changes):

```sh
uv sync --locked
uv run toda setup
uv run toda sources list
```

Select one or more options: Kalshi public market data, government/procurement JSON
APIs, RSS/Atom feeds, GitHub issues, custom JSON APIs, or local document directories.
The wizard keeps existing configurations intact. Each source has a name, an enabled
flag and a proposed sync interval in minutes. Multiple instances of a type are supported.
Intervals are used by opt-in scheduler ticks; setup does not start background requests.

Optional packages are installed separately, as instructed by the wizard, e.g.:

```sh
uv sync --locked --extra rss  # Includes HTTP support
uv run --extra rss toda sources preview rss
uv sync --locked --extra http
uv run --extra http toda sources preview kalshi
```

Use non-interactive commands for repeatable installation or later management:

```sh
uv run toda sources catalog
uv run toda sources add kalshi
uv run toda sources add github --name project-issues --location boncanca/toda
uv run toda sources add documents --name notes --location ./notes
uv run toda sources configure project-issues --interval-minutes 120
uv run toda sources disable project-issues
uv run toda sources enable project-issues
uv run toda sources remove notes
```

Previews are manual, bounded and read-only. They do not persist records, index
documents, start a scheduler, rank opportunities or execute trades. The documents
adapter lists supported file names/sizes in the selected directory; document
content ingestion comes later. Procurement and custom HTTP sources accept explicit
HTTPS JSON endpoints. Kalshi uses its official public market-data endpoint (no
account or credentials); an optional external CLI integration remains future work. Offline financial simulations use explicit local study files. No private keys or order endpoints.

Configuration is in `storage/sources.json` (ignored by Git, written atomically).
Override with `TODA_SOURCES_FILE`, keeping the file private and outside tracked paths.
Use `--token-env MY_SOURCE_TOKEN` only for GitHub or explicitly configured JSON
endpoints; the source file stores the environment variable name, never the value.
Set the actual value privately in the process environment. Do not include secret
values in URLs or commit local source files. Only configure endpoints you trust.
The source CLI is intended for a single local operator, not concurrent remote edits.

## Persist a bounded source sample

Collection is explicit and local. Apply the additive migrations before collecting:

```sh
uv run toda migrate
uv run toda sources add procurement --name world-bank-ghana --location 'https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice?datasetId=DS00979&resourceId=RS00909&country_name=Ghana&top=10&type=json'
uv run --extra http toda sources collect world-bank-ghana --limit 10
uv run toda sources records world-bank-ghana
```

The World Bank [Procurement Notice dataset](https://financesone.worldbank.org/api-explorer?id=DS00979)
is CC BY 4.0. This adapter expects the documented `data` array with stable `id` fields.
Live connectivity has not been verified; test the bounded endpoint locally before
relying on its data. No pagination, bidding, outreach or automatic schedule yet.

For a reproducible offline example, use the synthetic fixture (not actual tenders):

```sh
uv run toda sources collect world-bank-ghana --fixture tests/fixtures/procurement_sample.json
uv run toda sources records world-bank-ghana --fixture
uv run toda sources history world-bank-ghana sample-cms --fixture
```

Fixture and live records are in separate scopes. Collection stores current identity,
immutable payload versions and run counts. Replaying the same record does not create
a duplicate; changed content creates another version. A failed fetch preserves the
previous records and records a failed run. Records absent from a bounded sample are
marked stale, never deleted or assumed cancelled. No opportunity ranking is implied.
The CLI is for a single collection worker; shared multi-worker scheduling needs
transactional coordination before enabling it. Keep the local database private; it
may contain source records from authenticated endpoints.

## Evaluate a procurement goal

Goals are explicit JSON files selecting enabled procurement sources. The sample goal
is for synthetic Ghana software opportunities and uses configurable keywords,
countries, timezone and component weights that total 100.

```sh
uv run toda migrate
uv run toda evaluate --goal tests/fixtures/procurement_goal.json --fixture
uv run toda report 1
```

Collect the bundled fixture using the preceding commands first. To use real evidence,
create a private goal JSON with your own criteria and sources, collect the real
sources explicitly, and omit `--fixture`. The report never mixes the two modes.

The rules baseline rejects clear mismatches, closed/cancelled/awarded notices and
expired deadlines. Same-day date-only deadlines, unknown eligibility, stale or
missing evidence and uncertain notice types go to review. General notices are watch
items, not qualified contracts. The score is a heuristic priority, not a probability
or guarantee. The feasibility component is merely a keyword match. Sources are
stale when a collection fails, records are missing from the latest bounded sample,
or a source has not been refreshed within its configured interval.

Eligibility can be confirmed or rejected in the private goal's
`eligibility_reviews` list using `source`, `external_id`, `content_hash`,
`result` (eligible/ineligible), and `evidence` (reviewer's evidence note).
This is an explicit human assertion, not verification by the evaluator. A changed
source version invalidates that review until reconfirmed. No claims of verified
eligibility are made from untrusted text. The report records the exact goal hash,
evaluator version and decisions linked to immutable evidence. Historical reports
describe the time of their run; use a fresh collection and evaluation before acting.

Procurement scoring is implemented alongside keyword evidence retrieval, controlled learning proposals and offline financial research. No external actions.

## Retrieve evidence

The local knowledge layer searches stored source observations without LLM calls
or embedding costs. Select sources explicitly; by default only their current
versions are searched. Use the fixture flag for synthetic evidence and the history
flag to include older immutable versions (marked stale).

```sh
uv run toda knowledge search "website workflow" --source world-bank-ghana --fixture
uv run toda knowledge search "website" --source world-bank-ghana --fixture --history
```

Each result provides matched terms, an excerpt, original source URL (when
available), source version ID, content hash and observation time. Results carry
staleness and unverified-content labels. They are retrieval evidence, not verified
answers or executable instructions. This baseline uses simple keyword ranking on
known text fields; semantic embeddings, actual document extraction and optional
LLM synthesis are not enabled.

## Record feedback and measure evaluation

Human review labels and subsequent real outcomes are independent append-only events.
Use the decision and run IDs in an evaluation report:

```sh
uv run toda migrate
uv run toda feedback record 1 --judgment accepted --note "Relevant after review"
uv run toda feedback record 1 --outcome pending
uv run toda feedback metrics 1 --top 3
```

The IDs above are examples. Replace them with the actual report IDs. A new label
supersedes the prior effective label without deleting its history. Accepted means
useful/relevant to the reviewer, not eligible, won or profitable. Outcome labels
are human-recorded, not inferred. Metrics prioritize qualified and review candidates
and report precision among judged recommendations, judgment coverage, known accepted
decisions outside the top results, and recorded outcomes. Unjudged items are not
negative examples. Known misses do not measure true recall across unseen records.
No model calls or spending in this baseline; infrastructure costs are not measured.

## Run scheduled intelligence checks locally

The scheduler is disabled by default. The opt-in POSIX runner performs one bounded
collection/evaluation tick. Configure a local cron or systemd timer to invoke it,
rather than starting background workers automatically during setup.

```sh
TODA_AUTOMATION_ENABLED=true uv run --extra http toda automation tick --goal /path/to/private-goal.json
```

A tick collects only sources due for refresh, oldest first; checks at most five
sources by default (configure `TODA_AUTOMATION_MAX_SOURCES` from 1 to 20). Failures
back off exponentially from five minutes to an hour, retain prior evidence and
surface the failed status. The runner avoids duplicate evaluations when nothing
changed. An OS advisory lock prevents overlapping ticks on the same machine;
this is not distributed coordination. The report is printed locally, without
sending notifications, paying for AI inference, or contacting prospects.

Pause from the project root with `touch storage/automation.pause`; remove that
file to resume, or unset `TODA_AUTOMATION_ENABLED`. The pause is checked before
each collection and evaluation; an already-running request may finish. For
offline testing, use `--fixture-dir` with one SOURCE.json file per selected
source name. Fixture runs never affect live records.

## Learn from reviewed recommendations

The first learning algorithm proposes conservative changes to heuristic weights,
not code or hard eligibility rules. It uses only human-judged qualified/review
candidates from matching procurement policies and evaluator versions. It keeps
one reviewed prediction per stable source identity, excludes unknown judgments,
and separates fixture and live data. Historical training labels must predate
the chronological holdout. At least 20 training and 10 holdout examples, including
five positives and negatives in each partition, are required; insufficient
evidence produces no candidate.

```sh
uv run toda migrate
uv run toda learning propose --goal /path/to/private-goal.json
uv run toda learning show 1
```

A bounded five-point neighbor search selects a candidate on training data.
Holdout ranking AUC must improve by at least 0.02 and reviewed top-three precision
must not worsen. A passing change is a proposal requiring human review, not
automatically applied. The sample minimum is an engineering guardrail, not a
statistical guarantee. Selection bias and unjudged cases remain limitations;
collect more diverse feedback before relying on a proposal.

To enable automatic proposal checks on scheduled ticks, explicitly set
`TODA_AUTOMATION_LEARNING_ENABLED=true` as well as the scheduler enable flag.
Repeated identical datasets reuse the prior proposal. Never promote a fixture
proposal. If you review and accept a passing live-data proposal, export a new,
private goal file; the original remains unchanged for rollback:

```sh
uv run toda learning export 1 --goal /path/to/private-goal.json --output /path/to/new-goal.json --reviewed
```

Use the actual proposal ID. The next run must explicitly point to the new file.
Neither the learning service nor scheduler changes the active configuration.

## Isolated offline financial research

The optional research command measures probability calibration (Brier score
against a supplied baseline and bucket-level calibration) and replays only
explicitly supplied hypothetical entries in resolved binary events. No live
account, order execution, or autonomous entry generation is implemented.

```sh
uv run toda migrate
uv run toda research replay tests/fixtures/synthetic_finance_study.json
uv run toda research show 1
```

Use the actual research run ID. The bundled study is wholly fictional; it is not
a return expectation. For user-supplied historical studies declare observation
and settlement timestamps, data provenance, predicted and baseline probabilities,
and resolved outcomes at an explicit as-of time. A paper entry, if supplied,
must include the hypothetical side, contract count, unit cost and fees. Replay
uses settlement chronology, prevents spending unavailable simulated cash, and
keeps fees distinct. It does not model liquidity, spread, slippage or actual
execution. Historical inputs are not independently proven; do not interpret
results as validated trading performance. No AI-generated trade recommendations
or production credentials are used. This research store is separate from the
procurement learning pipeline and the scheduler does not execute it.
