"""Road distance and drive-time matrix.

The matrix comes from OpenStreetMap road data via the OSRM ``table`` service and is cached
in ``osrm_matrix.json`` (committed), so the app never calls the internet at runtime.
If the cache does not match the points (e.g. a different seed), it falls back to
great-circle distance x 1.3 at 55 km/h and says so in ``matrix_source``.
HGV drive times are taken as OSRM car times x 1.18 (tankers are slower; assumption).
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path

log = logging.getLogger(__name__)
CACHE = Path(__file__).with_name("osrm_matrix.json")
HGV_FACTOR = 1.18


def _key(points: list[tuple[float, float]]) -> str:
    return hashlib.sha1(json.dumps([[round(a, 5), round(b, 5)] for a, b in points]).encode()).hexdigest()


def _fallback(points: list[tuple[float, float]]) -> tuple[list[list[float]], list[list[float]]]:
    def hav(a, b):
        lat1, lon1 = map(math.radians, a)
        lat2, lon2 = map(math.radians, b)
        h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
        return 2 * 6371.0 * math.asin(math.sqrt(h))

    dist = [[round(hav(a, b) * 1.3, 2) for b in points] for a in points]
    time = [[round(d / 55 * 60, 1) for d in row] for row in dist]
    return dist, time


def fetch_osrm(points: list[tuple[float, float]], timeout: float = 30.0) -> tuple[list, list]:
    import httpx

    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    url = f"https://router.project-osrm.org/table/v1/driving/{coords}?annotations=distance,duration"
    r = httpx.get(url, timeout=timeout, headers={"User-Agent": "cryoroute-demo/0.1"})
    r.raise_for_status()
    body = r.json()
    dist = [[round((x or 0) / 1000, 2) for x in row] for row in body["distances"]]
    time = [[round((x or 0) / 60 * HGV_FACTOR, 1) for x in row] for row in body["durations"]]
    return dist, time


def load_matrix(points: list[tuple[float, float]]) -> tuple[list[list[float]], list[list[float]], str]:
    key = _key(points)
    if CACHE.exists():
        cached = json.loads(CACHE.read_text())
        if cached.get("key") == key:
            return cached["dist_km"], cached["time_min"], "OpenStreetMap roads (OSRM), HGV time x1.18"
    log.warning("road matrix cache miss: using great-circle fallback")
    d, t = _fallback(points)
    return d, t, "great-circle x1.3 at 55 km/h (fallback)"


def refresh_cache(points: list[tuple[float, float]]) -> None:
    dist, time = fetch_osrm(points)
    CACHE.write_text(json.dumps({"key": _key(points), "dist_km": dist, "time_min": time}))
