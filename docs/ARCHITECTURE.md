# ARCHITECTURE

System and container description for Blanket Run. Source of truth: `docs/BLUEPRINT.md` sections 5–8, 10, 11. Scope-locked resolutions applied from `docs/SPEC_REVIEW.md` (items 1–5).

## 1. System diagram

```mermaid
flowchart TB
    subgraph client["Coordinator client"]
        UI["React dashboard (Vite)<br/>hosted on Amplify Hosting"]
    end
    subgraph tg["Volunteer channel"]
        TB["Telegram Bot"]
    end
    subgraph awslambda["AWS Region (single region; VERIFY-1)"]
        APIGW["API Gateway HTTP API"]
        LAPI["Lambda: api<br/>ingest · review · match · board · stats"]
        LTG["Lambda: telegram_webhook<br/>claim/callback handler"]
        SFN["Step Functions Standard<br/>task lifecycle (waitForTaskToken)"]
        LW1["Lambda: wf_offer<br/>broadcast + await claim token"]
        LW2["Lambda: wf_pickup<br/>pickup buttons + await token"]
        LW3["Lambda: wf_delivery<br/>delivery buttons + await token"]
        LW4["Lambda: wf_finalize<br/>transact delivery accounting"]
        LW5["Lambda: wf_release / wf_escalate"]
        BR["Amazon Bedrock<br/>Strands Agent (parse-only)"]
        DDB[("DynamoDB<br/>Items · Tasks · Volunteers<br/>Locations · Stats · ProcessedUpdates")]
        CW["CloudWatch logs + one dashboard"]
        SSM["SSM Parameter Store / Secrets Manager<br/>(bot token, webhook secret, coordinator key, parser model id)"]
    end
    UI -- "HTTPS + X-Coordinator-Key" --> APIGW
    TB -- "webhook POST (secret token header)" --> APIGW
    APIGW --> LAPI
    APIGW --> LTG
    LAPI --> BR
    LAPI --> DDB
    LAPI -- "StartExecution (1/task)" --> SFN
    SFN --> LW1 & LW2 & LW3 & LW4 & LW5
    LW1 & LW2 & LW3 & LW4 & LW5 --> DDB
    LW1 & LW2 & LW3 & LW5 -- "sendMessage (inline buttons)" --> TB
    LTG --> DDB
    LTG -- "SendTaskSuccess / SendTaskFailure<br/>(stored task tokens)" --> SFN
    LAPI & LTG & LW1 & LW2 & LW3 & LW4 & LW5 -. logs .-> CW
    LAPI -. secrets at runtime .-> SSM
```

Notes:

- One `api` Lambda serves all dashboard endpoints (BLUEPRINT Section 6); per-route modules under `src/api/`.
- The Telegram send path (bot outbound messages) is a Telegram Bot API call over HTTPS from the workflow step Lambdas and the webhook Lambda. ASSUMPTION: outbound Telegram calls need no AWS intermediary; VERIFY-7 documents Telegram API specifics before code is written.
- Every DynamoDB access is a table in the same account/region; no cross-region anything. CloudWatch is Should-have; logs are mandatory from day 1.

## 2. Claim sequence (the core guarantee)

```mermaid
sequenceDiagram
    participant WF as Step Functions task lifecycle
    participant OW as Lambda wf_offer
    participant TG as Telegram
    participant WH as Lambda telegram_webhook
    participant DB as DynamoDB Tasks
    participant ST as DynamoDB Stats

    WF->>OW: waitForTaskToken (token: claim)
    OW->>DB: persist tokens.claim; SET attempt; append offeredTo
    OW->>TG: sendMessage to top-K volunteers (Claim button)
    TG->>WH: callback_query "claim|taskId|nonce"
    WH->>DB: conditional put ProcessedUpdates[callback id] (idempotency gate)
    WH->>DB: UpdateItem Tasks SET status=claimed, claimedBy, leaseExpiresAt, version+1<br/>CONDITION status = :offered
    alt condition ok (first claim wins)
        WH->>WF: SendTaskSuccess(tokens.claim)
        WH->>TG: "You have it." + edit original message
    else ConditionalCheckFailedException (racing volunteer)
        WH->>ST: ADD doubleClaimsPrevented 1
        WH->>TG: "Already taken." + offer next open task
    end
    WF->>WF: pickup phase (token: pickup) → delivery phase (token: delivery)
```

Why conditional writes: a DynamoDB conditional update is a single serialized decision point, so exactly one of N racing claims transitions `offered → claimed`; every loser observes the failure branch deterministically. A chat group has no such serialization point — this is the visible product difference.

## 3. Task lifecycle state machine (logical view)

```mermaid
stateDiagram-v2
    [*] --> proposed: match/run creates proposal
    proposed --> offered: coordinator dispatches (accept)
    proposed --> cancelled: coordinator drops proposal
    offered --> claimed: atomic claim (conditional write)
    offered --> escalated: claim attempts exhausted
    claimed --> picked_up: volunteer taps Picked up
    claimed --> reassigning: pickup timeout / Can't do it (conditional release)
    picked_up --> delivered: volunteer taps Delivered
    picked_up --> escalated: delivery timeout / abort after pickup
    reassigning --> offered: re-offer to next top-K
    claimed --> escalated: delivery timeout
    escalated --> cancelled: coordinator abandons task
    delivered --> [*]
    cancelled --> [*]
    escalated --> offered: coordinator manual re-dispatch
```

Realization in Step Functions: the states above are realized by the execution in `docs/WORKFLOW.md` (ASL draft included there). Timeout arcs come from state-machine `TimeoutSeconds` and `States.Timeout` catch paths — never from DynamoDB TTL (ADR-005).

## 4. Deployment diagram

```mermaid
flowchart LR
    DEV["Dev machine<br/>AWS SAM CLI"] -- "sam build && sam deploy" --> CFN["CloudFormation change set"]
    CFN --> RES["Resources in one AWS region:<br/>HTTP API · 6 Lambdas · 6 DynamoDB tables · 1 state machine · IAM roles · CW log groups"]
    AMP["Amplify Hosting"] --- WEB["web/ build artifacts"]
    TGB["BotFather-provisioned bot"] -- "setWebhook(secret_token) → API stage route POST /telegram/webhook" --> RES
    SEED["data/*.json (synthetic)"] -- "make demo-seed (script writes tables)" --> RES
```

Deployment facts:

- SAM template `template.yaml` declares tables, functions, the state machine (definition substitution from `src/workflow/`), and the HTTP API with routes per `docs/API.md`. Exact resource/property spellings are checked against the SAM spec when written — tracked as VERIFY-6.
- Amplify Hosting flow for a Vite SPA without a Git pipeline is VERIFY-8; the fallback is hosting the built SPA wherever the team already has approved static hosting within the declared stack — resolve before Day 2 evening, do not improvise on camera.
- Webhook registration is a one-time setup command run after deploy (PowerShell/bash variants in `docs/TELEGRAM.md`).

## 5. Why each service (build rationale, reused verbatim in writeup and video)

| Service | Why it is here (and not something else) |
|---|---|
| Lambda + API Gateway (HTTP API) | Pay-per-use, no servers to babysit on a cold night; HTTP API keeps the surface minimal for a small JSON API. |
| DynamoDB (on-demand) | Conditional writes serialize the claim decision atomically — the guarantee the WhatsApp group cannot give. On-demand billing suits a 4-day event profile; no capacity planning. |
| Step Functions Standard | Durable waits of minutes to hours with per-state timeouts, retries, and catch paths — exactly the claim → pickup → delivery → reassign lifecycle; `waitForTaskToken` connects Telegram human callbacks to the durable execution without polling. |
| Amazon Bedrock + Strands Agents | Structured extraction from messy multilingual text, constrained to parsing only; everything downstream is deterministic code. Model selection is config-driven (VERIFY-1/2/3). |
| SAM + CloudFormation | One-command reproducible deploy; the README alone must suffice to rebuild the stack (test 7). |
| CloudWatch | Logs from day 1; one simple dashboard is a Should-have. |
| Amplify Hosting | Hosts the React dashboard; keeps the UI inside the AWS story. |
| SSM / Secrets Manager | Runtime-only secrets: bot token, webhook secret, coordinator key, parser model id. |

Explicitly absent (scope lock, Section 5 Won't-build): maps, Cognito/multi-tenant auth, WhatsApp, SMS, payments, scheduled reminders, second UI channel, any queue/scheduler service for expiry — Step Functions owns all timing.

## 6. Cross-cutting concerns

- **Correlation ids:** every request and execution carries a correlation id into structured logs (`docs/CONVENTIONS.md`).
- **Failure policy:** every Lambda is idempotent and side-effect-ordered so a retry cannot double-apply; state transitions happen only under conditional writes (`docs/DATA_MODEL.md`).
- **Demo-speed:** all timing knobs come from one config; `DEMO_SPEED=1` swaps the profile (WORKFLOW.md §4). The video states that timeouts are shortened.
