# PROGRESS — status board, decisions log, next up, blockers

This is the cross-editor handoff file. Every agent session ends by updating this page (AGENTS.md session protocol). Keep entries terse; detail belongs in the referenced doc.

## Telegram and Step Functions integration, 19 December 2026

The production integration uses three Lambda functions, a Standard callback state machine and SSM SecureStrings. The SAM build, template validation, Ruff and 90 tests passed. The integration test uses Moto, mocked Telegram transport and mocked Step Functions calls. Live deployment remains blocked by InvalidClientTokenId on the configured AWS profile. No real bot registration or messages occurred. See [the setup guide](TELEGRAM_SETUP.md).

## Local integration update, 19 December 2026

The local dashboard supports review through delivery with a simulated volunteer selector. Dispatch reserves the offer, matching accounts for active tasks, and cancellation releases unclaimed reservations. The assigned volunteer confirms pickup and delivery. The browser walkthrough verified cancellation, a conflicting claim and delivery of 15 blankets. All 87 Python tests, Ruff and the Vite production build passed. The local database is temporary.

All ten dashboard routes work locally. The browser walkthrough verified a quantity change, escalation after three rounds and completion by a replacement volunteer after a missed pickup. Real Telegram and AWS deployment remain open. The local simulator uses the coordinator key and local synthetic identities. It does not exercise a real Telegram webhook or Step Functions execution.

## Earlier status board

| Area | Status | Notes |
|---|---|---|
| Planning artifacts (docs/) | DONE | Full artifact set current; source normalized in docs/BLUEPRINT.md |
| Spec review resolutions | ADOPTED | docs/SPEC_REVIEW.md items 1–10 are build-binding |
| ADRs | ADOPTED | ADR-0001…0006 under docs/DECISIONS/ |
| Kiro spec pack | DONE | .kiro/specs/blanket-run/{requirements,design,tasks}.md — REQ-M1…M8 + REQ-NFR-*, traceability complete |
| Ticket pack | DONE | docs/tickets/T01–T14.md, ordered skeleton → core loop → evidence; each self-contained |
| Session prompts | DONE | docs/PROMPTS.md (ticket-start prompt, handoff prompt, consistency prompt) |
| Consistency pass | DONE | docs/CONSISTENCY_REPORT.md lists fixes applied and residual ambiguities |
| Open questions | TRACKED | VERIFY-2, VERIFY-6 CLOSED; VERIFY-1, 3…5, 7…12 OPEN; spike findings in docs/VERIFY.md |
| Parser spike (`spike/`) | BLOCKED | Strands 1.70.0 script + local schema checks ready; Bedrock Converse blocked by account model authorization (`ValidationException: Operation not allowed`) |
| Code / template.yaml | IN PROGRESS | T01 files/tests written plus `src/common/claim.py` and `scripts/claim_race.py`; local `pytest` 32 passed (incl. moto 20-way claim race), `ruff` clean, `cfn-lint` clean; `make lint`/`make test` run real tools; guided deploy not run yet (pending user) |
| M1–M8 (Must-haves) | IN PROGRESS | Per-must-have status and evidence below; T01 awaiting guided deploy + `/board` 200 evidence, then T02 → T14 per .kiro/specs/blanket-run/tasks.md |
| Should-haves | NOT STARTED | behind all Must-haves (ROADMAP Sat evening) |
| Event admin (accounts, verification, bot, budget) | NOT STARTED | Thu morning checklist, docs/ROADMAP.md |

### Must-have status (M1–M8)

Status values: `NOT STARTED` / `IN PROGRESS` / `DONE`. Evidence is a test name or command runnable from the repo root; no must-have is `DONE` without passing evidence.

| Must-have | Status | Evidence |
|---|---|---|
| M1 — Ingest, parse, review | IN PROGRESS | Rule-based fallback parser + pydantic schema + guardrails pass in `tests/test_parser_*.py` (10 synthetic messages en/hinglish/hi/mr + unknown location); `POST /ingest`, `PATCH /items/{itemId}`, approve/reject still 501 (`tests/test_board_empty.py::test_handler_stubs_remaining_dashboard_routes`); no Bedrock path or gold set yet |
| M2 — Locations and gazetteer | NOT STARTED | Only the `Locations` table schema exists (`tests/test_template.py::test_six_tables_match_data_model_keys_and_gsis`); no seed script, alias matching, or distance code |
| M3 — Match proposals | NOT STARTED | `POST /match/run`, `PATCH /tasks/{taskId}`, `POST /tasks/{taskId}/cancel` return 501 (`tests/test_board_empty.py::test_handler_stubs_remaining_dashboard_routes`); no matcher code |
| M4 — Telegram dispatch and atomic claim | IN PROGRESS | Claim core implemented with single conditional `UpdateItem` (`src/common/claim.py`): claim success/already-claimed/wrong-state and lease-expired release pass in `tests/test_claim.py`; 20-way moto race gives 1 winner, 19 `already_taken`, `doubleClaimsPrevented == 19` in `tests/test_claim_concurrency.py`; `scripts/claim_race.py` ready but not run (no deployed stack). Still missing: Telegram registration/webhook, dispatch route, next-task offer, token handoff (`POST /telegram/webhook` absent, dispatch still 501) |
| M5 — Step Functions workflow | NOT STARTED | No `AWS::Serverless::StateMachine` resource (`tests/test_template.py::test_http_api_exposes_dashboard_routes_and_one_lambda`); no timeout, token, reassignment, or finalize code |
| M6 — Dashboard and counters | IN PROGRESS | Empty board works: `GET /board` returns 200 with every status key (`tests/test_board_empty.py::test_handler_get_board_returns_200_with_empty_board`); `web/` is mock-only and not wired to the API; `GET /stats` returns 501 (`tests/test_board_empty.py::test_handler_stubs_remaining_dashboard_routes`); no counter logic |
| M7 — SAM deploy, README, architecture diagram | IN PROGRESS | Template passes offline contracts (`tests/test_template.py`) and `cfn-lint template.yaml`; README rewritten to claim only existing behavior; deploy never run (no stack/URL), no Amplify hosting, no rendered diagram |
| M8 — Automated tests and parser eval | IN PROGRESS | `make test` → 32 passed; `make lint` → ruff clean; no gold set or `eval/` harness (`make eval` exits non-zero); tests cover T01 template, empty board, and offline claim/release |

## Decisions log (append-only; one line each)

| Date | Decision | Ref |
|---|---|---|
| pre-event | Task gains `proposed` status + `PATCH /tasks/{id}`, `POST /tasks/{id}/cancel` for proposal review (minimal spec-required surface) | SPEC_REVIEW 1 |
| pre-event | Quantity reserve on dispatch, restore on cancel; request decrement only in finalize transaction | SPEC_REVIEW 2, DATA_MODEL |
| pre-event | Task stores phase token map (`tokens.claim/pickup/delivery`), never API-exposed | SPEC_REVIEW 3 |
| pre-event | Stale-claim release via pickup-timeout path closes the SendTaskSuccess crash window | SPEC_REVIEW 4 |
| pre-event | ProcessedUpdates table gates webhook/callback idempotency | SPEC_REVIEW 5 |
| pre-event | All timeouts from one config profile; DEMO_SPEED=1 selects seconds-scale | SPEC_REVIEW 6 |
| pre-event | Canonical doc names: DECISIONS/, WHAT_FOUGHT_BACK.md (lowercase variants forbidden) | SPEC_REVIEW 10 |
| pre-event | People-covered counts every delivered item qty, assumption shown on screen | DATA_MODEL counters |
| pre-event | Attempt-cap env/config name standardized as CLAIM_ATTEMPTS_MAX everywhere (WORKFLOW, SECURITY, .env.example, tickets, spec) | CONSISTENCY_REPORT F1 |
| pre-event | Offer status semantics fixed: reserve → `partially_assigned`, restore → `open`, offer fulfilled only when qtyRemaining = 0 (fully committed) | CONSISTENCY_REPORT F2 |
| pre-event | Workflow Lambda set reconciled to wf_init/offer/pickup/delivery/widen/release/finalize/escalate; ASL timeout placeholders renamed to `*_SECONDS` env names; SECURITY IAM table gained the `wf_widen` row | CONSISTENCY_REPORT F9–F11 |
| pre-event | Planned tree extended with `scripts/` and `tests/deployed/` (documented layout decision, not silent drift) | CONSISTENCY_REPORT residual 8 |
| pre-event | Ticket order T01–T14 adopted as execution plan; T10/T11 integration window owns the full claim→workflow handoff | tasks.md, T10/T11 |
| 2026-12-17 | T01 skeleton defaults: table names `<TablePrefix>-{Items,Tasks,Volunteers,Locations,Stats,ProcessedUpdates}` with `blanket-run` default; HTTP API `$default` stage; one `api` Lambda with GET `/board` empty grouped payload and 501 stubs for the other nine dashboard routes; coordinator-key auth deferred to T02/T06; `Region` parameter default `ap-south-1` is provisional until VERIFY-1 | T01, VERIFY-6 |
| 2026-12-17 | End-to-end ingest/parse/review/dashboard flow wired: fallback parser (13 tests), `POST /ingest` + `/items/{id}/{approve,reject}` (Decimal confidence fix, 2 tests), Bedrock+Strands parser behind `PARSER_MODE`/`PARSER_MODEL_ID` with fallback (2 tests), `web/` wired to real API with `template.yaml` CORS, and prompt-injection test (1 test). | T05, T06, T07 |
| 2026-12-17 | Core loop implemented: deterministic matching (`src/api/match.py`, 1 test), atomic dispatch (`src/api/dispatch.py`, 1 test), Step Functions lifecycle handlers (`src/workflow/handlers.py`, 3 tests), and Telegram webhook with secret-token auth, `ProcessedUpdates` dedupe, and Claim/Pickup/Delivery callbacks (`src/telegram/webhook.py`, 2 tests). | T08, T09, T10, T11 |
| 2026-12-17 | Integrity fixes from `docs/AUDIT_2026-12-17-1530.md`: `make lint`/`make test` run ruff/pytest and fail on errors or missing tests; unimplemented `make eval`/`make demo-seed` exit non-zero; README claims only existing behavior; M1–M8 status table with evidence added | audit, Makefile, README |
| 2026-12-17 | Atomic claim/release in `src/common/claim.py`: single conditional `UpdateItem` (`offered→claimed`; `claimed→reassigning` only when `claimedBy` matches and `leaseExpiresAt < now`), `TASK_TRANSITIONS` rejects illegal pairs, `doubleClaimsPrevented` ADD on claim condition failure, `autoReassigned` ADD only on successful release; moto 20-way race proof offline; live `scripts/claim_race.py` pending deploy | T03/T10/T11 claim core |
| 2026-12-17 | Parser v1 fallback (`src/parser/{schema,locations,fallback,guardrails}.py`): pydantic `ParsedItem`/`ParseResult`, synthetic approved locations in `data/shelters.json` + `data/gazetteer.json`, deterministic regex fallback for en/hi/mr/hinglish with confidence 0.5 and honest parser identity; guardrails force review on low confidence, unresolved location, or out-of-bounds qty (`PARSER_CONFIDENCE_THRESHOLD` default 0.8, `PARSER_MAX_QTY` default 1000 marked ASSUMPTION) | T05, M1/M2/M8 step 1 |

## Next up

1. Run the T01 guided deploy with the chosen region (commands in docs/tickets/T01.md once README deploy section is verified); verify `GET /board` returns 200 with all empty status keys and all six tables exist; record actual region/stack names here and commit T01.
2. T02: extend `src/common/config.py` (already has `TABLE_PREFIX` table-name resolution) with demo-speed profiles, secret resolution, and structured logging; wire SSM reads/secrets IAM and close VERIFY-11.
3. Close VERIFY-1/3 (Bedrock + Strands + model config) and lock the region when access is enabled — blocks parser path choice (T05).
4. T03 data layer next, then T04 ∥ T05; close VERIFY-7 before Telegram code (T09), VERIFY-5 (T06), VERIFY-4/9 (T03/T11), VERIFY-12 (T11).
5. Outreach messages out by Thu 12:30 (validation plan); Friday 10:00 call slot reserved.

## Blockers

- BLOCKER — AWS account owner — enable Bedrock model access/agreement in console (all tested models/profiles return `ValidationException: Operation not allowed`; `authorizationStatus=NOT_AUTHORIZED`, contact verification `UNVERIFIED`) — 2026-12-17. Unblocks parser spike 5-message run and VERIFY-1/3.
- BLOCKER — user — T01 guided deploy has not run (explicitly deferred); install SAM CLI, run `sam build` + `sam deploy --guided` per docs/tickets/T01.md, verify `/board` 200 and six tables, then record region/stack names and close T01 — 2026-12-17.

(Format: BLOCKER — owner — what unblocks it — date raised.)
