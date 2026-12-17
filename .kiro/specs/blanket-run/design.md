# Blanket Run — Design (.kiro/specs/blanket-run/design.md)

This page is a map, not a copy: authoritative detail lives in `docs/` and is linked per section. If this file and a linked doc disagree, the linked doc wins and this file must be fixed in the same change.

## System shape

`docs/ARCHITECTURE.md` is authoritative for the system and container views: coordinator dashboard (React/Vite on Amplify) → API Gateway HTTP API → `api` Lambda; Telegram bot → webhook route → `telegram_webhook` Lambda; one Step Functions Standard execution per Task with `.waitForTaskToken` phases; Bedrock via Strands Agents for parsing only; DynamoDB tables Items, Tasks, Volunteers, Locations, Stats, ProcessedUpdates; SSM/Secrets Manager for runtime secrets. It contains the four diagrams (system, claim sequence, task lifecycle state machine, deployment) and the per-service rationale table reused verbatim in the writeup.

## Components and ownership

| Component | Location (planned) | Responsibility | Ticket |
|---|---|---|---|
| SAM template | `template.yaml` | Tables, functions, state machine, HTTP API routes, IAM policies | T01, T02 |
| Config module | `src/common/config.py` | Single source of timeouts/attempts/top-K/thresholds/model-id resolution; demo profile switch | T02 |
| Data layer | `src/common/` (dynamo helpers, models) | All conditional expressions and transactions; token store; dedupe puts | T03 |
| Seed script + data | `scripts/seed.py`, `data/*.json` | Synthetic shelters/areas/gazetteer/volunteers | T04 |
| Parser | `src/parser/` | Schema, prompt harness, guardrails, rule-based fallback | T05 |
| API routes | `src/api/` | Ingest/review/match/board/stats/dispatch/task-edit/cancel | T06, T08, T10, T12 |
| Dashboard | `web/` | Ingest/review UI, board + counters with stated assumptions | T07, T12 |
| Telegram | `src/telegram/` | Webhook, registration flow, send helpers, callback handling | T09, T10 |
| Workflow | `src/workflow/` | ASL definition JSON + wf_* Lambdas (init/offer/pickup/delivery/release/finalize/escalate/widen) | T11 |
| Tests + evidence | `tests/`, docs | Full test pack, deployed-stack evidence capture | T13 |
| Eval | `eval/` | Gold set, harness, results table | T14 |

## Interfaces

- **HTTP API surface:** `docs/API.md` (human summary) and `docs/openapi.yaml` (authoritative schemas). Auth: `X-Coordinator-Key` on dashboard routes; Telegram secret-token header on `/telegram/webhook`. Error codes 400/401/404/409/422/500 with meanings fixed in API.md. Endpoint set is closed: adding one requires a SPEC_REVIEW proposal.
- **Parser contract:** `docs/PARSER_SPEC.md` — pydantic `ParseResult`/`ParsedItem`, prompt, guardrails, confidence policy, fallback parser identity and disclosure.
- **Workflow contract:** `docs/WORKFLOW.md` — states, timeouts, retries, catch paths, per-phase token handling, draft ASL, invariants. Step Lambdas exchange a payload containing at least `taskId`, `attempt`, and phase identifiers.
- **Telegram contract:** `docs/TELEGRAM.md` — `callback_data` format `v1|{action}|{taskId}|{nonce}`, `/start` registration state machine, webhook registration commands (PowerShell + bash), idempotency layers.
- **Config contract:** env/SSM names exactly as `.env.example` (names only): `AWS_REGION`, `STACK_NAME`, `COORDINATOR_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `PARSER_MODEL_ID`, `PARSER_CONFIDENCE_THRESHOLD`, `PARSER_MAX_QTY`, `DEMO_SPEED`, `CLAIM_TIMEOUT_SECONDS`, `PICKUP_TIMEOUT_SECONDS`, `DELIVERY_TIMEOUT_SECONDS`, `CLAIM_ATTEMPTS_MAX`, `DISPATCH_TOP_K`, `TABLE_PREFIX`, plus `AWS_PROFILE` locally. No literal timeouts, attempt caps, model ids, or table names outside the config module and template definitions.

## Data models

`docs/DATA_MODEL.md` is authoritative: table schemas (Items, Tasks, Volunteers, Locations, Stats, ProcessedUpdates), GSIs, access-pattern table, conditional-write expressions 1–9, the allowed-transition tables for Items and Tasks (nothing else is legal), and counter-integrity rules. Quantity accounting rule: reserve offer `qtyRemaining` on dispatch; restore on legal cancellation; decrement request `qtyRemaining` only inside the finalize transaction.

## Error handling policy

- Conditional-write failures are expected control flow with dedicated branches (claim loser path, release guard, dedupe duplicate) — never generic 500s.
- Parser/validation failures degrade to zero-confidence review stubs; ingest never 500s on bad text.
- Telegram duplicate/stale-nonce callbacks return success-shaped no-ops.
- Step Functions task states retry only transient Lambda error classes; every terminal path ends in delivered, escalated, or coordinator-cancelled; `Finalize` failures escalate rather than end silently.
- Structured logs carry `correlationId`; scrub rule bans secrets and tokens (SECURITY.md §2).

## Testing strategy

`docs/TEST_PLAN.md` lists the 15 named tests (what each proves, how to run, pass criteria) covering BLUEPRINT Section 14 plus planning-phase guarantees (transition-table enforcement, token non-exposure, finalize atomicity, registration). Offline pytest suites use mocked AWS clients; deployed-stack tests (concurrency, timeout/reassign, idempotency, clean deploy) carry markers and run against the demo-speed stack. Parser evaluation runs via `make eval` against `eval/gold_messages.jsonl` (format and metrics in PARSER_SPEC §7). Evidence capture (screenshots/traces/tables) is a submission artifact produced in T13/T14.

## Security posture

`docs/SECURITY.md` is authoritative: threat/mitigation table (prompt injection, webhook spoofing, secret leakage, token exfiltration, replay, PII, cost abuse), data-handling rules, and the per-function least-privilege IAM table. IAM action spellings and secure-parameter plumbing are VERIFY-6/VERIFY-11 items, closed while writing the template.

## Open questions

`docs/VERIFY.md` VERIFY-1…VERIFY-11 must be closed at the points named in each ticket's "Read first" step; no ticket may assert an unverified AWS/Strands/Telegram fact in code.
