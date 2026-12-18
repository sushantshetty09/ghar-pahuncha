"""The escalation rules: the safety floor under every decision.

Pure functions of (trip, now). They decide *whether* something should happen to an overdue
trip; the agent may only soften that (wait a bit, or nudge before alerting), and never below
the hard floor. All durations are real-world minutes passed through the demo-aware clock, so
DEMO_TIME_SCALE speeds the whole ladder up together.

The ladder, per member:
    ETA passes                         -> marked late (no message)
    late beyond grace, nothing sent    -> candidate: nudge the member      (level 1)
    nudged, no reply for 8 min         -> candidate: alert the group       (level 2)
    30 min past ETA, no reply          -> alert the group, always          (hard floor)
A "stopped_ok" reply resets the ladder (handled by /reply, which also pushes the ETA).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from .clock import story_minutes, trip_duration
from .models import Decision, DecisionAction, EscalationLevel, Trip, TripStatus

GRACE_MIN_MINUTES = 5
GRACE_SHARE = 0.20
PING_WINDOW_MINUTES = 8
HARD_FLOOR_MINUTES = 30
#: After the agent says "wait", don't ask it again about this trip for this long.
RECONSIDER_MINUTES = 3

CandidateAction = Literal["nudge", "alert_group"]


@dataclass(frozen=True)
class Candidate:
    action: CandidateAction
    hard_floor: bool
    minutes_overdue: int
    #: Plain words for logs and the fallback reason.
    why: str


@dataclass(frozen=True)
class Evaluation:
    """What the rules want for one trip right now."""

    mark_late: bool = False
    candidate: Candidate | None = None

    @property
    def nothing(self) -> bool:
        return not self.mark_late and self.candidate is None


def grace(trip: Trip) -> timedelta:
    """max(5 min, 20% of the fog-adjusted ride)."""
    ride_minutes = trip.base_eta_minutes * trip.fog_factor
    return trip_duration(max(GRACE_MIN_MINUTES, GRACE_SHARE * ride_minutes))


def minutes_overdue(trip: Trip, now: datetime) -> int:
    return max(0, int(story_minutes(now - trip.expected_arrival_at)))


def replied_since(trip: Trip, moment: datetime | None) -> bool:
    return trip.last_reply_at is not None and (moment is None or trip.last_reply_at > moment)


def pinged_within(trip: Trip, now: datetime, minutes: float = PING_WINDOW_MINUTES) -> bool:
    """Anti-spam: at most one nudge per member per 8 minutes (inclusive, like every boundary here)."""
    return trip.last_ping_at is not None and now - trip.last_ping_at <= trip_duration(minutes)


def is_hard_floor(trip: Trip, now: datetime) -> bool:
    """30 min past the ETA with no word from them since that ETA was set.

    Every reply that counts either ends the trip ("reached") or pushes the ETA back
    ("stopped_ok"), so silence is measured from the ETA that currently stands.
    """
    return now - trip.expected_arrival_at > trip_duration(HARD_FLOOR_MINUTES) and not replied_since(
        trip, trip.expected_arrival_at
    )


def waiting_on_agent(trip: Trip, now: datetime) -> bool:
    d = trip.last_decision
    return (
        d is not None
        and d.action is DecisionAction.WAIT
        and now - d.at < trip_duration(RECONSIDER_MINUTES)
    )


def evaluate(trip: Trip, now: datetime) -> Evaluation:
    if trip.status in (TripStatus.HOME, TripStatus.ALERT) or trip.escalation_level >= EscalationLevel.GROUP_ALERTED:
        return Evaluation()
    if now <= trip.expected_arrival_at:
        return Evaluation()

    mark_late = trip.status in (TripStatus.TRAVELLING, TripStatus.STOPPED)
    overdue = minutes_overdue(trip, now)

    if is_hard_floor(trip, now):
        return Evaluation(
            mark_late,
            Candidate("alert_group", True, overdue, f"{overdue} min past ETA with no reply: safety rule"),
        )
    if waiting_on_agent(trip, now):
        return Evaluation(mark_late)

    level = trip.escalation_level
    if level == EscalationLevel.NONE:
        if now - trip.expected_arrival_at > grace(trip) and not pinged_within(trip, now):
            return Evaluation(mark_late, Candidate("nudge", False, overdue, f"{overdue} min past ETA, beyond grace"))
    elif level == EscalationLevel.PINGED_MEMBER:
        if trip.last_ping_at is None or (
            not pinged_within(trip, now) and not replied_since(trip, trip.last_ping_at)
        ):
            return Evaluation(
                mark_late,
                Candidate("alert_group", False, overdue, f"no reply {PING_WINDOW_MINUTES}+ min after the nudge"),
            )
    return Evaluation(mark_late)


def enforce(candidate: Candidate, proposed: DecisionAction, trip: Trip, now: datetime) -> tuple[DecisionAction, str | None]:
    """Clamp what the agent proposed to what the rules allow. Returns (action, override note).

    - hard floor: always alert the group.
    - nudge candidate: wait or nudge. An alert without a nudge first is the false alarm we avoid.
    - alert candidate: wait, alert, or one more nudge if the anti-spam window allows it.
    """
    if candidate.hard_floor:
        if proposed is not DecisionAction.ALERT_GROUP:
            return DecisionAction.ALERT_GROUP, f"agent suggested {proposed.value}; the safety rule alerts anyway"
        return DecisionAction.ALERT_GROUP, None
    if candidate.action == "nudge" and proposed is DecisionAction.ALERT_GROUP:
        return DecisionAction.NUDGE, "agent suggested alerting; rules nudge the member first"
    if proposed is DecisionAction.NUDGE and pinged_within(trip, now):
        return DecisionAction.WAIT, "a nudge went out under 8 min ago"
    return proposed, None


def decided_by_for(candidate: Candidate, used_agent: bool) -> str:
    if candidate.hard_floor:
        return "hard-floor"
    return "agent" if used_agent else "rules"


# ---- fallback wording when the agent isn't available --------------------------------------

FOG_WORDS = {"clear": "", "haze": " in haze", "mist": " in mist", "fog": " in fog", "dense": " in dense fog"}


def template_decision(candidate: Candidate, name: str, fog_level: str | None) -> tuple[str, str]:
    """(reason, message) for when the rules decide alone."""
    fog = FOG_WORDS.get(fog_level or "", "")
    if candidate.hard_floor:
        return (
            f"{name} is {candidate.minutes_overdue} min past their ETA{fog} with no reply, so the group is told.",
            f"{name} hasn't checked in and is {candidate.minutes_overdue} min past their ETA. Can someone give them a call?",
        )
    if candidate.action == "nudge":
        return (
            f"{name} is {candidate.minutes_overdue} min past their ETA{fog}, beyond the grace period, so they get a gentle nudge.",
            f"Hey {name}, fog's thick tonight. Sab theek? Tap I'm home or Stopped when you can 🏮",
        )
    return (
        f"{name} didn't answer the nudge for {PING_WINDOW_MINUTES}+ min, so the group is told.",
        f"{name} hasn't replied to a check-in and is {candidate.minutes_overdue} min past their ETA. Maybe give them a call?",
    )


def make_decision(
    action: DecisionAction, reason: str, message: str, decided_by: str, now: datetime, candidate: Candidate, fog_level
) -> Decision:
    return Decision(
        action=action,
        reason=reason[:300],
        message=(message if action is not DecisionAction.WAIT else "")[:300],
        decided_by=decided_by,
        at=now,
        minutes_overdue=candidate.minutes_overdue,
        fog_level=fog_level,
    )
