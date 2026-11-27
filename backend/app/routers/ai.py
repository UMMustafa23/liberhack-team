"""AI endpoints. /chat is generic; /analyze-item shows the pattern for an
AI feature that uses your own data (this is usually what wins judges over)."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from ..ai import AIError, ask_ai, ask_ai_json
from ..auth import get_current_user
from ..db import get_session
from ..models import Item, User

router = APIRouter(prefix="/api/ai", tags=["ai"])

# Change this once you know the topic, e.g. "You are a recycling coach for Burgas residents..."
APP_SYSTEM_PROMPT = "You are the assistant inside our hackathon app. Be concise and practical."


class ChatIn(BaseModel):
    message: str


class ChatOut(BaseModel):
    reply: str


@router.post("/chat", response_model=ChatOut)
async def chat(data: ChatIn, user: User = Depends(get_current_user)):
    try:
        reply = await ask_ai(data.message, system=APP_SYSTEM_PROMPT)
    except AIError as e:
        raise HTTPException(502, str(e))
    return ChatOut(reply=reply)


@router.post("/analyze-item/{item_id}")
async def analyze_item(item_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    item = session.get(Item, item_id)
    if not item or item.owner_id != user.id:
        raise HTTPException(404, "Item not found")
    prompt = (
        f"Title: {item.title}\nDescription: {item.description}\nCategory: {item.category}\n\n"
        'Return JSON: {"summary": "<one sentence>", "tags": ["<tag>", ...]}'
    )
    try:
        return await ask_ai_json(prompt, system=APP_SYSTEM_PROMPT)
    except AIError as e:
        raise HTTPException(502, str(e))
