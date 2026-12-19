from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from app.api.deps import SessionDep
from app.schemas.action import ActionCreate, ActionListParams, ActionRead
from app.schemas.common import Page
from app.services import action_service

router = APIRouter(tags=["actions"])

VehicleId = Annotated[int, Path(ge=1)]
ActionId = Annotated[int, Path(ge=1)]


@router.post(
    "/vehicles/{vehicle_id}/actions",
    response_model=ActionRead,
    status_code=status.HTTP_201_CREATED,
)
def record_action(session: SessionDep, vehicle_id: VehicleId, body: ActionCreate):
    """Record a status / proposed action for an **aging** car. The time is set by the server.
    The manager must belong to the car's dealership."""
    return action_service.record_action(session, vehicle_id, body)


@router.delete("/vehicles/{vehicle_id}/actions/{action_id}", response_model=ActionRead)
def remove_action(
    session: SessionDep,
    vehicle_id: VehicleId,
    action_id: ActionId,
    manager_id: Annotated[int, Query(ge=1, description="The manager removing the action")],
):
    """Remove an action. It is kept in the history, marked with who removed it and when."""
    return action_service.remove_action(session, vehicle_id, action_id, manager_id)


@router.get("/vehicles/{vehicle_id}/actions", response_model=list[ActionRead])
def vehicle_history(session: SessionDep, vehicle_id: VehicleId):
    """Full action history of one car, newest first, including removed actions."""
    return action_service.vehicle_history(session, vehicle_id)


@router.get("/actions", response_model=Page[ActionRead])
def list_actions(session: SessionDep, params: Annotated[ActionListParams, Query()]):
    """All actions across cars, filterable by action type, dealership, car, manager and time."""
    return action_service.list_actions(session, params)
