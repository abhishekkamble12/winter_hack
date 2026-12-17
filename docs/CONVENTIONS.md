# CONVENTIONS

Engineering rules for every commit. Short and enforceable; violations block a ticket from closing.

## Language and runtime

- Python 3.12 for all Lambdas; full type hints (`mypy`-friendly annotations, no bare `dict`/`list` where a model fits).
- pydantic models for every boundary: parser output, API request/response bodies, DynamoDB item envelopes. No raw dict flows past a handler's edge.
- Node/npm conventions for `web/` follow Vite defaults; keep component count small.

## Style and tooling

- Lint: ruff (`make lint`), default rule set plus import sorting; line length 100.
- Tests: pytest (`make test`), layout mirrors `tests/`; deployed-stack tests carry a marker (see TEST_PLAN preamble) so offline runs stay fast.
- No formatter churn commits: formatting rides with the change that needs it.

## Logging and errors

- Structured JSON logs only; every log line carries `correlationId`, `function`, and `taskId`/`itemId` where applicable. Correlation ids originate at API/webhook entry and propagate through Step Functions execution input to workflow Lambdas.
- Never log secrets, tokens, or Step Functions task tokens; scrub rule defined in SECURITY.md §2.
- Errors: custom exception hierarchy per module; ConditionalCheckFailed-style outcomes are expected control flow with dedicated handlers, never generic 500s.
- Every state mutation goes through a helper that enforces DATA_MODEL conditional expressions; there is no code path that writes an item status without a condition.

## Process

- Conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`).
- Small trunk-based commits on main; feature branches live hours, not days. No force push, no history rewrites (event-history rule, hard rule 1).
- Tests land in the same commit as the behavior they verify (hard rule 6).
- Docs drift is a bug: user-visible change ⇒ README touched in the same commit; workflow/data-model change ⇒ corresponding doc updated.
- End of every session: update `docs/PROGRESS.md` (status board, decisions log, next up, blockers). Failures go into `docs/WHAT_FOUGHT_BACK.md` as problem → cause → fix.

## Data discipline

- No secrets in repo or code; runtime fetch from SSM/Secrets Manager with per-function cache.
- Synthetic data only in `data/` and eval fixtures, labeled as synthetic.
- Timezone discipline: all timestamps ISO-8601 with explicit offset; comparisons via parsed datetimes, never string compares where ordering matters (except documented DynamoDB sk ordering by ISO strings, which is deliberate).
- Config discipline: model IDs, timeouts, thresholds, table names come from the config module (env/SSM at deploy); literals appear exactly once, in the config definitions.

## Review checklist (pre-commit, mental)

1. Does this add anything outside Section 5? Stop if yes; write a SPEC_REVIEW proposal instead.
2. Does any model output reach a state change without validation + human gate where required? Stop.
3. Does any timing depend on DynamoDB TTL? Stop (ADR-0005).
4. Are tests included and passing locally?
5. PROGRESS.md updated?
