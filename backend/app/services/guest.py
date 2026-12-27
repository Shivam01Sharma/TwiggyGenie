"""What a guest takes along to an account that already exists."""

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.errors import AppError
from app.schemas_commerce import CartAddIn
from app.services.cart import load_state, refill


def bring_cart(db: Session, guest_id: str, user_id: str) -> bool | None:
    """Copies the guest's cart into the account. None if there was nothing to bring.

    The account's own cart is never emptied, and its city, diet and allergies are checked again.
    Allergies and the limit that were told as a guest keep counting for this cart.
    """
    state = load_state(db, guest_id)
    if not state.lines:
        return None
    lines = [(dish, item.quantity) for item, dish in state.lines]
    try:
        limits = CartAddIn(
            dish_id=lines[0][0].id,
            avoid_allergens=[*state.profile.allergens, *state.cart.avoid_allergens],
            max_total=state.cart.max_total,
        )
        refill(db, user_id, state.restaurant, lines, replace=False, limits=limits)
    except (
        AppError,
        ValidationError,
    ):
        return False  # the login has worked, and the cart must not spoil it
    return True
