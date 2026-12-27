"""The cart: one active cart per user, one restaurant per cart."""

from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Cart, CartItem, Dish, Profile, Restaurant
from app.schemas_commerce import CartAddIn, CartItemOut, CartOut, ReasonOut, WarningOut
from app.services.common import (
    active_cart,
    effective_rules,
    get_dish,
    get_profile,
    invalid,
    not_found,
    restaurant_out,
    rule_warnings,
    travel_minutes,
)
from app.services.guardrails import Rules, check_dish, check_open, dish_allergens, enforce

MAX_QUANTITY = 50


@dataclass(frozen=True)
class CartState:
    """A cart with everything needed to judge it, read fresh from the database."""

    cart: Cart | None
    profile: Profile
    rules: Rules
    restaurant: Restaurant | None
    lines: list[tuple[CartItem, Dish]]

    @property
    def total(self) -> int:
        return sum(dish.price * item.quantity for item, dish in self.lines)

    @property
    def travel(self) -> int | None:
        return travel_minutes(self.profile, self.restaurant) if self.restaurant else None

    @property
    def eta_minutes(self) -> int | None:
        if self.travel is None or not self.lines:
            return None
        return max(dish.prep_minutes for _, dish in self.lines) + self.travel

    @property
    def over_max_total(self) -> bool:
        limit = self.cart.max_total if self.cart else None
        return limit is not None and self.total > limit


def load_state(db: Session, user_id: str, *, lock: bool = False) -> CartState:
    """`lock` keeps the profile, restaurant and dishes unchanged until the transaction ends."""
    profile = get_profile(db, user_id, lock=lock)
    cart = active_cart(db, user_id)
    restaurant, lines = None, []
    if cart and cart.restaurant_id:
        query = (
            select(CartItem, Dish, Restaurant)
            .join(Dish, Dish.id == CartItem.dish_id)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .where(CartItem.cart_id == cart.id)
            .order_by(CartItem.dish_id)
        )
        if lock:
            query = query.with_for_update(read=True, of=[Dish, Restaurant])
        rows = db.execute(query.execution_options(populate_existing=True)).all()
        lines = [(item, dish) for item, dish, _ in rows]
        restaurant = rows[0][2] if rows else None
    return CartState(cart, profile, effective_rules(profile, cart), restaurant, lines)


def check_delivery_area(profile: Profile, restaurant: Restaurant) -> None:
    if profile.city is None:
        raise invalid("Your profile has no delivery city.", "Set your city in the profile first.")
    if profile.city != restaurant.city:
        raise invalid(
            f"{restaurant.name} is in {restaurant.city} and does not deliver to {profile.city}.",
            f"Search for restaurants in {profile.city}.",
        )


def items_out(state: CartState) -> list[CartItemOut]:
    return [
        CartItemOut(
            dish_id=dish.id,
            name=dish.name,
            price=dish.price,
            quantity=item.quantity,
            line_total=dish.price * item.quantity,
            veg_type=dish.veg_type,
            spice_level=dish.spice_level,
            allergens=dish_allergens(dish),
            blocked_reasons=[
                ReasonOut(code=r.code, message=r.message) for r in check_dish(state.rules, dish)
            ],
        )
        for item, dish in state.lines
    ]


def state_warnings(state: CartState) -> list[WarningOut]:
    warnings = rule_warnings(state.rules)
    reasons = [r for _, dish in state.lines for r in check_dish(state.rules, dish)]
    if state.restaurant and (closed := check_open(state.restaurant)):
        reasons.append(closed)
    warnings += [WarningOut(code=r.code, message=r.message) for r in reasons]
    if state.over_max_total:
        warnings.append(
            WarningOut(
                code="OVER_MAX_TOTAL",
                message=f"The items are in the cart, but the total ₹{state.total} is above your "
                f"limit of ₹{state.cart.max_total}, so it cannot be ordered.",
            )
        )
    budget = state.profile.default_budget
    if budget is not None and state.total > budget:
        warnings.append(
            WarningOut(
                code="OVER_DEFAULT_BUDGET",
                message=f"The total ₹{state.total} is above your usual budget of ₹{budget}.",
            )
        )
    return warnings


def view_cart(db: Session, user_id: str) -> CartOut:
    state = load_state(db, user_id)
    return CartOut(
        restaurant=restaurant_out(state.restaurant) if state.restaurant else None,
        items=items_out(state),
        total=state.total,
        eta_minutes=state.eta_minutes,
        avoid_allergens=state.cart.avoid_allergens if state.cart else [],
        max_total=state.cart.max_total if state.cart else None,
        version=state.cart.version if state.cart else 0,
        warnings=state_warnings(state),
    )


def _get_or_create(db: Session, user_id: str) -> Cart:
    if cart := active_cart(db, user_id):
        return cart
    db.add(Cart(user_id=user_id, avoid_allergens=[]))
    try:
        db.commit()
    except IntegrityError:  # a parallel request created it first
        db.rollback()
    return active_cart(db, user_id)


def _lock_and_bump(db: Session, cart: Cart) -> None:
    """Take the cart's row lock by raising its version.

    Changes to one cart therefore run one at a time, and never while it is being ordered.
    """
    changed = db.execute(
        update(Cart)
        .where(Cart.id == cart.id, Cart.status == "active")
        .values(version=Cart.version + 1)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise AppError("CART_CHANGED", "This cart was just ordered.", "View the cart again.", 409)
    db.refresh(cart)


def _get_item(db: Session, cart: Cart, dish_id: str) -> CartItem | None:
    return db.get(CartItem, (cart.id, dish_id), populate_existing=True)


def _has_items(db: Session, cart: Cart) -> bool:
    query = select(CartItem.dish_id).where(CartItem.cart_id == cart.id).limit(1)
    return db.scalar(query) is not None


def remove_item(db: Session, user_id: str, dish_id: str) -> CartOut:
    """Removing is always allowed, even when the dish or restaurant is now blocked."""
    dish = get_dish(db, dish_id)
    cart = active_cart(db, user_id)
    if cart is None or _get_item(db, cart, dish.id) is None:
        raise not_found("That dish in your cart", "View the cart to see its items.")
    _lock_and_bump(db, cart)
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id))
    if not _has_items(db, cart):
        cart.restaurant_id = None
    db.commit()
    return view_cart(db, user_id)


def refill(
    db: Session,
    user_id: str,
    restaurant: Restaurant,
    lines: list[tuple[Dish, int]],
    replace: bool,
    limits: CartAddIn | None = None,
) -> CartOut:
    """Fill the cart with dishes of one restaurant in one step: all of them or none.

    A cart that holds something is only emptied when `replace` is set. Allergies told for this
    cart stay, as everywhere, and every dish is checked against them. `limits` brings more.
    """
    cart = _get_or_create(db, user_id)
    _lock_and_bump(db, cart)
    try:
        if _has_items(db, cart) and not replace:
            raise AppError(
                "CART_NOT_EMPTY",
                "Your cart already has dishes in it.",
                "Ask the user, then retry with replace_cart=true to empty it first.",
                409,
            )
        if limits:
            _apply_limits(cart, limits)
        profile = get_profile(db, user_id)
        enforce(restaurant, [dish for dish, _ in lines], effective_rules(profile, cart))
        check_delivery_area(profile, restaurant)
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = restaurant.id
        db.add_all(CartItem(cart_id=cart.id, dish_id=d.id, quantity=n) for d, n in lines)
        db.commit()
    except AppError:
        db.rollback()
        raise
    return view_cart(db, user_id)


def _apply_limits(cart: Cart, body: CartAddIn) -> bool:
    """Allergens only ever accumulate. max_total is the latest limit the user stated."""
    allergens = list(dict.fromkeys([*cart.avoid_allergens, *body.avoid_allergens]))
    max_total = cart.max_total if body.max_total is None else body.max_total
    changed = (allergens, max_total) != (cart.avoid_allergens, cart.max_total)
    cart.avoid_allergens, cart.max_total = allergens, max_total
    return changed


def add_to_cart(db: Session, user_id: str, body: CartAddIn) -> CartOut:
    if body.quantity == 0 and body.mode == "add":
        raise invalid("quantity must be at least 1.", 'Use mode "set" with 0 to remove a dish.')
    dish = get_dish(db, body.dish_id)
    if body.restaurant_id and body.restaurant_id.upper() != dish.restaurant_id:
        raise invalid(
            f"{dish.name} ({dish.id}) is sold by restaurant {dish.restaurant_id}, "
            "not by the restaurant given.",
            "Use a dish id from that restaurant's menu, or leave restaurant_id out.",
        )
    cart = _get_or_create(db, user_id)
    _lock_and_bump(db, cart)
    limits_changed = _apply_limits(cart, body)
    if body.quantity == 0:
        if limits_changed:
            db.commit()
        else:
            db.rollback()
        return remove_item(db, user_id, dish.id)
    try:
        _put_item(db, user_id, cart, dish, body)
    except AppError:
        # A blocked dish must not lose an allergy or limit the user stated with it.
        if limits_changed:
            db.commit()
        else:
            db.rollback()
        raise
    db.commit()
    return view_cart(db, user_id)


def _put_item(db: Session, user_id: str, cart: Cart, dish: Dish, body: CartAddIn) -> None:
    """All checks come before any write, so a failure leaves the items untouched."""
    profile = get_profile(db, user_id)
    restaurant = db.get_one(Restaurant, dish.restaurant_id)
    in_cart = _get_item(db, cart, dish.id) is not None
    enforce(restaurant, [dish], effective_rules(profile, cart), in_cart=in_cart)
    check_delivery_area(profile, restaurant)

    other_restaurant = cart.restaurant_id not in (None, restaurant.id)
    if other_restaurant and not body.replace_cart:
        raise AppError(
            "RESTAURANT_CONFLICT",
            "Your cart has items from another restaurant.",
            "Ask the user, then retry with replace_cart=true to start a new cart.",
            409,
        )
    replacing = body.replace_cart and other_restaurant
    item = None if replacing else _get_item(db, cart, dish.id)
    quantity = body.quantity + (item.quantity if item and body.mode == "add" else 0)
    if quantity > MAX_QUANTITY:
        raise invalid(
            f"That would make {quantity} of {dish.name}; the limit is {MAX_QUANTITY}.",
            "Use a smaller quantity.",
        )
    if replacing:
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = restaurant.id
    if item:
        item.quantity = quantity
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
