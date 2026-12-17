# ADR-0002 — Task lifecycle on Step Functions `waitForTaskToken`

Status: Accepted (planning phase) · Date: pre-event planning · Owner: B

## Context

Each Task needs waits of minutes-to-hours for three human events: claim, pickup confirmation, delivery confirmation — plus timeout-driven reassignment and escalation. Polling the database from schedulers would add services (scope violation) and timing complexity; TTL-based expiry is explicitly forbidden (ADR-0005).

## Decision

One Step Functions (Standard) execution per Task. The claim/pickup/delivery phases are Task states whose Lambda integrations use `.waitForTaskToken`. Each phase Lambda persists its token on the Task (`tokens.claim/pickup/delivery`) before messaging volunteers; the Telegram webhook resolves the phase token and calls `SendTaskSuccess`/`SendTaskFailure` once per deduped callback. Phase timeouts are the state's `TimeoutSeconds` from the config profile; timeout catch paths drive widen/release/escalate (WORKFLOW.md).

## Consequences

- Human callback latency is decoupled from compute: nothing polls, nothing idles billed.
- All timing lives in one auditable definition — demo-speed swaps a config profile only.
- Costs: token bookkeeping on the Task item, and a crash-window obligation (claim write succeeds but SendTaskSuccess never runs) — covered by the stale-claim release in the pickup timeout path and idempotent token-call wrappers (VERIFY-4 records exact semantics).
- The state machine definition is template-substituted at deploy time (VERIFY-6), keeping timeouts out of code literals.
