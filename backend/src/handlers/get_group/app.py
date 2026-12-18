"""GET /groups/{groupId}: everything the night board needs."""

from datetime import UTC, datetime

from common.http import HttpError, api_handler, path_param, public_group, public_member, public_trip, response
from common.models import to_iso


@api_handler
def handler(event, repo):
    group_id = path_param(event, "groupId")
    group = repo.get_group(group_id)
    if group is None:
        raise HttpError(404, "unknown_group", "No such party")
    return response(
        200,
        {
            "group": public_group(group),
            "members": [public_member(m) for m in repo.list_members(group_id)],
            "trips": [public_trip(t) for t in repo.list_trips_for_group(group_id)],
            "serverTime": to_iso(datetime.now(UTC)),
        },
    )
