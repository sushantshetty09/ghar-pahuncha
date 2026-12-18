"""POST /groups/{groupId}/leave: "I'm leaving". Starts a trip with a fog-adjusted ETA."""

from datetime import UTC, datetime

from pydantic import BaseModel

from common.eta import base_eta_minutes, fog_factor
from common.http import HttpError, api_handler, authenticate, parse_body, path_param, public_trip, response
from common.models import TripStatus


class LeaveRequest(BaseModel):
    memberId: str


@api_handler
def handler(event, repo):
    group_id = path_param(event, "groupId")
    req = parse_body(event, LeaveRequest)
    member = authenticate(event, repo, group_id, req.memberId)
    group = repo.get_group(group_id)
    if group is None:
        raise HttpError(404, "unknown_group", "No such party")

    current = repo.get_trip(group_id, member.member_id)
    if current is not None and current.status is not TripStatus.HOME:
        return response(200, {"trip": public_trip(current)})  # already on the way: idempotent

    now = datetime.now(UTC)
    trip = repo.start_trip(
        group_id,
        member.member_id,
        base_eta_minutes=base_eta_minutes(group.party_lat, group.party_lng, member.home_lat, member.home_lng),
        fog_factor=fog_factor(now),
        now=now,
    )
    return response(201, {"trip": public_trip(trip)})
