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

_TODO_

### Backend

```
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt   # macOS/Linux: .venv/bin/pip
.venv\Scripts\python local_api.py                   # API on http://localhost:3001, in-memory DynamoDB
.venv\Scripts\python -m pytest                      # tests
```

### Frontend

```
cd frontend
npm install
npm run dev          # http://localhost:5173, talks to the local API on :3001
```

Set `VITE_API_URL` (see `frontend/.env.example`) to point at a deployed API instead. `/preview` shows the scene components with fake data.

## Configuration

The LLM provider is set with environment variables, see `backend/.env.example`:

- `MODEL_PROVIDER`
- `MODEL_ID`
