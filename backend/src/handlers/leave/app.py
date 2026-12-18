"""POST /groups/{groupId}/leave: "I'm leaving". Starts a trip with a fog-adjusted ETA."""

from datetime import UTC, datetime

from pydantic import BaseModel

from common.eta import base_eta_minutes
from common.fog import get_fog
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
    # Fog where the ride starts. Never fails: no weather means a neutral 1.0.
    fog = get_fog(group.party_lat, group.party_lng, now)
    trip = repo.start_trip(
        group_id,
        member.member_id,
        base_eta_minutes=base_eta_minutes(group.party_lat, group.party_lng, member.home_lat, member.home_lng),
        fog_factor=fog.fog_factor,
        visibility_m=fog.visibility_m,
        fog_level=fog.fog_level,
        now=now,
    )
    return response(201, {"trip": public_trip(trip), "fog": fog.to_json()})
