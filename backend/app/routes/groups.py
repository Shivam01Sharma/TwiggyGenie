"""Thin routes of group orders. Every rule lives in app/services/group*.py."""

from fastapi import APIRouter

from app.deps import Auth, Db
from app.schemas_groups import GroupCreated, GroupIn, GroupOut, GroupSummary, LinkIn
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
