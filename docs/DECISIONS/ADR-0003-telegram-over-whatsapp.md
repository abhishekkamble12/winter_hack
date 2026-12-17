# ADR-0003 — Telegram Bot API as the volunteer channel (not WhatsApp)

Status: Accepted (planning phase) · Date: pre-event planning · Owner: C

## Context

The target users live in WhatsApp groups, but the WhatsApp business messaging path requires approvals and account artifacts that cannot be conjured inside a 4-day event window, and Section 5 lists WhatsApp integration under Won't-build.

## Decision

Use the Telegram Bot API for volunteer dispatch and confirmations: bot created via BotFather, webhook with secret token on `POST /telegram/webhook`, inline keyboards for Claim/Picked up/Delivered/Can't-do-it, `/start` registration flow. State the limitation honestly in writeup and video (BLUEPRINT §17): Telegram is the demo channel; the adoption path is a web fallback then a WhatsApp adapter later.

## Consequences

- Buttons and callbacks are first-class, which the double-claim demo moment needs.
- Webhook security is verifiable via the secret-token header; idempotent handling absorbs Telegram retries (TELEGRAM §5).
- Residual risks (webhook flakiness, on-camera failure) carry a dashboard fallback Claim path for the demo only, disclosed if used (RISKS.md).
- No channel proliferation: exactly one volunteer channel, one UI.
