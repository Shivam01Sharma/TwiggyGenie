"""The weather in a delivery city now, from Open-Meteo (no key; CC BY 4.0, so the page names it).

Only the city centre is sent, never a user's address. The weather is an extra: any failure means
None, quickly, and nobody waits for the same failure again for a while.
"""

import logging
import time
from dataclasses import dataclass
from threading import Lock

import httpx2

from app.constants import CITY_CENTRES

logger = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
FIELDS = "temperature_2m,apparent_temperature,weather_code"
TIMEOUT_SECONDS = 2.0
KEEP_SECONDS = 30 * 60
KEEP_FAILURE_SECONDS = 3 * 60
HOT_FROM, COLD_UP_TO = 33, 17  # °C, as it feels
# WMO codes: drizzle, rain, showers, thunderstorms.
_RAIN = {*range(51, 68), *range(80, 83), *range(95, 100)}


@dataclass(frozen=True)
class Weather:
    temperature: int
    kind: str  # rain, hot, cold or mild


_kept: dict[str, tuple[float, Weather | None]] = {}
_locks = {city: Lock() for city in CITY_CENTRES}


def _read(current: dict) -> Weather:
    feels = float(current["apparent_temperature"])
    if int(current["weather_code"]) in _RAIN:
        kind = "rain"
    elif feels >= HOT_FROM:
        kind = "hot"
    elif feels <= COLD_UP_TO:
        kind = "cold"
    else:
        kind = "mild"
    return Weather(round(float(current["temperature_2m"])), kind)


def _fetch(city: str) -> Weather:
    centre = CITY_CENTRES[city]
    query = {"latitude": centre.lat, "longitude": centre.lng, "current": FIELDS}
    response = httpx2.get(URL, params=query, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return _read(response.json()["current"])


def weather_in(city: str | None) -> Weather | None:
    if city not in CITY_CENTRES:
        return None
    with _locks[city]:  # one request per city, however many people open the page
        until, weather = _kept.get(city, (0.0, None))
        if time.monotonic() < until:
            return weather
        try:
            weather, keep = _fetch(city), KEEP_SECONDS
        except (httpx2.HTTPError, KeyError, TypeError, ValueError) as exc:
            logger.warning("no weather for %s (%s)", city, type(exc).__name__)
            weather, keep = None, KEEP_FAILURE_SECONDS
        _kept[city] = (time.monotonic() + keep, weather)
        return weather


def forget() -> None:
    _kept.clear()
