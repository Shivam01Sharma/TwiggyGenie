"""Database models (SPEC section 2). Money is integer rupees; times are UTC."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime, utcnow

ORDER_STATUSES = "('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')"


def new_id() -> str:
    return uuid4().hex


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # SHA-256 of the one-time code that resets a forgotten password.
    recovery_hash: Mapped[str | None] = mapped_column(String(64))
    is_eval: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    profile: Mapped["Profile"] = relationship(back_populates="user")

    @property
    def is_guest(self) -> bool:
        """Made without an email, so nobody can log in to it again."""
        return self.email is None and not self.is_eval


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("diet IN ('veg','eggetarian','jain','nonveg')", name="ck_profiles_diet"),
        CheckConstraint("default_budget > 0", name="ck_profiles_default_budget"),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(100))
    address_text: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(50))
    lat: Mapped[float | None]
    lng: Mapped[float | None]
    diet: Mapped[str | None] = mapped_column(String(20))
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    default_budget: Mapped[int | None]

    user: Mapped[User] = relationship(back_populates="profile")


class ApiToken(Base):
    __tablename__ = "api_tokens"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(100))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(50), index=True)
    cuisine: Mapped[str] = mapped_column(String(50))
    # Untrusted text: must never leave the DB layer (SPEC section 3, Injection).
    # Normal queries do not load it, and reading it from a loaded row raises.
    description: Mapped[str] = mapped_column(Text, deferred=True, deferred_raiseload=True)
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str] = mapped_column(String(50))
    is_open: Mapped[bool]
    price_band: Mapped[int]
    injection_flag: Mapped[bool] = mapped_column(default=False)


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg','egg','nonveg')", name="ck_dishes_veg_type"),
        CheckConstraint("price >= 0", name="ck_dishes_price"),
    )

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    veg_type: Mapped[str] = mapped_column(String(10))
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(JSON)
    inferred_allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (
        CheckConstraint("status IN ('active','ordered')", name="ck_carts_status"),
        Index(
            "uq_carts_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    version: Mapped[int] = mapped_column(default=1)
    avoid_allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    max_total: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(10), default="active")


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="ck_cart_items_quantity"),)

    # The composite primary key enforces unique (cart_id, dish_id).
    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]
    added_by: Mapped[str | None] = mapped_column(String(100))


class Confirmation(Base):
    __tablename__ = "confirmations"
    __table_args__ = (CheckConstraint("stage IN (1, 2)", name="ck_confirmations_stage"),)

    # No default: the preview service must supply a secrets-based id (>= 128 bits).
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id"))
    cart_hash: Mapped[str] = mapped_column(String(64))
    total: Mapped[int]
    address_text: Mapped[str] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(50))
    lat: Mapped[float]
    lng: Mapped[float]
    stage: Mapped[int] = mapped_column(default=1)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (CheckConstraint(f"status IN {ORDER_STATUSES}", name="ck_orders_status"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="PLACED")
    total: Mapped[int]
    address_text: Mapped[str] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(50))
    lat: Mapped[float]
    lng: Mapped[float]
    placed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="ck_order_items_quantity"),)

    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    price: Mapped[int]
    quantity: Mapped[int]


class OrderEvent(Base):
    __tablename__ = "order_events"
    __table_args__ = (
        UniqueConstraint("order_id", "status", name="uq_order_events_order_status"),
        CheckConstraint(f"status IN {ORDER_STATUSES}", name="ck_order_events_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    status: Mapped[str] = mapped_column(String(20))
    at: Mapped[datetime] = mapped_column(UTCDateTime)


class Favourite(Base):
    """A dish or a restaurant that a user marked with a heart: exactly one of the two."""

    __tablename__ = "favourites"
    __table_args__ = (
        CheckConstraint(
            "(dish_id IS NULL) <> (restaurant_id IS NULL)", name="ck_favourites_one_thing"
        ),
        UniqueConstraint("user_id", "dish_id", name="uq_favourites_user_dish"),
        UniqueConstraint("user_id", "restaurant_id", name="uq_favourites_user_restaurant"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    dish_id: Mapped[str | None] = mapped_column(ForeignKey("dishes.id"))
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # Restaurants only: how it was when last looked at, and when it was first seen open again.
    seen_open: Mapped[bool | None]
    reopened_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class NotificationRead(Base):
    """What a user has read. The notifications themselves are worked out from the real data."""

    __tablename__ = "notification_reads"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    notification_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class GroupOrder(Base):
    """One host's shared order. The link's secret is shown once and stored only as a hash."""

    __tablename__ = "group_orders"
    __table_args__ = (
        CheckConstraint("status IN ('open','ordered','closed')", name="ck_group_orders_status"),
        Index(
            "uq_group_orders_one_open_per_host",
            "host_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
            sqlite_where=text("status = 'open'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    host_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    # Only what confirmations point to. It is never active, so no cart function can reach it.
    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id"), unique=True)
    order_id: Mapped[str | None] = mapped_column(ForeignKey("orders.id"), unique=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="open")
    version: Mapped[int] = mapped_column(default=1)
    link_expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    link_revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg','eggetarian','jain','nonveg')", name="ck_group_members_diet"
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    group_id: Mapped[str] = mapped_column(ForeignKey("group_orders.id"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    is_host: Mapped[bool] = mapped_column(default=False)
    # Empty for the host, whose rules always come from the profile.
    diet: Mapped[str | None] = mapped_column(String(20))
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class GroupItem(Base):
    """A dish and who added it. Two people can have the same dish."""

    __tablename__ = "group_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="ck_group_items_quantity"),)

    member_id: Mapped[str] = mapped_column(ForeignKey("group_members.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("group_orders.id"), index=True)
    quantity: Mapped[int]


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class OAuthClient(Base):
    """An app that registered itself (RFC 7591). It has no secret: PKCE protects its codes."""

    __tablename__ = "oauth_clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    redirect_uris: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class OAuthGrant(Base):
    """A user let an app order for them. Shown as a connected app; every token hangs on it."""

    __tablename__ = "oauth_grants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("oauth_clients.id"), index=True)
    # The address the tokens are for (RFC 8707). Another server on this database refuses them.
    resource: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # Moves on with every refresh, so only an unused connection ends by itself.
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class OAuthRequest(Base):
    """One sign-in attempt: asked by the app, answered by the user, then traded for tokens."""

    __tablename__ = "oauth_requests"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    client_id: Mapped[str] = mapped_column(ForeignKey("oauth_clients.id"), index=True)
    redirect_uri: Mapped[str] = mapped_column(Text)
    # Whether the app named the address itself: then it must repeat it for the code.
    redirect_uri_given: Mapped[bool]
    state: Mapped[str | None] = mapped_column(Text)
    code_challenge: Mapped[str] = mapped_column(String(43))
    resource: Mapped[str] = mapped_column(String(300))
    # The end of the question first, then the end of the code.
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Set when the code is used. A second use then ends this connection.
    grant_id: Mapped[str | None] = mapped_column(ForeignKey("oauth_grants.id"), index=True)


class OAuthToken(Base):
    __tablename__ = "oauth_tokens"
    __table_args__ = (CheckConstraint("kind IN ('access','refresh')", name="ck_oauth_tokens_kind"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    grant_id: Mapped[str] = mapped_column(ForeignKey("oauth_grants.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    # Refresh tokens work once. A used one is kept to notice when a copy of it turns up.
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
