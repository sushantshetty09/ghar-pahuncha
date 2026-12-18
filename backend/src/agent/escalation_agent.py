"""The judgement call between "late" and "worrying", made by a Strands agent.

Called only when the rules engine has a candidate escalation. The agent can soften it
(wait a bit, nudge before alerting) and words the message; common.escalation.enforce()
clamps whatever it says, so it can never go below the safety floor.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from common.escalation import Candidate

from .context import group_context, trip_context
from .model import ModelUnavailable, agent_timeout_s, build_model

log = logging.getLogger("lithome.agent")

# One worker per concurrent decision. A call that overruns is abandoned, not joined.
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="escalation-agent")

SYSTEM_PROMPT = """\
You help Lit Home, an app that makes sure friends get home safely after a winter night party
in Bengaluru. A rules engine has flagged a friend who is overdue. Decide what happens next.

Use the tools first: get_trip_context for this friend, get_group_context for the rest of the party.

Choose one action:
- "wait": hold off a few minutes. Good when fog is thick and they are only a little past grace,
  or others on a similar route are slow too, or they replied recently.
- "nudge": a gentle check-in sent only to them.
- "alert_group": tell the whole party to check on them. Only when a nudge went unanswered or
  something is clearly off.

Rules you cannot break: the app enforces a safety floor after you answer, so a wait at the
safety point will be overridden. Never invent facts you didn't get from the tools.

Write:
- reason: ONE plain-English sentence a friend would understand, with the numbers that matter
  (minutes past ETA, fog, visibility).
- message: the short text that gets sent. For a nudge: warm, casual, never alarming, addressed
  to them by name, Hinglish welcome (e.g. "Arre Kabir, sab theek? Fog's crazy tonight"), ask them
  to tap "I'm home" or "Stopped, all good". For alert_group: calm and practical, addressed to the
  group, suggest calling them. For wait: empty string. Under 160 characters, at most one emoji.
"""


class AgentDecision(BaseModel):
    action: Literal["wait", "nudge", "alert_group"]
    reason: str = Field(description="One plain-English sentence explaining the decision.", max_length=300)
    message: str = Field(default="", description="Text to send; empty for wait.", max_length=300)


class AgentFailed(Exception):
    """The agent couldn't decide (no model, error, timeout or bad output). `path` says which."""

    def __init__(self, path: str, detail: str = "") -> None:
        super().__init__(f"{path}: {detail}" if detail else path)
        self.path = path
        self.detail = detail


def _make_tools(repo, group_id: str, member_id: str, now: datetime) -> list[Any]:
    from strands import tool

    @tool
    def get_trip_context(groupId: str, memberId: str) -> str:
        """Status, minutes overdue, fog level and visibility, ETA, last reply, escalation level and
        ping history for one friend's trip home.

        Args:
            groupId: The party's id.
            memberId: The friend's member id.
        """
        if groupId != group_id:
            return json.dumps({"error": "only this party can be looked up"})
        return json.dumps(trip_context(repo, groupId, memberId, now))

    @tool
    def get_group_context(groupId: str) -> str:
        """How many friends are home, who is still on the way, and who lives on a similar route.

        Args:
            groupId: The party's id.
        """
        if groupId != group_id:
            return json.dumps({"error": "only this party can be looked up"})
        return json.dumps(group_context(repo, groupId, member_id, now))

    return [get_trip_context, get_group_context]


def _prompt(candidate: Candidate, group_id: str, member_id: str) -> str:
    proposed = "alert the group" if candidate.action == "alert_group" else "nudge the friend"
    floor = " This is the SAFETY POINT: the group will be alerted whatever you decide; write that alert." if candidate.hard_floor else ""
    return (
        f"Party groupId={group_id}, friend memberId={member_id}.\n"
        f"The rules propose to {proposed}: {candidate.why}.{floor}\n"
        "Look up the context, then decide."
    )


def _run(model, repo, candidate: Candidate, group_id: str, member_id: str, now: datetime) -> AgentDecision:
    from strands import Agent

    agent = Agent(
        model=model,
        tools=_make_tools(repo, group_id, member_id, now),
        system_prompt=SYSTEM_PROMPT,
        callback_handler=None,
    )
    result = agent(_prompt(candidate, group_id, member_id), structured_output_model=AgentDecision)
    output = result.structured_output
    if not isinstance(output, AgentDecision):
        raise AgentFailed("bad-output", f"got {type(output).__name__}")
    return output


def decide(
    repo,
    candidate: Candidate,
    group_id: str,
    member_id: str,
    now: datetime,
    *,
    timeout_s: float | None = None,
    model_factory=build_model,
) -> AgentDecision:
    """Ask the agent. Raises AgentFailed (with .path) on any problem; never hangs past timeout_s."""
    timeout_s = agent_timeout_s() if timeout_s is None else timeout_s
    try:
        model = model_factory()
    except ModelUnavailable as err:
        raise AgentFailed("no-model", str(err)) from err
    future = _pool.submit(_run, model, repo, candidate, group_id, member_id, now)
    try:
        return future.result(timeout=timeout_s)
    except FutureTimeout as err:
        future.cancel()
        raise AgentFailed("timeout", f"no answer in {timeout_s:g}s") from err
    except AgentFailed:
        raise
    except Exception as err:  # noqa: BLE001 - any model/tool failure falls back to the rules
        raise AgentFailed("error", f"{type(err).__name__}: {err}"[:200]) from err
