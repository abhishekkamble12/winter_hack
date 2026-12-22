# Blanket Run submission draft

**Pending team review and submission.** The team target is 16:00 IST on Sunday, December 20, 2026. Confirm the event deadline in the submission portal.

## Problem

On a cold night, a coordinator may have a donation offer in Hinglish, a shelter request in English and several volunteers replying at once. Who owns the pickup? What happens if that volunteer stops responding?

The problem framing is based on general experience, not user interviews. All messages, locations and volunteer examples in this demo are synthetic.

## What we built

Blanket Run turns chat messages into a board of offers and requests. The coordinator reviews the records, checks a suggested match and dispatches a pickup. In our example, a donor offers 30 blankets and a shelter needs 15. Dispatch reserves 15. A second claim is declined. If pickup is missed, the next group can take over. Confirming delivery increases the people-covered estimate by 15.

ASSUMPTION: Each blanket covers one person. The counter estimates coverage and does not identify unique recipients.

## Where AWS fits

![Blanket Run dispatch and delivery architecture](architecture.svg)

| Component | Job |
|---|---|
| API Gateway and Lambda | Route coordinator requests and Telegram updates to separate handlers. Deterministic code controls matching and task transitions. |
| DynamoDB | Store items, tasks, volunteers, locations, counters and processed updates. A conditional write allows one claim even when volunteers respond together. |
| Step Functions Standard | Wait for claim, pickup and delivery callbacks. Missed pickups trigger another offer. Overdue deliveries go to the coordinator because the stock has already left the donor. |
| Parameter Store | Keep deployment secrets out of source files. |
| Optional Bedrock parser | Extract candidate fields from messages. The application also supports a rule-based parser. Report the mode actually used in the recording. |

The [workflow definition](../workflow.asl.json) and [deployment template](../template.yaml) describe the cloud design. The Telegram buttons carry short identifiers. Workflow callback tokens stay server-side.

## Evidence and limitations

The rule-based parser averaged **90.2% field accuracy** on 48 synthetic messages containing 56 items. Scores were 85.7% for type, 89.3% for quantity, 96.4% for location and 89.3% for time window. It returned the expected item count for 46 of 48 messages, and 0/4 adversarial pairs changed parser output. See the [language breakdown and mismatches](../eval/REPORT.md). This small offline exercise measures the fallback parser only.

| Language | Messages | Items | Type | Quantity | Location | Window | Count | Valid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 48 | 56 | 85.7% | 89.3% | 96.4% | 89.3% | 46/48 | 48/48 |
| en | 13 | 15 | 80.0% | 93.3% | 93.3% | 80.0% | 12/13 | 13/13 |
| hi | 11 | 13 | 92.3% | 84.6% | 100.0% | 92.3% | 11/11 | 11/11 |
| mr | 11 | 13 | 84.6% | 92.3% | 100.0% | 92.3% | 11/11 | 11/11 |
| hinglish | 13 | 15 | 86.7% | 86.7% | 93.3% | 93.3% | 12/13 | 13/13 |

- The [local claim test](../tests/test_claim_concurrency.py) produced one winner and 19 blocked claims from 20 attempts. The Moto test serializes mock writes. This result describes local behavior only.
- The [webhook tests](../tests/test_telegram_webhook.py) cover an invalid secret, duplicate updates and the claim-to-delivery sequence. The [local dashboard tests](../tests/test_local_dashboard.py) exercise the simulator.
- A missed pickup needs a new volunteer while the stock remains reserved. The [workflow tests](../tests/test_workflow.py) cover timeout behavior. The demo uses shortened deadlines.
- The shared coordinator key limits accountability. The next steps are individual accounts, feedback from coordinators and broader language evaluation. The prototype uses Telegram and does not optimize multi-stop routes.

### Build challenges and resolutions

- **Unexpected pickup release (`WF-2`):** During two live tests, the workflow received a decline after a volunteer claimed a task. We separated pickup and release into distinct Telegram messages, verified callback button labels/data, and added a second confirmation tied to the current volunteer and round (covered in [cloud tests](../tests/test_cloud.py)). See [What fought back](WHAT_FOUGHT_BACK.md) for full details including `WF-1` (AWS profile and path resolution).

## AI assistance and credits

Kiro supported project planning and specifications. OpenAI Codex assisted with implementation, tests, documentation and review. The team must verify this list, disclose any additional assistants and video tools used, and credit third-party assets before publishing.

## Pending release checklist

- [ ] Confirm the final parser report matches the recording and include its per-language table.
- [ ] Verify a fresh deployment from the README. Add sanitized evidence of the board, Telegram claim, missed pickup, reassignment and confirmed delivery. Label any simulator footage.
- [ ] Add a verified build challenge and its resolution from [What fought back](WHAT_FOUGHT_BACK.md). Check the [decision records](DECISIONS/) and README against the final build.
- [ ] Team members must each complete registration and student verification. Review the existing Git history for event eligibility, secrets and personal information before making the repository public. Add the public URL and check it signed out.
- [ ] Record the [demo](DEMO_SCRIPT.md), include AWS in use and verify captions, audio and duration. Add the public or unlisted YouTube URL and test it signed out twice.
- [ ] Confirm credits and all form fields. Submit once as a team, save the receipt privately and agree on a [cost and teardown plan](RISKS.md).
