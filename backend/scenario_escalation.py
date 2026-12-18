"""Escalation scenario against a running API (best with demo mode, so it takes minutes, not hours).

    DEMO_FOG_OVERRIDE=dense DEMO_TIME_SCALE=20 python local_server.py --memory
    python scenario_escalation.py

Three friends leave a party in Koramangala:
  Asha   taps "I'm home" before her ETA          -> no escalation at all
  Kabir  is nudged, replies "Stopped, all good",  -> ladder resets, then he gets home
         then gets home
  Meher  never replies                           -> nudge, then the group is alerted

Prints each friend's decision timeline from the trip's event log.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime

PARTY = {"name": "Winter night at Rahul's", "partyLabel": "Koramangala", "partyLat": 12.9352, "partyLng": 77.6245}
FRIENDS = {
    "Asha": ("Indiranagar", 12.9719, 77.6412),
    "Kabir": ("HSR Layout", 12.9116, 77.6474),
    "Meher": ("Jayanagar", 12.9250, 77.5838),
}
TIMEOUT_S = 15 * 60


def call(base, method, path, body=None, token=None):
    req = urllib.request.Request(
        base + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"content-type": "application/json", **({"authorization": f"Bearer {token}"} if token else {})},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read())


def say(text):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {text}", flush=True)


def main() -> int:
    # Windows consoles aren't UTF-8 by default; messages can contain emoji.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    # 127.0.0.1, not "localhost": on Windows that tries IPv6 first and adds ~2 s to every request.
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    base = parser.parse_args().base_url.rstrip("/")

    group = call(base, "POST", "/groups", PARTY)["group"]
    gid = group["groupId"]
    people = {}
    for name, (area, lat, lng) in FRIENDS.items():
        joined = call(base, "POST", "/groups/join", {"joinCode": group["joinCode"], "displayName": name, "homeLabel": area, "homeLat": lat, "homeLng": lng})
        people[name] = {"memberId": joined["member"]["memberId"], "token": joined["memberToken"]}

    board = call(base, "GET", f"/groups/{gid}")
    demo = board.get("demoSettings") or {}
    scale = demo.get("timeScale", 1)
    say(f"party {gid} | fog {board['fog']['fogLevel']} ({board['fog']['source']}) | time x{scale:g}")

    for name, p in people.items():
        trip = call(base, "POST", f"/groups/{gid}/leave", {"memberId": p["memberId"]}, p["token"])["trip"]
        ride = trip["baseEtaMinutes"] * trip["fogFactor"]
        say(f"{name} leaves: {trip['baseEtaMinutes']} min ride x{trip['fogFactor']} fog = {ride:.0f} min ({ride * 60 / scale:.0f}s real)")

    def reply(name, kind, minutes=None):
        p = people[name]
        body = {"memberId": p["memberId"], "reply": kind, **({"minutes": minutes} if minutes else {})}
        return call(base, "POST", f"/groups/{gid}/reply", body, p["token"])["trip"]

    started = time.monotonic()
    asha_home = kabir_stopped = kabir_home = False
    kabir_stopped_at = 0.0
    while time.monotonic() - started < TIMEOUT_S:
        time.sleep(1)
        trips = {t["memberId"]: t for t in call(base, "GET", f"/groups/{gid}")["trips"]}
        by_name = {n: trips[p["memberId"]] for n, p in people.items()}
        elapsed = time.monotonic() - started

        if not asha_home and elapsed > 20:
            reply("Asha", "reached")
            asha_home = True
            say("Asha taps I'm home")
        kabir = by_name["Kabir"]
        if not kabir_stopped and kabir.get("escalationLevel", 0) >= 1:
            reply("Kabir", "stopped_ok", 15)
            kabir_stopped, kabir_stopped_at = True, elapsed
            say("Kabir taps Stopped, all good (15 min)")
        if kabir_stopped and not kabir_home and elapsed - kabir_stopped_at > 20:
            reply("Kabir", "reached")
            kabir_home = True
            say("Kabir taps I'm home")
        if kabir_home and asha_home and by_name["Meher"]["status"] == "alert":
            break
    else:
        say("timed out before the scenario finished")

    print("\nDecision timeline")
    trips = {t["memberId"]: t for t in call(base, "GET", f"/groups/{gid}")["trips"]}
    for name, p in people.items():
        trip = trips[p["memberId"]]
        left = datetime.fromisoformat(trip["leftAt"])
        print(f"\n{name}  (final: {trip['status']}, escalation level {trip['escalationLevel']})")
        rows = [(e["at"], e["kind"], e.get("decidedBy"), e.get("message", "")) for e in trip.get("events", [])]
        if not rows:
            print("  (nothing recorded)")
        for at, kind, by, message in sorted(rows):
            story = (datetime.fromisoformat(at) - left).total_seconds() * scale / 60
            tag = f" [{by}]" if by else ""
            print(f"  +{story:5.1f} min  {kind}{tag}" + (f": {message}" if message else ""))
        d = trip.get("lastDecision")
        if d:
            print(f"  last decision: {d['action']} by {d['decidedBy']}: {d['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
