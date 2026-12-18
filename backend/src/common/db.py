"""Small DynamoDB repository for groups, members and trips.

Table names come from GROUPS_TABLE, MEMBERS_TABLE and TRIPS_TABLE. Set DYNAMODB_ENDPOINT
to point at DynamoDB Local or LocalStack.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from pydantic import BaseModel

from .clock import trip_duration
from .join_code import generate_join_code, is_valid_join_code, normalize_join_code
from .models import FogLevel, Group, Member, Trip, TripStatus, to_iso

JOIN_CODE_INDEX = "ByJoinCode"
STATUS_INDEX = "ActiveByStatus"
#: Trips the overdue checker cares about. "alert" is already escalated, "stopped" was
#: confirmed by the member, "home" is done.
#: Trips the checker looks at once their ETA has passed. Alerted trips are left alone.
OVERDUE_STATUSES = (TripStatus.TRAVELLING, TripStatus.STOPPED, TripStatus.LATE)

# Join codes are made unique with a lock item in the groups table, written in the same
# transaction as the group. Group ids are uuid hex, so they never clash with this prefix.
_CODE_LOCK_PREFIX = "joincode#"
_MAX_CODE_ATTEMPTS = 8
_TRIP_KEYS = {"group_id", "member_id"}

#: One house per member on the horizon.
MAX_HOUSES = 6
# Houses are claimed with an item in the members table, keyed groupId + "HOUSE#<n>", written
# in the same transaction as the member. The condition on it makes the claim atomic.
_HOUSE_CLAIM_PREFIX = "HOUSE#"


def _is_claim_item(item: dict[str, Any]) -> bool:
    return str(item.get("memberId", "")).startswith(_HOUSE_CLAIM_PREFIX)


class GroupNotFound(LookupError):
    pass


class MemberNotFound(LookupError):
    pass


class TripNotFound(LookupError):
    pass


class HouseTaken(ValueError):
    pass


class GroupFull(RuntimeError):
    pass


class StatusConflict(RuntimeError):
    """The trip's status was not what the caller expected (someone else updated it)."""


class JoinCodeExhausted(RuntimeError):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


def _to_dynamo(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    return value


def _is_condition_cancel(err: ClientError) -> bool:
    if err.response["Error"]["Code"] != "TransactionCanceledException":
        return False
    reasons = err.response.get("CancellationReasons", [])
    return any(r.get("Code") == "ConditionalCheckFailed" for r in reasons)


def _to_item(model: BaseModel) -> dict[str, Any]:
    data = model.model_dump(mode="json", by_alias=True, exclude_none=True)
    return {k: _to_dynamo(v) for k, v in data.items()}


def _from_item(item: dict[str, Any]) -> dict[str, Any]:
    return {k: _from_dynamo(v) for k, v in item.items()}


class Repository:
    def __init__(
        self,
        *,
        groups_table: str | None = None,
        members_table: str | None = None,
        trips_table: str | None = None,
        endpoint_url: str | None = None,
        region: str | None = None,
    ) -> None:
        endpoint_url = endpoint_url or os.environ.get("DYNAMODB_ENDPOINT") or None
        local_creds = {}
        if endpoint_url:
            # LocalStack / DynamoDB Local accept any credentials, but boto3 still needs some.
            local_creds = {
                "aws_access_key_id": os.environ.get("AWS_ACCESS_KEY_ID") or "local",
                "aws_secret_access_key": os.environ.get("AWS_SECRET_ACCESS_KEY") or "local",
            }
        resource = boto3.resource(
            "dynamodb",
            endpoint_url=endpoint_url,
            region_name=region or os.environ.get("AWS_REGION") or "ap-south-1",
            **local_creds,
        )
        # The resource's client converts plain Python values to DynamoDB types for us.
        self._client = resource.meta.client
        self.groups = resource.Table(groups_table or os.environ["GROUPS_TABLE"])
        self.members = resource.Table(members_table or os.environ["MEMBERS_TABLE"])
        self.trips = resource.Table(trips_table or os.environ["TRIPS_TABLE"])

    # ---- groups ---------------------------------------------------------

    def create_group(
        self,
        name: str,
        *,
        party_lat: float | None = None,
        party_lng: float | None = None,
        party_label: str | None = None,
        now: datetime | None = None,
    ) -> Group:
        group_id = uuid.uuid4().hex
        created_at = now or _now()
        for _ in range(_MAX_CODE_ATTEMPTS):
            group = Group(
                group_id=group_id,
                name=name,
                join_code=generate_join_code(),
                created_at=created_at,
                party_lat=party_lat,
                party_lng=party_lng,
                party_label=party_label,
            )
            lock = {"groupId": _CODE_LOCK_PREFIX + group.join_code, "lockFor": group_id}
            try:
                self._client.transact_write_items(
                    TransactItems=[
                        self._put_if_absent(self.groups.name, lock, "groupId"),
                        self._put_if_absent(self.groups.name, _to_item(group), "groupId"),
                    ]
                )
                return group
            except ClientError as err:
                if not _is_condition_cancel(err):
                    raise
                # Join code already taken: try another one.
        raise JoinCodeExhausted("could not find a free join code")

    def get_group(self, group_id: str) -> Group | None:
        item = self.groups.get_item(Key={"groupId": group_id}).get("Item")
        if not item or "joinCode" not in item:
            return None
        return Group.model_validate(_from_item(item))

    def set_group_topic(self, group_id: str, topic_arn: str) -> str:
        """Store the party's SNS topic once. Returns the stored ARN (an earlier one wins a race)."""
        try:
            self.groups.update_item(
                Key={"groupId": group_id},
                UpdateExpression="SET topicArn = :arn",
                ConditionExpression="attribute_exists(joinCode) AND attribute_not_exists(topicArn)",
                ExpressionAttributeValues={":arn": topic_arn},
            )
            return topic_arn
        except ClientError as err:
            if err.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        group = self.get_group(group_id)
        if group is None:
            raise GroupNotFound(group_id)
        return group.topic_arn or topic_arn

    def get_group_by_code(self, join_code: str) -> Group | None:
        code = normalize_join_code(join_code)
        if not is_valid_join_code(code):
            return None
        items = self.groups.query(
            IndexName=JOIN_CODE_INDEX, KeyConditionExpression=Key("joinCode").eq(code)
        )["Items"]
        return Group.model_validate(_from_item(items[0])) if items else None

    # ---- members --------------------------------------------------------

    def add_member(
        self,
        group_id: str,
        *,
        display_name: str,
        home_label: str,
        home_lat: float,
        home_lng: float,
        house_index: int | None = None,
        contact_email: str | None = None,
        token_hash: str | None = None,
        now: datetime | None = None,
    ) -> Member:
        """Add a member and atomically claim a house for them.

        With ``house_index`` the member gets exactly that house or HouseTaken is raised.
        Without it they get the lowest free house, or GroupFull once all are claimed. Two
        joins racing for the same house can never both win it.
        """
        if self.get_group(group_id) is None:
            raise GroupNotFound(group_id)
        if house_index is not None:
            candidates = [house_index]
        else:
            # The read only decides which house to try first; the claim condition decides.
            seen = {m.house_index for m in self.list_members(group_id)}
            candidates = [i for i in range(MAX_HOUSES) if i not in seen]
            candidates += [i for i in range(MAX_HOUSES) if i in seen]

        member_id = uuid.uuid4().hex
        for index in candidates:
            member = Member(
                group_id=group_id,
                member_id=member_id,
                display_name=display_name,
                house_index=index,
                home_label=home_label,
                home_lat=home_lat,
                home_lng=home_lng,
                contact_email=contact_email,
                token_hash=token_hash,
                joined_at=now or _now(),
            )
            claim = {
                "groupId": group_id,
                "memberId": f"{_HOUSE_CLAIM_PREFIX}{index}",
                "claimedBy": member_id,
            }
            try:
                self._client.transact_write_items(
                    TransactItems=[
                        self._put_if_absent(self.members.name, claim, "memberId"),
                        self._put_if_absent(self.members.name, _to_item(member), "memberId"),
                    ]
                )
                return member
            except ClientError as err:
                reasons = err.response.get("CancellationReasons", [])
                claim_lost = (
                    err.response["Error"]["Code"] == "TransactionCanceledException"
                    and reasons
                    and reasons[0].get("Code") == "ConditionalCheckFailed"
                )
                if not claim_lost:
                    raise
                # Someone else holds this house: try the next one.
        if house_index is not None:
            raise HouseTaken(f"house {house_index} is already taken")
        raise GroupFull(f"all {MAX_HOUSES} houses are taken")

    def get_member(self, group_id: str, member_id: str) -> Member | None:
        if member_id.startswith(_HOUSE_CLAIM_PREFIX):
            return None
        item = self.members.get_item(Key={"groupId": group_id, "memberId": member_id}).get("Item")
        return Member.model_validate(_from_item(item)) if item else None

    def list_members(self, group_id: str) -> list[Member]:
        items = self._query_all(self.members, KeyConditionExpression=Key("groupId").eq(group_id))
        return sorted(
            (Member.model_validate(_from_item(i)) for i in items if not _is_claim_item(i)),
            key=lambda m: m.house_index,
        )

    # ---- trips ----------------------------------------------------------

    def start_trip(
        self,
        group_id: str,
        member_id: str,
        *,
        base_eta_minutes: int,
        fog_factor: float,
        visibility_m: int | None = None,
        fog_level: FogLevel | None = None,
        now: datetime | None = None,
    ) -> Trip:
        """Start (or restart) the member's one active trip."""
        if self.get_member(group_id, member_id) is None:
            raise MemberNotFound(member_id)
        left_at = now or _now()
        trip = Trip(
            group_id=group_id,
            member_id=member_id,
            status=TripStatus.TRAVELLING,
            left_at=left_at,
            base_eta_minutes=base_eta_minutes,
            fog_factor=fog_factor,
            visibility_m=visibility_m,
            fog_level=fog_level,
            expected_arrival_at=left_at + trip_duration(base_eta_minutes * fog_factor),
            updated_at=left_at,
        )
        self.trips.put_item(Item=_to_item(trip))
        return trip

    def get_trip(self, group_id: str, member_id: str) -> Trip | None:
        item = self.trips.get_item(Key={"groupId": group_id, "memberId": member_id}).get("Item")
        return Trip.model_validate(_from_item(item)) if item else None

    def update_trip(
        self,
        group_id: str,
        member_id: str,
        /,
        *,
        if_status: TripStatus | Iterable[TripStatus] | None = None,
        if_updated_at: datetime | None = None,
        now: datetime | None = None,
        **changes: Any,
    ) -> Trip:
        """Change some fields of a trip. A value of None removes the attribute.

        Only the named fields are written, so concurrent updates to other fields are kept.
        Pass ``if_status`` to apply the change only while the trip is still in that status
        (e.g. don't escalate a trip the member just marked as reached); otherwise
        StatusConflict is raised. ``if_updated_at`` applies it only if nobody changed the
        trip since it was read (optimistic locking for the checker).
        """
        unknown = set(changes) - (set(Trip.model_fields) - _TRIP_KEYS - {"updated_at"})
        if unknown:
            raise ValueError(f"cannot update fields: {sorted(unknown)}")

        current = self.get_trip(group_id, member_id)
        if current is None:
            raise TripNotFound(member_id)
        merged = Trip.model_validate(
            {**current.model_dump(), **changes, "updated_at": now or _now()}
        )
        dumped = merged.model_dump(mode="json", by_alias=True)

        names: dict[str, str] = {}
        values: dict[str, Any] = {}
        sets: list[str] = []
        removes: list[str] = []
        for i, field in enumerate([*changes, "updated_at"]):
            alias = Trip.model_fields[field].alias or field
            names[f"#f{i}"] = alias
            if dumped[alias] is None:
                removes.append(f"#f{i}")
            else:
                values[f":v{i}"] = _to_dynamo(dumped[alias])
                sets.append(f"#f{i} = :v{i}")

        expression = "SET " + ", ".join(sets)
        if removes:
            expression += " REMOVE " + ", ".join(removes)

        condition = "attribute_exists(memberId)"
        if if_status is not None:
            allowed = [if_status] if isinstance(if_status, TripStatus) else list(if_status)
            names["#status"] = "status"
            placeholders = []
            for j, status in enumerate(allowed):
                values[f":s{j}"] = TripStatus(status).value
                placeholders.append(f":s{j}")
            condition += f" AND #status IN ({', '.join(placeholders)})"
        if if_updated_at is not None:
            names["#updatedAt"] = "updatedAt"
            values[":seen"] = to_iso(if_updated_at)
            condition += " AND #updatedAt = :seen"

        try:
            result = self.trips.update_item(
                Key={"groupId": group_id, "memberId": member_id},
                UpdateExpression=expression,
                ConditionExpression=condition,
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )
        except ClientError as err:
            if err.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            if if_status is not None or if_updated_at is not None:
                raise StatusConflict(f"trip {member_id} changed since it was read") from err
            raise TripNotFound(member_id) from err
        return Trip.model_validate(_from_item(result["Attributes"]))

    def list_trips_for_group(self, group_id: str) -> list[Trip]:
        items = self._query_all(self.trips, KeyConditionExpression=Key("groupId").eq(group_id))
        return [Trip.model_validate(_from_item(i)) for i in items]

    def query_overdue_trips(self, now: datetime) -> list[Trip]:
        """Travelling, stopped or late trips whose expected arrival is before ``now``, oldest first."""
        cutoff = to_iso(now)
        trips: list[Trip] = []
        for status in OVERDUE_STATUSES:
            items = self._query_all(
                self.trips,
                IndexName=STATUS_INDEX,
                KeyConditionExpression=Key("status").eq(status.value)
                & Key("expectedArrivalAt").lt(cutoff),
            )
            trips.extend(Trip.model_validate(_from_item(i)) for i in items)
        return sorted(trips, key=lambda t: t.expected_arrival_at)

    # ---- helpers --------------------------------------------------------

    def _put_if_absent(self, table: str, item: dict[str, Any], key: str) -> dict[str, Any]:
        return {
            "Put": {
                "TableName": table,
                "Item": item,
                "ConditionExpression": f"attribute_not_exists({key})",
            }
        }

    @staticmethod
    def _query_all(table: Any, **kwargs: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        while True:
            page = table.query(**kwargs)
            items.extend(page["Items"])
            if "LastEvaluatedKey" not in page:
                return items
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


@lru_cache(maxsize=1)
def get_repository() -> Repository:
    """Shared instance, reused across warm Lambda invocations."""
    return Repository()
