# Product context (always-on)

Blanket Run: coordination tool for volunteer blanket-drives on a cold night. Messy multilingual WhatsApp-style messages become a live, trustworthy board; every pickup runs through a durable workflow with an atomic claim guarantee and automatic reassignment when a volunteer goes silent.

- Event: WeMakeDevs x AWS Winter Hacks, Dec 17–20 2026. Submission: public repo + ≤3 min YouTube video + writeup, closes Sun Dec 20 midnight IST. Judges see only the submission.
- Primary user: volunteer coordinator (small NGO / student group). Secondary: volunteers (Telegram claim/deliver), shelters (requests, indirect).
- Must beat the WhatsApp group on: parsing messy messages, preventing double-claims, recovering from no-shows.
- Headline metric: people covered tonight (1 delivered item = 1 person, stated on screen).
- Scope is locked by Section 5 of docs/BLUEPRINT.md (M1–M8 Must; demo-speed/eval-numbers/CloudWatch-post Should; everything else Won't-build). Never add services, channels, or features silently — record proposals in docs/SPEC_REVIEW.md.
- Hard rules: no commits before Thu 08:00 IST Dec 17; no secrets in repo (SSM/Secrets Manager); synthetic data only, labeled as such; disclose all AI tools; record failures in docs/WHAT_FOUGHT_BACK.md.
