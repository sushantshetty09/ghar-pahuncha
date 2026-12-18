"""GET /groups/{groupId}: everything the night board needs."""

from datetime import UTC, datetime

from common.clock import demo_active, demo_settings
from common.eta import base_eta_minutes
from common.fog import get_fog
from common.http import HttpError, api_handler, path_param, public_group, public_member, public_trip, response
from common.models import to_iso


@api_handler
def handler(event, repo):
    group_id = path_param(event, "groupId")
    group = repo.get_group(group_id)
    if group is None:
        raise HttpError(404, "unknown_group", "No such party")
    now = datetime.now(UTC)
    body = {
        "group": public_group(group),
        # Each member's clear-weather ride, so they see what the fog adds before they leave.
        # Derived from their home area, which the board already shows.
        "members": [
            {**public_member(m), "baseEtaMinutes": base_eta_minutes(group.party_lat, group.party_lng, m.home_lat, m.home_lng)}
            for m in repo.list_members(group_id)
        ],
        "trips": [public_trip(t) for t in repo.list_trips_for_group(group_id)],
        "fog": get_fog(group.party_lat, group.party_lng, now).to_json(),
        "serverTime": to_iso(now),
        "demo": demo_active(),
    }
    if body["demo"]:
        body["demoSettings"] = demo_settings()
    return response(200, body)
