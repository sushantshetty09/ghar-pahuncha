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


def test_base_eta_uses_distance():
    from common.eta import base_eta_minutes

    assert base_eta_minutes(None, None, 12.9, 77.6) == 25
    assert base_eta_minutes(12.97, 77.59, 12.97, 77.59) == 5  # minimum
    assert 15 < base_eta_minutes(12.97, 77.59, 12.93, 77.68) < 40  # ~10 km across town


def _leave(api, gid, joined):
    return api("leave", "POST", {"groupId": gid}, {"memberId": joined["member"]["memberId"]}, joined["memberToken"])


def _minutes(trip, field_a="leftAt", field_b="expectedArrivalAt"):
    from datetime import datetime

    return (datetime.fromisoformat(trip[field_b]) - datetime.fromisoformat(trip[field_a])).total_seconds() / 60


def test_leave_stores_fog_and_stretches_the_eta(api, monkeypatch):
    from common import fog

    monkeypatch.setattr(
        fog, "reading_from_forecast", lambda data, at: fog.FogReading(150, 1.85, fog.FogLevel.DENSE, "open-meteo")
    )
    monkeypatch.setattr(fog, "fetch_forecast", lambda lat, lng: {})
    group = _party(api)
    asha = _join(api, group["joinCode"], "Asha")
    status, body = _leave(api, group["groupId"], asha)
    trip = body["trip"]
    assert status == 201
    assert (trip["visibilityM"], trip["fogFactor"], trip["fogLevel"]) == (150, 1.85, "dense")
    assert body["fog"]["source"] == "open-meteo"
    assert abs(_minutes(trip) - trip["baseEtaMinutes"] * 1.85) < 1 / 60 + 0.01  # second precision


def test_leave_works_when_the_weather_is_down(api):
    group = _party(api)  # conftest makes every weather call fail
    asha = _join(api, group["joinCode"], "Asha")
    status, body = _leave(api, group["groupId"], asha)
    assert status == 201 and body["trip"]["fogFactor"] == 1.0 and body["fog"]["source"] == "fallback"
    assert body["trip"]["visibilityM"] is None


def test_board_carries_fog_and_no_demo_flag_by_default(api):
    group = _party(api)
    status, board = api("get_group", path_params={"groupId": group["groupId"]})
    assert status == 200
    assert board["fog"] == {"visibilityM": None, "fogFactor": 1.0, "fogLevel": "clear", "source": "fallback"}
    assert board["demo"] is False and "demoSettings" not in board


def test_board_gives_each_member_their_clear_weather_ride(api):
    group = _party(api)
    _join(api, group["joinCode"], "Asha", 12.93, 77.68)  # ~10 km across town
    _, board = api("get_group", path_params={"groupId": group["groupId"]})
    member = board["members"][0]
    assert 15 < member["baseEtaMinutes"] < 40
    assert not {"homeLat", "homeLng", "tokenHash", "contactEmail"} & set(member)


def test_demo_mode_override_and_time_scale(api, monkeypatch):
    monkeypatch.setenv("DEMO_FOG_OVERRIDE", "dense")
    monkeypatch.setenv("DEMO_TIME_SCALE", "20")
    group = _party(api)
    asha = _join(api, group["joinCode"], "Asha")
    _, body = _leave(api, group["groupId"], asha)
    trip = body["trip"]
    assert trip["fogLevel"] == "dense" and body["fog"]["source"] == "override"
    # base x 1.85, then 20x faster: a 25-min dense-fog ride lasts ~2.3 min.
    assert abs(_minutes(trip) - trip["baseEtaMinutes"] * 1.85 / 20) < 0.02

    _, stopped = api(
        "reply", "POST", {"groupId": group["groupId"]}, {"memberId": asha["member"]["memberId"], "reply": "stopped_ok", "minutes": 20}, asha["memberToken"]
    )
    from datetime import datetime

    pushed = (datetime.fromisoformat(stopped["trip"]["expectedArrivalAt"]) - datetime.fromisoformat(trip["expectedArrivalAt"])).total_seconds()
    assert 59 <= pushed <= 61  # a 20-minute break is 1 minute of demo time

    _, board = api("get_group", path_params={"groupId": group["groupId"]})
    assert board["demo"] is True
    assert board["demoSettings"] == {"fogOverride": "dense", "timeScale": 20.0}
    assert board["fog"]["fogLevel"] == "dense"


def test_replies_are_recorded_as_events(api):
    group = _party(api)
    asha = _join(api, group["joinCode"], "Asha")
    gid, me = group["groupId"], {"memberId": asha["member"]["memberId"]}
    _leave(api, gid, asha)
    api("reply", "POST", {"groupId": gid}, {**me, "reply": "stopped_ok", "minutes": 30}, asha["memberToken"])
    _, body = api("reply", "POST", {"groupId": gid}, {**me, "reply": "reached"}, asha["memberToken"])
    assert [(e["kind"], e["message"]) for e in body["trip"]["events"]] == [("stopped", "30 min"), ("reached", "")]
