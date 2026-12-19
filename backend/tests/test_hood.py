"""The demo's "under the hood" panel: GET /debug/hood and the checker's run record."""

from datetime import UTC, datetime, timedelta

from common import hood
from common.models import FogLevel
from handlers import checker
from tests.test_checker import no_agent

LEFT = datetime(2026, 12, 18, 17, 0, tzinfo=UTC)
M = timedelta(minutes=1)


def _overdue_party(repo):
    group = repo.create_group("Winter night", party_lat=12.97, party_lng=77.59)
    m = repo.add_member(group.group_id, display_name="Kabir", home_label="HSR Layout", home_lat=12.91, home_lng=77.65, house_index=0)
    repo.start_trip(group.group_id, m.member_id, base_eta_minutes=20, fog_factor=1.85, fog_level=FogLevel.DENSE, visibility_m=150, now=LEFT)
    return group


def test_hood_is_hidden_outside_demo_mode(api, repo):
    group = _overdue_party(repo)
    status, body = api("debug_hood", query={"groupId": group.group_id})
    assert status == 404 and body["error"]["code"] == "not_found"


def test_checker_records_nothing_outside_demo_mode(repo):
    _overdue_party(repo)
    checker.run_checks(repo, LEFT + 60 * M, decide_fn=no_agent)
    assert hood.last_run(repo) is None


def test_hood_shows_the_checker_decisions_tables_and_fog(api, repo, monkeypatch):
    monkeypatch.setenv("DEMO_FOG_OVERRIDE", "dense")
    group = _overdue_party(repo)
    # ETA 17:37 (20 x 1.85); 6+ min past it the rules nudge, and the agent isn't available.
    results = checker.run_checks(repo, LEFT + 45 * M, decide_fn=no_agent, source="local loop · every 1s")
    assert [r["action"] for r in results] == ["nudge"]

    status, body = api("debug_hood", query={"groupId": group.group_id})
    assert status == 200
    assert body["checker"]["source"] == "local loop · every 1s"
    assert body["checker"]["tripsChecked"] == 1 and body["checker"]["decisions"] == 1
    assert body["checker"]["agent"]["framework"] == "Strands Agents"
    assert body["checker"]["agent"]["ready"] is False  # no key in tests

    (decision,) = body["decisions"]
    assert decision["name"] == "Kabir" and decision["kind"] == "nudge" and decision["decidedBy"] == "rules"
    assert decision["path"].startswith("rules (no-model")
    assert decision["notified"]["in-app"] == "on the board for 1"
    assert decision["notified"]["email"] == "no one gave an email"

    tables = {t["table"]: t for t in body["tables"]}
    assert tables["TripsTable"]["partyItems"] == 1
    assert tables["MembersTable"]["partyItems"] == 2  # the member and their house claim
    assert body["fog"] == {"visibilityM": 150, "fogFactor": 1.85, "fogLevel": "dense", "source": "override"}
    assert body["store"] == "in-memory DynamoDB (moto)"


def test_hood_needs_a_real_party(api, monkeypatch):
    monkeypatch.setenv("DEMO_TIME_SCALE", "20")
    assert api("debug_hood")[0] == 404
    assert api("debug_hood", query={"groupId": "nope"})[0] == 404


def test_hood_records_are_not_parties(repo, monkeypatch):
    monkeypatch.setenv("DEMO_TIME_SCALE", "20")
    group = _overdue_party(repo)
    checker.run_checks(repo, LEFT + 45 * M, decide_fn=no_agent)
    assert repo.get_group(hood.CHECKER_KEY) is None
    assert repo.get_group(hood.PREFIX + group.group_id) is None
