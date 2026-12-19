# Blanket Run demo

Target 2 minutes 45 seconds. Use synthetic messages throughout. Rehearse twice.

## Before recording

- Follow the [live test checklist](TELEGRAM_SETUP.md). Use a dedicated bot, at least four consenting testers and fictional display names. Round one can reach three volunteers. Keep a fourth ready for the next round.
- Check the board, parser mode, starting counters and shortened deadlines. Sign in before recording. Hide notifications, credentials, chat IDs, account identifiers and raw execution inputs and outputs.
- Arrange two volunteer views beside the board. Prepare the [architecture diagram](architecture.svg), a cropped state graph from the actual run and the [offline parser report](../eval/REPORT.md). Skip unverified results.
- For local rehearsal use the [simulator instructions](../README.md). Keep a “Local simulation” label visible if using this footage. A simulator run cannot verify Telegram or AWS.

## Shot list

| Time | Action | Suggested narration |
|---|---|---|
| 0:00–0:17 | Show the two sample messages side by side with a synthetic data label. | “Someone has 30 blankets at the station. A shelter needs 15 tonight. Two volunteers might head out for the same pickup, or the only person who claims it might go silent.” |
| 0:17–0:43 | Choose **Load sample**, then **Parse to Review**. Show the Hinglish offer and English request. Check areas and quantities, then approve both. | “The parser turns each message into a record. A coordinator checks the details before anyone gets a task.” Name the parser actually used. |
| 0:43–0:58 | Choose **Find matches**. Show the proposed quantity and the starting counters. | “We can fill this request with half the offer. Dispatch reserves those 15 blankets.” |
| 0:58–1:20 | Dispatch and immediately tap Claim on two invited accounts. Capture the outcome before the pickup deadline. Replay the decline and blocked claim count if needed. | “Only one volunteer can hold this pickup. DynamoDB checks the claim as it writes the task.” |
| 1:20–1:53 | Leave pickup unconfirmed. Capture the next invitation, claim with the new volunteer, confirm pickup and then delivery promptly. Pause the recording on the updated counters. | “We shortened the deadlines for this demo. When the first volunteer misses pickup, the next group gets a turn. Delivery adds one completed task and 15 people covered. We assume one blanket per person.” |
| 1:53–2:28 | Show the diagram, a sanitized execution graph if verified and the parser evaluation table. | “Step Functions waits for each response. Lambda handles the messages. The workflow keeps its callback tokens inside AWS.” “On 48 synthetic messages, the rule-based parser averaged 90.2% across four fields.” |
| 2:28–2:45 | Show a limitations card. | “This is a prototype with a shared coordinator key. Next we need field feedback, individual coordinator accounts and a larger set of language examples.” |

Record the timed actions continuously and add narration afterward. In the local demo, claim as Asha, try a second claim as Kabir, then let the eight-second pickup timer expire. Claim as Ravi in round two and confirm both steps. If a live step fails, label the fallback and disclose the gap in the writeup.

## Release checks

Add captions, review every frame for private information and check the exported duration is under three minutes. The team still needs to upload the video to YouTube as public or unlisted and test signed-out playback on upload day and again before submission.
