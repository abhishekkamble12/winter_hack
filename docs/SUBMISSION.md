# SUBMISSION

Everything the judges see, assembled and checked. Deadline: form closes Sun Dec 20 2026 midnight IST; internal target submit by 16:00 IST (ROADMAP Sunday).

## Deliverables

1. Public repository (clean, date-consistent history starting Thu Dec 17).
2. Demo video ≤ 3:00 on YouTube (public/unlisted), link opens signed-out.
3. Writeup covering problem, build, and where AWS fits.

## Video checklist

- [ ] Under 3:00 exported (check file duration, not stopwatch).
- [ ] Beats match DEMO_SCRIPT.md / BLUEPRINT §18.
- [ ] Says aloud that timeouts are demo-speed shortened.
- [ ] Shows AWS in use (console/architecture beat) — mandatory for prize eligibility.
- [ ] Shows the parser accuracy number.
- [ ] Shows the double-claims-prevented counter moving.
- [ ] Shows automatic reassignment and the people-covered counter moving.
- [ ] States synthetic-data usage and the one-item-per-person assumption.
- [ ] No secrets, tokens, raw chat ids, real names/addresses anywhere in frame or terminal scrollback.
- [ ] Captions present; audio intelligible.
- [ ] Link verified in a signed-out browser, twice (upload day and submission day).

## Writeup outline (BLUEPRINT §19)

1. Problem and user — validation evidence: real quote + anonymized messages if obtained; otherwise the exact honest-framing sentence: "The problem framing is based on general experience, not user interviews." Never fabricate a quote, partner, or adoption number.
2. What we built — the one-night story in five beats.
3. How it works — architecture diagram, data model, atomic-claim conditional write, workflow token handling.
4. Where AWS fits and why — per-service rationale table (ARCHITECTURE §5), including why DynamoDB conditional writes beat a chat group.
5. Evidence — parser eval table (per-field, per-language) + headline number; concurrency test result (20→1 winner, 19 prevented); timeout/reassign trace; idempotency test result; failure-path test list (TEST_PLAN).
6. What fought back — distilled entries from WHAT_FOUGHT_BACK.md.
7. Limitations and next steps — Telegram demo channel, WhatsApp adapter path, shared-key auth, small gold set, shortened demo timeouts, no routing optimization.
8. AI tools used and credits — disclosure list below; license/credit for anything not written by the team.

## AI-tools disclosure list (mandatory; keep current from day one — append in PROGRESS.md decisions log too)

- [ ] Kiro (session planning + agent orchestration) — planning artifacts
- [ ] Claude / Gemini CLI usage as it occurs (fill per use)
- [ ] Any other tool the team uses (Copilot, code generation, video tooling) — list each with what it touched

## Final submission checklist

- [ ] Repo public; history begins Dec 17 (no earlier commits anywhere, including force-pushed remnants).
- [ ] README: one-command deploy verified from a fresh stack (test 7), eval table embedded, synthetic-data label, limitations.
- [ ] docs/ architecture diagram, DECISIONS/, WHAT_FOUGHT_BACK.md present and current.
- [ ] All four teammates registered, verified, each on their own account.
- [ ] Form fields complete; submission receipt saved (screenshot).
- [ ] Video link re-checked signed-out immediately before submitting.
- [ ] Submitted once, as one team, hours before midnight — not at 23:59.
- [ ] Post-submit: teardown/cost plan scheduled (RISKS §2).
