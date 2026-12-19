"""Scheduled checker: finds overdue trips and escalates them, gently.

rules (common.escalation) -> agent (only for a candidate) -> enforce the safety floor -> write.
Runs every minute on EventBridge, or in a loop in the fast local runner.

Nudges and alerts are recorded as events on the trip, then handed to the notifier.
Every write is conditional on the trip being unchanged since it was read, so a member's
"I'm home" or "Stopped, all good" always wins a race with the checker.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any, Callable

from agent.escalation_agent import AgentFailed, decide
from common import hood
from common.db import Repository, StatusConflict, get_repository
from common.escalation import (
    Candidate,
    enforce,
    evaluate,
    make_decision,
    template_decision,
)
from common.notify import LEVEL, Notifier, alert_facts, compose, default_notifier
from common.models import MAX_TRIP_EVENTS, DecisionAction, EscalationLevel, Trip, TripEvent, TripStatus

log = logging.getLogger("lithome.checker")
log.setLevel(logging.INFO)

#: Stop asking the agent when less than this is left of the Lambda's time.
AGENT_BUDGET_MS = 12_000

EVENT_KIND = {DecisionAction.WAIT: "wait", DecisionAction.NUDGE: "nudge", DecisionAction.ALERT_GROUP: "alert"}


def _events(trip: Trip, *new: TripEvent) -> list[TripEvent]:
    return [*trip.events, *new][-MAX_TRIP_EVENTS:]


def _decide(repo, trip: Trip, candidate: Candidate, name: str, now: datetime, ask_agent: bool, decide_fn):
    """Returns (Decision, path) where path says which route produced it, for the logs."""
    fog = trip.fog_level.value if trip.fog_level else None
    proposal = None
    path = "rules"
    if ask_agent:
        try:
            proposal = decide_fn(repo, candidate, trip.group_id, trip.member_id, now)
            path = "agent"
        except AgentFailed as err:
            path = f"rules ({err.path}: {err.detail})" if err.detail else f"rules ({err.path})"
    else:
        path = "rules (out of time budget)"

    rule_action = DecisionAction.ALERT_GROUP if candidate.action == "alert_group" else DecisionAction.NUDGE
    reason, message = template_decision(candidate, name, fog)

    if proposal is None:
        action = rule_action
        decided_by = "hard-floor" if candidate.hard_floor else "rules"
    else:
        action, override = enforce(candidate, DecisionAction(proposal.action), trip, now)
        if override:
            path += f", overridden: {override}"
        decided_by = "hard-floor" if candidate.hard_floor else "agent"
        if action is DecisionAction(proposal.action):
            # The agent's choice stood: use its words (template message if it left one out).
            reason = proposal.reason
            if action is not DecisionAction.WAIT and proposal.message.strip():
                message = proposal.message
        else:
            # Clamped: its message was written for another action, so use the template one.
            reason = f"{reason} ({override[0].upper()}{override[1:]}.)"

    return make_decision(action, reason, message, decided_by, now, candidate, trip.fog_level), path


def check_trip(
    repo: Repository,
    trip: Trip,
    now: datetime,
    *,
    ask_agent: bool = True,
    decide_fn=decide,
    notifier: Notifier | None = None,
) -> dict | None:
    evaluation = evaluate(trip, now)
    if evaluation.nothing:
        return None
    member = repo.get_member(trip.group_id, trip.member_id)
    name = member.display_name if member else "Your friend"

    try:
        if evaluation.mark_late:
            trip = repo.update_trip(
                trip.group_id,
                trip.member_id,
                if_status=trip.status,
                if_updated_at=trip.updated_at,
                status=TripStatus.LATE,
                events=_events(trip, TripEvent(kind="late", at=now)),
                now=now,
            )
            log.info("trip %s/%s: marked late", trip.group_id, trip.member_id)

        candidate = evaluation.candidate
        if candidate is None:
            return {"groupId": trip.group_id, "memberId": trip.member_id, "name": name, "action": "late", "path": "rules"}

        decision, path = _decide(repo, trip, candidate, name, now, ask_agent, decide_fn)
        kind = EVENT_KIND[decision.action]
        # One notification per member per escalation level: claimed in this same conditional
        # write, sent only once the write has won.
        send = kind in LEVEL and LEVEL[kind] not in trip.notified_levels
        detail = alert_facts(member, trip, now) if kind == "alert" and member else ""
        changes: dict[str, Any] = {
            "last_decision": decision,
            "events": _events(
                trip,
                TripEvent(kind=kind, at=now, message=decision.message, detail=detail, decided_by=decision.decided_by),
            ),
        }
        if send:
            changes["notified_levels"] = sorted({*trip.notified_levels, LEVEL[kind]})
        if decision.action is DecisionAction.NUDGE:
            changes.update(escalation_level=max(trip.escalation_level, EscalationLevel.PINGED_MEMBER), last_ping_at=now)
        elif decision.action is DecisionAction.ALERT_GROUP:
            changes.update(escalation_level=EscalationLevel.GROUP_ALERTED, status=TripStatus.ALERT)

        written = repo.update_trip(
            trip.group_id, trip.member_id, if_status=trip.status, if_updated_at=trip.updated_at, now=now, **changes
        )
    except StatusConflict:
        # They replied (or another checker run got there first). Their word wins.
        log.info("trip %s/%s changed while checking; skipped", trip.group_id, trip.member_id)
        return {"groupId": trip.group_id, "memberId": trip.member_id, "name": name, "action": "skipped", "path": "conflict"}

    notified = _notify(repo, notifier, kind, member, trip, decision.message, now) if send and member else {}
    log.info(
        "trip %s/%s: candidate=%s%s -> %s by %s via %s | %s",
        trip.group_id,
        trip.member_id,
        candidate.action,
        " (hard floor)" if candidate.hard_floor else "",
        decision.action.value,
        decision.decided_by.value,
        path,
        decision.reason,
    )
    return {
        "groupId": trip.group_id,
        "memberId": trip.member_id,
        "name": name,
        "candidate": candidate.action,
        "hardFloor": candidate.hard_floor,
        "action": decision.action.value,
        "decidedBy": decision.decided_by.value,
        "path": path,
        "reason": decision.reason,
        "message": decision.message,
        "notified": notified,
        "eventId": written.events[-1].id,
    }


def _notify(repo, notifier, kind, member, trip, message, now) -> dict[str, str]:
    """Hand the nudge or alert to every channel. Never raises: the decision is already stored."""
    try:
        group = repo.get_group(trip.group_id)
        if group is None:
            return {}
        note = compose(kind, group, member, trip, message, repo.list_members(trip.group_id), now)
        return (notifier or default_notifier()).notify(note)
    except Exception:  # noqa: BLE001
        log.exception("notifying about %s/%s failed", trip.group_id, trip.member_id)
        return {"error": "notifier failed"}


def run_checks(
    repo: Repository,
    now: datetime | None = None,
    *,
    remaining_ms: Callable[[], int] | None = None,
    decide_fn=decide,
    notifier: Notifier | None = None,
    source: str = hood.SOURCE_EVENTBRIDGE,
) -> list[dict]:
    """``source`` says what started this run (shown on the demo's "under the hood" panel)."""
    now = now or datetime.now(UTC)
    started = time.monotonic()
    results = []
    overdue = repo.query_overdue_trips(now)
    for trip in overdue:
        ask_agent = remaining_ms is None or remaining_ms() > AGENT_BUDGET_MS
        try:
            result = check_trip(repo, trip, now, ask_agent=ask_agent, decide_fn=decide_fn, notifier=notifier)
        except Exception:  # noqa: BLE001 - one bad trip mustn't stop the others being checked
            log.exception("trip %s/%s: check failed", trip.group_id, trip.member_id)
            continue
        if result:
            results.append(result)
    hood.record_run(repo, now, results, source=source, checked=len(overdue), duration_ms=(time.monotonic() - started) * 1000)
    return results


def handler(event, context):
    started = time.monotonic()
    remaining = context.get_remaining_time_in_millis if context is not None and hasattr(context, "get_remaining_time_in_millis") else None
    results = run_checks(get_repository(), remaining_ms=remaining)
    log.info("checked: %d decision(s) in %.1fs", len(results), time.monotonic() - started)
    return {"decisions": results}
