from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.schemas.common import DbId
from app.schemas.vehicle import DashboardSummary
from app.services import inventory_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(
    session: SessionDep,
    dealership_id: Annotated[DbId | None, Query(description="Omit for all dealerships")] = None,
):
    """Aging overview of cars currently in stock: counts, value, age bands, and how many
    aging cars still have no action planned."""
    return inventory_service.dashboard_summary(session, dealership_id)
