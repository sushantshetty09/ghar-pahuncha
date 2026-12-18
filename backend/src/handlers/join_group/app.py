"""POST /groups/join: join a party by code. Returns the member's secret token once."""

from pydantic import BaseModel, Field

from common.db import HouseTaken
from common.http import HttpError, api_handler, new_token, parse_body, public_member, response

MAX_MEMBERS = 6  # one house per member on the horizon


class JoinRequest(BaseModel):
    joinCode: str = Field(min_length=1, max_length=12)
    displayName: str = Field(min_length=1, max_length=40)
    homeLabel: str = Field(min_length=1, max_length=60)
    homeLat: float = Field(ge=-90, le=90)
    homeLng: float = Field(ge=-180, le=180)
    contactEmail: str | None = None


@api_handler
def handler(event, repo):
    req = parse_body(event, JoinRequest)
    group = repo.get_group_by_code(req.joinCode)
    if group is None:
        raise HttpError(404, "unknown_code", "No party with that code")

    for _ in range(3):  # retry if someone grabbed the same house at the same moment
        taken = {m.house_index for m in repo.list_members(group.group_id)}
        free = [i for i in range(MAX_MEMBERS) if i not in taken]
        if not free:
            raise HttpError(409, "party_full", f"This party already has {MAX_MEMBERS} lanterns")
        token, token_hash = new_token()
        try:
            member = repo.add_member(
                group.group_id,
                display_name=req.displayName.strip(),
                house_index=free[0],
                home_label=req.homeLabel.strip(),
                home_lat=req.homeLat,
                home_lng=req.homeLng,
                contact_email=req.contactEmail,
                token_hash=token_hash,
            )
        except HouseTaken:
            continue
        return response(
            201,
            {"groupId": group.group_id, "memberToken": token, "member": public_member(member)},
        )
    raise HttpError(409, "busy", "Too many people joining at once, try again")
