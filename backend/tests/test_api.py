from common.models import TripStatus


def _party(api):
    status, body = api("create_group", "POST", body={"name": "Winter party", "partyLabel": "Terrace", "partyLat": 12.9716, "partyLng": 77.5946})
    assert status == 201
    return body["group"]


def _join(api, code, name, lat=12.93, lng=77.58):
    status, body = api(
        "join_group", "POST", body={"joinCode": code, "displayName": name, "homeLabel": "Jayanagar", "homeLat": lat, "homeLng": lng}
    )
    assert status == 201, body
    return body


def test_full_night(api):
    group = _party(api)
    assert "partyLat" not in group  # the party's exact spot isn't handed out

    asha = _join(api, group["joinCode"].lower(), "Asha")
    kabir = _join(api, group["joinCode"], "Kabir", 12.97, 77.64)
    assert (asha["member"]["houseIndex"], kabir["member"]["houseIndex"]) == (0, 1)
    gid = group["groupId"]

    status, left = api("leave", "POST", {"groupId": gid}, {"memberId": asha["member"]["memberId"]}, asha["memberToken"])
    assert status == 201 and left["trip"]["status"] == "travelling"

    status, again = api("leave", "POST", {"groupId": gid}, {"memberId": asha["member"]["memberId"]}, asha["memberToken"])
    assert status == 200 and again["trip"]["leftAt"] == left["trip"]["leftAt"]  # idempotent

    status, stopped = api(
        "reply", "POST", {"groupId": gid}, {"memberId": asha["member"]["memberId"], "reply": "stopped_ok", "minutes": 15}, asha["memberToken"]
    )
    assert status == 200 and stopped["trip"]["status"] == "stopped"
    assert stopped["trip"]["expectedArrivalAt"] > left["trip"]["expectedArrivalAt"]

    status, home = api("reply", "POST", {"groupId": gid}, {"memberId": asha["member"]["memberId"], "reply": "reached"}, asha["memberToken"])
    assert status == 200 and home["trip"]["status"] == TripStatus.HOME.value

    status, board = api("get_group", path_params={"groupId": gid})
    assert status == 200
    assert [m["displayName"] for m in board["members"]] == ["Asha", "Kabir"]
    member_keys = set(board["members"][0])
    assert not member_keys & {"homeLat", "homeLng", "tokenHash", "contactEmail"}  # privacy
    assert [t["status"] for t in board["trips"]] == ["home"]


def test_leave_requires_the_members_token(api):
    group = _party(api)
    asha = _join(api, group["joinCode"], "Asha")
    kabir = _join(api, group["joinCode"], "Kabir")
    body = {"memberId": asha["member"]["memberId"]}

    assert api("leave", "POST", {"groupId": group["groupId"]}, body)[0] == 401
    assert api("leave", "POST", {"groupId": group["groupId"]}, body, kabir["memberToken"])[0] == 401


def test_join_errors(api):
    assert api("join_group", "POST", body={"joinCode": "ZZZZZZ", "displayName": "A", "homeLabel": "X", "homeLat": 1, "homeLng": 1})[0] == 404
    group = _party(api)
    for i in range(6):
        _join(api, group["joinCode"], f"Friend {i}")
    status, body = api("join_group", "POST", body={"joinCode": group["joinCode"], "displayName": "Late", "homeLabel": "X", "homeLat": 1, "homeLng": 1})
    assert status == 409 and body["error"]["code"] == "party_full"


def test_reply_before_leaving_and_bad_input(api):
    group = _party(api)
    asha = _join(api, group["joinCode"], "Asha")
    gid = group["groupId"]
    status, body = api("reply", "POST", {"groupId": gid}, {"memberId": asha["member"]["memberId"], "reply": "reached"}, asha["memberToken"])
    assert status == 409 and body["error"]["code"] == "no_trip"
    status, body = api("create_group", "POST", body={"name": ""})
    assert status == 400 and body["error"]["code"] == "invalid_request"
    assert api("get_group", path_params={"groupId": "nope"})[0] == 404


def test_eta_uses_distance_and_fog():
    from datetime import UTC, datetime

    from common.eta import base_eta_minutes, fog_factor

    assert base_eta_minutes(None, None, 12.9, 77.6) == 25
    assert base_eta_minutes(12.97, 77.59, 12.97, 77.59) == 5  # minimum
    assert 15 < base_eta_minutes(12.97, 77.59, 12.93, 77.68) < 40  # ~10 km across town
    assert fog_factor(datetime(2026, 12, 18, 18, 0, tzinfo=UTC)) == 1.3  # 23:30 IST
    assert fog_factor(datetime(2026, 12, 18, 8, 0, tzinfo=UTC)) == 1.1  # 13:30 IST
