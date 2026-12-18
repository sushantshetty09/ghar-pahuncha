# Lit Home architecture

![Architecture](architecture.png)

```mermaid
flowchart TB
  user(["Friends' phones<br/>browser + service worker"])
  amplify["AWS Amplify Hosting<br/>React app"]
  apigw["Amazon API Gateway<br/>HTTP API"]
  api["AWS Lambda: API<br/>create · join · leave · reply · board"]
  meteo["Open-Meteo<br/>visibility forecast"]
  ddb[("Amazon DynamoDB<br/>Groups · Members · Trips<br/>GSI ActiveByStatus · conditional writes")]
  sns["Amazon SNS<br/>one topic per party · email"]
  sched["Amazon EventBridge Scheduler<br/>every minute"]
  subgraph checker["AWS Lambda: checker"]
    direction LR
    rules["Rules engine<br/>grace · anti-spam · 30-min floor"]
    agent["Strands agent<br/>Gemini"]
    floor["Safety floor<br/>enforced in code"]
    notifier["Notifier"]
    rules -- "candidate only" --> agent --> floor --> notifier
    rules -. "no key · error · 8 s timeout" .-> floor
  end

  user -- "load app" --> amplify
  user -- "poll every 10 s" --> apigw --> api
  api -- "fog on leave" --> meteo
  api <--> ddb
  api -- "subscribe email on join" --> sns
  sched --> rules
  ddb <-- "overdue trips · decisions + events" --> checker
  notifier --> sns
  sns -. "nudge → the member · alert → everyone else" .-> user
```

## Request path

1. The React app (a static Vite build, hosted on Amplify) talks to an **API Gateway HTTP API**.
2. Each route is its own small **Lambda** handler (`backend/src/handlers/*`), sharing `common/` code.
3. **DynamoDB** holds three tables:
   - `Groups`, with the GSI `ByJoinCode` so a 6-letter code finds its party. Codes are made unique with a lock item written in the same transaction.
   - `Members`. Each house on the street is claimed with a conditional `HOUSE#n` item written in the same transaction as the member, so two friends joining at once never share a house.
   - `Trips`, with the GSI `ActiveByStatus` (status, expectedArrivalAt), so the checker reads only overdue trips instead of scanning.
4. On **leave**, the handler asks **Open-Meteo** for the visibility at the party's (rounded) location and
   stretches the ETA. Results are cached for 30 minutes, and if the weather is down the factor is 1.0.
   Leaving never fails because of weather.

## The checker

**EventBridge Scheduler** runs the checker Lambda every minute.

1. It queries overdue trips from `ActiveByStatus`.
2. The **rules engine** (`common/escalation.py`, pure functions) proposes a candidate: nudge the member, or alert the group.
3. The **Strands agent** is called only for a candidate. It reads trip and group context through two tools (names, home areas and timings; never coordinates or tokens) and returns `wait | nudge | alert_group` with a reason and a message.
4. **Code enforces the safety floor** after the agent answers. A hard-floor alert (30 min past the current ETA with no reply) can't be downgraded, and a nudge can't jump straight to a group alert. If there's no model key, the call fails, or it takes more than 8 s, the rules' decision stands.
5. The decision is written to the trip with a conditional write, so a member's reply always wins a race. Then the **notifier** sends it:
   - **in-app** (the board, the source of truth)
   - **SNS email**: one topic per party; each subscription filters on its member's id, so a nudge reaches the member and an alert reaches everyone else
   - **browser notifications**: raised by the app when its poll sees something new

   Each level is sent at most once per member.

## Local development

The fast runner (`backend/local_server.py`) serves the same Lambda handlers on :3000 and runs the checker in
a loop. DynamoDB is LocalStack or in-memory moto; SNS is off and logged. `sam local start-api` is the
official path. See the README.
