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

## Escalation: a real delay, a dead phone or a chai stop?

Deterministic rules are the safety floor; a [Strands Agents](https://strandsagents.com/) agent makes the
judgement calls in between. The agent can make the app smarter but never less safe.

**Rules** (`backend/src/common/escalation.py`, pure functions on the demo-aware clock):

| When | Then |
|---|---|
| travelling or stopped, ETA passed | marked late (no message) |
| late beyond grace = max(5 min, 20% of the fog-adjusted ride), nothing sent yet | candidate: nudge the member |
| nudged, no reply for 8 min | candidate: alert the group |
| **30 min past ETA with no reply** | **alert the group, always (hard floor)** |
| "Stopped, all good" | ladder resets, ETA pushed back |

At most one nudge per member per 8 minutes. After the agent says "wait", it isn't asked again about that
trip for 3 minutes.

**Agent** (`backend/src/agent/`): called only when the rules produce a candidate, never on quiet ticks. It
looks up `get_trip_context` (status, minutes overdue, fog, ETA, replies, pings) and `get_group_context`
(who's home, who lives on a similar route), and returns `{action: wait | nudge | alert_group, reason,
message}`. It sees names, home *areas* and timings, never coordinates or tokens. After it answers, code
enforces the floor: a hard-floor alert can't be softened, and a nudge candidate can't jump straight to a
group alert. If there's no key, the call fails, or it takes over 8 s, the rules' own decision is used with a
template message. Every decision is logged with the path taken.

**Checker** (`backend/src/handlers/checker.py`): every minute on EventBridge Scheduler, it reads overdue
trips from the `ActiveByStatus` index, runs rules → agent → floor, and writes the decision
(`lastDecision {action, reason, message, decidedBy: agent | rules | hard-floor, at}`) and an event on the
trip. Writes are conditional on the trip being unchanged, so a member's reply always wins a race. Nudges and
alerts are only recorded for now; delivery over SNS comes next. The fast runner runs the checker itself every
5 s (every second in demo mode) and prints each decision.

**Model:** Google Gemini by default, through Strands' native provider. Put the key in `backend/.env`
(gitignored):

```
MODEL_PROVIDER=gemini
MODEL_API_KEY=your-gemini-key
```

`bedrock` works with the function's IAM role (add a `bedrock:InvokeModel` policy to the checker);
`anthropic`, `openai` and `litellm` need their Strands extra installed. For a deployed stack the key goes in
the `ModelApiKey` parameter (NoEcho), and only the checker function gets it.

**Try it:** start the fast runner in demo mode, then run the scenario. Three friends leave: one gets home,
one is nudged and says they stopped, one never replies. It prints each friend's decision timeline.

```
$env:DEMO_FOG_OVERRIDE="dense"; $env:DEMO_TIME_SCALE="20"; scripts\dev-api-fast.ps1 -Memory
backend\.venv\Scripts\python backend\scenario_escalation.py
```

## Notifications

Every nudge and alert from the checker goes through one notifier (`backend/src/common/notify.py`). Each
channel is tried on its own, so a failing channel never blocks the others or the checker.

| Channel | Nudge goes to | Alert goes to |
|---|---|---|
| In-app (the board, always on, the source of truth) | the member | everyone |
| Browser notification | the member | everyone else |
| Email via Amazon SNS (if they gave an email) | the member | everyone else |

- **One notification per member per escalation level.** The level is claimed in the same conditional write
  as the decision, so repeat checks or races can't send twice. A second nudge from the agent still shows on
  the board but isn't sent again.
- **Alerts say** who, how long since they left, the fog, and the last known status. Never a location:
  Lit Home doesn't have one.
- **Browser:** after you join, the board asks "Let Lit Home tap your shoulder if a friend is late?". When a
  poll brings a new nudge for you or a new alert about a friend, a small service worker (`frontend/public/sw.js`,
  notifications only, no caching) shows it, even with the tab in the background. Clicking it opens the
  party. Seen notifications are remembered in localStorage, so other tabs and later polls don't repeat them.
  Limits: the board has to be open somewhere (there's no Web Push yet), and browsers poll background tabs less
  often, about once a minute after 5 minutes.
- **Email:** one SNS topic per party, created when the first member gives an email. Each subscription filters
  on the member's id, and each publish lists who it's for. **SNS emails each person once to confirm the
  subscription; nothing reaches them until they click that link.** Set `SnsEnabled` (default `true`) and,
  optionally, `AppUrl` for the party link. Locally `SNS_ENABLED` is off and the fast runner prints
  `would email ...` instead.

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
