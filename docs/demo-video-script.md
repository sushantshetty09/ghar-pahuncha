# Demo video script (target 2:45, hard limit under 3:00)

## Setup before recording

1. Put a real `MODEL_API_KEY` in `backend/.env`, so the lantern notes are tagged **AGENT**, not RULES. Without
   a key, everything still works and the notes say RULES. Do one dry run first and check the agent's tag appears.
2. Start the API in demo mode, then the frontend:
   ```
   $env:DEMO_FOG_OVERRIDE="dense"; $env:DEMO_TIME_SCALE="20"; scripts\dev-api-fast.ps1 -Memory
   cd frontend; npm run dev
   ```
3. **Shot 2 (start + join) uses its own throwaway party.** The seeded party already has Kabir, so record
   the start and join in two fresh private windows, joining as a new name ("Zoya"). Then switch to the seeded party.
4. `scripts\demo-seed.ps1` prints a sign-in link per friend. Open each in its own browser profile or private window:
   - **Desktop (1440 wide):** Asha
   - **Phone-sized (390 wide, DevTools device mode):** Kabir and Meher

   Then start `scripts\demo-run.ps1 --step --wait-for-holds`. You hold-to-leave as Kabir on camera, and it
   leaves for the rest. Press Enter for each act. The whole night runs about 3 minutes, so record it in one
   take and cut the waits in editing.
5. Hide bookmarks, turn on Do Not Disturb, and use a 1440 × 900 recording area.

## Shots

| Time | On screen | Say (exact lines) |
|---|---|---|
| **0:00–0:20** Hook | A phone with a group chat: "reached?" "reached ghar 👍" ... one friend with no reply, a timestamp of 1:12 a.m. Cut to the Lit Home landing page: the foggy street, "No friend lost in the fog." | "Every friend group has this ritual. *Reached ghar?* It only works if the person leaving remembers to text, and someone else stays awake to notice when they don't. On a foggy winter night, that's exactly when it breaks. Lit Home notices for you." |
| **0:20–0:45** Start + join | Main window: **Start a party**, type "New Year's Eve at Koramangala", pick the area. The board shows the code. Cut to the phone window: Join, enter the code, name "Zoya", tap a suggested area. Her lantern appears on the street. Cut to the seeded party, where four friends are already waiting. | "You start a party and get a six-letter code. Friends join with just a name and a home *area*. Not an address, and no live location, ever. Each friend gets a house on this street." |
| **0:45–1:15** Leave + fog ETA | Kabir's window: hold the lantern ring until it lights (demo-run is waiting for this). Zoom on "Dense fog tonight (visibility ~150 m). Your ride home: ~15 min → ~28 min" and the "Dense fog · ~150 m" badge. Press Enter for Act 1: all four lanterns set off. Act 2: Asha's window lights up. Act 3: Rohan's cup appears with "stopped for a bit". | "When you head out, you hold your lantern. Lit Home checks real visibility at the party from Open-Meteo, and tonight is dense fog, so a fifteen-minute ride is planned as nearly thirty. Asha's already home. Rohan has stopped for chai, and one tap tells everyone he's fine." |
| **1:15–1:45** Nudge with the AI's reason | Act 4. Desktop: a note appears on Kabir's lantern, "5 min past ETA in dense fog → sent Kabir a gentle nudge", tagged **AGENT**. Zoom on the note. Cut to Kabir's phone: "Checking in on you", "Hey Kabir, fog's thick tonight. Sab theek?" He taps **I'm home** and his window lights. | "Kabir's late, but in this fog that's normal, so nobody panics. After a grace period that scales with his ride, an agent built on Strands decides what to do. It writes its reason right on his lantern, and it asks *Kabir* first, not the group. He taps I'm home. Nobody else was ever bothered." |
| **1:45–2:15** Group alert + safety rule | Act 5. Meher's lantern turns blue and is nudged. She doesn't answer. The "Check on Meher" card appears on the desktop: "17 min past their ETA. No word since they left. They left 51 min ago." Cut to Meher's phone: "Your friends were told". Overlay text: **Rules are the floor. The AI can't go below it.** | "Meher doesn't answer. Eight minutes after the nudge, her friends see *Check on Meher*: when she left, the fog, her last status, but never her location. And there's a line the AI can't cross. Thirty minutes past her ETA with no reply, the group is told, always. The agent can make Lit Home smarter, never less safe. If the model fails, the rules decide on their own." |
| **2:15–2:30** Everyone home | Act 6. Meher taps **I'm home**, then Rohan. Every window lights up: "Everyone's home", the paper lantern, "Sleep well." | "Her phone had died. She's fine. Rohan finishes his chai. Every window is lit, and the whole group can sleep." |
| **2:30–2:45** Architecture | `docs/architecture.png`, full screen, then highlight each part as you name it. | "It's all serverless on AWS. API Gateway and Lambda for the API, and DynamoDB, with conditional writes so a friend's reply always beats the checker. EventBridge runs the checker every minute, the Strands agent makes the call, SNS emails exactly the right friends, and Amplify hosts the app." |
| **2:45–2:50** Close | The landing page with the lit street and "No friend lost in the fog." | "Lit Home. No friend lost in the fog." |

## Editing notes

- Cut the waits between acts (the checker needs ~10–40 s each) with quick fades through fog. Leave the
  lanterns moving in real time for a second or two, so it's clear nothing is staged.
- Keep the "Demo mode · fog simulated · time ×20" chip visible at least once, and say it if asked: the fog
  is simulated for the recording, and the real weather lookup is shown in the README.
- If the run tags a note RULES instead of AGENT, say "the rules decide" for that shot rather than "the agent".
