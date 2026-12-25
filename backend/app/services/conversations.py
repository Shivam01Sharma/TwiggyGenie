"""Saved chat history, per user.

Rows are written once per finished turn. Besides the messages, each turn ends with a "state" row:
the allergies and limit stated so far, and the preview that is waiting for a yes.
"""

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Conversation, Message
from app.services.common import is_id, not_found

FULL_TURNS = 2  # recent turns keep their tool calls; older ones keep only what was said
MAX_TURNS = 12
MAX_ROWS = 400


@dataclass
class ChatState:
    avoid: list[str] = field(default_factory=list)
    max_total: int | None = None
    # The confirmation id shown at the end of the latest turn, and whether it is the second one.
    pending_id: str | None = None
    pending_stage: int = 1
    # The latest turn was stopped from leaving the cart's restaurant, so the user was asked.
    switch_asked: bool = False
    # How many the user asked for while no dish was chosen yet, and for how many turns it waited.
    quantity: int | None = None
    quantity_age: int = 0


def open_conversation(db: Session, user_id: str, conversation_id: str | None) -> str:
    if conversation_id is None:
        conversation = Conversation(user_id=user_id)
        db.add(conversation)
        db.commit()
        return conversation.id
    owned = is_id(conversation_id) and db.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )
    if not owned:
        raise not_found("Conversation", "Leave conversation_id out to start a new one.")
    return conversation_id


def load(db: Session, conversation_id: str) -> tuple[list[dict[str, Any]], ChatState]:
    """History in the LLM's message format, and the latest state."""
    rows = db.execute(
        select(Message.role, Message.content)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(MAX_ROWS)
    ).all()
    state: ChatState | None = None
    turns: list[list[dict[str, Any]]] = []
    for role, content in reversed(rows):
        if role == "state":
            state = ChatState(**json.loads(content))
        elif role == "user":
            turns.append([{"role": "user", "content": content}])
        elif turns:  # rows cut off from their user message are dropped
            turns[-1].append(json.loads(content))
    turns = turns[-MAX_TURNS:]
    history: list[dict[str, Any]] = []
    for age, turn in zip(range(len(turns), 0, -1), turns, strict=True):
        if age > FULL_TURNS:
            said = [m for m in turn if m["role"] != "tool" and not m.get("tool_calls")]
            turn = said if len(said) > 1 else turn[:1]
        history += turn
    return history, state or ChatState()


def save_turn(
    db: Session, conversation_id: str, messages: list[dict[str, Any]], state: ChatState
) -> None:
    for message in messages:
        plain = message["role"] == "user"
        content = message["content"] if plain else json.dumps(message, ensure_ascii=False)
        db.add(Message(conversation_id=conversation_id, role=message["role"], content=content))
        db.flush()  # one by one, so ids follow the order of the conversation
    db.add(
        Message(conversation_id=conversation_id, role="state", content=json.dumps(asdict(state)))
    )
    db.commit()
