"""What the agent is allowed to see about a trip and its party.

No coordinates, tokens or emails: names, home *areas*, statuses and timings only.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from common.clock import story_minutes
from common.escalation import grace, minutes_overdue
from common.eta import haversine_km
from common.models import TripStatus

IST = timezone(timedelta(hours=5, minutes=30))
#: Homes within this distance count as "a similar route".
SIMILAR_ROUTE_KM = 3.0


def _ago(now: datetime, then: datetime | None) -> int | None:
    return None if then is None else max(0, round(story_minutes(now - then)))


def trip_context(repo, group_id: str, member_id: str, now: datetime) -> dict[str, Any]:
    trip = repo.get_trip(group_id, member_id)
    member = repo.get_member(group_id, member_id)
    if trip is None or member is None:
        return {"error": "no such trip in this party"}
    return {
        "name": member.display_name,
        "homeArea": member.home_label,
        "status": trip.status.value,
        "leftMinutesAgo": _ago(now, trip.left_at),
        "expectedArrivalIST": trip.expected_arrival_at.astimezone(IST).strftime("%H:%M"),
        "minutesOverdue": minutes_overdue(trip, now),
        "graceMinutes": round(story_minutes(grace(trip))),
        "clearWeatherRideMinutes": trip.base_eta_minutes,
        "fogFactor": trip.fog_factor,
        "fogLevel": trip.fog_level.value if trip.fog_level else "unknown",
        "visibilityM": trip.visibility_m,
        "escalationLevel": int(trip.escalation_level),
        "lastReply": trip.last_reply.value if trip.last_reply else None,
        "lastReplyMinutesAgo": _ago(now, trip.last_reply_at),
        "pings": [
            {"minutesAgo": _ago(now, e.at), "message": e.message} for e in trip.events if e.kind == "nudge"
        ],
        "previousDecisions": [
            {"kind": e.kind, "minutesAgo": _ago(now, e.at), "by": e.decided_by.value if e.decided_by else None}
            for e in trip.events[-6:]
        ],
    }


def group_context(repo, group_id: str, member_id: str | None, now: datetime) -> dict[str, Any]:
    members = repo.list_members(group_id)
    trips = {t.member_id: t for t in repo.list_trips_for_group(group_id)}
    me = next((m for m in members if m.member_id == member_id), None)

    def similar(m) -> bool:
        if me is None or m.member_id == me.member_id:
            return False
        same_area = m.home_label.strip().lower() == me.home_label.strip().lower()
        return same_area or haversine_km(me.home_lat, me.home_lng, m.home_lat, m.home_lng) <= SIMILAR_ROUTE_KM

    others = []
    for m in members:
        if m.member_id == member_id:
            continue
        t = trips.get(m.member_id)
        others.append(
            {
                "name": m.display_name,
                "homeArea": m.home_label,
                "status": t.status.value if t else "at_party",
                "similarRoute": similar(m),
                "minutesOverdue": minutes_overdue(t, now) if t and t.status is not TripStatus.HOME else 0,
                "reachedMinutesAgo": _ago(now, t.last_reply_at) if t and t.status is TripStatus.HOME else None,
            }
        )
    statuses = [o["status"] for o in others]
    return {
        "partySize": len(members),
        "home": statuses.count("home"),
        "onTheWay": sum(s in ("travelling", "late", "stopped", "alert") for s in statuses),
        "stillAtParty": statuses.count("at_party"),
        "others": others,
    }
