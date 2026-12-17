# API

HTTP API (API Gateway), JSON bodies, single shared coordinator key. Machine-readable contract: `docs/openapi.yaml` (authoritative shapes live there; this page is the human summary). Endpoint set is exactly BLUEPRINT Section 11 plus the two minimal proposal-management routes required by Section 10's accept/edit/drop step (SPEC_REVIEW item 1). Nothing else may be added without a SPEC_REVIEW proposal.

## Auth

| Surface | Mechanism |
|---|---|
| All routes except `/telegram/webhook` | Header `X-Coordinator-Key` compared constant-time against the SSM-stored value. 401 on mismatch (and on missing header). |
| `POST /telegram/webhook` | Header `X-Telegram-Bot-Api-Secret-Token` must equal the webhook secret set at registration (TELEGRAM.md §4). 401 otherwise. |

Limitations stated in writeup: single shared key, no per-user identity, no rotation API — multi-tenant auth is a Won't-build.

## Routes

| Method | Path | Purpose | Success |
|---|---|---|---|
| POST | `/ingest` | Parse raw text into zero or more `pending_review` Items | 200, items array |
| PATCH | `/items/{itemId}` | Edit fields before/after approval | 200, updated item |
| POST | `/items/{itemId}/approve` | Move parse-verified item to `open` | 200 |
| POST | `/items/{itemId}/reject` | Reject item | 200 |
| POST | `/match/run` | Create deterministic match proposals (Tasks `proposed`) | 200, proposals list |
| POST | `/tasks/{taskId}/dispatch` | Accept proposal: reserve qty, start execution, broadcast | 200 |
| PATCH | `/tasks/{taskId}` | Edit a `proposed` task's qty/parties | 200 |
| POST | `/tasks/{taskId}/cancel` | Drop/abandon a task (restores reservation where legal) | 200 |
| GET | `/board` | Items + Tasks grouped by status, incl. `escalated` with attempts | 200 |
| GET | `/stats` | Counter values | 200 |
| POST | `/telegram/webhook` | Telegram updates | 200 |

## Payloads (summary; full schemas in openapi.yaml)

### POST /ingest
```json
{ "text": "30 blankets at AreaA, free till 8pm" }
```
200 →
```json
{
  "items": [
    {
      "itemId": "it_…",
      "type": "offer",
      "itemKind": "blanket",
      "qtyTotal": 30,
      "qtyRemaining": 30,
      "rawLocation": "AreaA",
      "locationId": null,
      "windowStart": null,
      "windowEnd": null,
      "status": "pending_review",
      "confidence": 0.62,
      "language": "en",
      "rawText": "30 blankets at AreaA, free till 8pm",
      "needsReview": true
    }
  ],
  "parser": "bedrock-strands"
}
```
`needsReview` is true when confidence < threshold or `locationId` is unresolved; board pins these rows. Bedrock unavailable → `parser: "rule-based-fallback"` and the writeup/video disclose it (PARSER_SPEC §6). The `text` payload is untrusted data at every layer.

### PATCH /items/{itemId}
Partial edit of scalar fields the coordinator controls (`type`, `itemKind`, `qtyTotal`, `qtyRemaining` only pre-assignment, `locationId`, `windowStart`, `windowEnd`). Illegal-field or illegal-state edits → 422.

### POST /items/{itemId}/approve · /reject
Approve requires a resolved `locationId` (DATA_MODEL expression 1). Reject is unconditional except for state.

### POST /match/run
Body optional `{ "dryRun": false }`. Returns proposals:
```json
{ "proposals": [ { "taskId": "tk_…", "offerId": "it_…", "requestId": "it_…", "qty": 20,
  "rationale": { "distanceKm": 2.4, "urgencyRank": 1, "windowOverlap": true } } ] }
```
Deterministic ordering per BLUEPRINT Section 10; splitting yields multiple proposals.

### POST /tasks/{taskId}/dispatch
No body. Runs dispatch transaction (reserve offer qty, Task `proposed → offered`), starts one Step Functions execution, and the workflow broadcasts. 409 if the task is not `proposed`.

### PATCH /tasks/{taskId}
Only while `proposed`; may adjust `qty` (bounded by offer/request remaining) or swap the parent offer/request within matching rules. Re-running the deterministic matcher is out of band.

### POST /tasks/{taskId}/cancel
Drops a proposal or abandons a task (DATA_MODEL expression 8); restores reservations only from legal states.

### GET /board
```json
{
  "items": { "pending_review": [ … ], "open": [ … ], "partially_assigned": [ … ], "fulfilled": [ … ], "expired": [ … ], "rejected": [ … ] },
  "tasks": { "proposed": [ … ], "offered": [ … ], "claimed": [ … ], "picked_up": [ … ], "delivered": [ … ], "reassigning": [ … ], "escalated": [ { "taskId": "tk_…", "attempt": 3, "claimedBy": null } ], "cancelled": [ … ] },
  "generatedAt": "2026-12-18T21:00:00+05:30"
}
```
Task payloads never include `tokens` (SECURITY.md). Every item/task row echoes `version` for optimistic UI edits.

### GET /stats
```json
{ "peopleCovered": 87, "doubleClaimsPrevented": 19, "autoReassigned": 2, "deliveries": 60,
  "assumptions": { "peopleCovered": "one delivered item = one person covered" } }
```
The assumptions block is rendered on the dashboard (metric honesty, Section 10).

### POST /telegram/webhook
Accepts Telegram update payloads (TELEGRAM.md). Always returns 200 quickly for deduplicated or malformed-but-authentic updates; never echoes secrets; never reflects message text into logs beyond the structured parse path.

## Error codes

| Code | Meaning | Notes |
|---|---|---|
| 400 | Malformed JSON / bad path params | |
| 401 | Coordinator key missing/wrong; webhook secret mismatch | No detail in response body beyond `{"error":"unauthorized"}` |
| 404 | Unknown itemId/taskId | |
| 409 | Conditional-write conflict (e.g., dispatch on a non-`proposed` task; claim already taken) | Body carries `{"error":"already_taken"}` for the claim race so the loser path can react |
| 422 | Schema/validation failure (parser output rejected by pydantic; illegal field edit; qty bounds) | Parser rejections fall back to `pending_review` item with `confidence: 0` rather than surfacing 422 to the coordinator |
| 500 | Unhandled | Correlation id returned; details only in logs |

ASSUMPTION: HTTP API stage routes map 4xx from Lambda responses as designed; exact mapping configuration is VERIFY-5.
