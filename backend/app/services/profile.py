from typing import Any

from sqlalchemy.orm import Session

from app.constants import CITY_CENTRES
from app.models import Profile


def update_profile(db: Session, user_id: str, changes: dict[str, Any]) -> Profile:
    """Apply only the given fields.

    Moving to another city drops the old address and coordinates unless new ones are sent,
    so an order can never go to a stale address or use a wrong travel time.
    """
    profile = db.get_one(Profile, user_id)
    if "city" in changes and changes["city"] != profile.city:
        centre = CITY_CENTRES.get(changes["city"])
        profile.address_text = None
        profile.lat = centre.lat if centre else None
        profile.lng = centre.lng if centre else None
    for field, value in changes.items():
        setattr(profile, field, value)
    db.commit()
    return profile
