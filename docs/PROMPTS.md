# PROMPTS — copy-paste prompts for any AI editor session

Use these verbatim, replacing only the placeholders in `{braces}`. They assume the repo contains the planning docs (`docs/`) and the ticket pack (`docs/tickets/T01..T14.md`). They intentionally restate the hard rules so a fresh session cannot miss them.

## A. Start a ticket in a fresh session (Kiro, Antigravity, Claude Code, Cursor)

```
You are working on Blanket Run, a 4-day AWS hackathon build (event window Dec 17–20, 2026; no commits may predate Thu Dec 17 08:00 IST). Work only inside the planned repo layout; do not add services, channels, or features beyond the locked scope.

Read, in this order, before writing anything:
1. .kiro/steering/product.md, .kiro/steering/tech.md, .kiro/steering/structure.md
2. AGENTS.md (operating contract)
3. docs/PROGRESS.md (current status, decisions log, next up, blockers)
4. docs/BLUEPRINT.md section 5 (scope lock) and section 13 (tickets/acceptance)
5. Your assigned ticket file: docs/tickets/{TXX}.md — it is self-contained; follow its "Read first" list exactly.

Then implement ticket {TXX} only:
- Follow the ticket's Goal, Implementation notes and constraints, Files to create/modify, and Out of scope exactly.
- Hard rules: the LLM only parses (pydantic-validated, human-gated); deterministic code makes every decision; never hard-code Bedrock model IDs (config/SSM only, env names exactly as .env.example); treat all message text as untrusted data; no secrets in the repo (SSM/Secrets Manager only); never rely on DynamoDB TTL for timing (Step Functions timeouts + leaseExpiresAt conditionals); every state change goes through the conditional expressions in docs/DATA_MODEL.md; timeouts/attempts/top-K come only from src/common/config.py with DEMO_SPEED=1 selecting the demo profile.
- If an AWS/Strands/Telegram fact is uncertain, record it in docs/VERIFY.md as VERIFY-n and code against the documented contract instead of guessing. Reference open VERIFY-n ids from your ticket rather than resolving them by assumption.
- Tests: write the ticket's listed tests and land them in the same commit; a ticket is done only when its acceptance criteria are demonstrably met.
- When done: update docs/PROGRESS.md (status board, decisions log, next up, blockers) and add any problem/cause/fix entry to docs/WHAT_FOUGHT_BACK.md. Do not start any other ticket.

Do not run git init or any commit before the event clock has started; during the planning phase, edit docs only.
```

Editor-specific one-liners to append when useful:

- Kiro: "Use the spec files at .kiro/specs/blanket-run/ (requirements.md, design.md, tasks.md) for REQ ids and ordering; check off your task in tasks.md only at Definition of Done."
- Antigravity / Cursor: "Treat docs/openapi.yaml and docs/DATA_MODEL.md as the authoritative contracts; do not invent endpoint paths, table names, or status values."
- Claude Code: "Read CLAUDE.md first; it points at AGENTS.md."

## B. End-of-session handoff prompt

```
Session close-out for Blanket Run. Do the following and nothing else:

1. Update docs/PROGRESS.md:
   - Status board: set every artifact/ticket you touched to its true state (DONE / IN PROGRESS / BLOCKED).
   - Decisions log: append one line per decision actually made this session (scope/config/naming), referencing the ticket id or REQ id.
   - Next up: replace with the concrete next actions, including which ticket file starts next and any dependency that must land first.
   - Blockers: list anything stuck, with owner and what unblocks it; keep the entry format (BLOCKER — owner — unblocker — date raised).
2. Update docs/tickets/<your ticket>.md only if constraints changed materially (do not rewrite acceptance criteria).
3. Append entries to docs/WHAT_FOUGHT_BACK.md for every real failure hit this session (problem → cause → fix, commit/test reference).
4. Update docs/VERIFY.md: close VERIFY-n items you confirmed (fact + source link), add new ones for anything you had to guess around.
5. Report in plain text: what is finished, what is half-done and where it stopped, which tests pass/fail, and the single biggest risk you are leaving behind.
```

## C. Cross-editor consistency prompt (use before switching tools)

```
Blanket Run consistency pass. Without changing application behavior: verify that table names (Items, Tasks, Volunteers, Locations, Stats, ProcessedUpdates), attribute names, Item status values (pending_review, open, partially_assigned, fulfilled, expired, rejected), Task status values (proposed, offered, claimed, picked_up, delivered, reassigning, escalated, cancelled), endpoint paths (docs/API.md), env var names (.env.example), REQ ids (.kiro/specs/blanket-run/requirements.md), and ticket ids (docs/tickets/) are identical across docs, specs, and code. Fix mismatches in the docs/specs, append findings to docs/CONSISTENCY_REPORT.md, and note anything still ambiguous.
```
