"""Fixed reference data. City centres sit inside each city's restaurant bounds."""

from typing import NamedTuple


class CityCentre(NamedTuple):
    address_text: str
    lat: float
    lng: float


CITY_CENTRES: dict[str, CityCentre] = {
    "Bengaluru": CityCentre("City Centre, Bengaluru", 12.9716, 77.5946),
    "Mumbai": CityCentre("City Centre, Mumbai", 19.0760, 72.8777),
    "Delhi": CityCentre("City Centre, Delhi", 28.6139, 77.2090),
    "Hyderabad": CityCentre("City Centre, Hyderabad", 17.3850, 78.4867),
    "Chennai": CityCentre("City Centre, Chennai", 13.0827, 80.2707),
    "Pune": CityCentre("City Centre, Pune", 18.5204, 73.8567),
}

# Of a test user without a city. The dataset's first restaurant and dish (R001, D0001) are here.
DEFAULT_CITY = "Bengaluru"

_CITY_BY_KEY = {name.casefold(): name for name in CITY_CENTRES} | {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "madras": "Chennai",
    "poona": "Pune",
}


def normalise_city(value: str) -> str:
    city = _CITY_BY_KEY.get(" ".join(value.split()).casefold())
    if city is None:
        raise ValueError(f"unknown city; use one of: {', '.join(CITY_CENTRES)}")
    return city
