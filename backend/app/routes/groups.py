"""Thin routes of group orders. Every rule lives in app/services/group*.py."""

from fastapi import APIRouter

from app.deps import Auth, Db, RawToken
from app.schemas_commerce import MenuOut, PlaceIn, PlaceOut
from app.schemas_groups import (
    FriendJoined,
    FriendRulesIn,
    GroupCreated,
    GroupIn,
    GroupItemIn,
    GroupOut,
    GroupPreviewOut,
    GroupSummary,
    JoinIn,
    LinkIn,
    LinkOut,
)
from app.services import group_checkout, group_items, groups

router = APIRouter(prefix="/api")


# --- The host, with the normal login ---


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, auth: Auth, db: Db) -> GroupCreated:
    return groups.create_group(db, auth.user.id, body)


@router.get("/groups")
def list_groups(auth: Auth, db: Db) -> list[GroupSummary]:
    return groups.list_groups(db, auth.user.id)


@router.get("/groups/{group_id}")
def view_group(group_id: str, auth: Auth, db: Db) -> GroupOut:
    return groups.view_as_host(db, auth.user.id, group_id)


@router.delete("/groups/{group_id}")
def close_group(group_id: str, auth: Auth, db: Db) -> GroupOut:
    return groups.close_group(db, auth.user.id, group_id)


@router.post("/groups/{group_id}/link")
def new_link(group_id: str, body: LinkIn, auth: Auth, db: Db) -> GroupCreated:
    return groups.new_link(db, auth.user.id, group_id, body)


@router.delete("/groups/{group_id}/link")
def revoke_link(group_id: str, auth: Auth, db: Db) -> GroupOut:
    return groups.revoke_link(db, auth.user.id, group_id)


@router.delete("/groups/{group_id}/members/{member_id}")
def remove_member(group_id: str, member_id: str, auth: Auth, db: Db) -> GroupOut:
    return groups.remove_member(db, auth.user.id, group_id, member_id)


@router.get("/groups/{group_id}/menu")
def host_menu(group_id: str, auth: Auth, db: Db) -> MenuOut:
    return group_items.menu(db, *groups.host_group(db, auth.user.id, group_id))


@router.post("/groups/{group_id}/items")
def host_adds(group_id: str, body: GroupItemIn, auth: Auth, db: Db) -> GroupOut:
    return group_items.put_item(db, *groups.host_group(db, auth.user.id, group_id), body)


@router.delete("/groups/{group_id}/items/{member_id}/{dish_id}")
def host_removes(group_id: str, member_id: str, dish_id: str, auth: Auth, db: Db) -> GroupOut:
    """The host may remove anybody's dish."""
    group, host = groups.host_group(db, auth.user.id, group_id)
    return group_items.remove_item(db, group, host, member_id, dish_id)


@router.post("/groups/{group_id}/preview")
def preview(group_id: str, auth: Auth, db: Db) -> GroupPreviewOut:
    return group_checkout.preview(db, auth.user.id, group_id)


@router.post("/groups/{group_id}/orders")
def place(group_id: str, body: PlaceIn, auth: Auth, db: Db) -> PlaceOut:
    return group_checkout.place(db, auth.user.id, group_id, body.confirmation_id)


# --- Friends. The bearer token is the link's secret until they join, then their own ---


@router.get("/friend/link")
def open_link(token: RawToken, db: Db) -> LinkOut:
    return groups.open_link(db, token)


@router.post("/friend/join", status_code=201)
def join(body: JoinIn, token: RawToken, db: Db) -> FriendJoined:
    return groups.join(db, token, body)


@router.get("/friend/group")
def view_as_friend(token: RawToken, db: Db) -> GroupOut:
    return groups.view_as_friend(db, token)


@router.put("/friend/me")
def change_rules(body: FriendRulesIn, token: RawToken, db: Db) -> GroupOut:
    return groups.change_rules(db, token, body)


@router.get("/friend/menu")
def friend_menu(token: RawToken, db: Db) -> MenuOut:
    return group_items.menu(db, *groups.friend_group(db, token))


@router.post("/friend/items")
def friend_adds(body: GroupItemIn, token: RawToken, db: Db) -> GroupOut:
    return group_items.put_item(db, *groups.friend_group(db, token), body)


@router.delete("/friend/items/{dish_id}")
def friend_removes(dish_id: str, token: RawToken, db: Db) -> GroupOut:
    """Only the friend's own."""
    group, friend = groups.friend_group(db, token)
    return group_items.remove_item(db, group, friend, friend.id, dish_id)
