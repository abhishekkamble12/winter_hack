# DATA_MODEL

DynamoDB, on-demand capacity, one table per entity (BLUEPRINT Section 7), plus the idempotency table required by Section 8's dedupe rule (SPEC_REVIEW item 5). All keys are strings; timestamps are ISO-8601 strings with offset. `version` is an integer incremented on every write to the entity and used in conditional expressions.

## Tables

### Items (offers and requests)

| Attribute | Type | Notes |
|---|---|---|
| `itemId` (pk) | S | UUID. |
| `type` | S | `offer` or `request`. |
| `itemKind` | S | `blanket`, `jacket`, or `other`. |
| `qtyTotal` | N | From parse or coordinator edit; bounds-checked by parser guardrails. |
| `qtyRemaining` | N | Offers: decremented on dispatch (reserve), restored on cancellation. Requests: decremented at delivery. |
| `locationId` | S? | Set after fuzzy match to the approved Locations list; null until then. |
| `rawLocation` | S? | Parser's `location_text`; retained for coordinator review. |
| `windowStart`, `windowEnd` | S? | ISO-8601 or null (null means "tonight", resolved at review). |
| `status` | S | `pending_review`, `open`, `partially_assigned`, `fulfilled`, `expired`, `rejected`. |
| `confidence` | N | Parser confidence 0.0-1.0; below threshold forces review. |
| `language` | S | `en`, `hi`, `mr`, or `hinglish`. |
| `rawText` | S | Original message, retained for eval; untrusted data. |
| `createdAt` | S | |
| `version` | N | |

GSIs (eventually-consistent reads; board reconciliation re-reads items when acting on them):

| GSI | pk | sk | Serves |
|---|---|---|---|
| `status-window-index` | `status` | `windowEnd` | Board columns by status; matching candidate scan (`status = open` / `partially_assigned`); expiry ordering by `windowEnd`. |

ASSUMPTION: matching scans the GSI partition for each relevant status value and filters in code; item volume over one demo night is small enough that this beats keying by `type`.

### Tasks (one pickup-and-delivery unit)

| Attribute | Type | Notes |
|---|---|---|
| `taskId` (pk) | S | UUID. |
| `offerId`, `requestId` | S | Parent items. |
| `itemKind` | S | Denormalized from the offer for counter logic. |
| `qty` | N | Quantity this task moves; splitting creates several Tasks. |
| `status` | S | `proposed`, `offered`, `claimed`, `picked_up`, `delivered`, `reassigning`, `escalated`, `cancelled`. `proposed` added by SPEC_REVIEW item 1. |
| `claimedBy` | S? | volunteerId while claimed/picked_up. |
| `leaseExpiresAt` | S? | Set at claim; checked in release conditions. Never TTL-driven (ADR-0005). |
| `attempt` | N | Broadcast rounds used so far (starts 1 on dispatch). |
| `offeredTo` | L(S) | volunteerIds ever messaged for this task; widening excludes these. |
| `tokens` | M | `tokens.claim/pickup/delivery` - Step Functions task tokens per phase (SPEC_REVIEW item 3). Never projected into API responses. |
| `createdAt`, `updatedAt` | S | |
| `version` | N | |

GSIs:

| GSI | pk | sk | Serves |
|---|---|---|---|
| `status-lease-index` | `status` | `leaseExpiresAt` | Board by status (incl. `escalated`, `reassigning` badges); stale-claim visibility. |
| `offer-id-index` | `offerId` | - | Tasks per offer (reserve/restore accounting, board drill-down). |
| `request-id-index` | `requestId` | - | Tasks per request (fulfillment check at delivery). |

### Volunteers

| Attribute | Type | Notes |
|---|---|---|
| `volunteerId` (pk) | S | Telegram chat id. Synthetic ids in demo data; never rendered raw in the repo/video (SECURITY.md). |
| `name` | S | Registration flow sets this (TELEGRAM.md section 3). |
| `areaId` | S | Home area (from approved Locations list); used for top-K distance ranking. |
| `active` | BOOL | Inactive volunteers are never dispatched to. |
| `regState` | S? | Registration step for the `/start` flow (TELEGRAM.md section 3). |

GSI: `area-index` (pk `areaId`, sk `volunteerId`) -> dispatch candidates per area; top-K ranking then orders candidates across areas by haversine distance to the task's offer location.

### Locations (shelters/areas; coordinator-approved, seeded from `data/`)

| Attribute | Type | Notes |
|---|---|---|
| `locationId` (pk) | S | Slug of name; stable. |
| `name` | S | Display name (synthetic, labeled). |
| `kind` | S | `shelter` or `area`. |
| `lat`, `lon` | N | Gazetteer coordinates (synthetic). |
| `aliases` | L(S) | Fuzzy-match aliases for parser location resolution. |

### Stats

| Attribute | Type | Notes |
|---|---|---|
| `counterName` (pk) | S | `peopleCovered`, `doubleClaimsPrevented`, `autoReassigned`, or `deliveries`. |
| `value` | N | Mutated only by atomic `ADD` inside the transition expressions below. |

### ProcessedUpdates (idempotency gate; SPEC_REVIEW item 5)

| Attribute | Type | Notes |
|---|---|---|
| `dedupeKey` (pk) | S | `u:{update_id}` for webhook payloads; `cb:{callback_id}` for callback effects. |
| `seenAt` | S | |

Retention: entries serve short-window dedupe; ASSUMPTION: a TTL attribute may be set for janitorial cleanliness, but correctness never depends on it (ADR-0005).

## Access-pattern table

| Pattern | Operation | Key / index |
|---|---|---|
| Board columns | Query | `Items.status-window-index` (pk status values) |
| Review queue | Query | `Items.status-window-index` pk `pending_review` |
| Matching candidates (offers) | Query | `Items.status-window-index` pk in {`open`,`partially_assigned`} filter `type = offer` |
| Urgent requests | Query | `Items.status-window-index` pk in {`open`,`partially_assigned`} filter `type = request`, sorted in code by `windowEnd` then `qtyRemaining` desc |
| One item lifecycle action | UpdateItem | `Items` pk `itemId` |
| Task claim / release / pickup / delivery transitions | UpdateItem | `Tasks` pk `taskId` |
| Tasks per offer (reserve/restore, board drill-down) | Query | `Tasks.offer-id-index` |
| Tasks per request (fulfillment) | Query | `Tasks.request-id-index` |
| Board task columns / escalated badge | Query | `Tasks.status-lease-index` |
| Dispatch candidates near an area | Query | `Volunteers.area-index` per candidate area, then rank by haversine |
| Register/update volunteer | UpdateItem | `Volunteers` pk chat id |
| Resolve location alias | Scan (small, seeded set) | `Locations` - loaded/cached per Lambda invocation |
| Counters read | GetItem x4 | `Stats` pk `counterName` |
| Counter increments | UpdateItem `ADD value :one` | inside the transition expressions below |
| Webhook/callback dedupe | PutItem conditional | `ProcessedUpdates` pk `dedupeKey` |

## Conditional-write expressions

All state changes are conditional updates; on `ConditionalCheckFailedException` the caller takes a defined, non-destructive branch.

1. **Approve item:** `UPDATE Items SET status=:open, version=version+1 CONDITION status=:pending_review AND attribute_exists(locationId)`. Items without a resolved `locationId` cannot leave review (unknown-location guardrail).
2. **Reject item:** `UPDATE Items SET status=:rejected, version=version+1 CONDITION status=:pending_review`.
3. **Dispatch proposal (reserve offer quantity, create execution):** one `TransactWriteItems` group: (a) Task update `SET status=:offered, attempt=1, updatedAt=:now, version=version+1 CONDITION status=:proposed`; (b) offer Item update `SET qtyRemaining = qtyRemaining - :qty, status=:partially_assigned, version=version+1 CONDITION itemId=:offerId AND qtyRemaining >= :qty AND status IN (:open,:partially_assigned)`. The offer's status moves to `partially_assigned` on the first reservation and returns to `open` only when live tasks are cancelled and quantity restored; the matcher's candidate filter (`status IN (:open,:partially_assigned)` plus `qtyRemaining > 0`) keeps fully-committed offers out of new proposals.
4. **Atomic claim:** `UPDATE Tasks SET status=:claimed, claimedBy=:vol, leaseExpiresAt=:exp, version=version+1 CONDITION status=:offered` - on failure: reply "already taken", `ADD Stats[doubleClaimsPrevented] value 1`, offer next open task (BLUEPRINT section 7).
5. **Conditional release (pickup timeout / "Can't do it"):** `UPDATE Tasks SET status=:reassigning, claimedBy=null, leaseExpiresAt=null, version=version+1 CONDITION taskId=:id AND status=:claimed AND claimedBy=:vol AND leaseExpiresAt < :now` (timeout path) or the same update with `... AND claimedBy=:vol` (explicit decline path); then `ADD Stats[autoReassigned] value 1`. Offer quantity stays reserved (the task re-offers rather than cancels).
6. **Pickup confirm:** `UPDATE Tasks SET status=:picked_up, version=version+1 CONDITION status=:claimed AND claimedBy=:vol`.
7. **Delivery finalize (one `TransactWriteItems` group):** Task update (`SET status=:delivered, version=version+1 CONDITION status=:picked_up AND claimedBy=:vol`) + Items request update (`SET qtyRemaining = qtyRemaining - :qty, status=:fulfilled_when_zero, version=version+1 CONDITION itemId=:requestId AND qtyRemaining >= :qty AND status IN (:open,:partially_assigned)`) + Stats `ADD peopleCovered :qty` + Stats `ADD deliveries :one`. The request's status computes to `fulfilled` when the decrement reaches zero, else stays unchanged. VERIFY-9 records exact boto3 expression spelling and transaction constraints at code time.
8. **Cancel task (drop proposal or coordinator abandon):** `TransactWriteItems`: Task (`SET status=:cancelled, version=version+1 CONDITION status IN (:proposed,:offered,:escalated)`) + Items offer restore (`SET qtyRemaining = qtyRemaining + :qty, status=:open_when_restored, version=version+1 CONDITION itemId=:offerId`). The restore branch applies only when the cancelled task had reserved quantity (statuses `offered`/`escalated`); a `proposed` task restores nothing.
9. **Dedupe put:** `PutItem ProcessedUpdates[dedupeKey] CONDITION attribute_not_exists(dedupeKey)` - failure means duplicate delivery; the handler returns 200 without effects.

## State-transition tables (allowed transitions ONLY)

### Items

| From | To | Trigger |
|---|---|---|
| pending_review | open | Coordinator approve (location must be resolved) |
| pending_review | rejected | Coordinator reject |
| open | partially_assigned | A Task for this offer/request is dispatched (offer) or assigned (request) |
| partially_assigned | open | All live Tasks for the item ended cancelled; quantity restored |
| open, partially_assigned | fulfilled | Request: `qtyRemaining` reaches 0 inside the delivery finalize transaction. Offer: `qtyRemaining` reaches 0 when fully reserved by dispatched tasks |
| open, partially_assigned | expired | Deterministic expiry check (`windowEnd < now`) evaluated at dispatch/claim/board time |

No other transition is legal; any attempted write outside this table fails its conditional expression by construction.

### Tasks

| From | To | Trigger |
|---|---|---|
| proposed | offered | Coordinator dispatches (accept proposal) - reserves offer qty |
| proposed | cancelled | Coordinator drops proposal |
| offered | claimed | Atomic claim (expression 4) |
| offered | escalated | Claim attempts exhausted (`CLAIM_ATTEMPTS_MAX`) |
| claimed | picked_up | Volunteer taps Picked up (expression 6) |
| claimed | reassigning | Pickup timeout / "Can't do it" (expression 5) |
| claimed | escalated | Delivery timeout |
| picked_up | delivered | Volunteer taps Delivered (finalize transaction 7) |
| picked_up | escalated | Delivery timeout / post-pickup abort |
| reassigning | offered | Re-offer to next top-K volunteers |
| reassigning | escalated | Workflow error while preparing a re-offer |
| escalated | cancelled | Coordinator abandons the task (restores offer qty) |
| escalated | offered | Coordinator manually re-dispatches |

`delivered` and `cancelled` are terminal.

## Counter integrity rules

- `doubleClaimsPrevented` increments only on a `ConditionalCheckFailedException` for expression 4.
- `autoReassigned` increments only on a successful expression-5 update.
- `peopleCovered` increments only inside finalize transaction 7, by the task's `qty`. ASSUMPTION: every delivered item (any `itemKind`) counts as one person covered; the dashboard states the one-item-per-person assumption.
- `deliveries` increments once per delivered task, same transaction.
- No test may increment a counter without an accompanying legal transition (TEST_PLAN test 6).
