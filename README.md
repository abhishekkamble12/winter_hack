# Blanket Run

Blanket Run helps volunteers deliver winter supplies to shelters. A coordinator pastes donation offers and requests into a dashboard, checks the details, and dispatches a pickup. Volunteers claim tasks and confirm delivery through Telegram.

[Hosted dashboard](https://main.d2mcmdercm4his.amplifyapp.com) · [AWS and Telegram setup](docs/TELEGRAM_SETUP.md) · [Architecture](docs/architecture.svg)

The hosted dashboard requires a private coordinator key. The local demo uses simulated volunteers and needs no AWS account or Telegram bot.

## Run locally on Windows

Install Python 3.12, Node.js and npm. Open PowerShell in the folder containing this README and run these commands once.

```powershell
py -3.12 -m venv .venv/local
.\.venv\local\Scripts\python.exe -m pip install -r requirements-dev.txt
npm ci --prefix web
```

Start the dashboard and API together.

```powershell
.\.venv\local\Scripts\python.exe scripts/local.py
```

Open [localhost](http://127.0.0.1:5173/) and sign in with `local`. Press Ctrl+C in PowerShell to stop the demo and clear its temporary data.

## Try a pickup

1. Select **Load sample**, then **Parse to Review**. Check and approve both messages.
2. Select **Find matches**. The shelter needs 15 of the 30 blankets offered. Review the proposal and select **Dispatch**.
3. Claim the pickup as **Asha**. Switch to **Kabir** and select **Try claim** to see the second claim blocked.
4. Let the eight-second pickup timer expire. Switch to **Ravi** and claim the new offer.
5. Select **Confirm pickup**, then **Confirm delivery**. The board records one delivery and estimates 15 people covered, assuming one blanket per person.

## Tests and evaluation

```powershell
.\.venv\local\Scripts\python.exe -m pytest -q
.\.venv\local\Scripts\python.exe eval/run_eval.py
```

The rule-based parser averaged 90.2% field accuracy on 48 synthetic messages. See the [evaluation report](eval/REPORT.md) for examples and limitations.

The demo uses fictional data. AI assistants helped with code, tests and documentation.
