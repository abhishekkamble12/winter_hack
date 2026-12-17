# Blanket Run

Volunteer blanket-drive coordination: messy multilingual donation messages in, a live board, and a durable task workflow with atomic Telegram claims and timeout-based reassignment. **Status: early T01 skeleton.** Most of the product is planned, not built. This README claims only what exists in the repository and passes tests today; everything else is marked **Planned**.

- Source of truth (normalized): `docs/BLUEPRINT.md`
- Architecture: `docs/ARCHITECTURE.md`
- Build plan and schedule: `docs/ROADMAP.md`
- Agent contract: `AGENTS.md`
- Status board and M1–M8 evidence table: `docs/PROGRESS.md`

## What exists today

| Area | Implemented today | Evidence |
|---|---|---|
| API Lambda (`src/api/handler.py`) | `GET /board` returns HTTP `200` with an empty grouped board: every Item status key and every Task status key is present as `[]`, plus an IST `generatedAt` timestamp. The `tokens` field is never serialized. The other nine dashboard routes are stubs returning `501 {"error":"not_implemented"}`; unknown routes return `404 {"error":"not_found"}`. **No coordinator-key auth and no CORS.** | `tests/test_board_empty.py` |
| Claim core (`src/common/claim.py`) | Offline helpers using a single conditional `UpdateItem`: atomic `offered → claimed` claim, rejected claims increment `Stats.doubleClaimsPrevented` with atomic `ADD`, and lease-expired `claimed → reassigning` release increments `autoReassigned` only on success. Illegal transition pairs are rejected in code. **Not yet wired to Telegram, API, or the workflow.** `scripts/claim_race.py` is the live 20-way race script (env `TABLE_NAME`), **not yet run against a deployed stack.** | `tests/test_claim.py`; `tests/test_claim_concurrency.py` (moto, 20 parallel claims) |
| SAM template (`template.yaml`) | Six on-demand DynamoDB tables (`Items`, `Tasks`, `Volunteers`, `Locations`, `Stats`, `ProcessedUpdates`) with the keys/GSIs from `docs/DATA_MODEL.md`; one Python 3.12 `api` Lambda; an HTTP API with 10 dashboard routes; one scoped IAM role (no wildcard actions or resources); one CloudWatch log group. No state machine resource. **Never deployed.** | `tests/test_template.py`; `cfn-lint template.yaml` (offline checks only) |
| Dashboard (`web/`) | React/Vite coordinator UI wired to `VITE_API_BASE_URL` with runtime `X-Coordinator-Key` input, empty/loading/error states, paste-messages ingest box, review queue (`approve`/`edit`/`reject` with `needsReview` pins), 4-column board, and counter strip. Built cleanly (`tsc && vite build`); not yet hosted. | `web/src/App.tsx`; `web/src/api/client.ts` |
| Parser (`src/parser/`) | Rule-based fallback parser (`src/parser/fallback.py`), guardrails (`src/parser/guardrails.py`), pydantic schema (`src/parser/schema.py`), Bedrock + Strands parser (`src/parser/bedrock_strands.py` behind `PARSER_MODE`/`PARSER_MODEL_ID` with automatic fallback), and prompt-injection tests. | `tests/test_parser_fallback.py` (13 passed); `tests/test_parser_guardrails.py` + `tests/test_parser_schema.py` (21 passed); `tests/test_parser_bedrock.py` (2 passed); `tests/test_prompt_injection.py` (1 passed) |
| Core loop (`src/api/`, `src/workflow/`, `src/telegram/`) | `POST /ingest` + `/items/{itemId}/{approve,reject}`, deterministic matching (`src/api/match.py`), atomic task dispatch (`src/api/dispatch.py`), Step Functions lifecycle handlers (`src/workflow/handlers.py`), and Telegram webhook (`src/telegram/webhook.py`) with secret-token auth and `ProcessedUpdates` dedupe. | `tests/test_ingest_review.py` (2 passed); `tests/test_match.py` (1 passed); `tests/test_dispatch.py` (1 passed); `tests/test_workflow.py` (3 passed); `tests/test_telegram_webhook.py` (2 passed) — **46 passed in 6.33s** |
| Tooling | `make lint` runs `ruff check src tests scripts`; `make test` runs `pytest` and fails if tests fail, error, or are missing. `make eval` and `make demo-seed` are not implemented and exit non-zero. | `Makefile`, `pyproject.toml`, `tests/` |
| Deployment | **Not deployed.** No AWS stack, no API URL, no stack outputs. The SAM CLI is not installed in the development environment. | `docs/PROGRESS.md` blockers |

## Planned (not implemented yet)

- **M1 — Ingest, parse, review:** `POST /ingest`, Bedrock/Strands parser and rule-based fallback, pydantic validation, confidence gating and `needsReview`, `PATCH /items/{itemId}`, approve/reject persistence.
- **M2 — Locations and gazetteer:** seeded synthetic shelter/area list (~15 areas with lat/lon and aliases), deterministic alias matching, haversine distance.
- **M3 — Matching proposals:** `POST /match/run`, deterministic urgency/distance proposals with quantity splits, edit/cancel proposals.
- **M4 — Telegram dispatch and claim wiring:** volunteer registration, dispatch to top-K volunteers, Claim button, callback -> claim core, next-task offer, and workflow token handoff. The offline atomic claim/release core exists (see table above); Telegram and dispatch are not built.
- **M5 — Step Functions workflow:** claim/pickup/delivery timeouts, widen/re-offer, automatic reassignment, escalation, delivery finalization, processed-update idempotency.
- **M6 — Live dashboard and counters:** dashboard wired to the API, `GET /stats`, people-covered, double-claims-prevented, auto-reassigned, and deliveries counters. Today only the empty `/board` route and a mock UI exist.
- **M7 — Deployment and hosting:** first SAM deploy with recorded region/stack and `/board` `200` evidence, Amplify Hosting deploy, rendered architecture diagram, clean-checkout deploy verification.
- **M8 — Tests and parser evaluation:** full `docs/TEST_PLAN.md` suite, gold-set parser evaluation in `eval/results.md`, demo seed script.
- **Security:** `X-Coordinator-Key` enforcement on dashboard routes, CORS for the dashboard origin, SSM/Secrets Manager wiring, review of `rawText` exposure.
- **Demo:** demo-speed configuration, recorded demo video, writeup (`docs/DEMO_SCRIPT.md`, `docs/SUBMISSION.md`).

> Planned AWS services (not in the template yet): Step Functions, Amazon Bedrock via Strands Agents, Telegram Bot API, Amplify Hosting. What is in the template today: AWS SAM, Lambda, API Gateway HTTP API, DynamoDB, CloudWatch Logs.

## Local checks

```bash
python -m pip install -r requirements-dev.txt
make lint
make test
```

`make lint` and `make test` require GNU make. Without make, run the same checks directly:

```bash
python -m ruff check src tests scripts
python -m pytest
```

Both commands run offline; no AWS credentials are needed. There are no deployed-stack tests yet.

## Deploy (planned — not yet run)

Deployment has never been executed and is not verified. The template exists and passes offline contract tests and `cfn-lint`, but `sam build`, `sam deploy`, and the output `ApiEndpoint` have not been run or checked against AWS. This section will list the verified commands and recorded region/stack outputs once the first deploy happens; until then, treat any deploy procedure as unverified.

## Demo data disclaimer

All shelters, areas, volunteers, and messages used in the web mock, tests, and future demos are **synthetic** unless explicitly labeled otherwise. No real personal data is stored.

## AI tools

AI coding assistants were used to draft code, tests, and documentation. The disclosure checklist is maintained in `docs/SUBMISSION.md` and will be completed before submission.

## License & credits

To be filled at submission time; credit and license anything the team did not write (see `docs/SUBMISSION.md`).
