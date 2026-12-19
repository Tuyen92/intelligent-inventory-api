from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import SessionDep
from app.schemas.common import Page
from app.schemas.vehicle import VehicleDetail, VehicleListParams, VehicleSummary, VehicleUpdate
from app.services import inventory_service

router = APIRouter(prefix="/vehicles", tags=["vehicles"])

VehicleId = Annotated[int, Path(ge=1)]
# 17 letters/digits; case-insensitive (normalised to upper case)
Vin = Annotated[str, Path(min_length=17, max_length=17, pattern="^[A-Za-z0-9]{17}$", examples=["EF916C5NX79KD5GYF"])]


@router.get("", response_model=Page[VehicleSummary])
def list_vehicles(session: SessionDep, params: Annotated[VehicleListParams, Query()]):
    """List cars with search (`q`), filters, ordering (`sort_by`, `order`) and pagination."""
    return inventory_service.list_vehicles(session, params)


@router.get("/by-vin/{vin}", response_model=VehicleDetail)
def get_vehicle_by_vin(session: SessionDep, vin: Vin):
    """Car detail looked up by VIN (case-insensitive). Same response as GET /vehicles/{vehicle_id}."""
    return inventory_service.get_vehicle_by_vin(session, vin)


@router.patch("/by-vin/{vin}", response_model=VehicleDetail)
def update_vehicle_by_vin(session: SessionDep, vin: Vin, body: VehicleUpdate):
    """Edit a car looked up by VIN (case-insensitive). Same body and rules as PATCH /vehicles/{vehicle_id}."""
    return inventory_service.update_vehicle_by_vin(session, vin, body)


@router.get("/{vehicle_id}", response_model=VehicleDetail)
def get_vehicle(session: SessionDep, vehicle_id: VehicleId):
    """Car detail, including its dealership and planned actions (newest first)."""
    return inventory_service.get_vehicle(session, vehicle_id)


@router.patch("/{vehicle_id}", response_model=VehicleDetail)
def update_vehicle(session: SessionDep, vehicle_id: VehicleId, body: VehicleUpdate):
    """Edit a car. Only the fields sent are changed."""
    return inventory_service.update_vehicle(session, vehicle_id, body)
