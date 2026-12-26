"""Thin routes of group orders. Every rule lives in app/services/group*.py."""

from fastapi import APIRouter

from app.deps import Auth, Db, RawToken
from app.schemas_groups import (
    FriendJoined,
    FriendRulesIn,
    GroupCreated,
    GroupIn,
    GroupOut,
    GroupSummary,
    JoinIn,
    LinkIn,
    LinkOut,
)
from app.services import groups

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
