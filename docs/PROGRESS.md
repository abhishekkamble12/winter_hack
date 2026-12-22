# Blanket Run progress

## December 19, 2026

The deployment and manual AWS/Telegram results below are the team's recorded reports from December 19; they were not independently reverified in this close-out batch. No AWS API, CLI or deployment command was run here. Local simulation uses short deadlines and synthetic volunteers.

| Area | Verification |
|---|---|
| Review and locations | AWS accepted two sample records and matched the bundled locations. Bedrock was not used. |
| Matching and reservations | Edited a proposal from 15 to 12, dispatched it and verified the request reservation in DynamoDB. Cancellation released both sides. |
| Telegram | One approved tester completed registration, claim, pickup and delivery. The first delivery tap was reported as acknowledged but did not change the stored status. The tester completed the same task using a reissued Telegram button. |
| Step Functions | AWS confirmed claim, pickup and delivery callbacks on the successful run. The board showed one synthetic delivery of 15 blankets with no outstanding reservation. Two earlier attempts entered reassignment and were cancelled. All three executions finished and none remained active. |
| Competing claims | In an isolated AWS stack, two synchronized synthetic claims produced one winner and one blocked claim. Repeating the losing claim left the blocked counter at one. |
| Pickup timeout | Step Functions recorded a timeout in AwaitPickup after the eight-second demo deadline. The fourth synthetic volunteer received round two. The reservation stayed at three blankets, the previous winner’s pickup was rejected, and the replacement completed delivery. Replaying delivery did not increment counters again. |
| Dashboard | Hosted board, stats and dry-run matching returned 200. Local browser rehearsal covered a blocked claim, missed pickup, reassignment, delivery and logout. |
| Security | Missing credentials returned 401 on board and webhook. Dashboard key stays in memory. API responses use no-store. npm audit and the five packaged Python dependencies reported no advisories at review time. |
| Tests | Full local run: `.venv/bin/python -m pytest` — 117 passed (Python 3.14.11); `.venv/bin/python -m ruff check src tests scripts` — all checks passed. SAM and TypeScript builds were not run in this batch. The [evaluation](../eval/REPORT.md) reports 90.2% on 48 synthetic messages. |
| Core claim/workflow close-out | Webhook claim now calls the common atomic helper; callback failure responses remain retryable; ASL static and Moto-backed webhook tests added. These checks do not prove live DynamoDB contention or a deployed Step Functions run. |

The isolated run used the deployed Lambda worker and workflow definition with separate DynamoDB tables. The test driver called the webhook handler locally with synthetic button events. Telegram transport was disabled. A previous setup attempt offered the task to nobody because the test assigned a shelter as the volunteer area. We cancelled that attempt and reran with an approved area.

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

## December 22, 2026

- Ran `python -m pytest` on Windows (Python 3.14.7): **117 passed in 76.50s**.
- Audited git history (`44d9c8b`) and scanned tracked files for hardcoded secret patterns; none found.
- `ruff`, `tsc`/`vite` (`web/node_modules`), and `sam` CLI are not installed in this local Windows environment, so lint, frontend TypeScript build, and SAM template validation were not run here.
- Updated [SUBMISSION.md](SUBMISSION.md) with the per-language parser evaluation table from `eval/REPORT.md` and a build-challenge summary (`WF-2`) from `WHAT_FOUGHT_BACK.md`.

## Next up

Follow the [Telegram guide](TELEGRAM_SETUP.md) with more consenting testers to verify competing claims and actual timeout handoff between volunteers. Investigate any further mismatch between Telegram acknowledgements and stored state without logging message contents or credentials. Review the [submission checklist](SUBMISSION.md) before publishing.
