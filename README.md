# Ghar Pahuncha

Friends leaving a winter night party tap **Leaving**, and Ghar Pahuncha works out a fog-adjusted ETA for each of them. If someone hasn't tapped **Reached** in time, it escalates gently: first a ping to them, then an alert to the group. The hard part is telling a real delay apart from a dead phone or a chai stop, without spamming false alarms.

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

## Configuration

The LLM provider is set with environment variables, see `backend/.env.example`:

- `MODEL_PROVIDER`
- `MODEL_ID`
