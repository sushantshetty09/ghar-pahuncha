# Lit Home

Friends leaving a winter night party tap **Leaving**, and Lit Home works out a fog-adjusted ETA for each of them. If someone hasn't tapped **Reached** in time, it escalates gently: first a ping to them, then an alert to the group. The hard part is telling a real delay apart from a dead phone or a chai stop, without spamming false alarms.

## Tech stack

- **Strands Agents**: escalation reasoning agent
- **AWS Lambda**: Python 3.12 handlers
- **Amazon API Gateway**: HTTP API
- **Amazon DynamoDB**: trips and groups
- **Amazon EventBridge**: scheduled ETA checks
- **Amazon SNS**: pings and group alerts
- **AWS Amplify**: frontend hosting (React + Vite + TypeScript + Tailwind CSS)

## Repository layout

```
backend/    AWS SAM project (Lambda handlers, shared code, agent)
frontend/   React + Vite + TypeScript web app
docs/       Architecture notes
```

## How to run locally

### Prerequisites

- Python 3.12+ (Lambda runs 3.12; a newer local Python is fine for the fast runner and tests)
- Node.js 20+
- For the official SAM path: [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
  (Windows: `winget install --id Amazon.SAM-CLI -e`) and Docker
- LocalStack for a persistent local DynamoDB: `docker run -d -p 4566:4566 localstack/localstack`

One-time backend setup:

```
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt     # macOS/Linux: .venv/bin/pip
```

### Backend, option 1: fast dev runner (day-to-day development)

`backend/local_server.py` serves the real Lambda handlers on http://localhost:3000. Each route builds an
API Gateway-style event and calls the same handler function Lambda runs, so nothing is duplicated.
It starts in about a second, with no build step.

```
scripts\dev-api-fast.ps1            # DynamoDB on LocalStack (DYNAMODB_ENDPOINT, default http://localhost:4566)
scripts\dev-api-fast.ps1 -Memory    # in-memory DynamoDB, no Docker needed (data is lost on restart)
```

macOS/Linux: `scripts/dev-api-fast.sh` (add `--memory` for in-memory). The tables from `template.yaml`
are created in LocalStack if they're missing.

### Backend, option 2: SAM local (the official AWS path)

Builds inside the Lambda Python 3.12 container, so your local Python version doesn't matter, then runs the
API with `sam local start-api` on http://localhost:3000 against LocalStack. Needs Docker running.

```
scripts\dev-api.ps1                 # macOS/Linux: scripts/dev-api.sh
```

The build command on its own, also for deploying:

```
cd backend
sam validate --lint
sam build --use-container
sam deploy --guided                 # first time; afterwards: sam deploy
```

### Tests

```
cd backend
.venv\Scripts\python -m pytest     # unit and handler tests (moto, no Docker)
scripts\smoke-test.ps1              # end-to-end over HTTP against whichever API is running on :3000
scripts\smoke-test.ps1 https://<api-id>.execute-api.ap-south-1.amazonaws.com   # or a deployed stack
```

macOS/Linux: `scripts/smoke-test.sh [base-url]`.

### Frontend

```
cd frontend
npm install
npm run dev          # http://localhost:5173, talks to the API on :3000
```

Set `VITE_API_URL` (see `frontend/.env.example`) to point at a deployed API instead. `/preview` shows the
scene components with fake data.

## Fog-adjusted ETA

When someone taps **Leaving**, the backend asks the [Open-Meteo](https://open-meteo.com/) forecast API (free,
no key) for the hourly visibility and weather code at the party, and stretches the clear-weather ETA:

| Visibility | Level | ETA × |
|---|---|---|
| over 5 km | clear | 1.0 |
| 2 to 5 km | haze | 1.1 |
| 1 to 2 km | mist | 1.25 |
| 500 m to 1 km | fog | 1.4 |
| 200 to 500 m | fog | 1.6 |
| under 200 m | dense | 1.85 |

A reported fog code (WMO 45 or 48) means at least ×1.4. Lookups are cached for 30 minutes per ~11 km cell and
hour, and only that rounded location is sent. If Open-Meteo is slow (3 s timeout) or down, the factor is 1.0
and the request still succeeds. The trip stores the visibility, level and factor it left with, and the board
shows the party's fog level, which also sets how thick the fog is drawn.

## Demo mode (for recordings only)

Real nights don't always have fog, and real rides take half an hour. Two environment variables fake both.
**They're for demos and recordings only; leave them unset everywhere else.** Whenever either is set, the board
shows a "Demo mode · fog simulated · time ×20" chip and the fast runner prints `DEMO MODE` on start.

| Variable | Effect |
|---|---|
| `DEMO_FOG_OVERRIDE` | `clear`, `haze`, `mist`, `fog` or `dense`: use that level instead of real weather |
| `DEMO_TIME_SCALE` | e.g. `20`: every trip duration is divided by it, so a 25-minute ride takes ~75 s |

The time scale lives in one helper (`backend/src/common/clock.py`) that every duration goes through, so the
overdue checker uses the same clock. Shown minutes ("~18 min → ~33 min") stay real-world ones.

```
$env:DEMO_FOG_OVERRIDE="dense"; $env:DEMO_TIME_SCALE="20"; scripts\dev-api-fast.ps1 -Memory
DEMO_FOG_OVERRIDE=dense DEMO_TIME_SCALE=20 scripts/dev-api-fast.sh --memory      # macOS/Linux
sam deploy --parameter-overrides DemoFogOverride=dense DemoTimeScale=20           # a demo stack
```

## Configuration

The LLM provider is set with environment variables, see `backend/.env.example`:

- `MODEL_PROVIDER`
- `MODEL_ID`
