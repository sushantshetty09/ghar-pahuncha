"""Rules engine: the safety floor. Pure functions, no AWS."""

from datetime import UTC, datetime, timedelta

import pytest

from common import escalation as esc
from common.models import Decision, DecisionAction, EscalationLevel, FogLevel, Reply, Trip, TripStatus

LEFT = datetime(2026, 12, 18, 17, 0, tzinfo=UTC)  # 22:30 IST


def make_trip(base=20, fog=1.0, status=TripStatus.TRAVELLING, level=EscalationLevel.NONE, **extra) -> Trip:
    return Trip(
        group_id="g",
        member_id="m",
        status=status,
        left_at=LEFT,
        base_eta_minutes=base,
        fog_factor=fog,
        fog_level=FogLevel.CLEAR if fog == 1.0 else FogLevel.DENSE,
        expected_arrival_at=LEFT + timedelta(minutes=base * fog),
        escalation_level=level,
        updated_at=LEFT,
        **extra,
    )


def eta(trip):
    return trip.expected_arrival_at


S = timedelta(seconds=1)
M = timedelta(minutes=1)


# ---- grace -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("base", "fog", "grace_min"),
    [(20, 1.0, 5), (25, 1.0, 5), (10, 1.0, 5), (30, 1.0, 6), (40, 1.85, 14.8)],
)
def test_grace_is_5_min_or_20_percent_of_the_fog_adjusted_ride(base, fog, grace_min):
    assert esc.grace(make_trip(base, fog)) == timedelta(minutes=grace_min)


def test_nothing_before_or_exactly_at_the_eta():
    trip = make_trip()
    assert esc.evaluate(trip, eta(trip) - M).nothing
    assert esc.evaluate(trip, eta(trip)).nothing


def test_just_past_eta_is_only_late():
    trip = make_trip()
    ev = esc.evaluate(trip, eta(trip) + S)
    assert ev.mark_late and ev.candidate is None


@pytest.mark.parametrize("status", [TripStatus.TRAVELLING, TripStatus.STOPPED])
def test_travelling_and_stopped_both_go_late(status):
    trip = make_trip(status=status)
    assert esc.evaluate(trip, eta(trip) + M).mark_late


def test_nudge_only_after_grace_boundary():
    trip = make_trip(status=TripStatus.LATE)  # grace 5 min
    assert esc.evaluate(trip, eta(trip) + 5 * M).candidate is None  # exactly at grace: still waiting
    cand = esc.evaluate(trip, eta(trip) + 5 * M + S).candidate
    assert cand.action == "nudge" and not cand.hard_floor and cand.minutes_overdue == 5


def test_grace_is_longer_for_a_long_foggy_ride():
    trip = make_trip(base=40, fog=1.85, status=TripStatus.LATE)  # grace 14.8 min
    assert esc.evaluate(trip, eta(trip) + 14 * M).candidate is None
    assert esc.evaluate(trip, eta(trip) + 15 * M).candidate.action == "nudge"


def test_late_and_nudge_in_one_tick_if_checks_were_missed():
    trip = make_trip(status=TripStatus.TRAVELLING)
    ev = esc.evaluate(trip, eta(trip) + 10 * M)
    assert ev.mark_late and ev.candidate.action == "nudge"


def test_anti_spam_no_second_nudge_within_8_minutes():
    # e.g. a nudge recorded while still at level 0
    trip = make_trip(status=TripStatus.LATE, last_ping_at=LEFT + 26 * M)
    assert esc.evaluate(trip, LEFT + 33 * M).candidate is None  # 7 min after the ping
    assert esc.evaluate(trip, LEFT + 34 * M + S).candidate.action == "nudge"  # 8 min + 1 s
    assert esc.enforce(
        esc.Candidate("alert_group", False, 9, "x"), DecisionAction.NUDGE, trip, LEFT + 30 * M
    ) == (DecisionAction.WAIT, "a nudge went out under 8 min ago")


def test_alert_group_8_minutes_after_an_unanswered_nudge():
    ping = LEFT + 26 * M  # 6 min past a 20 min ETA
    trip = make_trip(status=TripStatus.LATE, level=EscalationLevel.PINGED_MEMBER, last_ping_at=ping)
    assert esc.evaluate(trip, ping + 8 * M).candidate is None
    cand = esc.evaluate(trip, ping + 8 * M + S).candidate
    assert cand.action == "alert_group" and not cand.hard_floor


def test_no_alert_if_they_replied_after_the_nudge():
    ping = LEFT + 26 * M
    trip = make_trip(
        status=TripStatus.LATE,
        level=EscalationLevel.PINGED_MEMBER,
        last_ping_at=ping,
        last_reply=Reply.STOPPED_OK,
        last_reply_at=ping + 2 * M,
    )
    assert esc.evaluate(trip, ping + 12 * M).candidate is None


def test_hard_floor_at_30_minutes_with_no_reply():
    trip = make_trip(status=TripStatus.LATE)
    assert not esc.evaluate(trip, eta(trip) + 30 * M).candidate.hard_floor  # exactly 30: not yet
    cand = esc.evaluate(trip, eta(trip) + 30 * M + S).candidate
    assert cand.action == "alert_group" and cand.hard_floor and cand.minutes_overdue == 30


def test_hard_floor_ignores_a_pending_agent_wait():
    waited = Decision(
        action=DecisionAction.WAIT, reason="dense fog", decided_by="agent", at=LEFT + 49 * M, minutes_overdue=29
    )
    trip = make_trip(status=TripStatus.LATE, level=EscalationLevel.PINGED_MEMBER, last_ping_at=LEFT + 26 * M, last_decision=waited)
    assert esc.evaluate(trip, LEFT + 50 * M).candidate is None  # wait respected below the floor
    assert esc.evaluate(trip, LEFT + 51 * M).candidate.hard_floor  # 31 min past: floor wins


def test_a_wait_is_reconsidered_after_3_minutes():
    waited = Decision(action=DecisionAction.WAIT, reason="fog", decided_by="agent", at=LEFT + 26 * M)
    trip = make_trip(status=TripStatus.LATE, last_decision=waited)
    assert esc.evaluate(trip, LEFT + 28 * M).candidate is None
    assert esc.evaluate(trip, LEFT + 29 * M + S).candidate.action == "nudge"


def test_stopped_ok_resets_the_clock_for_the_floor():
    # Replied "stopped" 25 min past the old ETA: ETA pushed to old + 25 + 15.
    old_eta = LEFT + 20 * M
    trip = make_trip(status=TripStatus.STOPPED, last_reply=Reply.STOPPED_OK, last_reply_at=old_eta + 25 * M)
    trip = trip.model_copy(update={"expected_arrival_at": old_eta + 40 * M})
    assert esc.evaluate(trip, old_eta + 39 * M).nothing
    ev = esc.evaluate(trip, old_eta + 40 * M + 31 * M)  # 31 min past the *new* ETA, silent since
    assert ev.candidate.hard_floor


@pytest.mark.parametrize(
    ("status", "level"),
    [(TripStatus.HOME, EscalationLevel.NONE), (TripStatus.ALERT, EscalationLevel.GROUP_ALERTED), (TripStatus.LATE, EscalationLevel.GROUP_ALERTED)],
)
def test_nothing_more_once_home_or_alerted(status, level):
    trip = make_trip(status=status, level=level)
    assert esc.evaluate(trip, eta(trip) + 120 * M).nothing


# ---- enforce: the agent can soften, never go below the floor ------------------


@pytest.mark.parametrize("proposed", list(DecisionAction))
def test_hard_floor_cannot_be_downgraded(proposed):
    floor = esc.Candidate("alert_group", True, 31, "safety")
    action, note = esc.enforce(floor, proposed, make_trip(status=TripStatus.LATE), LEFT + 60 * M)
    assert action is DecisionAction.ALERT_GROUP
    assert (note is None) == (proposed is DecisionAction.ALERT_GROUP)


def test_agent_can_soften_a_nudge_to_wait_but_not_jump_to_alert():
    nudge = esc.Candidate("nudge", False, 8, "past grace")
    trip = make_trip(status=TripStatus.LATE)
    assert esc.enforce(nudge, DecisionAction.WAIT, trip, LEFT + 28 * M) == (DecisionAction.WAIT, None)
    assert esc.enforce(nudge, DecisionAction.NUDGE, trip, LEFT + 28 * M) == (DecisionAction.NUDGE, None)
    assert esc.enforce(nudge, DecisionAction.ALERT_GROUP, trip, LEFT + 28 * M)[0] is DecisionAction.NUDGE


def test_decided_by_labels():
    assert esc.decided_by_for(esc.Candidate("alert_group", True, 31, ""), used_agent=True) == "hard-floor"
    assert esc.decided_by_for(esc.Candidate("nudge", False, 6, ""), used_agent=True) == "agent"
    assert esc.decided_by_for(esc.Candidate("nudge", False, 6, ""), used_agent=False) == "rules"


# ---- demo clock ------------------------------------------------------------


def test_the_whole_ladder_runs_on_the_demo_clock(monkeypatch):
    monkeypatch.setenv("DEMO_TIME_SCALE", "20")
    trip = make_trip(status=TripStatus.LATE)  # 20 story-min ride; created before scaling, ETA as given
    assert esc.grace(trip) == timedelta(seconds=15)  # 5 min / 20
    cand = esc.evaluate(trip, eta(trip) + timedelta(seconds=16)).candidate
    assert cand.action == "nudge" and cand.minutes_overdue == 5  # reported in real-world minutes
    assert esc.evaluate(trip, eta(trip) + timedelta(seconds=91)).candidate.hard_floor  # 30 min / 20 = 90 s


def test_template_wording():
    reason, message = esc.template_decision(esc.Candidate("nudge", False, 6, ""), "Kabir", "dense")
    assert "6 min past their ETA in dense fog" in reason and message.startswith("Hey Kabir")
    reason, message = esc.template_decision(esc.Candidate("alert_group", True, 31, ""), "Kabir", None)
    assert "31 min" in reason and "call" in message
