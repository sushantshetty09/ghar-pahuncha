"""Fog on the way home, from the Open-Meteo forecast API (free, no key).

get_fog() never raises: if the weather can't be fetched it returns a neutral reading
(factor 1.0, source "fallback") so leaving or loading the board never fails because of it.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from .clock import fog_override
from .models import FogLevel

log = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_S = 3.0
CACHE_TTL_S = 30 * 60
#: Failures are cached briefly too, so a weather outage doesn't add 3 s to every board poll.
FALLBACK_TTL_S = 2 * 60
#: Ignore a forecast hour more than this far from the time asked about.
MAX_HOUR_GAP = timedelta(hours=3)
IST = timezone(timedelta(hours=5, minutes=30))
FOG_WEATHER_CODES = {45, 48}  # WMO: fog, depositing rime fog

#: Representative values when a level is forced (demo mode).
LEVEL_PRESETS: dict[FogLevel, tuple[int, float]] = {
    FogLevel.CLEAR: (10000, 1.0),
    FogLevel.HAZE: (3500, 1.1),
    FogLevel.MIST: (1500, 1.25),
    FogLevel.FOG: (700, 1.4),
    FogLevel.DENSE: (150, 1.85),
}


@dataclass(frozen=True)
class FogReading:
    visibility_m: int | None
    fog_factor: float
    fog_level: FogLevel
    source: str  # "open-meteo" | "override" | "fallback"

    def to_json(self) -> dict[str, Any]:
        return {
            "visibilityM": self.visibility_m,
            "fogFactor": self.fog_factor,
            "fogLevel": self.fog_level.value,
            "source": self.source,
        }


FALLBACK = FogReading(visibility_m=None, fog_factor=1.0, fog_level=FogLevel.CLEAR, source="fallback")


def factor_for_visibility(visibility_m: float) -> tuple[float, FogLevel]:
    """Visibility in metres -> (ETA multiplier, level). Bands follow IMD fog categories."""
    if visibility_m > 5000:
        return 1.0, FogLevel.CLEAR
    if visibility_m >= 2000:
        return 1.1, FogLevel.HAZE
    if visibility_m >= 1000:
        return 1.25, FogLevel.MIST
    if visibility_m >= 500:
        return 1.4, FogLevel.FOG
    if visibility_m >= 200:
        return 1.6, FogLevel.FOG
    return 1.85, FogLevel.DENSE


def apply_weather_code(factor: float, level: FogLevel, weather_code: int | None) -> tuple[float, FogLevel]:
    """A reported fog code means at least "fog", even if the visibility model disagrees."""
    if weather_code in FOG_WEATHER_CODES and factor < 1.4:
        return 1.4, FogLevel.FOG
    return factor, level


def fetch_forecast(lat: float, lng: float) -> dict[str, Any]:
    query = urllib.parse.urlencode(
        {
            "latitude": lat,
            "longitude": lng,
            "hourly": "visibility,weather_code",
            "timezone": "Asia/Kolkata",
            "past_days": 1,
            "forecast_days": 2,
        }
    )
    req = urllib.request.Request(f"{OPEN_METEO_URL}?{query}", headers={"User-Agent": "lit-home/1.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res:
        return json.loads(res.read())


_real_fetch_forecast = fetch_forecast


def reading_from_forecast(data: dict[str, Any], at: datetime) -> FogReading:
    hourly = data["hourly"]
    # Hours come back as local Asia/Kolkata times without an offset.
    times = [datetime.fromisoformat(t).replace(tzinfo=IST) for t in hourly["time"]]
    best = min(range(len(times)), key=lambda i: abs(times[i] - at))
    if abs(times[best] - at) > MAX_HOUR_GAP:
        raise ValueError("forecast doesn't cover the requested time")
    visibility = hourly["visibility"][best]
    if visibility is None:
        raise ValueError("no visibility for that hour")
    code = (hourly.get("weather_code") or [None] * len(times))[best]
    factor, level = apply_weather_code(*factor_for_visibility(float(visibility)), code)
    return FogReading(visibility_m=round(float(visibility)), fog_factor=factor, fog_level=level, source="open-meteo")


_cache: dict[tuple[float, float, datetime], tuple[float, FogReading]] = {}
_lock = threading.Lock()


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def get_fog(lat: float | None, lng: float | None, at_time: datetime | None = None) -> FogReading:
    override = fog_override()
    if override is not None:
        visibility, factor = LEVEL_PRESETS[override]
        return FogReading(visibility_m=visibility, fog_factor=factor, fog_level=override, source="override")
    if lat is None or lng is None:
        return FALLBACK

    at = (at_time or datetime.now(UTC)).astimezone(UTC)
    # ~11 km and one hour: fog doesn't change faster than that, and the coarse location
    # is all that leaves our servers.
    key = (round(lat, 1), round(lng, 1), at.replace(minute=0, second=0, microsecond=0))
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]

    try:
        reading = reading_from_forecast(fetch_forecast(key[0], key[1]), at)
        ttl = CACHE_TTL_S
    except Exception as err:  # noqa: BLE001 - weather must never break a request
        log.warning("fog lookup failed, using fallback: %s", err)
        reading, ttl = FALLBACK, FALLBACK_TTL_S

    with _lock:
        _cache[key] = (time.monotonic() + ttl, reading)
    return reading
