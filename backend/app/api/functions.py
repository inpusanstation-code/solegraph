from datetime import date

from fastapi import APIRouter, Query

from app.functions import analytics
from app.seed.generate import TODAY

DEFAULT_SINCE = date(2026, 11, 1)

router = APIRouter(prefix="/functions", tags=["functions"])


@router.get("/supplier-delay-impact")
async def supplier_delay_impact(supplier_id: str, delay_days: int = Query(5)) -> dict:
    """SC-1: if this supplier's open deliveries arrive `delay_days` late, which
    customer orders are at risk?"""
    return await analytics.supplier_delay_impact(supplier_id, delay_days)


@router.get("/defect-root-cause")
async def defect_root_cause(
    defect_type: str,
    since: date = DEFAULT_SINCE,
    until: date = TODAY,
) -> dict:
    """SC-2: which lots, suppliers and machines are over-represented among
    orders with this defect type in the period?"""
    return await analytics.defect_root_cause(defect_type, since, until)
