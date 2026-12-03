from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agent.runner import run_agent
from app.api.objects import get_ontology
from app.config import get_settings
from app.llm import get_provider
from app.llm.base import Message

router = APIRouter(prefix="/agent", tags=["agent"])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatBody(BaseModel):
    message: str = Field(min_length=1, examples=["SUP-EVA-1 납품이 5일 늦으면 어떤 주문이 위험해?"])
    history: list[Turn] = []


@router.post("/chat")
async def chat(body: ChatBody) -> dict:
    """Ask the operations agent a question. Returns the answer plus the tool trace."""
    history = [Message(role=t.role, content=t.content) for t in body.history]
    provider = get_provider(get_settings())
    result = await run_agent(provider, get_ontology(), body.message, history)
    return asdict(result) | {"provider": provider.name}
