from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import PathId, SessionDep
from app.schemas.common import DbId, Page
from app.schemas.vehicle import (
    VehicleChangeRead,
    VehicleDetail,
    VehicleListParams,
    VehicleSummary,
    VehicleUpdate,
)
from app.services import inventory_service

router = APIRouter(prefix="/vehicles", tags=["vehicles"])

# 17 letters/digits; case-insensitive (normalised to upper case)
Vin = Annotated[str, Path(min_length=17, max_length=17, pattern="^[A-Za-z0-9]{17}$", examples=["EF916C5NX79KD5GYF"])]
EditorId = Annotated[
    DbId | None, Query(description="The manager making the edit, shown in the change history")
]


@router.get("", response_model=Page[VehicleSummary])
def list_vehicles(session: SessionDep, params: Annotated[VehicleListParams, Query()]):
    """List cars with search (`q`), filters, ordering (`sort_by`, `order`) and pagination."""
    return inventory_service.list_vehicles(session, params)


@router.get("/by-vin/{vin}", response_model=VehicleDetail)
def get_vehicle_by_vin(session: SessionDep, vin: Vin):
    """Car detail looked up by VIN (case-insensitive). Same response as GET /vehicles/{vehicle_id}."""
    return inventory_service.get_vehicle_by_vin(session, vin)


@router.patch("/by-vin/{vin}", response_model=VehicleDetail)
def update_vehicle_by_vin(
    session: SessionDep, vin: Vin, body: VehicleUpdate, manager_id: EditorId = None
):
    """Edit a car looked up by VIN (case-insensitive). Same body and rules as PATCH /vehicles/{vehicle_id}."""
    return inventory_service.update_vehicle_by_vin(session, vin, body, manager_id)


@router.get("/{vehicle_id}", response_model=VehicleDetail)
def get_vehicle(session: SessionDep, vehicle_id: PathId):
    """Car detail, including its dealership and planned actions (newest first)."""
    return inventory_service.get_vehicle(session, vehicle_id)


@router.patch("/{vehicle_id}", response_model=VehicleDetail)
def update_vehicle(
    session: SessionDep, vehicle_id: PathId, body: VehicleUpdate, manager_id: EditorId = None
):
    """Edit a car. Only the fields sent are changed."""
    return inventory_service.update_vehicle(session, vehicle_id, body, manager_id)


@router.get("/{vehicle_id}/changes", response_model=list[VehicleChangeRead])
def vehicle_changes(session: SessionDep, vehicle_id: PathId):
    """Edit history of one car, newest first: which fields changed, from what to what,
    when, and by whom if `manager_id` was sent with the edit."""
    return inventory_service.vehicle_changes(session, vehicle_id)
