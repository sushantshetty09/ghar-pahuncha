"""GET /debug/hood?groupId=...: what the backend is doing, for the demo's "under the hood" panel.

Demo mode only (DEMO_FOG_OVERRIDE or DEMO_TIME_SCALE set): otherwise it answers 404, as if it
didn't exist. Shows nothing secret: no tokens, emails, coordinates or API keys.
"""

from datetime import UTC, datetime

from boto3.dynamodb.conditions import Key

from common import hood
from common.clock import demo_active, demo_settings
from common.db import _from_dynamo
from common.fog import get_fog
from common.http import HttpError, api_handler, response
from common.models import to_iso

DECISION_KINDS = {"wait", "nudge", "alert"}
MAX_DECISIONS = 6


@api_handler
def handler(event, repo):
    if not demo_active():
        raise HttpError(404, "not_found", "Not found")
    group_id = (event.get("queryStringParameters") or {}).get("groupId", "")
    group = repo.get_group(group_id) if group_id else None
    if group is None:
        raise HttpError(404, "unknown_group", "No such party")
    now = datetime.now(UTC)

    members = repo.list_members(group_id)
    names = {m.member_id: m.display_name for m in members}
    trips = repo.list_trips_for_group(group_id)
    extra = hood.details(repo, group_id)
    decisions = sorted(
        (
            {
                "eventId": e.id,
                "at": to_iso(e.at),
                "name": names.get(t.member_id, "?"),
                "kind": e.kind,
                "message": e.message,
                "decidedBy": e.decided_by.value if e.decided_by else None,
                "path": extra.get(e.id, {}).get("path"),
                "notified": extra.get(e.id, {}).get("notified"),
            }
            for t in trips
            for e in t.events
            if e.kind in DECISION_KINDS
        ),
        key=lambda d: d["at"],
        reverse=True,
    )[:MAX_DECISIONS]

    member_items = hood.count_items(repo.members, KeyConditionExpression=Key("groupId").eq(group_id))
    tables = [
        {
            "table": repo.groups.name,
            "reads": "GetItem by groupId · Query on the ByJoinCode index when someone joins",
            "partyItems": 1,
            "totalItems": hood.count_items(repo.groups),
        },
        {
            "table": repo.members.name,
            "reads": "Query by groupId (members + their house claims)",
            "partyItems": member_items,
            "totalItems": hood.count_items(repo.members),
        },
        {
            "table": repo.trips.name,
            "reads": "Query by groupId for the board · the checker queries the ActiveByStatus index",
            "partyItems": len(trips),
            "totalItems": hood.count_items(repo.trips),
        },
    ]

    checker = hood.last_run(repo)
    body = {
        "serverTime": to_iso(now),
        "runtime": hood.runtime(),
        "store": hood.dynamodb_store(),
        "checker": _from_dynamo(checker) if checker else None,
        "decisions": decisions,
        "tables": tables,
        "fog": get_fog(group.party_lat, group.party_lng, now).to_json(),
        "demoSettings": demo_settings(),
    }
    return response(200, body)
