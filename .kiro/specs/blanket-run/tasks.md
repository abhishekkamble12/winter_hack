# Blanket Run - Task list (.kiro/specs/blanket-run/tasks.md)

Ordered execution list. Each entry references REQ IDs from `.kiro/specs/blanket-run/requirements.md` and its self-contained ticket file under `docs/tickets/`. Check a box only when the ticket's Definition of Done is met and `docs/PROGRESS.md` reflects it. Order rationale: deployed skeleton first, core loop second, evidence and polish third.

Phase 1 - Skeleton (Thu)
- [ ] T01 - Repo + SAM skeleton + tables + `/board` 200 - `docs/tickets/T01.md` - REQ-M7
- [ ] T02 - Config module + secrets plumbing + demo-speed profile - `docs/tickets/T02.md` - REQ-NFR-DEMO, REQ-NFR-SEC, REQ-NFR-LOG
- [ ] T03 - Data layer: conditional expressions, transactions, token store, dedupe - `docs/tickets/T03.md` - REQ-M4/M5 foundation, REQ-NFR-IDEM, REQ-NFR-NOTTL
- [ ] T04 - Synthetic seed data + `demo-seed` script - `docs/tickets/T04.md` - REQ-M2, REQ-NFR-DATA
- [ ] T05 - Parser v1: schema, guardrails, Strands harness, rule-based fallback - `docs/tickets/T05.md` - REQ-M1 (parse half), REQ-M8, REQ-NFR-LLM

Phase 2 - Core loop (Fri)
- [ ] T06 - Ingest + review/approve/reject API routes - `docs/tickets/T06.md` - REQ-M1
- [ ] T07 - Dashboard ingest/review UI - `docs/tickets/T07.md` - REQ-M1.6
- [ ] T08 - Deterministic matcher + proposal edit/cancel routes - `docs/tickets/T08.md` - REQ-M3
- [ ] T09 - Telegram bot, webhook, registration, send helpers - `docs/tickets/T09.md` - REQ-M4.3/M4.4, REQ-NFR-IDEM, REQ-NFR-SEC
- [ ] T10 - Dispatch + atomic claim + loser path + counters - `docs/tickets/T10.md` - REQ-M4.1/M4.2
- [ ] T11 - Step Functions lifecycle: tokens, timeouts, release/re-offer/escalate - `docs/tickets/T11.md` - REQ-M5, REQ-NFR-DEMO, REQ-NFR-NOTTL

Phase 3 - Evidence and polish (Sat)
- [ ] T12 - Board + stats routes and dashboard with stated assumptions - `docs/tickets/T12.md` - REQ-M6
- [ ] T13 - Full test pack + deployed-stack evidence capture - `docs/tickets/T13.md` - REQ-M8.1, REQ-NFR-* verification
- [ ] T14 - Gold-set eval harness + results + README/docs finalization - `docs/tickets/T14.md` - REQ-M8.2

Dependency chain (blocks ->): T01 -> T02 -> T03 -> {T04, T05}; T05+T03 -> T06 -> T07; T06+T04 -> T08; T02+T03 -> T09; T08+T09 -> T10 -> T11 -> T12; T11+T12 -> T13 -> T14. Parallelizable after T03: T04 || T05, T07 || T09, T12 tail overlaps T13 prep.
