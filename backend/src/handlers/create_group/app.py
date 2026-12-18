"""POST /groups: start a party."""

from pydantic import BaseModel, Field

from common.http import api_handler, parse_body, public_group, response


class CreateGroupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    partyLabel: str | None = Field(default=None, max_length=80)
    partyLat: float | None = Field(default=None, ge=-90, le=90)
    partyLng: float | None = Field(default=None, ge=-180, le=180)


@api_handler
def handler(event, repo):
    req = parse_body(event, CreateGroupRequest)
    group = repo.create_group(
        req.name.strip(),
        party_label=req.partyLabel.strip() if req.partyLabel else None,
        # ~100 m is plenty for an ETA; no need to keep the exact spot
        party_lat=round(req.partyLat, 3) if req.partyLat is not None else None,
        party_lng=round(req.partyLng, 3) if req.partyLng is not None else None,
    )
    return response(201, {"group": public_group(group)})
