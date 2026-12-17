# Repo structure (always-on)

Planned layout (create nothing before the event clock starts):

```
blanket-run/
  template.yaml            # SAM: tables, functions, state machine, HTTP API
  src/api/                 # ingest, review, match, board, stats
  src/telegram/            # webhook, send, callbacks
  src/workflow/            # state machine definition + step lambdas
  src/parser/              # strands agent, schema, fallback parser
  src/common/              # dynamo helpers, haversine, models
  scripts/                 # seed.py, register_webhook.py
  data/                    # shelters.json, gazetteer.json (synthetic, labeled)
  eval/                    # gold_messages.jsonl, run_eval.py, results.md
  tests/                   # unit + tests/deployed/ (marked, deployed-stack)
  web/                     # React dashboard
  docs/                    # planning + evidence docs (see below)
```

Canonical docs (do not create the stale lowercase variants `docs/what-fought-back.md`, `docs/decisions.md` referenced by the raw source): docs/BLUEPRINT.md, SPEC_REVIEW.md, ARCHITECTURE.md, DATA_MODEL.md, API.md + openapi.yaml, WORKFLOW.md, PARSER_SPEC.md, TELEGRAM.md, TEST_PLAN.md, SECURITY.md, CONVENTIONS.md, ROADMAP.md, RISKS.md, DECISIONS/ADR-*.md, VERIFY.md, PROGRESS.md, DEMO_SCRIPT.md, SUBMISSION.md, WHAT_FOUGHT_BACK.md. Also canonical: ticket pack docs/tickets/T01-T14.md (self-contained execution units), prompts docs/PROMPTS.md, cross-check log docs/CONSISTENCY_REPORT.md, and the Kiro spec files .kiro/specs/blanket-run/requirements.md, design.md, tasks.md (REQ IDs live there).

Planned-artifact phase note: until code exists, agents update docs/PROGRESS.md and the docs above; they do not scaffold src/ or template.yaml early.
