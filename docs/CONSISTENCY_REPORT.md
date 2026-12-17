# CONSISTENCY_REPORT — cross-file cross-check of the planning artifact set

Method: every planning file (`docs/*.md`, `docs/DECISIONS/ADR-*.md`, `docs/tickets/T01-T14.md`, `docs/PROMPTS.md`, `.kiro/specs/blanket-run/*.md`, `.kiro/steering/*.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `README.md`, `Makefile`, `.env.example`, `docs/openapi.yaml`) was checked against the contract dimensions below; mismatches were fixed in place, then rescanned (stale-literal scan and encoding-artifact scan both return zero matches).

Dimensions checked:
1. Table names: Items, Tasks, Volunteers, Locations, Stats, ProcessedUpdates — identical across DATA_MODEL, ARCHITECTURE, SECURITY, spec files, and ticket capsules.
2. Attribute names (incl. `tokens.claim/pickup/delivery`, `offeredTo`, `leaseExpiresAt`, `qtyTotal`/`qtyRemaining`, `regState`, `dedupeKey`) — DATA_MODEL is the single spelling source; WORKFLOW, TELEGRAM, SECURITY, API.md, openapi.yaml, tickets verified against it.
3. Item status values: pending_review, open, partially_assigned, fulfilled, expired, rejected — identical across DATA_MODEL, openapi.yaml (Item.status enum), tickets, spec requirements.
4. Task status values: proposed, offered, claimed, picked_up, delivered, reassigning, escalated, cancelled — identical across DATA_MODEL, WORKFLOW (logical view), ARCHITECTURE (state diagram), openapi.yaml (TaskBoardEntry.status enum), tickets, tasks.md.
5. Endpoint paths: POST /ingest; PATCH /items/{itemId}; POST /items/{itemId}/approve; POST /items/{itemId}/reject; POST /match/run; POST /tasks/{taskId}/dispatch; PATCH /tasks/{taskId}; POST /tasks/{taskId}/cancel; GET /board; GET /stats; POST /telegram/webhook — API.md route table and openapi.yaml paths match one-to-one; tickets reference only these paths.
6. Env/config names: AWS_REGION, STACK_NAME, COORDINATOR_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET, PARSER_MODEL_ID, PARSER_CONFIDENCE_THRESHOLD, PARSER_MAX_QTY, DEMO_SPEED, CLAIM_TIMEOUT_SECONDS, PICKUP_TIMEOUT_SECONDS, DELIVERY_TIMEOUT_SECONDS, CLAIM_ATTEMPTS_MAX, DISPATCH_TOP_K, TABLE_PREFIX (AWS_PROFILE local-only) — `.env.example`, design.md config contract, T02, WORKFLOW section 4/profile keys, and tickets use identical spellings.
7. REQ IDs: REQ-M1..M8 (with sub-ids), REQ-NFR-IDEM/SEC/LLM/DEMO/NOTTL/DATA/LOG — unique, stable, referenced identically from requirements traceability, tasks.md, and ticket headers.
8. Ticket IDs: T01-T14 — unique; each appears in tasks.md, in the requirements traceability table, and as a file `docs/tickets/TXX.md`; dependency chain in tasks.md matches each ticket's "Depends on".
9. Test IDs: TEST_PLAN rows 1-15 — every row referenced by at least one REQ/ticket and vice versa (test 5 owned by T14's eval run; tests 1-4, 6-15 verified in T13).
10. Workflow state/Lambda set: wf_init, wf_offer, wf_pickup, wf_delivery, wf_widen, wf_release, wf_finalize, wf_escalate — WORKFLOW states/ASL, T11 file list, SECURITY IAM rows now all name the same set (fix F9/F10).

## Fixes applied

| ID | Fix |
|---|---|
| F1 | Attempt-cap key standardized as `CLAIM_ATTEMPTS_MAX` everywhere it had appeared as `MAX_ATTEMPTS`: WORKFLOW states table, config-profile table, ASL Choice placeholder, invariant 5; SECURITY cost row; DATA_MODEL Task transition trigger; aligned with `.env.example`, T02/T11, and spec requirements (REQ-M5.1). |
| F2 | Offer-status semantics clarified and made single-sourced in DATA_MODEL: expression 3 rewritten (reserve sets `partially_assigned`; restore returns `open`; matcher filters on status set + `qtyRemaining > 0`); the two ambiguous fulfilled rows in the Items transition table were unified into one row stating request-vs-offer fulfillment conditions; expression 8's restore branch conditions stated explicitly (restores only from `offered`/`escalated`, never from `proposed`). |
| F3 | `.kiro/specs/blanket-run/tasks.md` header referenced a wrong path (`docs/.kiro`) and duplicated "REQ IDs" wording; corrected to the requirements.md path and tightened; dependency-chain arrows normalized to ASCII (`->`, `||`). |
| F4 | `.kiro/steering/structure.md` canonical-docs list extended with the ticket pack (`docs/tickets/T01-T14.md`), `docs/PROMPTS.md`, `docs/CONSISTENCY_REPORT.md`, and the Kiro spec files; the planned tree gained `scripts/` and `tests/deployed/` rows so the layout matches T04/T09/T10/T13 file lists. |
| F5 | `AGENTS.md` canonical-docs section extended with ticket pack, spec paths, prompts, and consistency log; the commands table gained the rows tickets actually reference (`pytest -m deployed`, `make verify-clean-deploy`); punctuation normalized to ASCII. |
| F6 | `docs/SECURITY.md` cost row's attempt-cap literal replaced with the standardized backticked `CLAIM_ATTEMPTS_MAX`. |
| F7 | `docs/DATA_MODEL.md` normalized wholesale (in the F8 repair): enum-style bars replaced with comma lists; Stats read pattern notation (`GetItem x4`); expression 7 keyed explicitly by `requestId`; counter rules reference `CLAIM_ATTEMPTS_MAX`; ProcessedUpdates retention note references ADR-0005. |
| F8 | **Encoding incident and repair.** A PowerShell `Set-Content` edit pass double-encoded non-ASCII characters (em dashes, arrows, middle dots) in the five files it rewrote (WORKFLOW.md, DATA_MODEL.md, structure.md, AGENTS.md, tasks.md), leaving mojibake bytes on disk. All five files were rewritten cleanly as UTF-8 through the file tool with ASCII punctuation, and two final scans confirm zero stale literals and zero encoding artifacts across every planning file. Standing rule recorded: planning docs are edited with file tools, not shell rewrites; non-ASCII punctuation is avoided unless meaningful. |
| F9 | Workflow state set reconciled: the table-only pass states (`Claimed`, `DeliveredPickup`) that never existed in the draft ASL were removed, and `Widen`'s integration was corrected from a `wf_offer` side-effect to Lambda `wf_widen`, matching T11's file list. |
| F10 | ASL timeout placeholders renamed to the canonical env names (`${CLAIM_TIMEOUT_SECONDS}`, `${PICKUP_TIMEOUT_SECONDS}`, `${DELIVERY_TIMEOUT_SECONDS}`), and the WORKFLOW config table now maps profile keys to those env names, matching `.env.example` and T02/T11. |
| F11 | `docs/SECURITY.md` IAM table gained the missing `wf_widen` row (Tasks Get/Update, Volunteers Get/Query, logs only), so every workflow Lambda in WORKFLOW/T11 has an explicit least-privilege row. |

## Residual ambiguities (deliberate, with owners)

1. GSI names (`status-window-index`, `status-lease-index`, `offer-id-index`, `request-id-index`, `area-index`) are planning-proposed identifiers; final spellings are fixed when `template.yaml` is written and must be backported to DATA_MODEL in the same change (VERIFY-6). Owner: T01/T03.
2. Conditional-write expression strings are design-level; exact boto3 update/transaction syntax and TransactWriteItems limits are confirmed at code time (VERIFY-9). Owner: T03.
3. `peopleCovered` counts every delivered item's qty, including `itemKind = other` (ASSUMPTION in DATA_MODEL). If the team prefers blanket/jacket-only counting, change exactly one line in DATA_MODEL's counter rules plus finalize expression 7's note before T11 codes it. Owner: coordinator decision at T11 kickoff.
4. ASL `${...}` placeholders are template-substitution tokens; SAM must resolve them to JSON numbers, not strings (VERIFY-6). Owner: T11.
5. Stats reads are specified as four keyed Gets; a batched read is an implementation choice that does not change the contract. Owner: T12.
6. The internal dedupe key `callback_id` is named by our docs; its provenance field inside Telegram's callback payload is confirmed at VERIFY-7 closure. Owner: T09.
7. Item expiry (`expired`) is enforced by deterministic checks at dispatch/claim/board time only; there is no scheduled sweeper by design (scope lock — Step Functions owns timing). Accepted residual, restated in writeup limitations. Owner: T08/T12.
8. The `scripts/` directory addition to the planned tree is within BLUEPRINT Section 12's "seeded by a script" language but is technically a layout extension; recorded here so it is a documented decision rather than silent drift (also logged in PROGRESS.md decisions log).
