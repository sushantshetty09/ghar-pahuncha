from datetime import UTC, datetime, timedelta

import pytest

from common import db
from common.join_code import ALPHABET, generate_join_code, normalize_join_code
from common.models import EscalationLevel, Reply, TripStatus

NOW = datetime(2026, 12, 18, 22, 0, tzinfo=UTC)


def _member(repo, group_id, house_index, name=None):
    return repo.add_member(
        group_id,
        display_name=name or f"Friend {house_index}",
        house_index=house_index,
        home_label="Jayanagar",
        home_lat=12.93,
        home_lng=77.58,
    )


# ---- join codes -------------------------------------------------------------


def test_join_code_avoids_confusing_characters():
    codes = [generate_join_code() for _ in range(2000)]
    assert all(len(c) == 6 for c in codes)
    seen = set("".join(codes))
    assert seen <= set(ALPHABET)
    assert not seen & set("0O1I")


def test_normalize_join_code():
    assert normalize_join_code("  ab-c 234 ") == "ABC234"


# ---- groups -----------------------------------------------------------------


def test_create_group_and_join_by_code(repo):
    group = repo.create_group(
        "Winter party", party_lat=12.9716, party_lng=77.5946, party_label="Terrace", now=NOW
    )

    assert group.join_code.isupper() and len(group.join_code) == 6
    assert repo.get_group(group.group_id) == group
    # People type codes in lowercase, with spaces or dashes.
    typed = group.join_code[:3].lower() + "-" + group.join_code[3:].lower()
    assert repo.get_group_by_code(typed) == group


def test_get_group_by_code_unknown_or_invalid(repo, monkeypatch):
    monkeypatch.setattr(db, "generate_join_code", lambda: "ABCDEF")
    repo.create_group("Winter party")
    assert repo.get_group_by_code("ZZZZZZ") is None
    assert repo.get_group_by_code("0OIIO1") is None  # contains characters never generated
    assert repo.get_group_by_code("ABC") is None


def test_join_code_collision_retries_with_new_code(repo, monkeypatch):
    codes = iter(["ABCDEF", "ABCDEF", "GHJKLM"])
    monkeypatch.setattr(db, "generate_join_code", lambda: next(codes))

    first = repo.create_group("Party one")
    second = repo.create_group("Party two")

    assert first.join_code == "ABCDEF"
    assert second.join_code == "GHJKLM"
    assert repo.get_group_by_code("ABCDEF").group_id == first.group_id
    assert repo.get_group_by_code("GHJKLM").group_id == second.group_id


# ---- members ----------------------------------------------------------------


def test_add_member_rounds_home_area_and_lists_by_house(repo):
    group = repo.create_group("Winter party")
    repo.add_member(
        group.group_id,
        display_name="Asha",
        house_index=3,
        home_label="Jayanagar",
        home_lat=12.934567,
        home_lng=77.583912,
        contact_email="asha@example.com",
    )
    _member(repo, group.group_id, 1, "Kabir")

    members = repo.list_members(group.group_id)

    assert [m.display_name for m in members] == ["Kabir", "Asha"]
    asha = members[1]
    assert (asha.home_lat, asha.home_lng) == (12.93, 77.58)
    assert asha.contact_email == "asha@example.com"
    assert members[0].contact_email is None


def test_add_member_rejects_taken_house_and_unknown_group(repo):
    group = repo.create_group("Winter party")
    _member(repo, group.group_id, 2)

    with pytest.raises(db.HouseTaken):
        _member(repo, group.group_id, 2)
    with pytest.raises(db.GroupNotFound):
        _member(repo, "no-such-group", 0)


# ---- trips ------------------------------------------------------------------


def test_start_trip_applies_fog_factor(repo):
    group = repo.create_group("Winter party")
    member = _member(repo, group.group_id, 0)

    trip = repo.start_trip(group.group_id, member.member_id, base_eta_minutes=20, fog_factor=1.5, now=NOW)

    assert trip.status is TripStatus.TRAVELLING
    assert trip.escalation_level is EscalationLevel.NONE
    assert trip.expected_arrival_at == NOW + timedelta(minutes=30)
    assert repo.list_trips_for_group(group.group_id) == [trip]


def test_restarting_a_trip_replaces_it(repo):
    group = repo.create_group("Winter party")
    member = _member(repo, group.group_id, 0)

    repo.start_trip(group.group_id, member.member_id, base_eta_minutes=20, fog_factor=1.0, now=NOW)
    later = repo.start_trip(
        group.group_id, member.member_id, base_eta_minutes=15, fog_factor=1.2, now=NOW + timedelta(hours=1)
    )

    assert repo.list_trips_for_group(group.group_id) == [later]


def test_start_trip_requires_member(repo):
    group = repo.create_group("Winter party")
    with pytest.raises(db.MemberNotFound):
        repo.start_trip(group.group_id, "nobody", base_eta_minutes=10, fog_factor=1.0)


def test_update_trip_sets_and_removes_fields(repo):
    group = repo.create_group("Winter party")
    member = _member(repo, group.group_id, 0)
    repo.start_trip(group.group_id, member.member_id, base_eta_minutes=20, fog_factor=1.0, now=NOW)

    pinged = repo.update_trip(
        group.group_id,
        member.member_id,
        status=TripStatus.LATE,
        escalation_level=EscalationLevel.PINGED_MEMBER,
        last_ping_at=NOW + timedelta(minutes=25),
        now=NOW + timedelta(minutes=25),
    )
    assert pinged.status is TripStatus.LATE
    assert pinged.escalation_level is EscalationLevel.PINGED_MEMBER
    assert pinged.updated_at == NOW + timedelta(minutes=25)

    replied = repo.update_trip(
        group.group_id,
        member.member_id,
        status=TripStatus.HOME,
        last_reply=Reply.REACHED,
        last_reply_at=NOW + timedelta(minutes=27),
        last_ping_at=None,
    )
    assert replied.last_reply is Reply.REACHED
    assert replied.last_ping_at is None
    assert "lastPingAt" not in repo.trips.get_item(
        Key={"groupId": group.group_id, "memberId": member.member_id}
    )["Item"]


def test_update_trip_if_status_guards_against_races(repo):
    group = repo.create_group("Winter party")
    member = _member(repo, group.group_id, 0)
    repo.start_trip(group.group_id, member.member_id, base_eta_minutes=20, fog_factor=1.0, now=NOW)
    repo.update_trip(group.group_id, member.member_id, status=TripStatus.HOME, last_reply=Reply.REACHED)

    # The checker must not escalate a trip the member just closed.
    with pytest.raises(db.StatusConflict):
        repo.update_trip(
            group.group_id,
            member.member_id,
            if_status=(TripStatus.TRAVELLING, TripStatus.LATE),
            status=TripStatus.ALERT,
        )
    assert repo.get_trip(group.group_id, member.member_id).status is TripStatus.HOME


def test_update_trip_rejects_key_and_unknown_fields(repo):
    group = repo.create_group("Winter party")
    member = _member(repo, group.group_id, 0)
    repo.start_trip(group.group_id, member.member_id, base_eta_minutes=20, fog_factor=1.0)

    with pytest.raises(ValueError):
        repo.update_trip(group.group_id, member.member_id, member_id="someone-else")
    with pytest.raises(ValueError):
        repo.update_trip(group.group_id, member.member_id, gps_track=[1, 2])
    with pytest.raises(db.TripNotFound):
        repo.update_trip(group.group_id, "nobody", status=TripStatus.LATE)


def test_overdue_query_returns_travelling_stopped_and_late_past_eta(repo):
    group = repo.create_group("Winter party")

    def trip(house, status, expected_in_minutes):
        member = _member(repo, group.group_id, house, f"{status}-{expected_in_minutes}")
        # leave 60 minutes ago, ETA lands at NOW + expected_in_minutes
        repo.start_trip(
            group.group_id,
            member.member_id,
            base_eta_minutes=60 + expected_in_minutes,
            fog_factor=1.0,
            now=NOW - timedelta(minutes=60),
        )
        if status is not TripStatus.TRAVELLING:
            repo.update_trip(group.group_id, member.member_id, status=status)
        return member.member_id

    travelling_overdue = trip(0, TripStatus.TRAVELLING, -10)
    late_overdue = trip(1, TripStatus.LATE, -30)
    trip(2, TripStatus.TRAVELLING, 15)  # not due yet
    trip(3, TripStatus.ALERT, -40)  # already escalated
    stopped_overdue = trip(4, TripStatus.STOPPED, -20)  # past even the pushed-back ETA
    trip(5, TripStatus.HOME, -50)  # reached

    overdue = repo.query_overdue_trips(NOW)

    assert [t.member_id for t in overdue] == [late_overdue, stopped_overdue, travelling_overdue]  # oldest ETA first


def test_overdue_query_excludes_trip_due_exactly_now(repo):
    group = repo.create_group("Winter party")
    member = _member(repo, group.group_id, 0)
    repo.start_trip(group.group_id, member.member_id, base_eta_minutes=30, fog_factor=1.0, now=NOW - timedelta(minutes=30))

    assert repo.query_overdue_trips(NOW) == []
    assert len(repo.query_overdue_trips(NOW + timedelta(seconds=1))) == 1


# ---- house claims -----------------------------------------------------------


def _join_without_house(repo, group_id, name):
    return repo.add_member(group_id, display_name=name, home_label="Jayanagar", home_lat=12.93, home_lng=77.58)


def test_racing_joins_get_different_houses(repo, monkeypatch):
    """Both joins read the members list before either writes, so both try house 0 first."""
    group = repo.create_group("Winter party")
    monkeypatch.setattr(repo, "list_members", lambda group_id: [])  # the stale read each racer sees

    first = _join_without_house(repo, group.group_id, "Asha")
    second = _join_without_house(repo, group.group_id, "Kabir")

    assert first.house_index == 0
    assert second.house_index == 1
    monkeypatch.undo()
    assert [m.display_name for m in repo.list_members(group.group_id)] == ["Asha", "Kabir"]


def test_concurrent_joins_never_share_a_house(repo, monkeypatch):
    import threading

    # DynamoDB applies each request atomically. moto doesn't: a failed transaction restores a
    # snapshot of the whole table, which can erase a claim another thread just committed. So
    # serialise single requests (as DynamoDB would) and let the threads race between them:
    # all six read an empty street, then fight over the same houses.
    client = repo._client
    real_call = client._make_api_call
    request_lock = threading.Lock()

    def one_request_at_a_time(operation, params):
        with request_lock:
            return real_call(operation, params)

    monkeypatch.setattr(client, "_make_api_call", one_request_at_a_time)
    reads = threading.Barrier(6)
    real_list = repo.list_members

    def list_then_wait(group_id):
        members = real_list(group_id)
        reads.wait()  # nobody writes until everyone has read: every join's view is stale
        return members

    monkeypatch.setattr(repo, "list_members", list_then_wait)

    group = repo.create_group("Winter party")
    barrier = threading.Barrier(6)
    results, errors = [], []

    def join(i):
        barrier.wait()  # start all six at once
        try:
            results.append(_join_without_house(repo, group.group_id, f"Friend {i}").house_index)
        except Exception as err:  # noqa: BLE001
            errors.append(err)

    threads = [threading.Thread(target=join, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert sorted(results) == [0, 1, 2, 3, 4, 5]


def test_seventh_member_finds_the_street_full(repo):
    group = repo.create_group("Winter party")
    for i in range(6):
        _join_without_house(repo, group.group_id, f"Friend {i}")
    with pytest.raises(db.GroupFull):
        _join_without_house(repo, group.group_id, "One too many")
    # claim items are bookkeeping, never members
    assert len(repo.list_members(group.group_id)) == 6
    assert repo.get_member(group.group_id, "HOUSE#0") is None
