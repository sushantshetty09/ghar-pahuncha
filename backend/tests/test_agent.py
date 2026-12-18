"""The escalation agent: real Strands Agent loop with a scripted model, and every fallback path.
No real LLM is ever called."""

import time
from datetime import UTC, datetime, timedelta

import pytest

from agent import escalation_agent as ea
from agent import model as agent_model
from common.escalation import Candidate
from fakes import ScriptedModel

NOW = datetime(2026, 12, 18, 17, 40, tzinfo=UTC)
NUDGE = Candidate("nudge", False, 6, "6 min past ETA, beyond grace")


def _overdue_trip(repo, name="Kabir", fog=1.85):
    group = repo.create_group("Winter night", party_lat=12.97, party_lng=77.59)
    member = repo.add_member(group.group_id, display_name=name, home_label="Indiranagar", home_lat=12.97, home_lng=77.64)
    repo.add_member(group.group_id, display_name="Asha", home_label="Indiranagar", home_lat=12.98, home_lng=77.64)
    repo.start_trip(group.group_id, member.member_id, base_eta_minutes=12, fog_factor=fog, now=NOW - timedelta(minutes=30))
    return group.group_id, member.member_id


def test_real_strands_agent_with_tools_and_structured_output(repo):
    gid, mid = _overdue_trip(repo)
    fake = ScriptedModel({"action": "nudge", "reason": "Kabir is 8 min past ETA in dense fog.", "message": "Arre Kabir, sab theek?"})
    fake.update_config(group_id=gid, member_id=mid)
    decision = ea.decide(repo, NUDGE, gid, mid, NOW, model_factory=lambda: fake)
    assert decision == ea.AgentDecision(action="nudge", reason="Kabir is 8 min past ETA in dense fog.", message="Arre Kabir, sab theek?")
    trip_ctx, group_ctx = fake.seen[0][1], fake.seen[1][1]
    assert trip_ctx["name"] == "Kabir" and trip_ctx["fogLevel"] == "unknown" and trip_ctx["minutesOverdue"] > 0
    assert group_ctx["partySize"] == 2 and group_ctx["others"][0]["similarRoute"] is True
    # privacy: no coordinates or secrets reach the model
    blob = repr(fake.seen)
    assert "home_lat" not in blob and "homeLat" not in blob and "12.98" not in blob and "token" not in blob.lower()


def test_tools_refuse_other_parties(repo):
    gid, mid = _overdue_trip(repo)
    tools = {t.tool_name: t for t in ea._make_tools(repo, gid, mid, NOW)}
    assert "error" in tools["get_group_context"]._tool_func(groupId="someone-else")
    assert "error" in tools["get_trip_context"]._tool_func(groupId="someone-else", memberId=mid)


def test_no_key_means_no_model(monkeypatch):
    for name in ("MODEL_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "MODEL_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(agent_model.ModelUnavailable, match="no API key for gemini"):
        agent_model.build_model()
    with pytest.raises(ea.AgentFailed) as err:
        ea.decide(None, NUDGE, "g", "m", NOW)
    assert err.value.path == "no-model"


def test_gemini_is_the_default_provider(monkeypatch):
    monkeypatch.delenv("MODEL_PROVIDER", raising=False)
    monkeypatch.delenv("MODEL_ID", raising=False)
    monkeypatch.setenv("MODEL_API_KEY", "test-key-not-real")
    model = agent_model.build_model()
    assert type(model).__name__ == "GeminiModel" and model.get_config()["model_id"] == "gemini-3.5-flash-lite"


def test_unknown_or_uninstalled_provider_is_unavailable(monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "x")
    monkeypatch.setenv("MODEL_PROVIDER", "carrier-pigeon")
    with pytest.raises(agent_model.ModelUnavailable, match="unknown"):
        agent_model.build_model()


def test_model_error_is_reported_not_raised(repo):
    gid, mid = _overdue_trip(repo)
    broken = ScriptedModel(raise_on_call=ConnectionError("503 from provider"))
    with pytest.raises(ea.AgentFailed) as err:
        ea.decide(repo, NUDGE, gid, mid, NOW, model_factory=lambda: broken)
    assert err.value.path == "error" and "503" in err.value.detail


def test_timeout_gives_up_on_time(monkeypatch):
    monkeypatch.setattr(ea, "_run", lambda *a: time.sleep(2))
    started = time.monotonic()
    with pytest.raises(ea.AgentFailed) as err:
        ea.decide(None, NUDGE, "g", "m", NOW, timeout_s=0.2, model_factory=lambda: object())
    assert err.value.path == "timeout" and time.monotonic() - started < 1


def test_invalid_structured_output_is_a_failure(repo):
    gid, mid = _overdue_trip(repo)
    fake = ScriptedModel({"action": "panic", "reason": "x"})  # not an allowed action
    fake.update_config(group_id=gid, member_id=mid)
    with pytest.raises(ea.AgentFailed):
        ea.decide(repo, NUDGE, gid, mid, NOW, model_factory=lambda: fake, timeout_s=5)


def test_agent_timeout_is_configurable_and_clamped(monkeypatch):
    assert agent_model.agent_timeout_s() == 8.0
    for raw, expected in (("25", 25.0), ("1", 3.0), ("500", 50.0), ("soon", 8.0)):
        monkeypatch.setenv("AGENT_TIMEOUT_S", raw)
        assert agent_model.agent_timeout_s() == expected


def test_gemini_client_meets_its_minimum_deadline_and_thinks_minimally(monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "test-key")
    model = agent_model.build_model()
    assert model.get_config()["params"]["thinking_config"] == {"thinking_level": "minimal"}
    # Gemini rejects client deadlines under 10 s; the 8 s answer limit is enforced by decide()
    assert model.client_args["http_options"]["timeout"] == 10_000
    monkeypatch.setenv("GEMINI_THINKING", "default")
    assert "thinking_config" not in agent_model.build_model().get_config()["params"]
