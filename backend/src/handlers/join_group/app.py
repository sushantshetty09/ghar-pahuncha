"""POST /groups/join: join a party by code. Returns the member's secret token once."""

import re

from pydantic import BaseModel, Field, field_validator

from common.db import MAX_HOUSES, GroupFull
from common.notify import subscribe_member_email
from common.http import HttpError, api_handler, new_token, parse_body, public_member, response


EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class JoinRequest(BaseModel):
    joinCode: str = Field(min_length=1, max_length=12)
    displayName: str = Field(min_length=1, max_length=40)
    homeLabel: str = Field(min_length=1, max_length=60)
    homeLat: float = Field(ge=-90, le=90)
    homeLng: float = Field(ge=-180, le=180)
    #: Optional. Used only to email you if you're late, or if a friend is.
    contactEmail: str | None = Field(default=None, max_length=254)

    @field_validator("contactEmail", mode="before")
    @classmethod
    def _email(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        value = str(value).strip()
        if not EMAIL.fullmatch(value):
            raise ValueError("doesn't look like an email address")
        return value


@api_handler
def handler(event, repo):
    req = parse_body(event, JoinRequest)
    group = repo.get_group_by_code(req.joinCode)
    if group is None:
        raise HttpError(404, "unknown_code", "No party with that code")

    token, token_hash = new_token()
    try:
        member = repo.add_member(
            group.group_id,
            display_name=req.displayName.strip(),
            home_label=req.homeLabel.strip(),
            home_lat=req.homeLat,
            home_lng=req.homeLng,
            contact_email=req.contactEmail,
            token_hash=token_hash,
        )
    except GroupFull as err:
        raise HttpError(409, "party_full", f"This party already has {MAX_HOUSES} lanterns") from err
    if member.contact_email:
        # Never fails the join: worst case they only get in-app and browser notifications.
        subscribe_member_email(repo, group, member)
    return response(
        201,
        {"groupId": group.group_id, "memberToken": token, "member": public_member(member)},
    )
