# Lit Home: no friend lost in the fog

**Who it's for.** Friend groups heading home separately after a night out.

**Why this season.** Winter is party season in India, and it's also fog season. Dense fog turns a
15-minute ride into 30 minutes, which is exactly when "text me when you reach" breaks down. The person
leaving forgets, their phone dies in the cold, and the friend who promised to stay awake falls asleep.

**What it does.** Friends join a party with a six-letter code and pick their home *area*, not an address.
When you leave, you hold your lantern. Lit Home reads the visibility at the party from Open-Meteo and stretches
your ETA for the fog. If you're late, Lit Home
checks in with just you first. Only if you don't answer does the group see "Check on Meher", with how long
ago you left, the fog, and your last status, but never a location. When every window is lit: *Everyone's home*.

**The hard part.** Telling a real delay from a dead phone or a chai stop, without false alarms. Grace periods
scale with the ride, and each escalation level notifies once. "Stopped, all good" pushes your ETA back but
doesn't mute you: go quiet past the new ETA and the ladder restarts. Underneath it all is a hard floor:
30 minutes past the current ETA with no reply, the group is always told. A Strands agent makes the judgement
calls in between, like waiting a little longer or wording the nudge kindly. Code checks its answer against the
floor, so it can make Lit Home smarter but never less safe. If the model is down, the rules decide alone.

**AWS usage.** The agent is built with Strands Agents. The API runs on Lambda behind API Gateway. DynamoDB
uses GSIs and transactional conditional writes, so two friends joining at once never claim the same house and
a reply always beats the checker. EventBridge Scheduler runs the checker every minute. SNS sends email, with
per-member filter policies. Amplify hosts the React app.

**Honest status.** Runs locally with SAM CLI + LocalStack (scored equally per event rules). The SAM template is deploy-ready for Lambda, API Gateway, DynamoDB, EventBridge and SNS. Everything is tested locally (pytest
with moto, LocalStack, plus browser runs). SNS email and the Amplify deploy are configured but not yet tried on
a live account.

**Live demo.** Coming soon: the hosted link goes here.

**Under the hood.** For the video, `?hood=1` on a board opens a panel that reads the backend live (demo mode
only): the checker's last run, each decision tagged AGENT (Strands + model id), RULES or SAFETY RULE, the
DynamoDB tables with item counts, the fog source and every notification channel's result.

**What's next.** Web Push for closed browsers, Cognito sign-in across devices, and real road times instead of
a straight-line estimate.
