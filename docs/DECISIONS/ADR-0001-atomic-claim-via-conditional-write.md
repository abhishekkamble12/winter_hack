# ADR-0001 — Atomic claim via DynamoDB conditional write

Status: Accepted (planning phase) · Date: pre-event planning · Owner: B

## Context

The product's core promise is "one volunteer per pickup." N volunteers receive the same Claim button and can tap within the same second. Something must serialize the decision. Options: a lock service, a single-writer queue, or DynamoDB conditional writes.

## Decision

Use a single conditional `UpdateItem` on the Task item as the serializer:

```
SET status = :claimed, claimedBy = :vol, leaseExpiresAt = :exp, version = version + 1
CONDITION status = :offered
```

Losers receive the `ConditionalCheckFailedException` branch: polite "already taken", `ADD Stats.doubleClaimsPrevented 1`, offer of the next open task. This exact shape is BLUEPRINT §7's atomic-claim recipe.

## Consequences

- Exactly one winner per task without any additional coordination service (scope-friendly).
- Every other Task/Item transition reuses the same pattern (DATA_MODEL expressions), giving one uniform correctness model and an enforceable state-transition table (tests 1 and 9).
- `version` doubling as claim bookkeeping keeps audit simple.
- Concurrency proof obligation: test 1's 20-way parallel claim, run against the deployed stack, must show exactly one success and counter == 19 — published as submission evidence.
