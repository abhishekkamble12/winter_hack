# TELEGRAM

For the implemented integration, see [setup and verification](TELEGRAM_SETUP.md) and [the executable state machine](../workflow.asl.json). This document describes the original design and includes planned behavior.

Volunteer channel: Telegram Bot API only (Section 5 Won't-build excludes WhatsApp/SMS). All Telegram API specifics below are design targets; exact request/response shapes, button payload size limits, and webhook behaviors are checked against the official Telegram Bot API docs before code is written — tracked as VERIFY-7.

## 1. Bot surface

| Surface | Behavior |
|---|---|
| `/start` | Registers a volunteer: two-step deterministic flow — pick area (inline keyboard of approved Locations with `kind = area`), then confirm name; writes the Volunteer item (`active = true`) |
| Inline buttons on dispatch messages | `Claim` (claim phase), `Picked up` + `Can't do it` (pickup phase), `Delivered` (delivery phase) |
| "Already taken" replies | Sent to racing volunteers, followed by an offer of the next open task |
| Coordinator notifications | Escalation pings go to a configured coordinator chat id (from SSM); board badge is the guaranteed channel |

## 2. callback_data format

Compact, parse-safe, versioned; Telegram callback payload length is limited (VERIFY-7 records the exact limit; format is designed well under any plausible cap):

```
v1|{action}|{taskId}|{nonce}
```

- `action ∈ {claim, pickup, delivery, cant}`
- `taskId` — the Task key
- `nonce` — short random token minted per outbound message; the webhook validates that the nonce matches the task's current phase record so replayed/stale buttons from earlier rounds cannot act
- Example: `v1|claim|tk_9f2c|b41d`

Message-edit semantics: after a claim resolves, the workflow's reply path edits the original message text/button state (VERIFY-7 for the edit API), so late tappers hit the nonce/phase check and receive "already taken" anyway — belt and braces.

## 3. Registration state machine (`/start`)

Stored as `regState` on the Volunteer item; deterministic, per-chat:

1. `/start` → reply with area-choice keyboard (from `Locations` where `kind = area`).
2. Callback `v1|regarea|{locationId}` → save `areaId`, ask for name.
3. Next text message → save as `name`, set `active = true`, confirm registration.
Any other update while incomplete is answered with a "please finish registration" prompt; no other effects run for that chat id.

## 4. Webhook security

- Webhook registered with a `secret_token`; every request must carry the matching `X-Telegram-Bot-Api-Secret-Token` header, else 401 (BLUEPRINT §11, SECURITY.md).
- Registration command (run once post-deploy):
  - PowerShell: `curl.exe -X POST "https://api.telegram.org/bot$env:TELEGRAM_BOT_TOKEN/setWebhook" -H "Content-Type: application/json" -d '{\"url\": \"https://<api-stage>/telegram/webhook\", \"secret_token\": \"$env:TELEGRAM_WEBHOOK_SECRET\", \"allowed_updates\": [\"message\", \"callback_query\"]}'`
  - bash: `curl -X POST "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/setWebhook" -H "Content-Type: application/json" -d '{"url": "https://<api-stage>/telegram/webhook", "secret_token": "'"$TELEGRAM_WEBHOOK_SECRET"'", "allowed_updates": ["message", "callback_query"]}'`
  - ASSUMPTION: the exact `setWebhook` parameter names and `allowed_updates` values are as documented at verify time (VERIFY-7); do not run before that check.
- Bot token and webhook secret live only in SSM/Secrets Manager; never in the repo, logs, video, or screenshots.

## 5. Idempotency

1. `PutItem ProcessedUpdates["u:{update_id}"] CONDITION attribute_not_exists(dedupeKey)` first; failure ⇒ duplicate delivery ⇒ return 200 with no effects.
2. Callback effects additionally gate on `PutItem ProcessedUpdates["cb:{callback_id}"]` with the same conditional — Telegram retries can arrive under different update envelopes (SPEC_REVIEW item 5).
3. Every state-changing path is a conditional write (DATA_MODEL expressions), so even a missed dedupe cannot double-transition a task.
4. `SendTaskSuccess`/`SendTaskFailure` wrappers treat duplicate/unknown-token outcomes as no-op success (WORKFLOW §2; VERIFY-4).
5. Responses to Telegram must be fast and always 200-shaped on authenticated duplicates, so the platform does not retry-storm.

## 6. Volunteer-visible copy (tone, not scope)

- Claim win: "You have it. Bundle tk_… — tap Picked up when you have it."
- Claim loss: "Already taken — well tried. Next bundle: tk_…? Tap Claim." (offer next open task, per BLUEPRINT §7).
- Release notice (timeout/delivery): polite, blame-free; states that the task was reassigned.
- Every message to volunteers avoids personal data beyond first name; no addresses in messages (only area names from the approved list).

## 7. Demo-day Telegram specifics

- Five synthetic volunteers seeded (M2/T2) with distinct synthetic chat ids; the demo uses two devices/accounts to stage the double-claim moment.
- If Telegram misbehaves on camera, the fallback is the dashboard board (risk "Telegram webhook problems", BLUEPRINT §20) — the demo script carries the contingency line (DEMO_SCRIPT.md §4).
