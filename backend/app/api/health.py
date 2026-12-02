import asyncio

from fastapi import APIRouter

from app.db import graph, postgres

router = APIRouter(tags=["health"])

CHECK_TIMEOUT_S = 3.0


async def _check(name: str, probe) -> tuple[str, str]:
    try:
        await asyncio.wait_for(probe(), timeout=CHECK_TIMEOUT_S)
        return name, "ok"
    except Exception as exc:  # noqa: BLE001 - health must always answer, never crash
        return name, f"error: {type(exc).__name__}"


@router.get("/health")
async def health() -> dict:
    """Checks both stores concurrently; one slow store cannot block the other."""
    results = dict(
        await asyncio.gather(_check("postgres", postgres.ping), _check("neo4j", graph.ping))
    )
    status = "ok" if all(v == "ok" for v in results.values()) else "degraded"
    return {"status": status, "checks": results}
