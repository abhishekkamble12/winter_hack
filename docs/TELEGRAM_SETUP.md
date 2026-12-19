# Telegram and Step Functions setup

The stack is deployed in Mumbai. The dedicated Telegram webhook is connected. Registration, approval, claiming, pickup and delivery have been tested on AWS. Confirm completion from the board and Step Functions execution status. The live test required a fresh delivery button for the same task. Use a dedicated test bot and consenting testers. Anyone can request registration. Only approved volunteers can receive and claim offers. Use only the synthetic areas and messages during testing.

## Prepare the environment

Run from the repository root in PowerShell with Python 3.12, AWS CLI, SAM CLI and the README development environment. In this workspace SAM was installed separately under `.venv/sam`. Keep the same AWS profile and region throughout.

```powershell
if (!(Test-Path .\template.yaml) -or !(Test-Path .\.venv\sam\Scripts\sam.exe)) {
    throw 'Open PowerShell in winter_hack, the folder containing template.yaml and .venv.'
}
$env:AWS_DEFAULT_REGION = 'ap-south-1'
$env:PATH = "$PWD\.venv\local\Scripts;$PWD\.venv\sam\Scripts;$env:PATH"
sam validate --lint --region ap-south-1
if ($LASTEXITCODE -ne 0) { throw 'SAM validation failed.' }
if (!$env:AWS_PROFILE) { throw 'Set AWS_PROFILE to your signed-in project profile first.' }
aws sts get-caller-identity
if ($LASTEXITCODE -ne 0) { throw 'Sign in to AWS before continuing.' }
sam build
```

Stop if the identity check fails or shows the wrong account. Do not paste credentials into the repository, chat, deployment arguments or logs.

If the default profile gives `InvalidClientTokenId`, you can use [AWS browser sign-in](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) with a separate profile if your account allows it. Run `aws login --profile blanket-run`, then set `$env:AWS_PROFILE = 'blanket-run'` in the same PowerShell window and repeat the identity check.

## Connect a bot to the existing stack

The Mumbai deployment already has all three encrypted parameters and a connected bot. Skip bot provisioning for this deployment. For another deployment with only coordinator and webhook secrets, use the steps below. Run the following in the repository root with the signed-in AWS profile. Create a new bot with /newbot in [BotFather](https://t.me/BotFather). Wait until setup completes before sending it messages. The first script prompts privately for the token and checks the bot identity, existing webhook and pending updates. Check the displayed username against BotFather before typing yes. Skip it if the token is already stored. Avoid screenshots, command arguments and chat for secret values.

```powershell
$env:AWS_PROFILE = 'satyam'
$env:AWS_DEFAULT_REGION = 'ap-south-1'
.\.venv\sam\Scripts\python.exe scripts/telegram_setup.py add-bot
.\.venv\sam\Scripts\python.exe scripts/telegram_setup.py connect
```

Each tester sends /start in private, picks an area and enters a display name. Verify their volunteer ID directly with them. Approve each consenting tester separately using the command below. A volunteer who uses /stop needs to register and receive approval again.

```powershell
$volunteer = Read-Host 'Verified volunteer ID'
.\.venv\sam\Scripts\python.exe scripts/telegram_setup.py approve --volunteer-id $volunteer
```

## Configure a dedicated bot for a new stack

Create a bot using BotFather. The following command prompts privately for the bot token and a coordinator key of at least 20 ASCII characters. It generates a random webhook secret and creates three SSM SecureString parameters. It will not overwrite existing parameters. Skip provisioning if all three already exist.

```powershell
python scripts/telegram_setup.py provision
```

The default parameter names are `/blanket-run/telegram-bot-token`, `/blanket-run/telegram-webhook-secret` and `/blanket-run/coordinator-key`. The functions fetch the values at runtime and cache them for up to 60 seconds.

## Deploy and connect

Deployment creates AWS resources that may incur charges. Review the change set and IAM policies. The following commands assume the stack name `blanket-run` and the default secret prefix. Choose a unique table prefix if these tables already exist. Set DemoSpeed to 1 for short waits or keep 0 for normal waits.

```powershell
sam deploy --guided --stack-name blanket-run --region ap-south-1 --capabilities CAPABILITY_IAM
python scripts/telegram_setup.py connect --stack blanket-run
```

The second command obtains the API endpoint from CloudFormation. It checks the bot's existing webhook before calling [setWebhook](https://core.telegram.org/bots/api#setwebhook), then reads the registered URL back. It refuses to replace an unrelated webhook. Before removing the stack, disconnect the dedicated bot with [deleteWebhook](https://core.telegram.org/bots/api#deletewebhook) and review retained SSM parameters and data.

## Verify the live flow

Use a separate dashboard port if the simulator is running. For example set the stack parameter DashboardOrigin to `http://127.0.0.1:5175` before deployment, then run the following commands.

```powershell
$env:VITE_API_BASE_URL = aws cloudformation describe-stacks --stack-name blanket-run --query "Stacks[0].Outputs[?OutputKey=='ApiEndpoint'].OutputValue | [0]" --output text
$env:VITE_LOCAL_SIMULATION = '0'
npm --prefix web run dev -- --host 127.0.0.1 --port 5175 --strictPort --bypass-lock
```

1. Visit the dashboard and enter the provisioned coordinator key. The local placeholder will not authenticate against the deployed API.
2. Use a separate Telegram account for each tester. A new area selection on the same account replaces its existing registration and clears approval. Each tester privately sends `/start`, selects an area and enters a synthetic display name. Verify each tester before approval. Use `/stop` to opt out of new tasks.
3. Approve the sample offer and request, match, then dispatch. Confirm a Standard execution starts. Each round offers the task to up to three active volunteers, ordered by distance to the offer. With four approved testers, one stays available for round two. With three testers, approve two initially and approve the third after verifying that the first offer reached both initial testers.
4. Have both first-round testers tap **Claim** on the same task. Verify one winner and one blocked claim. Leave the pickup untouched for 45 minutes with normal deadlines. Check for a timeout in the Step Functions pickup state, a new recipient in round two and an unchanged reservation. A manual release also reassigns a task, so the reassignment counter alone cannot prove a timeout.
5. For a successful delivery, tap **Claim**, then **Confirm pickup** in its separate message, then **Delivered**. Verify one delivery and the correct quantity on the dashboard. A delivery timeout flags the task for review instead of restoring inventory.

The [state machine](../workflow.asl.json) uses [Lambda callback tasks](https://docs.aws.amazon.com/step-functions/latest/dg/connect-lambda.html). Task tokens stay in DynamoDB and the workflow. Volunteers receive only a task ID, action and short random button identifier. The webhook function alone receives region-limited [SendTaskSuccess](https://docs.aws.amazon.com/service-authorization/latest/reference/list_stepfunctions.html) permission. Callback payloads and execution details can contain sensitive identifiers. Keep them out of screenshots.

The runtime uses the dashboard for escalations. It does not message a coordinator chat, edit old Telegram messages or automatically suggest another task to unsuccessful claimants. The simulator remains independent of these AWS resources.
