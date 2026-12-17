Read AGENTS.md.

Tool-specific notes for Claude Code:
- Treat `.kiro/steering/*.md` as always-on context alongside AGENTS.md.
- Before any AWS/Bedrock/Strands/Telegram-specific code, check `docs/VERIFY.md` for an open VERIFY-n item; do not guess API shapes, model IDs, or quotas.
- Planning phase: docs/planning files only; no `git init`, no commits, no scaffolding of `src/` or `template.yaml`.
- Update `docs/PROGRESS.md` at the end of every session.
