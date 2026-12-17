# Blanket Run — Requirements (.kiro/specs/blanket-run/requirements.md)

Scope is locked to BLUEPRINT Section 5 Must-haves (M1–M8) plus the non-functional guarantees the spec itself mandates. Requirement statements are EARS-formatted with stable IDs. Tickets live in `docs/tickets/T01..T14.md`; tests are numbered per `docs/TEST_PLAN.md`.

## Functional requirements

### REQ-M1 — Ingest, parse, review (BLUEPRINT M1)

- REQ-M1.1 — WHEN the coordinator submits text to `POST /ingest`, THE SYSTEM SHALL return zero or more schema-validated parsed items, each persisted as an Item with status `pending_review`, carrying `confidence`, `language`, `rawText`, a `needsReview` flag, and the parser identity (`bedrock-strands` or `rule-based-fallback`).
- REQ-M1.2 — WHEN parser output fails pydantic validation or quantity bounds, THE SYSTEM SHALL persist a zero-confidence `pending_review` stub retaining `rawText` rather than dropping or erroring the ingest.
- REQ-M1.3 — WHEN an item's `confidence` is below the configured threshold or its location did not resolve to an approved `locationId`, THE SYSTEM SHALL mark `needsReview` and SHALL NOT permit any transition out of `pending_review` except coordinator approval or rejection.
- REQ-M1.4 — WHEN the coordinator calls `POST /items/{itemId}/approve` for an item with a resolved `locationId` and status `pending_review`, THE SYSTEM SHALL transition the item to `open` under the conditional expression in `docs/DATA_MODEL.md` expression 1.
- REQ-M1.5 — WHEN the coordinator calls `POST /items/{itemId}/reject` or edits the item via `PATCH /items/{itemId}`, THE SYSTEM SHALL apply only coordinator-controlled fields and only from legal states, rejecting everything else with 422.
- REQ-M1.6 — WHEN the coordinator pastes a message in the dashboard, THE SYSTEM SHALL surface pending items with confidence and needsReview pins, and offer approve/edit/reject actions.

### REQ-M2 — Approved locations and gazetteer (BLUEPRINT M2)

- REQ-M2.1 — WHEN demo data is seeded, THE SYSTEM SHALL load a coordinator-approved Locations set (~15 areas/shelters, synthetic, labeled) with `name`, `kind`, `lat`, `lon`, `aliases` into the Locations table via the `demo-seed` script.
- REQ-M2.2 — WHEN parser output contains `location_text`, THE SYSTEM SHALL resolve it only through deterministic alias fuzzy matching against Locations; unmatched locations SHALL leave `locationId` null and force `needsReview`.
- REQ-M2.3 — WHEN an offer or request is dispatched/matched, THE SYSTEM SHALL compute haversine distances only from gazetteer `lat`/`lon`.

### REQ-M3 — Deterministic matching proposals (BLUEPRINT M3)

- REQ-M3.1 — WHEN the coordinator calls `POST /match/run`, THE SYSTEM SHALL create Task items in status `proposed` from open requests ranked by urgency (earliest `windowEnd`, then largest `qtyRemaining`) greedily assigned to offers ranked by haversine distance and time-window overlap, splitting quantities where needed.
- REQ-M3.2 — WHEN the coordinator edits (`PATCH /tasks/{taskId}`) or drops (`POST /tasks/{taskId}/cancel`) a proposal, THE SYSTEM SHALL apply only legal-state changes and SHALL produce byte-identical proposals for identical inputs on re-run.

### REQ-M4 — Telegram dispatch and atomic claim (BLUEPRINT M4)

- REQ-M4.1 — WHEN a task is dispatched (`POST /tasks/{taskId}/dispatch`), THE SYSTEM SHALL run the dispatch transaction (Task `proposed → offered`, offer quantity reserved), start exactly one Step Functions execution, and cause Claim buttons to be sent to top-K volunteers not yet in `offeredTo`.
- REQ-M4.2 — WHEN two or more volunteers tap Claim for the same task concurrently, THE SYSTEM SHALL transition exactly one task from `offered` to `claimed` via the conditional write of `docs/DATA_MODEL.md` expression 4, SHALL notify each loser with a polite "already taken", SHALL increment `Stats.doubleClaimsPrevented` by the number of losers, and SHALL offer the next open task to losers.
- REQ-M4.3 — WHEN a volunteer completes `/start` registration (area then name), THE SYSTEM SHALL create/update a Volunteer item with `areaId`, `name`, `active=true`; incomplete registrations SHALL NOT be dispatchable.
- REQ-M4.4 — WHEN a Telegram callback arrives with a stale nonce or wrong phase, THE SYSTEM SHALL reject its effect and reply "already taken"/finished-state copy without state change.

### REQ-M5 — Durable task lifecycle (BLUEPRINT M5)

- REQ-M5.1 — WHEN a dispatched task receives no valid claim within `CLAIM_TIMEOUT`, THE SYSTEM SHALL increment `attempt`, widen the broadcast to the next top-K volunteers excluding `offeredTo`, and after `CLAIM_ATTEMPTS_MAX` attempts SHALL transition the task to `escalated`.
- REQ-M5.2 — WHEN a claimed task passes `PICKUP_TIMEOUT` without pickup confirmation (or the volunteer taps "Can't do it"), THE SYSTEM SHALL conditionally release the claim only while `claimedBy` matches and the lease has expired (or decline is explicit), notify volunteer and coordinator, increment `Stats.autoReassigned` by exactly one, and re-offer the task.
- REQ-M5.3 — WHEN the volunteer confirms pickup and then delivery, THE SYSTEM SHALL move the task `claimed → picked_up → delivered` and SHALL finalize delivery in one atomic transaction (request `qtyRemaining` decrement, fulfillment at zero, `Stats.peopleCovered ADD qty`, `Stats.deliveries ADD 1`).
- REQ-M5.4 — WHEN pickup or delivery confirmation does not arrive within its configured timeout, THE SYSTEM SHALL transition the task to `escalated` in a coordinator-visible way.
- REQ-M5.5 — WHEN any workflow phase waits for a human callback, THE SYSTEM SHALL persist that phase's Step Functions task token on the Task item before messaging volunteers and SHALL never expose tokens through any API response.

### REQ-M6 — Board and counters (BLUEPRINT M6)

- REQ-M6.1 — WHEN the coordinator opens the dashboard, THE SYSTEM SHALL render `GET /board` results grouped by Item and Task status, including `escalated` tasks with `attempt` counts and `reassigning` badges.
- REQ-M6.2 — WHEN the coordinator views stats, THE SYSTEM SHALL render `GET /stats` counters (`peopleCovered`, `doubleClaimsPrevented`, `autoReassigned`, `deliveries`) together with the displayed assumption "one delivered item = one person covered".
- REQ-M6.3 — WHEN any counter would change, THE SYSTEM SHALL change it only as a side effect of the legal state transition defined for it in `docs/DATA_MODEL.md` §Counters.

### REQ-M7 — One-command deploy (BLUEPRINT M7)

- REQ-M7.1 — WHEN a fresh stack is deployed following only the README, THE SYSTEM SHALL provision tables, functions, state machine, and HTTP API via SAM such that `GET /board` returns 200 on empty state.
- REQ-M7.2 — WHEN the stack is deployed, THE SYSTEM SHALL host the built dashboard on Amplify Hosting with no manual console resource creation required for core flow.

### REQ-M8 — Tests and parser evaluation (BLUEPRINT M8)

- REQ-M8.1 — WHEN a ticket is completed, THE SYSTEM SHALL include its tests passing in the same commit.
- REQ-M8.2 — WHEN the gold set (`eval/gold_messages.jsonl`, 40–50 messages incl. Hindi/Marathi/Hinglish, multi-item, typos, adversarial) is evaluated, THE SYSTEM SHALL emit per-field accuracies (type, quantity, location, window), item-count accuracy, validity rate, per-language breakdown, and zero adversarial behavioral delta into `eval/results.md`, summarized in the README.

## Non-functional requirements

- REQ-NFR-IDEM — WHEN the same Telegram `update_id` (or the same callback effect under a second envelope) is delivered more than once, THE SYSTEM SHALL produce exactly one state effect via conditional puts to the ProcessedUpdates table and idempotent `SendTaskSuccess`/`SendTaskFailure` wrappers.
- REQ-NFR-SEC — WHEN any dashboard request lacks a valid `X-Coordinator-Key` or any webhook request lacks the valid Telegram secret-token header, THE SYSTEM SHALL respond 401 with no side effects; secrets SHALL live only in SSM/Secrets Manager; task tokens SHALL never appear in any API payload or log line.
- REQ-NFR-LLM — WHEN the model produces output, THE SYSTEM SHALL schema-validate it before any persistence and SHALL route low-confidence or unresolved-location output to human approval; model output SHALL never trigger matching, dispatch, claims, timeouts, or counters.
- REQ-NFR-DEMO — WHEN `DEMO_SPEED=1` is set, THE SYSTEM SHALL select the seconds-scale timeout profile from the single config module (`CLAIM_TIMEOUT_SECONDS`, `PICKUP_TIMEOUT_SECONDS`, `DELIVERY_TIMEOUT_SECONDS`, `CLAIM_ATTEMPTS_MAX`, `DISPATCH_TOP_K`); no timeout or attempt literal SHALL appear outside the config definitions.
- REQ-NFR-NOTTL — WHEN any timing decision is made, THE SYSTEM SHALL use Step Functions state timeouts plus conditional `leaseExpiresAt` checks, never DynamoDB TTL.
- REQ-NFR-DATA — WHEN demo or eval data is created, THE SYSTEM SHALL use synthetic, labeled data and SHALL NOT store or display real personal data, addresses, phone numbers, or raw chat ids in repo or video.
- REQ-NFR-LOG — WHEN any handler or workflow step runs, THE SYSTEM SHALL emit structured JSON logs carrying `correlationId` plus task/item ids, with secrets and tokens scrubbed.

## Traceability table (REQ → tickets → tests)

Test numbers refer to the `#` column of `docs/TEST_PLAN.md`.

| REQ | Tickets | Tests |
|---|---|---|
| REQ-M1 | T05, T06, T07 | 6, 14 |
| REQ-M2 | T04 | 6 (location guard), 15 |
| REQ-M3 | T08 | 11 |
| REQ-M4 | T09, T10 | 1, 13, 15 |
| REQ-M5 | T03 (foundation), T11 | 2, 3, 4 |
| REQ-M6 | T12 | 7, 12 |
| REQ-M7 | T01 | 8 |
| REQ-M8 | T13, T14 | 5, 7, 8 |
| REQ-NFR-IDEM | T03, T09 | 4, 9 |
| REQ-NFR-SEC | T02, T09, T12 | 12, 13 |
| REQ-NFR-LLM | T05, T06 | 5, 6 |
| REQ-NFR-DEMO | T02, T11 | 2, 3 |
| REQ-NFR-NOTTL | T03, T11 | 2, 3 |
| REQ-NFR-DATA | T04, T13 | seed/label checks in 15 |
| REQ-NFR-LOG | T02 | asserted informally across all tests |

Coverage note: every REQ maps to at least one ticket and at least one named test or seed/label check; every ticket T01–T14 appears above; every TEST_PLAN test 1–15 appears above.
