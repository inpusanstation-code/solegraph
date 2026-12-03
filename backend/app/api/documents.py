from fastapi import APIRouter, Query

from app.rag import store

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("/search")
async def search(q: str, k: int = Query(4, description="1-20")) -> dict:
    """Find the manual / SOP sections most relevant to a question."""
    return {"query": q, "results": await store.search(q, k)}
