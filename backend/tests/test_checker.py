"""Scheduled checker end to end on moto tables: rules -> agent -> safety floor -> trip."""

from datetime import UTC, datetime, timedelta

import pytest

from agent.escalation_agent import AgentDecision, AgentFailed
from common.models import DecisionAction, EscalationLevel, FogLevel, Reply, TripStatus
from handlers import checker

LEFT = datetime(2026, 12, 18, 17, 0, tzinfo=UTC)
M = timedelta(minutes=1)


def no_agent(*args, **kwargs):
    raise AgentFailed("no-model", "no API key for gemini (set MODEL_API_KEY)")


def agent_says(action, reason="Agent reason.", message="Agent message"):
    calls = []

    def fake(repo, candidate, group_id, member_id, now):
        calls.append(candidate)
        return AgentDecision(action=action, reason=reason, message=message if action != "wait" else "")

    fake.calls = calls
    return fake


@pytest.fixture
def party(repo):
    group = repo.create_group("Winter night", party_lat=12.97, party_lng=77.59)

    def leave(name, house, base=20, fog=1.0):
        m = repo.add_member(group.group_id, display_name=name, home_label="Jayanagar", home_lat=12.93, home_lng=77.58, house_index=house)
        repo.start_trip(
            group.group_id, m.member_id, base_eta_minutes=base, fog_factor=fog,
            fog_level=FogLevel.CLEAR if fog == 1 else FogLevel.DENSE, visibility_m=150, now=LEFT,
        )
        return m.member_id

    return group.group_id, leave


def run(repo, at, decide_fn=no_agent, **kw):
    return checker.run_checks(repo, LEFT + at, decide_fn=decide_fn, **kw)


def test_full_ladder_with_rules_only(repo, party):
    gid, leave = party
    kabir = leave("Kabir", 0)  # ETA 17:20, grace 5 min

    assert run(repo, 19 * M) == []
    assert [d["action"] for d in run(repo, 20 * M + 30 * timedelta(seconds=1))] == ["late"]
    assert repo.get_trip(gid, kabir).status is TripStatus.LATE

    (nudge,) = run(repo, 26 * M)
    assert (nudge["action"], nudge["decidedBy"]) == ("nudge", "rules")
    assert nudge["path"].startswith("rules (no-model")
    trip = repo.get_trip(gid, kabir)
    assert trip.escalation_level is EscalationLevel.PINGED_MEMBER and trip.last_ping_at == LEFT + 26 * M
    assert trip.last_decision.message.startswith("Hey Kabir") and trip.last_decision.minutes_overdue == 6

    assert run(repo, 30 * M) == []  # anti-spam: nothing new within 8 min of the nudge
    (alert,) = run(repo, 34 * M + timedelta(seconds=1))
    assert (alert["action"], alert["decidedBy"]) == ("alert_group", "rules")
    trip = repo.get_trip(gid, kabir)
    assert trip.status is TripStatus.ALERT and trip.escalation_level is EscalationLevel.GROUP_ALERTED
    assert [e.kind for e in trip.events] == ["late", "nudge", "alert"]
    assert run(repo, 90 * M) == []  # alerted trips are left alone


def test_agent_wait_is_respected_then_the_hard_floor_overrides_it(repo, party):
    gid, leave = party
    meher = leave("Meher", 1, base=20, fog=1.85)  # ETA 17:37, grace 7.4 min
    patient = agent_says("wait", "Dense fog and only just past grace; give her a few minutes.")

    run(repo, 37 * M + timedelta(seconds=30), patient)  # late
    (d,) = run(repo, 45 * M, patient)
    assert (d["action"], d["decidedBy"]) == ("wait", "agent")
    trip = repo.get_trip(gid, meher)
    assert trip.escalation_level is EscalationLevel.NONE and trip.last_ping_at is None
    assert trip.last_decision.reason.startswith("Dense fog")

    assert run(repo, 47 * M, patient) == []  # not asked again for 3 min
    assert len(patient.calls) == 1
    run(repo, 49 * M, patient)
    assert len(patient.calls) == 2

    (floor,) = run(repo, 68 * M, patient)  # 31 min past ETA, no reply
    assert floor["hardFloor"] and floor["action"] == "alert_group" and floor["decidedBy"] == "hard-floor"
    assert "overridden" in floor["path"]
    trip = repo.get_trip(gid, meher)
    assert trip.status is TripStatus.ALERT
    assert trip.last_decision.reason.endswith("(Agent suggested wait; the safety rule alerts anyway.)")
    assert trip.last_decision.message  # the template alert, since the agent wrote none


def test_hard_floor_applies_even_without_the_agent_and_after_missed_ticks(repo, party):
    gid, leave = party
    rohan = leave("Rohan", 2)
    (d,) = run(repo, 60 * M)  # checker was down: first look is 40 min past ETA
    assert d["hardFloor"] and d["decidedBy"] == "hard-floor"
    assert repo.get_trip(gid, rohan).status is TripStatus.ALERT


def test_agent_alert_on_a_nudge_candidate_is_clamped_to_a_nudge(repo, party):
    gid, leave = party
    asha = leave("Asha", 3)
    (d,) = run(repo, 26 * M, agent_says("alert_group", "Seems off.", "Everyone, call Asha!"))
    assert d["action"] == "nudge" and d["decidedBy"] == "agent"
    trip = repo.get_trip(gid, asha)
    assert trip.status is TripStatus.LATE and trip.escalation_level is EscalationLevel.PINGED_MEMBER
    assert trip.last_decision.message.startswith("Hey Asha")  # not the group alert text


def test_agents_words_are_kept_when_its_choice_stands(repo, party):
    gid, leave = party
    kabir = leave("Kabir", 0)
    run(repo, 26 * M, agent_says("nudge", "Kabir is 6 min past ETA.", "Arre Kabir, sab theek? 🏮"))
    decision = repo.get_trip(gid, kabir).last_decision
    assert (decision.reason, decision.message, decision.decided_by.value) == ("Kabir is 6 min past ETA.", "Arre Kabir, sab theek? 🏮", "agent")


def test_a_reply_during_the_agent_call_wins(repo, party):
    gid, leave = party
    kabir = leave("Kabir", 0)
    run(repo, 21 * M)  # late

    def slow_agent(repo_, candidate, group_id, member_id, now):
        # the member taps "I'm home" while the model is thinking
        repo_.update_trip(group_id, member_id, status=TripStatus.HOME, last_reply=Reply.REACHED, last_reply_at=now, now=now + timedelta(seconds=2))
        return AgentDecision(action="nudge", reason="r", message="m")

    (d,) = run(repo, 26 * M, slow_agent)
    assert d["action"] == "skipped"
    trip = repo.get_trip(gid, kabir)
    assert trip.status is TripStatus.HOME and trip.escalation_level is EscalationLevel.NONE


def test_stopped_ok_resets_and_the_ladder_restarts_from_the_new_eta(api, repo):
    status, body = api("create_group", "POST", body={"name": "Party", "partyLat": 12.97, "partyLng": 77.59})
    gid, code = body["group"]["groupId"], body["group"]["joinCode"]
    _, joined = api("join_group", "POST", body={"joinCode": code, "displayName": "Zoya", "homeLabel": "HSR", "homeLat": 12.91, "homeLng": 77.64})
    me = {"memberId": joined["member"]["memberId"]}
    api("leave", "POST", {"groupId": gid}, me, joined["memberToken"])
    trip = repo.get_trip(gid, me["memberId"])
    eta = trip.expected_arrival_at

    checker.run_checks(repo, eta + M, decide_fn=no_agent)
    checker.run_checks(repo, eta + 10 * M, decide_fn=no_agent)
    assert repo.get_trip(gid, me["memberId"]).escalation_level is EscalationLevel.PINGED_MEMBER

    _, replied = api("reply", "POST", {"groupId": gid}, {**me, "reply": "stopped_ok", "minutes": 15}, joined["memberToken"])
    assert replied["trip"]["escalationLevel"] == 0 and replied["trip"]["status"] == "stopped"
    # the board shows the last decision
    _, board = api("get_group", path_params={"groupId": gid})
    assert board["trips"][0]["lastDecision"]["action"] == "nudge"
    assert board["trips"][0]["lastDecision"]["decidedBy"] == "rules"


def test_out_of_time_budget_skips_the_agent(repo, party):
    gid, leave = party
    leave("Kabir", 0)
    eager = agent_says("wait")
    (d,) = run(repo, 26 * M, eager, remaining_ms=lambda: 5_000)
    assert eager.calls == [] and d["action"] == "nudge" and d["path"] == "rules (out of time budget)"


def test_one_broken_trip_does_not_stop_the_rest(repo, party, monkeypatch):
    gid, leave = party
    a, b = leave("A", 0), leave("B", 1)
    real = checker.check_trip

    def flaky(repo_, trip, now, **kw):
        if trip.member_id == a:
            raise RuntimeError("boom")
        return real(repo_, trip, now, **kw)

    monkeypatch.setattr(checker, "check_trip", flaky)
    results = run(repo, 26 * M)
    assert [r["memberId"] for r in results] == [b]


def test_lambda_handler(repo, party, monkeypatch):
    _, leave = party
    leave("Kabir", 0)
    monkeypatch.setattr(checker, "get_repository", lambda: repo)
    monkeypatch.setattr(checker, "decide", no_agent)
    monkeypatch.setattr(checker, "datetime", type("D", (), {"now": staticmethod(lambda tz=None: LEFT + 26 * M)}))

    class Context:
        def get_remaining_time_in_millis(self):
            return 55_000

    out = checker.handler({}, Context())
    assert [d["action"] for d in out["decisions"]] == ["nudge"]
