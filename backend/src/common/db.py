"""Small DynamoDB repository for groups, members and trips.

Table names come from GROUPS_TABLE, MEMBERS_TABLE and TRIPS_TABLE. Set DYNAMODB_ENDPOINT
to point at DynamoDB Local or LocalStack.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from pydantic import BaseModel

from .join_code import generate_join_code, is_valid_join_code, normalize_join_code
from .models import Group, Member, Trip, TripStatus, to_iso

JOIN_CODE_INDEX = "ByJoinCode"
STATUS_INDEX = "ActiveByStatus"
#: Trips the overdue checker cares about. "alert" is already escalated, "stopped" was
#: confirmed by the member, "home" is done.
OVERDUE_STATUSES = (TripStatus.TRAVELLING, TripStatus.LATE)

# Join codes are made unique with a lock item in the groups table, written in the same
# transaction as the group. Group ids are uuid hex, so they never clash with this prefix.
_CODE_LOCK_PREFIX = "joincode#"
_MAX_CODE_ATTEMPTS = 8
_TRIP_KEYS = {"group_id", "member_id"}


class GroupNotFound(LookupError):
    pass


class MemberNotFound(LookupError):
    pass


class TripNotFound(LookupError):
    pass


class HouseTaken(ValueError):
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
    return value


def _from_dynamo(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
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
        resource = boto3.resource(
            "dynamodb",
            endpoint_url=endpoint_url or os.environ.get("DYNAMODB_ENDPOINT") or None,
            region_name=region or os.environ.get("AWS_REGION") or None,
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
        house_index: int,
        home_label: str,
        home_lat: float,
        home_lng: float,
        contact_email: str | None = None,
        token_hash: str | None = None,
        now: datetime | None = None,
    ) -> Member:
        if self.get_group(group_id) is None:
            raise GroupNotFound(group_id)
        member = Member(
            group_id=group_id,
            member_id=uuid.uuid4().hex,
            display_name=display_name,
            house_index=house_index,
            home_label=home_label,
            home_lat=home_lat,
            home_lng=home_lng,
            contact_email=contact_email,
            token_hash=token_hash,
            joined_at=now or _now(),
        )
        # Read-then-write: two people picking the same house at the same instant could
        # both succeed. Fine for a party-sized group.
        if any(m.house_index == house_index for m in self.list_members(group_id)):
            raise HouseTaken(f"house {house_index} is already taken")
        self.members.put_item(
            Item=_to_item(member), ConditionExpression="attribute_not_exists(memberId)"
        )
        return member

    def get_member(self, group_id: str, member_id: str) -> Member | None:
        item = self.members.get_item(Key={"groupId": group_id, "memberId": member_id}).get("Item")
        return Member.model_validate(_from_item(item)) if item else None

    def list_members(self, group_id: str) -> list[Member]:
        items = self._query_all(self.members, KeyConditionExpression=Key("groupId").eq(group_id))
        return sorted(
            (Member.model_validate(_from_item(i)) for i in items), key=lambda m: m.house_index
        )

    # ---- trips ----------------------------------------------------------

    def start_trip(
        self,
        group_id: str,
        member_id: str,
        *,
        base_eta_minutes: int,
        fog_factor: float,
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
            expected_arrival_at=left_at + timedelta(minutes=base_eta_minutes * fog_factor),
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
        now: datetime | None = None,
        **changes: Any,
    ) -> Trip:
        """Change some fields of a trip. A value of None removes the attribute.

        Only the named fields are written, so concurrent updates to other fields are kept.
        Pass ``if_status`` to apply the change only while the trip is still in that status
        (e.g. don't escalate a trip the member just marked as reached); otherwise
        StatusConflict is raised.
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
            if if_status is not None:
                raise StatusConflict(f"trip {member_id} is no longer in {if_status}") from err
            raise TripNotFound(member_id) from err
        return Trip.model_validate(_from_item(result["Attributes"]))

    def list_trips_for_group(self, group_id: str) -> list[Trip]:
        items = self._query_all(self.trips, KeyConditionExpression=Key("groupId").eq(group_id))
        return [Trip.model_validate(_from_item(i)) for i in items]

    def query_overdue_trips(self, now: datetime) -> list[Trip]:
        """Travelling or late trips whose expected arrival is before ``now``, oldest first."""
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
