"""Base (clear-weather) ETA from the party to a home area. Fog is applied separately (fog.py)."""

import math

AVG_SPEED_KMH = 22.0  # city driving at night, signals included
ROAD_FACTOR = 1.35  # roads are longer than straight lines
MIN_ETA_MINUTES = 5
DEFAULT_ETA_MINUTES = 25  # when the party has no location


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def base_eta_minutes(
    party_lat: float | None, party_lng: float | None, home_lat: float, home_lng: float
) -> int:
    if party_lat is None or party_lng is None:
        return DEFAULT_ETA_MINUTES
    km = haversine_km(party_lat, party_lng, home_lat, home_lng) * ROAD_FACTOR
    return max(MIN_ETA_MINUTES, round(km / AVG_SPEED_KMH * 60))
