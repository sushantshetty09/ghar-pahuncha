"""Fog factor from Open-Meteo, the demo overrides, and the shared trip clock. No real network."""

import socket
from datetime import UTC, datetime, timedelta

import pytest

from common import clock, fog
from common.models import FogLevel

# 22:40 IST on 18 Dec 2026: the closest forecast hour is 23:00.
AT = datetime(2026, 12, 18, 17, 10, tzinfo=UTC)
LAT, LNG = 12.9716, 77.5946


def forecast(visibility, code=0, hours=("2026-12-18T21:00", "2026-12-18T22:00", "2026-12-18T23:00")):
    """An Open-Meteo-shaped response. `visibility` applies to 23:00, the hour closest to AT."""
    return {
        "hourly": {
            "time": list(hours),
            "visibility": [24000, 24000, visibility],
            "weather_code": [0, 0, code],
        }
    }


def stub(monkeypatch, response):
    calls = []

    def fake(lat, lng):
        calls.append((lat, lng))
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(fog, "fetch_forecast", fake)
    return calls


@pytest.mark.parametrize(
    ("visibility", "factor", "level"),
    [
        (24000, 1.0, FogLevel.CLEAR),
        (5001, 1.0, FogLevel.CLEAR),
        (5000, 1.1, FogLevel.HAZE),
        (2000, 1.1, FogLevel.HAZE),
        (1999, 1.25, FogLevel.MIST),
        (1000, 1.25, FogLevel.MIST),
        (999, 1.4, FogLevel.FOG),
        (500, 1.4, FogLevel.FOG),
        (499, 1.6, FogLevel.FOG),
        (200, 1.6, FogLevel.FOG),
        (199, 1.85, FogLevel.DENSE),
        (0, 1.85, FogLevel.DENSE),
    ],
)
def test_visibility_maps_to_factor(visibility, factor, level):
    assert fog.factor_for_visibility(visibility) == (factor, level)


@pytest.mark.parametrize("code", [45, 48])
def test_fog_weather_code_means_at_least_1_4(monkeypatch, code):
    stub(monkeypatch, forecast(visibility=8000, code=code))  # model says clear, observation says fog
    reading = fog.get_fog(LAT, LNG, AT)
    assert reading.fog_factor == 1.4 and reading.fog_level is FogLevel.FOG


def test_fog_weather_code_never_lowers_a_denser_reading(monkeypatch):
    stub(monkeypatch, forecast(visibility=150, code=45))
    assert fog.get_fog(LAT, LNG, AT).fog_factor == 1.85


def test_picks_the_hour_closest_to_the_time(monkeypatch):
    stub(monkeypatch, forecast(visibility=150))
    assert fog.get_fog(LAT, LNG, AT).visibility_m == 150  # 22:40 IST -> 23:00
    fog.clear_cache()
    assert fog.get_fog(LAT, LNG, AT - timedelta(minutes=50)).visibility_m == 24000  # 21:50 IST -> 22:00


def test_reading_shape(monkeypatch):
    stub(monkeypatch, forecast(visibility=450))
    assert fog.get_fog(LAT, LNG, AT).to_json() == {
        "visibilityM": 450,
        "fogFactor": 1.6,
        "fogLevel": "fog",
        "source": "open-meteo",
    }


def test_cache_hit_skips_the_network(monkeypatch):
    calls = stub(monkeypatch, forecast(visibility=700))
    first = fog.get_fog(LAT, LNG, AT)
    # Same ~11 km cell and hour: served from cache.
    second = fog.get_fog(LAT + 0.02, LNG - 0.02, AT + timedelta(minutes=15))
    assert first == second and len(calls) == 1
    assert calls[0] == (13.0, 77.6)  # only the rounded location is sent
    fog.get_fog(LAT, LNG, AT + timedelta(hours=2))  # a different hour is a new lookup
    assert len(calls) == 2


def test_cache_expires_after_30_minutes(monkeypatch):
    calls = stub(monkeypatch, forecast(visibility=700))
    now = [1000.0]
    monkeypatch.setattr(fog.time, "monotonic", lambda: now[0])
    fog.get_fog(LAT, LNG, AT)
    now[0] += 29 * 60
    fog.get_fog(LAT, LNG, AT)
    assert len(calls) == 1
    now[0] += 2 * 60
    fog.get_fog(LAT, LNG, AT)
    assert len(calls) == 2


def test_timeout_falls_back_without_failing(monkeypatch):
    """A real socket that never answers: urlopen must give up after the timeout."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    host, port = server.getsockname()
    monkeypatch.setattr(fog, "OPEN_METEO_URL", f"http://{host}:{port}/v1/forecast")
    monkeypatch.setattr(fog, "TIMEOUT_S", 0.3)
    monkeypatch.setattr(fog, "fetch_forecast", fog.__dict__["_real_fetch_forecast"])
    try:
        started = datetime.now(UTC)
        reading = fog.get_fog(LAT, LNG, AT)
        elapsed = (datetime.now(UTC) - started).total_seconds()
    finally:
        server.close()
    assert reading == fog.FALLBACK and reading.source == "fallback" and reading.fog_factor == 1.0
    assert elapsed < 2


@pytest.mark.parametrize(
    "bad",
    [
        TimeoutError("timed out"),
        ValueError("bad json"),
        {"hourly": {"time": [], "visibility": []}},  # empty
        {"hourly": {"time": ["2026-12-18T23:00"], "visibility": [None]}},  # missing value
        {"hourly": {"time": ["2026-12-25T23:00"], "visibility": [100]}},  # wrong day
        {"oops": True},
    ],
)
def test_any_weather_error_falls_back(monkeypatch, bad):
    stub(monkeypatch, bad)
    assert fog.get_fog(LAT, LNG, AT) == fog.FALLBACK


def test_no_party_location_is_fallback(monkeypatch):
    calls = stub(monkeypatch, forecast(visibility=100))
    assert fog.get_fog(None, None, AT) == fog.FALLBACK and calls == []


def test_override_forces_the_level_without_network(monkeypatch):
    calls = stub(monkeypatch, forecast(visibility=24000))
    monkeypatch.setenv("DEMO_FOG_OVERRIDE", "dense")
    reading = fog.get_fog(LAT, LNG, AT)
    assert reading.to_json() == {"visibilityM": 150, "fogFactor": 1.85, "fogLevel": "dense", "source": "override"}
    assert calls == []
    monkeypatch.setenv("DEMO_FOG_OVERRIDE", "Haze")
    assert fog.get_fog(None, None).fog_level is FogLevel.HAZE  # works even without a party location


def test_unknown_override_is_ignored(monkeypatch):
    stub(monkeypatch, forecast(visibility=24000))
    monkeypatch.setenv("DEMO_FOG_OVERRIDE", "soup")
    assert fog.get_fog(LAT, LNG, AT).source == "open-meteo"
    assert not clock.demo_active()


@pytest.mark.parametrize(("raw", "scale"), [("", 1.0), ("20", 20.0), ("2.5", 2.5), ("0", 1.0), ("-3", 1.0), ("x", 1.0), ("1e9", 1000.0)])
def test_time_scale_parsing(monkeypatch, raw, scale):
    monkeypatch.setenv("DEMO_TIME_SCALE", raw)
    assert clock.time_scale() == scale


def test_time_scale_shrinks_every_trip_duration(monkeypatch):
    assert clock.trip_duration(25) == timedelta(minutes=25)
    monkeypatch.setenv("DEMO_TIME_SCALE", "20")
    assert clock.trip_duration(25) == timedelta(seconds=75)
    assert clock.demo_active() and clock.demo_settings() == {"fogOverride": None, "timeScale": 20.0}
