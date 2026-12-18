"""Demo driver for screen recordings. Needs the API running, ideally in demo mode:

    DEMO_FOG_OVERRIDE=dense DEMO_TIME_SCALE=20 python local_server.py --memory

    python demo.py seed     # party + 4 friends; prints a sign-in link per friend
    python demo.py run      # drives the night: leave, reach, stop, nudge, alert, everyone home
    python demo.py run --step            # wait for Enter before each act
    python demo.py run --wait-for-holds  # you hold-to-leave in the windows first; I leave the rest

The seed is saved to backend/.demo-party.json (gitignored: it holds member tokens).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

STATE = Path(__file__).resolve().parent / ".demo-party.json"
PARTY = {"name": "New Year's Eve at Koramangala", "partyLabel": "Koramangala", "partyLat": 12.9352, "partyLng": 77.6245}
#: Home areas chosen so the story plays in order at time x20: Asha is close, Kabir and Meher are
#: mid-distance, Rohan lives far out, so his "stopped" ETA lasts past Meher's alert.
FRIENDS = [
    ("Asha", "Indiranagar", 12.9719, 77.6412),
    ("Kabir", "HSR Layout", 12.9116, 77.6474),
    ("Rohan", "Electronic City", 12.8452, 77.6602),
    ("Meher", "Jayanagar", 12.9250, 77.5838),
]
WAIT_S = 6 * 60


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def call(self, method, path, body=None, token=None):
        req = urllib.request.Request(
            self.base + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"content-type": "application/json", **({"authorization": f"Bearer {token}"} if token else {})},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.loads(res.read())
        except urllib.error.URLError as err:
            sys.exit(f"Can't reach the API at {self.base} ({err}). Start it with scripts/dev-api-fast first.")


def say(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def seed(api: Api, app_url: str) -> int:
    board_check = api.call("GET", "/health")
    group = api.call("POST", "/groups", PARTY)["group"]
    gid = group["groupId"]
    friends = {}
    for name, area, lat, lng in FRIENDS:
        joined = api.call("POST", "/groups/join", {"joinCode": group["joinCode"], "displayName": name, "homeLabel": area, "homeLat": lat, "homeLng": lng})
        friends[name] = {"memberId": joined["member"]["memberId"], "token": joined["memberToken"], "area": area}
    STATE.write_text(json.dumps({"groupId": gid, "joinCode": group["joinCode"], "api": api.base, "friends": friends}, indent=2))

    board = api.call("GET", f"/groups/{gid}")
    demo = board.get("demoSettings") or {}
    print(f"\n{PARTY['name']}   code {group['joinCode']}   (health: {board_check.get('status')})")
    if board.get("demo"):
        print(f"Demo mode: fog {demo.get('fogOverride') or 'real'}, time x{demo.get('timeScale', 1):g}")
    else:
        print("Warning: demo mode is off, so this night will take real time. See README > Demo mode.")
    print(f"\nWatch (no one signed in):  {app_url}/g/{gid}")
    print("Open each friend in their own browser profile or private window:")
    for name, f in friends.items():
        print(f"  {name:<6} ({f['area']}): {app_url}/g/{gid}#member={f['memberId']}&token={f['token']}")
    print("\nMember tokens (also saved to backend/.demo-party.json):")
    for name, f in friends.items():
        print(f"  {name:<6} memberId={f['memberId']}  token={f['token']}")
    print("\nNext: python demo.py run")
    return 0


def run(api: Api, step: bool, wait_for_holds: bool) -> int:
    if not STATE.exists():
        sys.exit("No seeded party. Run: python demo.py seed")
    state = json.loads(STATE.read_text())
    gid, friends = state["groupId"], state["friends"]

    def board():
        b = api.call("GET", f"/groups/{gid}")
        return b, {t["memberId"]: t for t in b["trips"]}

    def trip(name):
        return board()[1].get(friends[name]["memberId"])

    def reply(name, kind, minutes=None):
        f = friends[name]
        api.call("POST", f"/groups/{gid}/reply", {"memberId": f["memberId"], "reply": kind, **({"minutes": minutes} if minutes else {})}, f["token"])

    def act(title):
        if step:
            input(f"\n>>> {title}  (Enter to go) ")
        else:
            print(f"\n>>> {title}", flush=True)

    def wait_until(what, check, timeout=WAIT_S):
        started = time.monotonic()
        while time.monotonic() - started < timeout:
            result = check()
            if result:
                return result
            time.sleep(1)
        sys.exit(f"Timed out waiting for {what}. Is the fast runner's checker running (demo mode recommended)?")

    def pause(seconds, why):
        say(f"(pause {seconds}s: {why})")
        time.sleep(seconds)

    b, trips = board()
    demo = b.get("demoSettings") or {}
    say(f"{b['group']['name']} | fog {b['fog']['fogLevel']} ({b['fog']['source']}) | time x{demo.get('timeScale', 1):g}")
    if any(t["status"] == "home" for t in trips.values()):
        sys.exit("This party has already played out. Seed a fresh one: python demo.py seed")

    act("Act 1: everyone leaves the party")
    if wait_for_holds:
        input("Hold to leave in the friends' windows now. Press Enter and I'll leave for anyone who hasn't. ")
    for name, f in friends.items():
        if trip(name) is None:
            t = api.call("POST", f"/groups/{gid}/leave", {"memberId": f["memberId"]}, f["token"])["trip"]
            say(f"{name} leaves: {t['baseEtaMinutes']} min ride x{t['fogFactor']} fog")
            time.sleep(2)
    pause(8, "lanterns set off into the fog")

    act("Act 2: Asha gets home early")
    reply("Asha", "reached")
    say("Asha: I'm home")
    pause(6, "Asha's window lights up")

    act("Act 3: Rohan stops for chai")
    reply("Rohan", "stopped_ok", 30)
    say("Rohan: Stopped, all good (30 min)")
    pause(4, "the cup appears by Rohan's lantern")

    act("Act 4: Kabir is late and gets a gentle nudge")
    wait_until("Kabir's nudge", lambda: (trip("Kabir") or {}).get("escalationLevel", 0) >= 1)
    d = trip("Kabir").get("lastDecision") or {}
    say(f"Kabir nudged by {d.get('decidedBy')}: {d.get('reason')}")
    pause(10, "show the nudge on Kabir's phone")
    reply("Kabir", "reached")
    say("Kabir: I'm home")

    act("Act 5: Meher never replies, so the group is alerted")
    wait_until("Meher's nudge", lambda: (trip("Meher") or {}).get("escalationLevel", 0) >= 1)
    say("Meher nudged. She doesn't answer...")
    wait_until("the group alert about Meher", lambda: (trip("Meher") or {}).get("status") == "alert")
    d = trip("Meher").get("lastDecision") or {}
    say(f"Group alerted by {d.get('decidedBy')}: {d.get('reason')}")
    pause(14, "everyone sees 'Check on Meher'")

    act("Act 6: Meher reaches, then Rohan: everyone's home")
    reply("Meher", "reached")
    say("Meher: I'm home (phone had died, she's fine)")
    pause(5, "Meher's window lights up")
    reply("Rohan", "reached")
    say("Rohan: I'm home")
    wait_until("everyone home", lambda: all(t["status"] == "home" for t in board()[1].values()), 30)
    say("Everyone's home.")

    print("\nTimeline")
    _, trips = board()
    for name, f in friends.items():
        t = trips[f["memberId"]]
        kinds = " -> ".join(e["kind"] + (f" [{e['decidedBy']}]" if e.get("decidedBy") else "") for e in t.get("events", []))
        print(f"  {name:<6} {kinds}")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["seed", "run"])
    # 127.0.0.1, not "localhost": on Windows that tries IPv6 first and adds ~2 s to every request.
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--app-url", default="http://localhost:5173", help="frontend URL for the sign-in links")
    parser.add_argument("--step", action="store_true", help="wait for Enter before each act")
    parser.add_argument("--wait-for-holds", action="store_true", help="let me hold-to-leave by hand first")
    args = parser.parse_args()
    api = Api(args.base_url)
    if args.command == "seed":
        return seed(api, args.app_url.rstrip("/"))
    return run(api, args.step, args.wait_for_holds)


if __name__ == "__main__":
    sys.exit(main())
