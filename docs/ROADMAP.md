# ROADMAP — hour-by-hour, Thu 08:00 IST Dec 17 → Sun submission Dec 20

Team: A (parser/eval), B (workflow/DynamoDB/claim), C (dashboard/Telegram UX), D (infra/SAM/tests/README/video/outreach). Merge C into B if fewer than four people. "Everyone" = all hands. All work follows AGENTS.md session protocol; PROGRESS.md is updated at every checkpoint.

## Thursday Dec 17 — skeleton deployed

| Time (IST) | Work | Owner |
|---|---|---|
| 08:00–09:00 | Clock-start commit (repo exists from 08:00 onward, nothing earlier). Everyone confirms registration/student verification status; open AWS account checklist started | Everyone |
| 09:00–11:00 | T1 SAM skeleton: tables (empty), HTTP API, `/board` route returning empty payload; deploy guided | D (+B review) |
| 09:00–11:00 | T3 parser v1 start: pydantic schema, prompt harness, fallback parser skeleton, config module (no model id literals) | A |
| 11:00–12:30 | Billing alert + budget; region decision closed after Bedrock availability check (VERIFY-1) and model access request; record choice in DECISIONS log on PROGRESS.md | D |
| 12:30–13:30 | Break / outreach messages sent (validation plan) — non-blocking | C |
| 13:30–15:30 | T2 seed data: `data/shelters.json`, `gazetteer.json` (~15 areas), 5 synthetic volunteers; seeding script via `make demo-seed` | C |
| 13:30–15:30 | Parser v1 continue: Strands-on-Bedrock invocation behind config switch; schema validation + guardrails + review-stub path; fallback wired | A |
| 15:30–17:00 | **Checkpoint C1:** deployed URL returns 200 for `/board`; seeds load; 10 sample messages parse (T1/T2/T3 acceptance) | Everyone |
| 17:00–19:00 | Telegram bot via BotFather; webhook registration with secret token; `/start` registration flow to Volunteer items (TELEGRAM §3) | C |
| 17:00–19:00 | Tests T1–T3 scaffolding: pytest config, markers, unit tests for schema/guardrails/seed script | D |
| 19:00–21:00 | Data-model helpers: conditional-expression library (all DATA_MODEL expressions), transaction wrappers, token store helpers | B |
| 21:00–22:30 | Dry-run of deploy from a clean checkout; fix template gaps; end-of-day PROGRESS.md checkpoint | D + B |

Cut rule Thursday: if Bedrock access is not confirmed working by 21:00, keep building with the rule-based fallback as the primary path (A) and re-check access Friday 09:00 — do not block the pipeline on Bedrock.

## Friday Dec 18 — the core loop

| Time | Work | Owner |
|---|---|---|
| 08:00–10:00 | T4 ingest endpoint + review/approve/reject routes (api Lambda); parser wired in with fallback | B (+A parser glue) |
| 08:00–10:00 | Dashboard: paste box, pending-review list with confidence + needsReview pins, approve/edit/reject actions | C |
| 10:00–11:30 | Outreach call(s) happen (validation plan): quote + any anonymized messages → gold-set additions | D |
| 10:00–13:00 | T5 matcher: urgency sort, haversine ranking, window overlap, quantity splitting, proposal persistence (`proposed` tasks) | B |
| 11:30–13:00 | Gold-set v1 drafted to 40–50 lines incl. Hindi/Marathi/Hinglish/adversarial | A |
| 13:00–14:00 | Break; verify-on-signed-out test of nothing yet — just lunch | — |
| 14:00–16:30 | T6 dispatch + Telegram Claim button + atomic claim conditional path + loser branch + counters; `POST /tasks/{id}/dispatch`, edit/cancel routes | B + C |
| 16:30–17:00 | **Checkpoint C2:** pasted message → approved item end to end (T4 acceptance) | Everyone |
| 17:00–20:00 | T7 state machine: all states per WORKFLOW.md, tokens persisted, demo-speed profile; release/re-offer/escalate Lambdas | B (+D review) |
| 17:00–19:00 | Dashboard board columns + stats panel with stated assumptions; escalated/reassigning badges | C |
| 19:00–21:00 | Run test 1 (concurrency, deployed demo profile) and tests 2–3 (timeout/reassign) — concurrency test must pass tonight | D + B |
| 21:00–22:00 | Fix fallout; PROGRESS.md checkpoint | Everyone |

Cut rules Friday: if the atomic-claim concurrency test is not green by 22:00, everything else freezes Saturday morning until it is — the claim guarantee is the product. If Telegram misbehaves irrecoverably by 20:00, drive claims from dashboard fallback buttons (dashboard shows task with Claim button for demo) and disclose honestly; Telegram stays in code and writeup.

## Saturday Dec 19 — completeness and evidence

| Time | Work | Owner |
|---|---|---|
| 08:00–10:00 | Full night-story dry run on deployed stack; log any manual database edit needed as a bug and fix it (T8 acceptance forbids manual edits) | Everyone |
| 10:00–12:00 | T9 eval harness: run gold set, produce eval/results.md, per-language table, headline number | A |
| 12:00–14:00 | T10 failure-path tests: bad parse, injection attempt, duplicate webhook, double delivery (tests 4, 5, 6, 13, 14) | D |
| 14:00–16:00 | README (deploy-from-scratch instructions), architecture diagram asset, DECISIONS ADRs finalized, WHAT_FOUGHT_BACK entries current | D + B |
| 16:00–17:00 | **Checkpoint C3:** definition-of-done dry run against BLUEPRINT §21 items 1–5 | Everyone |
| 16:00–18:00 | Demo-speed polish: seeded one-night messages staged, counter animations verified, two volunteer Telegram accounts ready | C |
| 18:00–19:00 | First recording attempt (screen + narration per DEMO_SCRIPT.md); review the take | D (voice), C (screen) |
| 19:00–21:00 | Should-haves in strict order: demo-speed final values → Hindi/Marathi eval numbers → CloudWatch dashboard; Builder Center post only if all else is green | A + D |
| 21:00–22:00 | Second recording rehearsal; list of pickups for morning | Everyone |

Cut rules Saturday: Should-haves are cut wholesale at 19:00 if any Must-have regressed during the day. If the eval table is incomplete by 21:00, ship with the fields that are measured and state the gap honestly — never fabricate numbers. If recording is impossible by 21:00, keep polishing and record Sunday 08:00 sharp.

## Sunday Dec 20 — ship early

| Time | Work | Owner |
|---|---|---|
| 08:00–09:30 | Final recording (two takes max), export under 3:00, captions checked | D + C |
| 09:30–10:30 | Upload to YouTube (public/unlisted), open link signed-out and verify playback | D |
| 10:30–12:00 | Final full-flow test on deployed stack (clean-seed reset, story run once, counters verified) | Everyone |
| 12:00–13:00 | Writeup final pass per SUBMISSION.md outline; AI-tools disclosure list complete; credits/licenses listed | A |
| 13:00–14:00 | Repo hygiene: clean history check (dates consistent), README eval table embedded, docs current | D |
| 14:00–15:00 | Team review of every submission field; teammate verification confirmed for all | Everyone |
| 15:00–16:00 | **Submit** (target: early evening at the absolute latest; hard internal deadline 20:00 IST) | D |
| 16:00–17:00 | Post-submit sanity: form receipt saved, video link re-checked signed-out, teardown/cost plan noted (post-judging cleanup scheduled) | D |

Sunday cut rules: any test red at 12:00 gets fixed only if the fix is under 30 minutes; otherwise the feature it guards is disclosed as broken/limited rather than hidden. No new code after 15:00. Submission happens before dinner, never near midnight.
