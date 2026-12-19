from fastapi import APIRouter

from app.api.deps import PathId, SessionDep
from app.schemas.dealership import DealershipRead, ManagerRead
from app.services import dealership_service

router = APIRouter(prefix="/dealerships", tags=["dealerships"])


@router.get("", response_model=list[DealershipRead])
def list_dealerships(session: SessionDep):
    """All dealerships, by name. Use the id as `dealership_id` in the other endpoints."""
    return dealership_service.list_dealerships(session)


@router.get("/{dealership_id}", response_model=DealershipRead)
def get_dealership(session: SessionDep, dealership_id: PathId):
    """One dealership."""
    return dealership_service.get_dealership(session, dealership_id)


@router.get("/{dealership_id}/managers", response_model=list[ManagerRead])
def list_managers(session: SessionDep, dealership_id: PathId):
    """Managers of a dealership, by name. Use the id as `manager_id` when recording
    or removing an action on one of its cars."""
    return dealership_service.list_managers(session, dealership_id)
