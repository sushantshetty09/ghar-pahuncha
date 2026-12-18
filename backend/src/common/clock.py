"""Trip time, in one place, so the overdue checker and the API share one clock.

Demo mode (DEMO_TIME_SCALE) speeds trips up for recording. It's off unless the variable is set.
"""

from __future__ import annotations

import os
from datetime import timedelta

from .models import FogLevel

#: Upper bound so a typo can't make trips last microseconds.
MAX_TIME_SCALE = 1000.0


def time_scale() -> float:
    """DEMO_TIME_SCALE=20 makes a 25-minute trip take 75 seconds. Defaults to 1 (real time)."""
    raw = os.environ.get("DEMO_TIME_SCALE", "").strip()
    try:
        value = float(raw)
    except ValueError:
        return 1.0
    return min(value, MAX_TIME_SCALE) if value > 1 else 1.0


def trip_duration(minutes: float) -> timedelta:
    """Real-world trip minutes -> how long the trip actually takes (shorter in demo mode)."""
    return timedelta(minutes=minutes) / time_scale()


def fog_override() -> FogLevel | None:
    """DEMO_FOG_OVERRIDE=dense forces that fog level instead of real weather."""
    raw = os.environ.get("DEMO_FOG_OVERRIDE", "").strip().lower()
    try:
        return FogLevel(raw) if raw else None
    except ValueError:
        return None


def demo_active() -> bool:
    return fog_override() is not None or time_scale() > 1


def demo_settings() -> dict:
    override = fog_override()
    return {"fogOverride": override.value if override else None, "timeScale": time_scale()}


def story_minutes(delta: timedelta) -> float:
    """How many real-world minutes a span of (possibly sped-up) trip time stands for."""
    return delta.total_seconds() * time_scale() / 60
