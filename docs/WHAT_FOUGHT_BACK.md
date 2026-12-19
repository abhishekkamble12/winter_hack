# WHAT_FOUGHT_BACK

Append one entry per real failure during the build; this file is a submission artifact (writeup section 6). Never delete entries; never fabricate them.

## Entry format

```
## WF-n: <short title>
Date/time:
Area: parser | workflow | dynamo | telegram | api | web | infra | deploy | eval | video
Problem (what we saw):
Cause (what it actually was):
Fix (what we changed, link the commit/tests that prove it):
Still open? (yes/no + where tracked):
```

## Entries

(none yet)

## Local integration, 19 December 2026

- The dashboard built but could not mount because the HTML and React root IDs differed. Both now use `root`.
- Missing database helpers and an ingestion response model blocked the backend. Restoring them and connecting the dashboard routes let the review tests run.
- Undated items and unclaimed proposals lacked the sort keys required by the board indexes. Local writes use `~` for an absent sort value and hide it from the dashboard. The integration test uses the SAM table definitions to catch missing index coverage.
- Workflow counters used a different key from the template. The workflow now stores one value per counter name, matching the claims code.

- Dispatched requests could be matched twice before delivery. The matcher now subtracts active tasks from outstanding demand while leaving the permanent decrement to delivery.
- In one concurrent local test, Moto recorded only five of 19 competing claims despite returning one successful claim. The test now serializes individual mock writes while starting 20 claim attempts concurrently. All counter assertions remain in place. A live DynamoDB race still needs separate verification.

## Telegram and AWS integration

- A test restored the simulator flag after its environment had closed. That suppressed two mocked workflow starts in subsequent tests. Local patches now close inside the database fixture. All 90 tests passed together.
- A failed workflow start could strand a reservation. Dispatch now attempts a conditional cancellation and restores the offer if it is still unclaimed.
- AWS rejected the default profile with InvalidClientTokenId. Packaging and offline checks passed. Live verification needs a valid AWS session and a dedicated bot.

## WF-1. Deployment failed before SAM could run

On December 19, 2026, the default AWS profile returned InvalidClientTokenId. PowerShell also failed to find SAM because the relative virtual environment paths were resolved from the home directory. We selected a signed-in project profile, switched to the repository root and ran validation and packaging there. CloudFormation created the stack in Mumbai. The [setup guide](TELEGRAM_SETUP.md) includes path and identity checks.

## WF-2. A pickup was released unexpectedly

During two live tests the workflow received a decline after the volunteer claimed a task. The tester reported tapping the pickup button. The original callback history could not establish why the selection differed. We separated pickup and release into different messages, checked returned Telegram button labels and data, and added a second confirmation tied to the current volunteer and round. The [cloud tests](../tests/test_cloud.py) cover confirmed release, stale confirmation, an unauthorized volunteer and mismatched button data.
