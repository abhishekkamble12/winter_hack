# DEMO_SCRIPT — the one-night story on camera

Follows BLUEPRINT §18's beat plan. Target duration 2:30–2:55 exported; rehearse twice (ROADMAP Sat evening). Demo-speed profile on, and the narration says so explicitly at the timeout beat.

## Pre-roll checklist

- Deployed stack healthy; `/board` 200; counters zeroed (fresh demo seed).
- Two volunteer Telegram accounts/devices signed in (V1 = eventual claimer, V2 = the loser of the double-tap).
- Seeded message queue ready: three messy messages (one Hinglish, one Marathi if eval supports it comfortably) staged in the paste box.
- Terminal/consoles closed or clean of secrets; only the dashboard, Telegram app, and the architecture diagram are on screen.
- Screen recording started before the first click; captions pass ready.

## Shot list

| Time | Screen | Narration (paraphrase; keep numbers) |
|---|---|---|
| 0:00–0:20 | Messy chat-group screenshot or real quote slide | "On a cold night, coordination happens here: offers buried, two people grabbing one bundle, someone going silent." |
| 0:20–0:35 | Paste the three messages into the ingest box | "Volunteers talk like this — English, Hindi, Hinglish, same night." |
| 0:35–0:55 | Pending-review list: parsed rows with confidence values; approve the confident ones; pin the low-confidence one | "The Bedrock agent only parses. Anything under the confidence bar, or with an unknown area, waits for the coordinator. Code decides — the model never does." |
| 0:55–1:10 | Match proposals board → dispatch | "Matching is deterministic: urgency, distance, time window — split across bundles." |
| 1:10–1:30 | Telegram: both volunteers tap Claim nearly together; show V2's polite decline; dashboard double-claims-prevented counter ticks | "DynamoDB conditional writes make this exactly one winner — and the counter keeps us honest." |
| 1:30–2:10 | V1 goes silent; wait through the shortened pickup timeout (say it is shortened); task flips to reassigned; V2 or next volunteer claims; Delivered tapped; people-covered counter moves | "Step Functions owns the wait. Timeouts are seconds here, minutes-to-hours in production — and the shelter still gets covered." |
| 2:10–2:40 | Architecture diagram; parser accuracy headline number from eval/results.md | "Why AWS: Lambda pay-per-use, DynamoDB's atomic claim, Step Functions' durable waits, Bedrock parsing only. Parser accuracy on our gold set: N%." |
| 2:40–3:00 | Limitations card | "Synthetic data, one region, Telegram for the demo — WhatsApp adapter is the adoption path. What's next." |

## Numbers to have memorized/on card

- Gold-set field accuracy (headline) + per-language table row.
- Concurrency test: 20 taps → 1 winner, 19 prevented.
- people-covered counter final value at delivery beat.

## Contingency lines (recorded calmly, no apologizing)

- Telegram callback stalls: switch to dashboard fallback Claim buttons, narrate "Telegram is the volunteer channel; for resilience the board can drive the same transition" — and disclose the fallback use in the writeup (RISKS.md).
- Parser low-confidence path stalls: approve the pinned item manually — that is literally the designed flow.
- Counter not moving on delivery: hard cut; if unrecoverable, end the video at the reassignment beat and state the delivery transition is shown in tests.

## Export and upload

Export under 3:00 with captions; upload public or unlisted; open the link signed-out and confirm playback before submission (SUBMISSION.md checklist).
