"""Getting nudges and alerts to people.

The checker hands every nudge or alert to a Notifier, which tries each channel on its own:
a failing channel is logged and never blocks the others or the checker.

    in-app   the board (always on, the source of truth: the event is already on the trip)
    email    Amazon SNS, one topic per party, created when the first member gives an email.
             Each email subscription has a filter policy {"to": [memberId]}, and every publish
             carries a "to" list, so one publish reaches exactly the right people:
               nudge -> the member themself; alert -> everyone else in the party.
             SNS_ENABLED=false (the local default) only logs "would email ...".

Browser notifications are raised by the frontend when its poll sees a new nudge or alert.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from typing import Literal, Protocol

from .clock import story_minutes
from .models import Group, Member, Reply, Trip

log = logging.getLogger("lithome.notify")
log.setLevel(logging.INFO)

Kind = Literal["nudge", "alert"]
LEVEL = {"nudge": 1, "alert": 2}

FOG_PHRASE = {"clear": "on a clear night", "haze": "in haze", "mist": "in mist", "fog": "in fog", "dense": "in dense fog"}


def sns_enabled() -> bool:
    return os.environ.get("SNS_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}


def _minutes(m: float) -> str:
    # Whole minutes, rounded down like the rules' "minutes overdue", so numbers agree.
    m = max(0, int(m))
    if m < 60:
        return f"{m} min"
    return f"{m // 60} h {m % 60} min" if m % 60 else f"{m // 60} h"


def last_known(trip: Trip, now: datetime) -> str:
    if trip.last_reply is Reply.STOPPED_OK and trip.last_reply_at:
        return f"said they'd stopped for a bit, {_minutes(story_minutes(now - trip.last_reply_at))} ago"
    if trip.last_ping_at:
        return f"didn't answer a check-in sent {_minutes(story_minutes(now - trip.last_ping_at))} ago"
    return "no word since they left"


def alert_facts(about: Member, trip: Trip, now: datetime) -> str:
    """Who, how long since they left, fog, last known status. Never a location: we don't have one."""
    fog = FOG_PHRASE.get(trip.fog_level.value if trip.fog_level else "", "")
    if fog and trip.visibility_m is not None and trip.fog_level and trip.fog_level.value != "clear":
        fog += f" (visibility ~{trip.visibility_m} m)"
    left = _minutes(story_minutes(now - trip.left_at))
    over = _minutes(story_minutes(now - trip.expected_arrival_at))
    where = f", heading home to {about.home_label}" if about.home_label else ""
    return (
        f"{about.display_name} left {left} ago{where}, {fog or 'fog unknown'}, and is {over} past their ETA. "
        f"Last known: {last_known(trip, now)}."
    )


@dataclass(frozen=True)
class Note:
    kind: Kind
    group: Group
    about: Member
    recipients: list[Member]
    subject: str
    body: str
    level: int = field(default=0)


def recipients_for(kind: Kind, about: Member, members: list[Member]) -> list[Member]:
    if kind == "nudge":
        return [about]
    return [m for m in members if m.member_id != about.member_id]


def compose(kind: Kind, group: Group, about: Member, trip: Trip, message: str, members: list[Member], now: datetime) -> Note:
    app = os.environ.get("APP_URL", "").rstrip("/")
    link = f"\n\nOpen the party: {app}/g/{group.group_id}" if app else ""
    footer = "\n\nLit Home never tracks live location, only when friends leave and reply."
    if kind == "nudge":
        subject = "Lit Home is checking in"
        body = f"{message}\n\nTap \"I'm home\" or \"Stopped, all good\" in Lit Home.{link}{footer}"
    else:
        subject = f"Check on {about.display_name}"
        body = f"{message}\n\n{alert_facts(about, trip, now)}{link}{footer}"
    return Note(kind, group, about, recipients_for(kind, about, members), subject, body, LEVEL[kind])


# ---- channels --------------------------------------------------------------


class Channel(Protocol):
    name: str

    def send(self, note: Note) -> str: ...


class InAppChannel:
    """The board. The checker has already stored the event on the trip; this just reports it."""

    name = "in-app"

    def send(self, note: Note) -> str:
        return f"on the board for {len(note.recipients)}"


def _sns_client():
    import boto3

    return boto3.client(
        "sns",
        endpoint_url=os.environ.get("SNS_ENDPOINT") or None,
        region_name=os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-south-1",
    )


def _ascii_subject(text: str) -> str:
    """SNS subjects: ASCII, one line, at most 100 characters."""
    clean = text.encode("ascii", "ignore").decode().replace("\n", " ").strip()
    return (clean or "Lit Home")[:100]


class EmailChannel:
    name = "email"

    def __init__(self, enabled: bool | None = None, client_factory=_sns_client):
        self._enabled = enabled
        self._client_factory = client_factory

    @property
    def enabled(self) -> bool:
        """SNS_ENABLED, read when sending (an explicit value wins)."""
        return sns_enabled() if self._enabled is None else self._enabled

    def send(self, note: Note) -> str:
        targets = [m for m in note.recipients if m.contact_email]
        if not targets:
            return "no one gave an email"
        if not self.enabled:
            log.info("email disabled: would email %s: %s", ", ".join(m.contact_email for m in targets), note.subject)
            return f"disabled, would email {len(targets)}"
        if not note.group.topic_arn:
            return "no topic for this party"
        self._client_factory().publish(
            TopicArn=note.group.topic_arn,
            Subject=_ascii_subject(note.subject),
            Message=note.body,
            MessageAttributes={
                "to": {"DataType": "String.Array", "StringValue": json.dumps([m.member_id for m in targets])},
                "kind": {"DataType": "String", "StringValue": note.kind},
            },
        )
        # Addresses stay out of the logs on AWS.
        return f"published for {len(targets)}"


class Notifier:
    def __init__(self, channels: list[Channel]):
        self.channels = channels

    def notify(self, note: Note) -> dict[str, str]:
        results: dict[str, str] = {}
        for channel in self.channels:
            try:
                results[channel.name] = channel.send(note)
            except Exception as err:  # noqa: BLE001 - one channel must never block another
                log.warning("%s channel failed for %s about %s: %s", channel.name, note.kind, note.about.member_id, err)
                results[channel.name] = f"failed: {type(err).__name__}"
        log.info("%s about %s: %s", note.kind, note.about.member_id, results)
        return results


@lru_cache
def default_notifier() -> Notifier:
    return Notifier([InAppChannel(), EmailChannel()])


# ---- subscriptions -----------------------------------------------------------


def filter_policy(member_id: str) -> dict:
    """A subscription only receives publishes whose "to" list contains this member."""
    return {"to": [member_id]}


def topic_name(group_id: str) -> str:
    prefix = os.environ.get("SNS_TOPIC_PREFIX") or "lit-home"
    return f"{prefix}-{group_id}"[:256]


def subscribe_member_email(repo, group: Group, member: Member, client_factory=_sns_client) -> str:
    """Subscribe a member's email to their party's topic. Never raises.

    SNS sends them a confirmation email first; nothing reaches them until they confirm.
    """
    if not member.contact_email:
        return "no email"
    if not sns_enabled():
        log.info("email disabled: would subscribe %s to party %s", member.contact_email, group.group_id)
        return "disabled"
    try:
        sns = client_factory()
        topic_arn = group.topic_arn
        if not topic_arn:
            created = sns.create_topic(Name=topic_name(group.group_id), Tags=[{"Key": "app", "Value": "lit-home"}])
            topic_arn = repo.set_group_topic(group.group_id, created["TopicArn"])
        sns.subscribe(
            TopicArn=topic_arn,
            Protocol="email",
            Endpoint=member.contact_email,
            Attributes={"FilterPolicy": json.dumps(filter_policy(member.member_id))},
        )
        return "pending confirmation"
    except Exception as err:  # noqa: BLE001 - joining must never fail because of email
        log.warning("email subscription failed for %s: %s", member.member_id, err)
        return "failed"
