# RISKS

Register for the build window. Expanded from BLUEPRINT Section 20 with owners and trigger conditions. Review at every PROGRESS.md checkpoint.

| Risk | L | Impact | Mitigation | Trigger / tripwire | Owner |
|---|---|---|---|---|---|
| Bedrock access or quota blocked (model not enabled, region gap, quota) | Medium | Parser demo degrades | Check Thursday morning (VERIFY-1/2/3); rule-based fallback wired from day 1 (PARSER_SPEC §6); disclose fallback use honestly in writeup/video | Bedrock call failing after 21:00 Thu → switch primary to fallback; re-check Fri 09:00 | A |
| Too many moving parts / integration crunch | High | Core loop never assembles | Section 5 scope lock; cut Should-haves first; C1/C2/C3 checkpoints with acceptance gates; integration dry-run Thu 21:00 | Any Must-have unstarted at its checkpoint → freeze side work | D |
| Telegram webhook problems (registration, callbacks, retries) | Medium | Claim flow unusable on camera | Day-one bot + webhook test; nonce/phase checks; dashboard fallback Claim buttons for the demo; idempotent handlers absorb retries | Webhook not processing callbacks by Fri 20:00 → dashboard fallback path | C |
| Demo fails on camera | Medium | Submission shows a broken loop | Demo-speed profile (WORKFLOW §4); seeded data; two rehearsals; backup recording kept; recorded contingency lines (DEMO_SCRIPT §4) | First take unusable Sat 21:00 → Sunday 08:00 recording slot reserved | D |
| Atomic claim race discovered late (test 1 red) | Medium | Core product claim collapses | Concurrency test run Friday night, not Saturday; conditional-expression library owned by one person (B); fix window Sat 08:00 frozen ahead of any Should-have | test 1 failing Fri 22:00 → Sat morning freeze rule (ROADMAP) | B |
| Step Functions token mishandling (lost token, wrong phase, crash window) | Medium | Tasks stuck waiting | Token persisted per phase before messaging; stale-claim release path in pickup timeout; idempotent SendTaskSuccess wrappers (VERIFY-4) | Any stuck task in a dry run → escalate to PROGRESS.md blocker immediately | B |
| No real-user evidence obtained | Medium | Writeup weakens on validation | Outreach Thursday (messages) and Friday 10:00 call slot; honest-framing fallback written in advance (SUBMISSION.md §3 language) | No contact by Fri 14:00 → ship honest framing, never fabricate | D |
| Late or invalid submission | Low–Medium | Everything wasted | Sunday submit by 16:00 target, 20:00 hard internal deadline; signed-out video link check at upload | 15:00 Sunday and writeup incomplete → submit with current state | D |
| Cost overrun | Low | Post-event charges | Billing alert + budget day one; on-demand everything; no provisioned concurrency; teardown plan post-judging (RISKS §2) | Any budget alert mid-event → trim Should-have infra (CloudWatch dashboard) first | D |
| Scope creep (someone builds maps/auth/WhatsApp) | Medium | Execution score drops | AGENTS.md hard rule 2; SPEC_REVIEW as the only intake for proposals; review checklist item 1 | Any unlisted service appears in a template diff → revert and record proposal | Everyone |
| Another team picks the same prompt | High | Differentiation blur | Differentiators: real quote/messages where obtained, published concurrency + eval evidence, the night-story demo, honest failure log | n/a (structural) — keep evidence links handy in writeup | A + D |
| Data/name leakage in artifacts | Low | Privacy/credibility harm | Synthetic-only data; SUBMISSION.md leak checklist; test 12 keeps tokens internal; video reviewed against checklist before upload | Any real-looking PII found in repo/video → replace before submit | C |

## 2. Post-judging teardown plan

Delete or stop unused resources after judging if the team does not want ongoing cost: the SAM stack (tables, functions, state machine, API), the Amplify hosting app, the bot webhook (deleted via the Telegram API path verified in VERIFY-7), and stray CloudWatch log groups. Budget alert stays until teardown completes. Keep the repo (rights are retained) and the eval artifacts.
