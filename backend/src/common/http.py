"""Helpers for API Gateway HTTP API (payload v2) Lambda handlers."""

from __future__ import annotations

import functools
import hashlib
import hmac
import json
import logging
import os
import secrets
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from .db import Repository, get_repository
from .models import Member

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class HttpError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def response(status: int, body: Any) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": os.environ.get("ALLOWED_ORIGIN", "*"),
        },
        "body": json.dumps(body),
    }


def error(status: int, code: str, message: str) -> dict[str, Any]:
    return response(status, {"error": {"code": code, "message": message}})


def api_handler(fn: Callable[[dict[str, Any], Repository], dict[str, Any]]):
    """Turns known exceptions into JSON errors. The handler gets (event, repo)."""

    @functools.wraps(fn)
    def wrapper(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
        try:
            return fn(event, get_repository())
        except HttpError as err:
            return error(err.status, err.code, err.message)
        except ValidationError as err:
            first = err.errors()[0]
            field = ".".join(str(p) for p in first.get("loc", ()))
            return error(400, "invalid_request", f"{field}: {first['msg']}" if field else first["msg"])
        except Exception:  # noqa: BLE001
            log.exception("unhandled error")
            return error(500, "internal", "Something went wrong")

    return wrapper


def parse_body(event: dict[str, Any], model: type[T]) -> T:
    raw = event.get("body") or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as err:
        raise HttpError(400, "invalid_json", "Body must be JSON") from err
    return model.model_validate(data)


def path_param(event: dict[str, Any], name: str) -> str:
    value = (event.get("pathParameters") or {}).get(name)
    if not value:
        raise HttpError(400, "missing_path_param", f"Missing {name}")
    return value


def new_token() -> tuple[str, str]:
    """Returns (token for the client, hash to store)."""
    token = secrets.token_urlsafe(24)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(event: dict[str, Any], repo: Repository, group_id: str, member_id: str) -> Member:
    """The caller must send `Authorization: Bearer <memberToken>` for this member."""
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    auth = headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    member = repo.get_member(group_id, member_id)
    if not token or member is None or member.token_hash is None:
        raise HttpError(401, "unauthorized", "Not a member of this party")
    if not hmac.compare_digest(member.token_hash, hash_token(token)):
        raise HttpError(401, "unauthorized", "Not a member of this party")
    return member


# ---- public shapes: what other members are allowed to see --------------------


def public_group(group) -> dict[str, Any]:
    return group.model_dump(mode="json", by_alias=True, exclude={"party_lat", "party_lng", "topic_arn"})


def public_member(member: Member) -> dict[str, Any]:
    # Home coordinates, email and token stay on the server.
    return member.model_dump(
        mode="json", by_alias=True, include={"member_id", "display_name", "house_index", "home_label", "joined_at"}
    )


def public_trip(trip) -> dict[str, Any]:
    return trip.model_dump(mode="json", by_alias=True, exclude={"group_id"})
