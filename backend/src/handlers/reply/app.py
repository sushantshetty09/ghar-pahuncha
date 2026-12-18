"""POST /groups/{groupId}/reply: "I'm home" or "Stopped, all good (n minutes)"."""

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from common.clock import trip_duration
from common.http import HttpError, api_handler, authenticate, parse_body, path_param, public_trip, response
from common.models import MAX_TRIP_EVENTS, EscalationLevel, Reply, TripEvent, TripStatus


class ReplyRequest(BaseModel):
    memberId: str
    reply: Reply
    #: For stopped_ok: how much longer they'll be.
    minutes: int | None = Field(default=None, ge=5, le=120)


@api_handler
def handler(event, repo):
    group_id = path_param(event, "groupId")
    req = parse_body(event, ReplyRequest)
    member = authenticate(event, repo, group_id, req.memberId)
    trip = repo.get_trip(group_id, member.member_id)
    if trip is None:
        raise HttpError(409, "no_trip", "You haven't left yet")

    now = datetime.now(UTC)
    if req.reply is Reply.REACHED:
        updated = repo.update_trip(
            group_id,
            member.member_id,
            status=TripStatus.HOME,
            last_reply=Reply.REACHED,
            last_reply_at=now,
            events=[*trip.events, TripEvent(kind="reached", at=now)][-MAX_TRIP_EVENTS:],
            now=now,
        )
    else:
        if trip.status is TripStatus.HOME:
            raise HttpError(409, "already_home", "You're already home")
        minutes = req.minutes or 15
        updated = repo.update_trip(
            group_id,
            member.member_id,
            status=TripStatus.STOPPED,
            last_reply=Reply.STOPPED_OK,
            last_reply_at=now,
            events=[*trip.events, TripEvent(kind="stopped", at=now, message=f"{minutes} min")][-MAX_TRIP_EVENTS:],
            # a stop pushes the ETA back; a calm reply also resets any escalation
            expected_arrival_at=max(trip.expected_arrival_at, now) + trip_duration(minutes),
            escalation_level=EscalationLevel.NONE,
            last_ping_at=None,
            now=now,
        )
    return response(200, {"trip": public_trip(updated)})
