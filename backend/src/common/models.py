"""Domain models. Field names are snake_case in Python and camelCase in DynamoDB."""

from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer
from pydantic.alias_generators import to_camel

from .join_code import ALPHABET, LENGTH

ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _to_utc_seconds(value: datetime) -> datetime:
    # Naive datetimes are treated as UTC. Sub-second precision is dropped so every
    # stored timestamp has the same width and sorts correctly as a string.
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).replace(microsecond=0)


def to_iso(value: datetime) -> str:
    return _to_utc_seconds(value).strftime(ISO_FORMAT)


UtcDatetime = Annotated[
    datetime,
    AfterValidator(_to_utc_seconds),
    PlainSerializer(to_iso, return_type=str, when_used="json"),
]

Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
# Home location is an approximate area only (~1 km): never a precise point.
ApproxLatitude = Annotated[Latitude, AfterValidator(lambda v: round(v, 2))]
ApproxLongitude = Annotated[Longitude, AfterValidator(lambda v: round(v, 2))]

JOIN_CODE_PATTERN = f"^[{ALPHABET}]{{{LENGTH}}}$"


class TripStatus(StrEnum):
    TRAVELLING = "travelling"
    LATE = "late"
    ALERT = "alert"
    STOPPED = "stopped"
    HOME = "home"


class Reply(StrEnum):
    REACHED = "reached"
    STOPPED_OK = "stopped_ok"


class FogLevel(StrEnum):
    CLEAR = "clear"
    HAZE = "haze"
    MIST = "mist"
    FOG = "fog"
    DENSE = "dense"


class EscalationLevel(IntEnum):
    NONE = 0
    PINGED_MEMBER = 1
    GROUP_ALERTED = 2


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, use_enum_values=False)


class Group(_Model):
    group_id: str
    name: str = Field(min_length=1, max_length=60)
    join_code: str = Field(pattern=JOIN_CODE_PATTERN)
    created_at: UtcDatetime
    party_lat: Latitude | None = None
    party_lng: Longitude | None = None
    party_label: str | None = Field(default=None, max_length=80)
    #: SNS topic for this party's emails, created when the first member gives an email.
    topic_arn: str | None = None


class Member(_Model):
    group_id: str
    member_id: str
    display_name: str = Field(min_length=1, max_length=40)
    house_index: int = Field(ge=0, le=5)
    home_label: str = Field(min_length=1, max_length=60)
    home_lat: ApproxLatitude
    home_lng: ApproxLongitude
    contact_email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    joined_at: UtcDatetime
    #: sha256 of the member's secret token. Never sent to clients.
    token_hash: str | None = None


class DecisionAction(StrEnum):
    WAIT = "wait"
    NUDGE = "nudge"
    ALERT_GROUP = "alert_group"


class DecidedBy(StrEnum):
    AGENT = "agent"
    RULES = "rules"
    HARD_FLOOR = "hard-floor"


class Decision(_Model):
    """What the checker decided about an overdue trip, and why. Shown on the board."""

    action: DecisionAction
    reason: str = Field(max_length=300)
    message: str = Field(default="", max_length=300)
    decided_by: DecidedBy
    at: UtcDatetime
    #: Context at decision time, so the board can say "6 min past ETA in dense fog".
    minutes_overdue: int = 0
    fog_level: FogLevel | None = None


class TripEvent(_Model):
    """Something that happened to a trip: it went late, a nudge, a wait, a group alert, a reply."""

    #: Stable id, so clients can tell new events from ones they've seen.
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    kind: Literal["late", "wait", "nudge", "alert", "stopped", "reached"]
    at: UtcDatetime
    message: str = ""
    #: Facts that go with an alert: who, how long since they left, fog, last known status.
    detail: str = ""
    decided_by: DecidedBy | None = None


#: Keep the event log bounded on long nights.
MAX_TRIP_EVENTS = 30


class Trip(_Model):
    group_id: str
    member_id: str
    status: TripStatus
    left_at: UtcDatetime
    base_eta_minutes: int = Field(ge=1, le=600)
    fog_factor: float = Field(ge=1.0, le=5.0)
    #: Fog when they left, as reported (or simulated in demo mode).
    visibility_m: int | None = Field(default=None, ge=0)
    fog_level: FogLevel | None = None
    expected_arrival_at: UtcDatetime
    escalation_level: EscalationLevel = EscalationLevel.NONE
    last_ping_at: UtcDatetime | None = None
    last_reply_at: UtcDatetime | None = None
    last_reply: Reply | None = None
    last_decision: Decision | None = None
    #: Escalation levels already sent out (1 nudge, 2 group alert): one notification per level.
    notified_levels: list[int] = Field(default_factory=list)
    events: list[TripEvent] = Field(default_factory=list)
    updated_at: UtcDatetime
