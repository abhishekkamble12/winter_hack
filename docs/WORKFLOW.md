# WORKFLOW - Step Functions design (Standard)

For the implemented integration, see [setup and verification](TELEGRAM_SETUP.md) and [the executable state machine](../workflow.asl.json). This document describes the original design and includes planned behavior.

## Implemented error handling

The executable ASL retries the configured transient Lambda service errors for each Task. `AwaitPickup` catches `States.Timeout` first and routes it through `Advance`, where the claimed Task is released and offered in the next round; other errors go to `Escalate` and do not count as reassignment. `Advance` also catches exhausted errors and routes to `Escalate`. That Task conditionally changes a nonterminal Task to `escalated` and ends; if escalation itself fails, the execution enters `Failed`.

The Telegram callback handler uses `common.claim.claim_task` for claims. It reserves update and callback IDs while processing, marks them complete only after the action succeeds, and releases the reservation for retry after a failed Step Functions callback. `TaskTimedOut`, `InvalidToken`, missing-task and throttling errors receive explicit non-success responses. A callback may have persisted the user's pickup/delivery confirmation before Step Functions rejects its token; `Advance` reconciles that persisted state on timeout, and delivery counters are changed only by the existing finalize transaction.

One execution per Task. Human callbacks arrive from Telegram through `waitForTaskToken` integrations; tokens are persisted on the Task item per phase (`tokens.claim/pickup/delivery`) and never leave the backend (SPEC_REVIEW items 3-4). All timing comes from the config profile (section 4); the state machine definition carries no inline literals beyond resolved substitutions.

## 1. States

| State | Type | Integration | Timeout | On success | On timeout/failure |
|---|---|---|---|---|---|
| `Init` | Task | Lambda `wf_init` | short fixed (config) | verifies Task `status = offered` (dispatch transaction already ran), stamps execution metadata | `States.ALL` -> `Escalate` |
| `OfferAndAwaitClaim` | Task | Lambda `wf_offer` with `.waitForTaskToken` | `CLAIM_TIMEOUT` | persists `tokens.claim`, sends Telegram Claim buttons to top-K not-yet-offered volunteers, appends `offeredTo`, then returns; waits for `SendTaskSuccess` | `States.Timeout` -> `NoClaimChoice` |
| `NoClaimChoice` | Choice | - | - | `attempt < CLAIM_ATTEMPTS_MAX` -> `Widen`; else -> `Escalate` | - |
| `Widen` | Task | Lambda `wf_widen` (increments attempt; broadcast is redone by `wf_offer` on re-entry) | short fixed | -> `OfferAndAwaitClaim` (next top-K, excluding `offeredTo`) | retry once, then `Escalate` |
| `PickupAndAwait` | Task | Lambda `wf_pickup` with `.waitForTaskToken` | `PICKUP_TIMEOUT` | persists `tokens.pickup`, sends Picked up / Can't-do-it buttons; waits | `States.Timeout` -> `ReleaseClaim`; `"cant"` payload -> `ReleaseClaim` with `reason=cant` |
| `ReleaseClaim` | Task | Lambda `wf_release` | short fixed | conditional release (DATA_MODEL expr. 5), notify volunteer + coordinator, `ADD autoReassigned 1` | retry once; still failing -> `Escalate` |
| `DeliveryAndAwait` | Task | Lambda `wf_delivery` with `.waitForTaskToken` | `DELIVERY_TIMEOUT` | persists `tokens.delivery`, sends Delivered button; waits | `States.Timeout` -> `Escalate` |
| `Finalize` | Task | Lambda `wf_finalize` | short fixed | delivery transaction (expr. 7): Task -> delivered, request decrement + fulfillment, Stats ADDs | retry with backoff x2; still failing -> `Escalate` (task stays `picked_up`, coordinator sees it) |
| `Escalate` | Task | Lambda `wf_escalate` | short fixed | Task `offered/claimed -> escalated` (conditional), Telegram ping to coordinator chat (if configured), board badge | retry once; log and end - escalation visibility itself must not throw |
| `End` / `Fail` | Succeed/Fail | - | - | terminal states | - |

Retry policy (all Task states): `IntervalSeconds` from config (1 s demo / 5 s real), `MaxAttempts: 2`, `BackoffRate: 2`, retryable errors limited to transient Lambda throttling/5xx classes; `ConditionalCheckFailed`-style application errors are NOT retried (they are answers, not faults).

## 2. Token handling

- Each `waitForTaskToken` state's Lambda writes its token to the Task item **before** sending any Telegram button referencing the phase, and only after the Task is confirmed in the state the phase expects (conditional write). A token written against a task that moved on is therefore unreachable.
- `telegram_webhook` reads the phase token fresh for every callback and calls `SendTaskSuccess` after persisting the corresponding Task transition. Callback errors are not treated as success: stale-token and throttling cases receive distinct, truthful responses, and the update/callback reservation is made retryable rather than completed.
- Crash-window repair: a `PickupAndAwait` timeout path releases a stale claim when `status = claimed AND leaseExpiresAt < now`; `CLAIM_TIMEOUT` is configured strictly greater than the claim lease so release ordering never races a live claim.

## 3. Catch paths

| Source | Error | Route |
|---|---|---|
| `AwaitClaim` | `States.Timeout` | `Advance` (widen or escalate at the attempt cap) |
| `AwaitPickup` | `States.Timeout` | `Advance` (release/reassign from claimed status) |
| `AwaitPickup` | `States.ALL` | `Escalate` (not a reassignment) |
| `AwaitDelivery` | `States.Timeout` | `Advance` (finalize a persisted delivery confirmation, otherwise escalate) |
| `Advance` and other Task states | transient Lambda errors | retry, then `States.ALL` -> `Escalate` |
| `Escalate` | success | terminal Task state; the Task is escalated |
| `Escalate` | `States.ALL` after retries | terminal `Failed` state; coordinator action is required |

Escalation is always a terminal, coordinator-visible state; nothing silently ends.

## 4. Demo-speed configuration

Single source of truth: a config module reading environment (deploy-time resolved into the ASL via template substitution - VERIFY-6 for the exact SAM mechanism).

| Key | Real profile | Demo profile (`DEMO_SPEED=1`) |
|---|---|---|
| `CLAIM_TIMEOUT` (`CLAIM_TIMEOUT_SECONDS`) | 10 min | 10 s |
| `PICKUP_TIMEOUT` (`PICKUP_TIMEOUT_SECONDS`) | 45 min | 8 s |
| `DELIVERY_TIMEOUT` (`DELIVERY_TIMEOUT_SECONDS`) | 3 h | 12 s |
| `CLAIM_ATTEMPTS_MAX` | 3 | 3 |
| `DISPATCH_TOP_K` | 3 | 3 |
| task-state retry interval | 5 s | 1 s |

Values are proposals, not invented AWS facts - they are pure product choices. The video states that timeouts are shortened (BLUEPRINT section 8). Change only this table plus the config module; the ASL and Lambdas read resolved values.

## 5. Draft ASL (structure; comments and `${...}` placeholders mark config-substituted values)

```json
{
  "Comment": "Blanket Run task lifecycle: offer -> claim -> pickup -> delivery, with reassign and escalate paths",
  "StartAt": "Init",
  "States": {
    "Init": {
      "Type": "Task",
      "Resource": "${WFInitArn}",
      "Retry": [{ "ErrorEquals": ["Lambda.TooManyRequests", "Lambda.ServiceException"], "IntervalSeconds": 5, "MaxAttempts": 2, "BackoffRate": 2.0 }],
      "Catch": [{ "ErrorEquals": ["States.ALL"], "Next": "Escalate" }],
      "Next": "OfferAndAwaitClaim"
    },
    "OfferAndAwaitClaim": {
      "Type": "Task",
      "Resource": "${WFOfferArn}.waitForTaskToken",
      "TimeoutSeconds": "${CLAIM_TIMEOUT_SECONDS}",
      "Catch": [{ "ErrorEquals": ["States.Timeout"], "Next": "NoClaimChoice" }],
      "Next": "PickupAndAwait"
    },
    "NoClaimChoice": {
      "Type": "Choice",
      "Choices": [{ "Variable": "$.attempt", "NumericLessThan": "${CLAIM_ATTEMPTS_MAX}", "Next": "Widen" }],
      "Default": "Escalate"
    },
    "Widen": {
      "Type": "Task",
      "Resource": "${WFWidenArn}",
      "Retry": [{ "ErrorEquals": ["Lambda.TooManyRequests", "Lambda.ServiceException"], "IntervalSeconds": 5, "MaxAttempts": 2, "BackoffRate": 2.0 }],
      "Catch": [{ "ErrorEquals": ["States.ALL"], "Next": "Escalate" }],
      "Next": "OfferAndAwaitClaim"
    },
    "PickupAndAwait": {
      "Type": "Task",
      "Resource": "${WFPickupArn}.waitForTaskToken",
      "TimeoutSeconds": "${PICKUP_TIMEOUT_SECONDS}",
      "Catch": [{ "ErrorEquals": ["States.Timeout"], "Next": "ReleaseClaim" }],
      "Next": "DeliveryAndAwait"
    },
    "ReleaseClaim": {
      "Type": "Task",
      "Resource": "${WFReleaseArn}",
      "Retry": [{ "ErrorEquals": ["Lambda.TooManyRequests", "Lambda.ServiceException"], "IntervalSeconds": 5, "MaxAttempts": 2, "BackoffRate": 2.0 }],
      "Catch": [{ "ErrorEquals": ["States.ALL"], "Next": "Escalate" }],
      "Next": "Widen"
    },
    "DeliveryAndAwait": {
      "Type": "Task",
      "Resource": "${WFDeliveryArn}.waitForTaskToken",
      "TimeoutSeconds": "${DELIVERY_TIMEOUT_SECONDS}",
      "Catch": [{ "ErrorEquals": ["States.Timeout"], "Next": "Escalate" }],
      "Next": "Finalize"
    },
    "Finalize": {
      "Type": "Task",
      "Resource": "${WFFinalizeArn}",
      "Retry": [{ "ErrorEquals": ["Lambda.TooManyRequests", "Lambda.ServiceException"], "IntervalSeconds": 5, "MaxAttempts": 3, "BackoffRate": 2.0 }],
      "Catch": [{ "ErrorEquals": ["States.ALL"], "Next": "Escalate" }],
      "Next": "End"
    },
    "Escalate": {
      "Type": "Task",
      "Resource": "${WFEscalateArn}",
      "Retry": [{ "ErrorEquals": ["Lambda.TooManyRequests", "Lambda.ServiceException"], "IntervalSeconds": 5, "MaxAttempts": 2, "BackoffRate": 2.0 }],
      "Catch": [{ "ErrorEquals": ["States.ALL"], "Next": "Fail" }],
      "Next": "Fail"
    },
    "End": { "Type": "Succeed" },
    "Fail": { "Type": "Fail", "Error": "TaskNotCompleted", "Cause": "Escalated or unrecoverable path; coordinator action required" }
  }
}
```

Implementation notes for code time (obligations, not decisions): numeric substitution values must be JSON numbers, not strings, after SAM resolves them (VERIFY-6); Choice on `$.attempt` requires the widen path to keep that field in the returned payload; the `waitForTaskToken` return-payload shape is verified against the Step Functions docs (VERIFY-4).

## 6. Invariants the tests enforce

1. Exactly one claim wins per task across concurrent callbacks (concurrency test).
2. A task never has two live tokens usable for the same phase.
3. No execution ends without the Task in `delivered`, `escalated`, or coordinator-cancelled `cancelled`.
4. Reassign cycles increment `autoReassigned` exactly once per released claim, never per retry.
5. Escalation after `CLAIM_ATTEMPTS_MAX` is reachable only via `NoClaimChoice`.
