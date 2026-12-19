# Blanket Run

Blanket Run helps volunteer groups organize winter donations. The goal is to turn scattered messages about blankets and jackets into a list of pickups and deliveries.

## Project status

The local dashboard supports message review, matching, dispatch, cancellation, volunteer claims, pickup and delivery. All ten dashboard routes work locally, including proposal editing. The local launcher still uses simulated volunteers. The Telegram bot and AWS Step Functions integration is implemented and tested offline. Live deployment and bot registration are pending.

See the [Telegram and AWS setup guide](docs/TELEGRAM_SETUP.md) for secure configuration, deployment and the live test checklist.

## How it works locally

1. A coordinator pastes donation offers and shelter requests into the dashboard.
2. Blanket Run reads each message and extracts details such as the item, quantity, and location. The coordinator checks anything unclear.
3. The system suggests matches based on urgency and distance.
4. The coordinator dispatches a proposal. One simulated volunteer claims the task and confirms pickup and delivery. The local server checks deadlines even if the browser is closed.
5. The dashboard tracks deliveries and estimates how many people received help. It counts one delivered item as one person helped.

## Progress against the project plan

| Requirement | What works or exists | What remains |
| --- | --- | --- |
| M1. Read and review messages | The rule-based parser extracts donation details and flags uncertain results. Coordinators can edit, approve or reject pending items. | Verify live Bedrock parsing. |
| M2. Recognize locations | The project includes 15 synthetic locations with coordinates and code to match alternate names. | Load the locations into the deployed system and verify lookups. |
| M3. Match offers to requests | The matching code sorts requests by deadline, ranks offers by distance and splits quantities. Coordinators can edit proposals before dispatch. | Verify matching and edits on AWS. |
| M4. Claim a pickup | Local dispatch reserves items. Only one volunteer can claim a pickup. Cancellation before claim releases the reservation. | Register the deployed webhook and verify claims with a dedicated test bot. |
| M5. Handle missed pickups | Local countdowns trigger new volunteer rounds, missed pickup reassignment and escalation. | Run the packaged Standard workflow on AWS and verify automatic reassignment. |
| M6. Show live progress | The board and counters read from local DynamoDB tables simulated by Moto. | Verify updates from real Telegram callbacks. |
| M7. Deploy on AWS | SAM packages the API, webhook, workflow worker, location data, six DynamoDB tables and a Standard state machine. | Provision SSM parameters, deploy and verify the service, then host the dashboard. |
| M8. Test the system | Local tests cover parsing, claims, the API and the infrastructure template. | Publish accuracy results for 40 to 50 labeled messages. |

## Run locally

Start in the folder that contains this README.

### Run both servers on Windows

For a fresh checkout, use Python 3.12, Node.js and npm. Run these commands once in PowerShell.

```powershell
py -3.12 -m venv .venv/local
.\.venv\local\Scripts\python.exe -m pip install -r requirements-dev.txt
npm ci --prefix web
```

Once the dependencies are installed, start both servers with one command.

```powershell
.\.venv\local\Scripts\python.exe scripts/local.py
```

Open the [dashboard](http://127.0.0.1:5173/) and enter `local` as the coordinator key. Choose **Load sample**, then **Parse to Review**. Approve both items and select **Find matches**. You should see a proposal for 15 blankets.

### Edit a proposal

Before dispatch, choose **Edit proposal** to change the offer, request or quantity. Select **Save changes**. The items must match in kind and have overlapping time windows. The quantity must fit both sides after other proposals and reservations are accounted for. Dispatched tasks cannot be edited.

### Try automatic reassignment

The launcher uses short demo timers by default. For longer testing sessions, set `$env:DEMO_SPEED='0'` in PowerShell before starting the launcher.

| Stage | Demo | Longer profile | What happens when time runs out |
| --- | --- | --- | --- |
| Claim | 10 seconds | 10 minutes | Offer the task to the next volunteer group. |
| Pickup | 8 seconds | 45 minutes | Release the claim and offer the reserved items to the next group. |
| Delivery | 12 seconds | 3 hours | Flag the delivery for coordinator review. Keep the stock reserved. |

Dispatch a proposal and claim it as **Asha**. Wait for the pickup countdown to expire. Select **Ravi** in round two, then claim, pick up and deliver. Asha can no longer complete that task. After three unsuccessful rounds, the coordinator can cancel the escalated task if the items have not been picked up. The simulator uses fixed groups of three synthetic volunteers.

### Try a delivery

1. Select **Dispatch** on a proposal. To test cancellation, choose **Cancel** before anyone claims it, then **Find matches** and **Dispatch** again. Cancelling a proposal before dispatch leaves stock unchanged.
2. Choose **Asha** in **Simulated volunteer** and select **Claim**.
3. Switch to **Kabir** and select **Try claim**. Asha keeps the task and the blocked claim counter increases.
4. Switch back to **Asha**, select **Confirm pickup**, then **Confirm delivery**. Only the assigned volunteer can complete these steps.
5. Check the delivered card and counters. The sample adds one delivery and 15 people covered. A repeated delivery confirmation cannot count the same task twice.

The launcher uses a rule-based parser and temporary tables. Refreshing the page keeps the data. Stopping the launcher clears it. Use Ctrl+C in the launcher terminal to stop both servers. The API at `http://127.0.0.1:3000` requires the `X-Coordinator-Key` header on all dashboard routes.

### Check the backend

Use a Python 3.12 virtual environment. These checks run locally without AWS credentials.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check src tests scripts
python -m pytest --disable-plugin-autoload --continue-on-collection-errors -q
```

The test command disables external pytest plugins and runs the available tests even when some files cannot load.

### Start only the dashboard

With Node.js and npm installed, run the following commands.

```sh
cd web
npm ci
npm run dev
```

Open the local address printed by Vite. This starts only the dashboard. It looks for the API at `http://localhost:3000` by default. To use another address, set `VITE_API_BASE_URL` in `web/.env.local` before starting Vite. Without a running API, the dashboard will show a connection error.

## Project guides

- [Project goals and requirements](docs/BLUEPRINT.md)
- [How the system fits together](docs/ARCHITECTURE.md)
- [Task workflow](docs/WORKFLOW.md)
- [Test plan](docs/TEST_PLAN.md)
- [Submission checklist](docs/SUBMISSION.md)

## Demo data and AI use

The sample shelters, volunteers, and messages are fictional. AI coding assistants helped write code, tests, and documentation.
