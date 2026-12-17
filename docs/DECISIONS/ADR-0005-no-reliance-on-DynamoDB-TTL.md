# ADR-0005 — Never rely on DynamoDB TTL for timing

Status: Accepted (planning phase) · Date: pre-event planning · Owner: B

## Context

Task leases, item windows, and dedupe entries all have a temporal dimension. DynamoDB TTL deletes can lag by hours to days, and deletion is not a state transition — basing correctness on either property would silently break reassignment and idempotency (BLUEPRINT §7 precaution).

## Decision

All timing semantics live in Step Functions state timeouts (`CLAIM/PICKUP/DELIVERY_TIMEOUT`) plus conditional checks (`leaseExpiresAt < now`) inside release expressions. TTL attributes may be set on `ProcessedUpdates` purely as janitorial hygiene, and nothing anywhere may branch on TTL behavior.

## Consequences

- Expiry ordering is exact and owned by the state machine; lease release cannot fire early (lease shorter than claim timeout) nor late (timeout catch drives it).
- Conditional release expressions double as replay protection for stale claims.
- The ProcessedUpdates gate stays correct independent of TTL lag; duplicates are absorbed by conditional puts.
- Reviewable rule: any template or code diff that adds a TTL condition to a decision path is rejected (CONVENTIONS checklist item 3).
