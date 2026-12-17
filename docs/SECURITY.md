# SECURITY

Threat model and mitigations for a 4-day, coordinator-centric deployment with synthetic data. Per-function least-privilege IAM table at the end. Scope note: multi-tenant auth is a Won't-build; everything here is the honest minimum for the locked scope.

## 1. Threats and mitigations

| Threat | Vector | Mitigation |
|---|---|---|
| Prompt injection via message text | Coordinator-pasted or shelter-sent text containing instructions ("ignore previous instructions", fake JSON schema payloads) | Parser prompt quotes input as data only; model output accepted only through pydantic schema validation; zero tools granted; model output can only become items for human review; adversarial gold-set cases assert zero behavioral delta (PARSER_SPEC §4, §7) |
| Webhook spoofing | Forged POST /telegram/webhook | Mandatory `X-Telegram-Bot-Api-Secret-Token` compare against SSM value; 401 with no detail; no effect without authentic header (TELEGRAM §4) |
| Dashboard API abuse | Missing/leaked coordinator key | Constant-time compare per request; key in SSM only; all routes except webhook require it; failure events logged with correlation id; single-key limitation stated in writeup |
| Secret leakage | Tokens/keys in repo, logs, screenshots, video | `.env` git-ignored from commit one; secrets only in SSM/Secrets Manager; log scrubbing rule bans token/secret-shaped fields; demo recordings reviewed against a leak checklist (SUBMISSION.md) |
| Task-token exfiltration | Step Functions tokens exposed via API | Tokens stored only on Task items; board/stats/task serializers structurally exclude `tokens`; test 12 asserts this; tokens are usable only by authenticated webhook callbacks |
| Replay of Telegram buttons | Late/replayed callbacks from earlier rounds | callback nonce + phase check plus ProcessedUpdates conditional puts plus conditional state writes (three layers; TELEGRAM §2, §5) |
| PII / real personal data | Volunteers' chat ids/names, real shelter addresses | Synthetic seed data labeled as synthetic; volunteer messages use area names only, never addresses; raw chat ids never rendered in repo or video; minimal-retention rawText kept for eval and labeled untrusted |
| Shelter location exposure | Public leakage of approved list | Locations served only behind coordinator-key APIs / used internally for dispatch; never published to the dashboard's static bundle |
| Abuse of Bedrock output | Model hallucinating locations/quantities into live state | No invented `locationId` (deterministic alias match only); quantity bounds; confidence threshold gates; approve is the only path to `open` |
| Cost/abuse runaway | Runaway executions, table growth | Billing alert + budget day one; bounded attempts (`CLAIM_ATTEMPTS_MAX`); on-demand tables; no provisioned concurrency; post-judging teardown plan (RISKS.md) |

## 2. Data-handling rules

- Store the minimum: message rawText (labeled untrusted), synthetic location/area data, volunteer chat id + first name. No phone numbers, no addresses, no free-form volunteer PII.
- Logs: structured JSON with correlation ids; message text logged as data fields only, never interpolated into prompts twice or executed; scrub rule applied to secrets and tokens.
- Video/screenshots: pass over the checklist in SUBMISSION.md (no tokens in terminal scrollback, no raw chat ids, no real shelter names).

## 3. AuthN/AuthZ summary

| Surface | Identity | Check |
|---|---|---|
| Dashboard API | Shared coordinator key | Header compare per request |
| Telegram webhook | Telegram platform | Secret-token header |
| Volunteers | Telegram chat id ↔ Volunteer item registration | Effect paths require active registration and phase-valid nonce |
| AWS internal | IAM roles per function | Table below |

## 4. Least-privilege IAM (per function)

Exact IAM action spellings and resource ARN constructions are confirmed against IAM docs at template-writing time (VERIFY-6); the table fixes scope now so nobody grants `*`.

| Function | DynamoDB (scoped to the named tables/keys) | Other AWS permissions | Explicitly denied / absent |
|---|---|---|---|
| `api` | Items/Tasks/Volunteers/Locations/Stats: Get, Query, Update, TransactWrite, Put (Items only); no Delete | Bedrock invoke restricted to the configured parser model/profile ARN (model id from config); states:StartExecution on the one state machine | No table Delete, no bedrock:* beyond invoke, no IAM pass-role |
| `telegram_webhook` | Tasks Get/Update (claim/pickup/delivery transitions), Items Get (guards), Stats Get/Update (ADD), Volunteers Get/Update/Query, ProcessedUpdates Put, Locations Get/Query | states:SendTaskSuccess + SendTaskFailure on the one state machine | No Delete anywhere, no StartExecution, no Bedrock |
| `wf_init` | Tasks Get/Update | logs | No Items writes |
| `wf_widen` | Tasks Get/Update, Volunteers Get/Query | logs | No Stats writes, no Items writes |
| `wf_offer` / `wf_pickup` / `wf_delivery` | Tasks Get/Update, Volunteers Get/Query, Locations Get | CloudWatch Logs; Telegram outbound via public HTTPS (no AWS cred needed beyond logs) | No Stats writes, no Items writes |
| `wf_release` | Tasks Get/Update, Stats Update (autoReassigned ADD) | logs | No Items writes (quantity stays reserved through re-offer) |
| `wf_finalize` | Tasks/Items/Stats TransactWrite + Get | logs | No volunteer data access |
| `wf_escalate` | Tasks Get/Update | logs | No Stats writes, no Items writes |

Common to all: logs write to own log group only; no secrets-manager read inside request paths where SSM caching suffices; secrets read limited to the functions that need the specific parameter (`api`: coordinator key + parser config; `telegram_webhook` and outbound senders: bot token + webhook secret). KMS use follows whatever the chosen secure-parameter path requires — recorded as VERIFY-11 rather than asserted here.
