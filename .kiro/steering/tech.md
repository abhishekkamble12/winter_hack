# Tech context (always-on)

- Stack: Python 3.12 Lambdas, AWS SAM (IaC), DynamoDB on-demand, Step Functions Standard with `.waitForTaskToken`, API Gateway HTTP API, Bedrock via Strands Agents SDK for parsing ONLY, Telegram Bot API (volunteers), React+Vite dashboard on Amplify Hosting. One region, chosen after verifying Bedrock availability (VERIFY-1).
- Principle: the LLM only parses text into schema-validated items; deterministic code makes every decision (matching, claiming, timeouts, counters). Model output never triggers an action without pydantic validation; low-confidence parses require human approval.
- Never hard-code Bedrock model IDs — resolve from config (env/SSM). Anything uncertain about AWS/Bedrock/Strands/Telegram APIs goes in docs/VERIFY.md as VERIFY-n and is referenced, not assumed.
- Atomic claim: conditional DynamoDB write (`condition status = :offered`); losers get "already taken" and Stats.doubleClaimsPrevented++. Never rely on DynamoDB TTL for timing — Step Functions timeouts plus `leaseExpiresAt` checks enforce expiry.
- Idempotency: dedupe Telegram updates by update_id and callbacks by callback_id (ProcessedUpdates table, conditional put); SendTaskSuccess/SendTaskFailure wrapped idempotently.
- Timeouts/attempt counts/top-K come from one config object; `DEMO_SPEED=1` selects the seconds-scale profile. No timeout literals inline.
- Tests ship in the same commit as the ticket; a ticket is done only when its tests pass.
