from typing import Any

from sqlalchemy.orm import Session

from app.constants import CITY_CENTRES
from app.errors import AppError
from app.models import Profile
from app.services.common import distance_km

CITY_RADIUS_KM = 50


def update_profile(db: Session, user_id: str, changes: dict[str, Any]) -> Profile:
    """Apply only the given fields.

    Moving to another city drops the old address and coordinates unless new ones are sent,
    so an order can never go to a stale address or use a wrong travel time.
    """
    profile = db.get_one(Profile, user_id)
    city = changes.get("city") or profile.city
    if city and changes.get("lat") is not None:
        centre = CITY_CENTRES[city]
        if distance_km(changes["lat"], changes["lng"], centre.lat, centre.lng) > CITY_RADIUS_KM:
            raise AppError(
                "INVALID_INPUT",
                f"That location is not in {city}, so delivery times would be wrong.",
                "Choose the city you are in, or leave the exact location out.",
                422,
            )
    if "city" in changes and changes["city"] != profile.city:
        centre = CITY_CENTRES.get(changes["city"])
        profile.address_text = None
        profile.lat = centre.lat if centre else None
        profile.lng = centre.lng if centre else None
    for field, value in changes.items():
        setattr(profile, field, value)
    db.commit()
    return profile
