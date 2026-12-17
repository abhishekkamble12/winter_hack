# ADR-0004 — The LLM parses; deterministic code decides

Status: Accepted (planning phase) · Date: pre-event planning · Owner: A

## Context

A Strands agent on Bedrock is in the stack because extraction from messy multilingual text is genuinely hard. But judging rewards execution and trust: an agent that also matched, dispatched, or counted would inject nondeterminism and prompt-injection risk into every product guarantee.

## Decision

The model's only job is to emit schema-constrained JSON items from one message. pydantic validates output; guardrails (quantity bounds, deterministic location alias matching, confidence threshold) run in code; anything below threshold or unresolved becomes a `pending_review` item and only the coordinator's approve action moves it to `open`. Matching, dispatch, claims, timeouts, and every counter are deterministic code paths with conditional writes. Message text is untrusted data everywhere.

## Consequences

- Product guarantees (atomic claim, timeout reassign, counter integrity) are testable without touching the model.
- Model choice becomes a config value (`PARSER_MODEL_ID`), never a literal; model access issues degrade to the rule-based fallback with explicit disclosure (VERIFY-1/2/3, PARSER_SPEC §6).
- Evaluation stays meaningful: field-level accuracy on a gold set, adversarial cases asserted behaviorally inert.
- The claim "the model only parses; deterministic code decides" is demonstrably true in code review and video.
