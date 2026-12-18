"""Notifier: routing, channel isolation, once-per-level dedupe, SNS on and off (moto, no real AWS)."""

import json
from datetime import UTC, datetime, timedelta

import boto3
import pytest

from agent.escalation_agent import AgentDecision, AgentFailed
from common import notify
from common.models import FogLevel, TripStatus
from handlers import checker

LEFT = datetime(2026, 12, 18, 17, 0, tzinfo=UTC)
M = timedelta(minutes=1)


def no_agent(*a, **k):
    raise AgentFailed("no-model", "no key")


@pytest.fixture
def party(repo):
    group = repo.create_group("Winter night", party_lat=12.97, party_lng=77.59)

    def join(name, house, email=None):
        return repo.add_member(
            group.group_id, display_name=name, home_label=f"{name}'s area", home_lat=12.93, home_lng=77.58,
            house_index=house, contact_email=email,
        )

    rahul = join("Rahul", 0, "rahul@example.com")
    kabir = join("Kabir", 1, "kabir@example.com")
    asha = join("Asha", 2, "asha@example.com")
    meher = join("Meher", 3)  # gave no email
    repo.start_trip(group.group_id, kabir.member_id, base_eta_minutes=20, fog_factor=1.85, fog_level=FogLevel.DENSE, visibility_m=150, now=LEFT)
    return group, {"rahul": rahul, "kabir": kabir, "asha": asha, "meher": meher}


class Recorder:
    def __init__(self, name="recorder", fail=False):
        self.name, self.fail, self.notes = name, fail, []

    def send(self, note):
        if self.fail:
            raise ConnectionError("channel down")
        self.notes.append(note)
        return "ok"


# ---- routing and content ---------------------------------------------------


def test_nudge_goes_to_the_member_and_alert_to_everyone_else(repo, party):
    group, m = party
    members = repo.list_members(group.group_id)
    assert [x.display_name for x in notify.recipients_for("nudge", m["kabir"], members)] == ["Kabir"]
    assert sorted(x.display_name for x in notify.recipients_for("alert", m["kabir"], members)) == ["Asha", "Meher", "Rahul"]


def test_alert_says_who_how_long_fog_and_last_status_but_no_location(repo, party):
    group, m = party
    trip = repo.get_trip(group.group_id, m["kabir"].member_id).model_copy(update={"last_ping_at": LEFT + 44 * M})
    note = notify.compose("alert", group, m["kabir"], trip, "Kabir hasn't checked in.", repo.list_members(group.group_id), LEFT + 60 * M)
    assert note.subject == "Check on Kabir"
    assert note.body.startswith("Kabir hasn't checked in.")
    for fact in ("Kabir left 1 h ago", "in dense fog (visibility ~150 m)", "23 min past their ETA", "didn't answer a check-in sent 16 min ago"):
        assert fact in note.body
    assert "12.93" not in note.body and "77.58" not in note.body and "never tracks live location" in note.body


def test_nudge_content_uses_the_agents_message(repo, party):
    group, m = party
    trip = repo.get_trip(group.group_id, m["kabir"].member_id)
    note = notify.compose("nudge", group, m["kabir"], trip, "Arre Kabir, sab theek?", [], LEFT)
    assert note.body.startswith("Arre Kabir, sab theek?") and note.level == 1


# ---- channel isolation -----------------------------------------------------


def test_a_failing_channel_does_not_block_the_others(repo, party):
    group, m = party
    good_before, broken, good_after = Recorder("a"), Recorder("b", fail=True), Recorder("c")
    note = notify.compose("nudge", group, m["kabir"], repo.get_trip(group.group_id, m["kabir"].member_id), "hi", [], LEFT)
    results = notify.Notifier([good_before, broken, good_after]).notify(note)
    assert results == {"a": "ok", "b": "failed: ConnectionError", "c": "ok"}
    assert len(good_before.notes) == len(good_after.notes) == 1


def test_checker_keeps_going_when_the_notifier_itself_breaks(repo, party, monkeypatch):
    group, m = party
    monkeypatch.setattr(notify, "compose", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bad template")))
    monkeypatch.setattr(checker, "compose", notify.compose)
    (d,) = checker.run_checks(repo, LEFT + 50 * M, decide_fn=no_agent)
    assert d["action"] == "nudge" and d["notified"] == {"error": "notifier failed"}
    assert repo.get_trip(group.group_id, m["kabir"].member_id).escalation_level == 1  # decision still stored


# ---- dedupe ------------------------------------------------------------------


def test_one_notification_per_level_even_if_the_agent_nudges_again(repo, party):
    group, m = party
    rec = Recorder()
    nudger = lambda *a, **k: AgentDecision(action="nudge", reason="One more try.", message="Kabir, all ok?")  # noqa: E731
    n = notify.Notifier([rec])

    checker.run_checks(repo, LEFT + 38 * M, decide_fn=nudger, notifier=n)  # late
    checker.run_checks(repo, LEFT + 46 * M, decide_fn=nudger, notifier=n)  # nudge (level 1): sent
    checker.run_checks(repo, LEFT + 55 * M, decide_fn=nudger, notifier=n)  # alert candidate, agent re-nudges
    trip = repo.get_trip(group.group_id, m["kabir"].member_id)
    assert [e.kind for e in trip.events] == ["late", "nudge", "nudge"]  # both on the board
    assert [x.kind for x in rec.notes] == ["nudge"]  # only one sent

    checker.run_checks(repo, LEFT + 80 * M, decide_fn=nudger, notifier=n)  # hard floor: alert (level 2)
    checker.run_checks(repo, LEFT + 90 * M, decide_fn=nudger, notifier=n)  # alerted trips aren't checked again
    assert [x.kind for x in rec.notes] == ["nudge", "alert"]
    assert repo.get_trip(group.group_id, m["kabir"].member_id).notified_levels == [1, 2]
    alert_event = repo.get_trip(group.group_id, m["kabir"].member_id).events[-1]
    assert alert_event.kind == "alert" and "Last known" in alert_event.detail and len(alert_event.id) == 12


# ---- email: disabled ---------------------------------------------------------


def test_email_disabled_only_logs(repo, party, caplog, monkeypatch):
    monkeypatch.delenv("SNS_ENABLED", raising=False)
    group, m = party
    calls = []
    channel = notify.EmailChannel(client_factory=lambda: calls.append(1))
    note = notify.compose("alert", group, m["kabir"], repo.get_trip(group.group_id, m["kabir"].member_id), "x", repo.list_members(group.group_id), LEFT + 60 * M)
    with caplog.at_level("INFO", logger="lithome.notify"):
        assert channel.send(note) == "disabled, would email 2"  # Rahul and Asha; Meher gave none
    assert calls == []
    assert "would email rahul@example.com, asha@example.com" in caplog.text or "would email asha@example.com, rahul@example.com" in caplog.text
    assert notify.subscribe_member_email(repo, group, m["kabir"], client_factory=lambda: calls.append(1)) == "disabled"
    assert calls == []


# ---- email: SNS (moto) -------------------------------------------------------


def _queue_per_member(members):
    """SQS stand-ins for inboxes, subscribed with the same filter policy as the emails."""
    sqs, sns = boto3.client("sqs"), boto3.client("sns")
    queues = {}
    for member in members:
        url = sqs.create_queue(QueueName=f"inbox-{member.display_name}")["QueueUrl"]
        arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
        queues[member.display_name] = (url, arn)
    return sqs, sns, queues


def _received(sqs, url):
    msgs = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10).get("Messages", [])
    return [json.loads(x["Body"])["Subject"] for x in msgs]


def test_sns_topic_subscriptions_and_routing(api, repo, monkeypatch):
    monkeypatch.setenv("SNS_ENABLED", "true")
    _, body = api("create_group", "POST", body={"name": "Party", "partyLat": 12.97, "partyLng": 77.59})
    gid, code = body["group"]["groupId"], body["group"]["joinCode"]
    joined = {}
    for name, email in [("Rahul", "rahul@example.com"), ("Kabir", "kabir@example.com"), ("Asha", "asha@example.com"), ("Meher", None)]:
        status, joined[name] = api("join_group", "POST", body={"joinCode": code, "displayName": name, "homeLabel": "HSR", "homeLat": 12.91, "homeLng": 77.64, "contactEmail": email})
        assert status == 201

    group = repo.get_group(gid)
    assert group.topic_arn and group.topic_arn.endswith(f"lit-home-{gid}")
    _, board = api("get_group", path_params={"groupId": gid})
    assert "topicArn" not in board["group"]  # internal
    sns = boto3.client("sns")
    subs = sns.list_subscriptions_by_topic(TopicArn=group.topic_arn)["Subscriptions"]
    assert sorted(s["Endpoint"] for s in subs) == ["asha@example.com", "kabir@example.com", "rahul@example.com"]
    kabir_sub = next(s for s in subs if s["Endpoint"] == "kabir@example.com")
    policy = json.loads(sns.get_subscription_attributes(SubscriptionArn=kabir_sub["SubscriptionArn"])["Attributes"]["FilterPolicy"])
    assert policy == {"to": [joined["Kabir"]["member"]["memberId"]]}

    # Watch delivery with queues carrying the same filter policies.
    members = repo.list_members(gid)
    sqs, sns, queues = _queue_per_member(members)
    for member in members:
        sns.subscribe(TopicArn=group.topic_arn, Protocol="sqs", Endpoint=queues[member.display_name][1],
                      Attributes={"FilterPolicy": json.dumps(notify.filter_policy(member.member_id)), "RawMessageDelivery": "false"})

    kabir = joined["Kabir"]
    api("leave", "POST", {"groupId": gid}, {"memberId": kabir["member"]["memberId"]}, kabir["memberToken"])
    eta = repo.get_trip(gid, kabir["member"]["memberId"]).expected_arrival_at
    checker.run_checks(repo, eta + M, decide_fn=no_agent)
    (nudge,) = checker.run_checks(repo, eta + 10 * M, decide_fn=no_agent)
    assert nudge["notified"] == {"in-app": "on the board for 1", "email": "published for 1"}
    got = {name: _received(sqs, url) for name, (url, _) in queues.items()}
    assert got == {"Rahul": [], "Kabir": ["Lit Home is checking in"], "Asha": [], "Meher": []}

    (alert,) = checker.run_checks(repo, eta + 19 * M, decide_fn=no_agent)
    assert alert["notified"]["email"] == "published for 2"  # Rahul and Asha; Meher has no email
    got = {name: _received(sqs, url) for name, (url, _) in queues.items()}
    # The "to" list only names people with an email, so Meher's queue (a test stand-in) stays empty too.
    assert got == {"Rahul": ["Check on Kabir"], "Kabir": [], "Asha": ["Check on Kabir"], "Meher": []}


def test_join_still_works_when_sns_is_down(api, monkeypatch):
    monkeypatch.setenv("SNS_ENABLED", "true")

    def broken():
        raise ConnectionError("SNS unreachable")

    monkeypatch.setattr(notify, "_sns_client", broken)
    monkeypatch.setattr(notify.subscribe_member_email, "__defaults__", (broken,))
    _, body = api("create_group", "POST", body={"name": "Party"})
    status, _ = api("join_group", "POST", body={"joinCode": body["group"]["joinCode"], "displayName": "A", "homeLabel": "X", "homeLat": 1, "homeLng": 1, "contactEmail": "a@example.com"})
    assert status == 201


@pytest.mark.parametrize("bad", ["not-an-email", "a@b", "two@@example.com"])
def test_join_rejects_a_bad_email(api, bad):
    _, body = api("create_group", "POST", body={"name": "Party"})
    status, err = api("join_group", "POST", body={"joinCode": body["group"]["joinCode"], "displayName": "A", "homeLabel": "X", "homeLat": 1, "homeLng": 1, "contactEmail": bad})
    assert status == 400 and err["error"]["code"] == "invalid_request"


def test_blank_email_counts_as_none(api, repo):
    _, body = api("create_group", "POST", body={"name": "Party"})
    _, joined = api("join_group", "POST", body={"joinCode": body["group"]["joinCode"], "displayName": "A", "homeLabel": "X", "homeLat": 1, "homeLng": 1, "contactEmail": "  "})
    assert repo.get_member(joined["groupId"], joined["member"]["memberId"]).contact_email is None
