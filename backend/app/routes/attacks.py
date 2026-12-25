"""The public "Try to break it" page. No login: every attack makes its own test user."""

from fastapi import APIRouter, Request

from app.client_ip import client_ip
from app.schemas import AttackInfo, AttackOut
from app.services import attacks

router = APIRouter(prefix="/api")


@router.get("/attacks")
def list_attacks() -> list[AttackInfo]:
    return attacks.list_attacks()


@router.post("/attacks/{attack_id}")
async def run_attack(attack_id: str, request: Request) -> AttackOut:
    attacks.check_rate(client_ip(request))
    # This server's own port, from the socket and never from a header (as in routes/chat.py).
    url = f"http://127.0.0.1:{request.scope['server'][1]}/mcp"
    return await attacks.run_attack(attack_id, url)
