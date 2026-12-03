from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.actions import service
from app.api.objects import get_ontology

router = APIRouter(prefix="/actions", tags=["actions"])


class ProposeBody(BaseModel):
    parameters: dict[str, Any]
    proposed_by: str = Field(min_length=1, examples=["kim.qa"])
    note: str | None = None


class DecideBody(BaseModel):
    decided_by: str = Field(min_length=1, examples=["lee.manager"])
    note: str | None = None


@router.post("/{action_type}", status_code=201)
async def propose(action_type: str, body: ProposeBody) -> dict:
    """Propose a change. Nothing is changed until someone approves it."""
    return await service.propose(
        get_ontology(), action_type, body.parameters, body.proposed_by, body.note
    )


@router.get("")
async def list_actions(
    status: str | None = None, limit: int = Query(50, ge=1, le=500)
) -> list[dict]:
    return await service.list_actions(status, limit)


@router.get("/{action_id:int}")
async def get_action(action_id: int) -> dict:
    return await service.get(action_id)


@router.post("/{action_id:int}/approve")
async def approve(action_id: int, body: DecideBody) -> dict:
    return await service.approve(get_ontology(), action_id, body.decided_by)


@router.post("/{action_id:int}/reject")
async def reject(action_id: int, body: DecideBody) -> dict:
    return await service.reject(action_id, body.decided_by, body.note)
