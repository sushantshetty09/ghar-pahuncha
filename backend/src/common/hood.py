"""'Under the hood': what the backend is doing, for the demo panel. Demo mode only.

The checker records each run here when demo mode is on: when it ran, what drove it
(EventBridge Scheduler on AWS, a loop in the fast local runner), and for each decision
which path produced it and what every notification channel answered. Nothing is written
outside demo mode.

Records live in the groups table under "hood#..." keys. They have no joinCode, so they are
never read as parties (Repository.get_group ignores them) and never enter the ByJoinCode index.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Any

from .clock import demo_active
from .models import to_iso

log = logging.getLogger("lithome.hood")

PREFIX = "hood#"
CHECKER_KEY = PREFIX + "checker"
#: Decision details kept per party (the trip events themselves keep their own history).
MAX_DETAILS = 12

#: What starts the checker, by runtime.
SOURCE_EVENTBRIDGE = "EventBridge Scheduler · rate(1 minute)"


def runtime() -> str:
    name = os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    return f"AWS Lambda · {name}" if name else "local fast runner (the same Lambda handlers)"


def dynamodb_store() -> str:
    endpoint = os.environ.get("DYNAMODB_ENDPOINT")
    region = os.environ.get("AWS_REGION") or "ap-south-1"
    if endpoint:
        return f"LocalStack · {endpoint}" if "4566" in endpoint else f"DynamoDB at {endpoint}"
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return f"Amazon DynamoDB · {region}"
    return "in-memory DynamoDB (moto)"


def agent_info() -> dict[str, Any]:
    """The escalation agent as the checker sees it (on AWS only the checker holds the model key)."""
    from agent.model import DEFAULT_MODEL_IDS, api_key, provider_name

    provider = provider_name()
    model_id = (os.environ.get("MODEL_ID") or "").strip() or DEFAULT_MODEL_IDS.get(provider, "")
    ready = provider == "bedrock" or api_key(provider) is not None
    return {"framework": "Strands Agents", "provider": provider, "modelId": model_id, "ready": ready}


def record_run(repo, now: datetime, results: list[dict], *, source: str, checked: int, duration_ms: float) -> None:
    """Store this checker run for the panel. Demo mode only; never raises."""
    if not demo_active():
        return
    try:
        repo.groups.put_item(
            Item={
                "groupId": CHECKER_KEY,
                "at": to_iso(now),
                "source": source,
                "runtime": runtime(),
                "tripsChecked": checked,
                "decisions": sum(1 for r in results if r.get("decidedBy")),
                "durationMs": int(duration_ms),
                "agent": agent_info(),
            }
        )
        by_group: dict[str, list[dict]] = {}
        for r in results:
            if r.get("eventId") and r.get("groupId"):
                by_group.setdefault(r["groupId"], []).append(
                    {
                        "eventId": r["eventId"],
                        "path": r.get("path", ""),
                        "notified": r.get("notified") or {},
                        "at": to_iso(now),
                    }
                )
        for group_id, details in by_group.items():
            key = {"groupId": PREFIX + group_id}
            old = (repo.groups.get_item(Key=key).get("Item") or {}).get("details", [])
            repo.groups.put_item(Item={**key, "details": [*old, *details][-MAX_DETAILS:]})
    except Exception:  # noqa: BLE001 - the panel must never break the checker
        log.exception("recording the checker run for the hood panel failed")


def last_run(repo) -> dict[str, Any] | None:
    return repo.groups.get_item(Key={"groupId": CHECKER_KEY}).get("Item")


def details(repo, group_id: str) -> dict[str, dict]:
    item = repo.groups.get_item(Key={"groupId": PREFIX + group_id}).get("Item") or {}
    return {d["eventId"]: d for d in item.get("details", [])}


def count_items(table, **kwargs) -> int:
    """Live item count (a COUNT scan or query). Fine for demo-sized tables only."""
    total = 0
    op = table.query if "KeyConditionExpression" in kwargs else table.scan
    while True:
        page = op(Select="COUNT", **kwargs)
        total += page["Count"]
        if "LastEvaluatedKey" not in page:
            return total
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
