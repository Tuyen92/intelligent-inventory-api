"""Use cases for actionable insights: record, remove, filter and history of vehicle actions."""
import logging

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import BusinessRuleError, ConflictError, NotFoundError
from app.models import Manager, Vehicle, VehicleAction
from app.repositories import action_repo, vehicle_repo
from app.schemas.action import ActionCreate, ActionListParams, ActionRead
from app.schemas.common import Page
from app.services.aging import is_aging

logger = logging.getLogger("app.actions")


def _manager_of_dealership(session: Session, manager_id: int, dealership_id: int) -> Manager:
    manager = action_repo.get_manager(session, manager_id)
    if manager is None or manager.dealership_id != dealership_id:
        # Same message for "does not exist" and "other dealership": do not reveal other dealers' staff
        raise BusinessRuleError(f"Manager {manager_id} is not a manager of this vehicle's dealership")
    return manager


def record_action(session: Session, vehicle_id: int, data: ActionCreate) -> ActionRead:
    # Lock the vehicle so it cannot be marked sold while we check that it is aging
    row = vehicle_repo.get_vehicle(session, vehicle_id, for_update=True)
    if row is None:
        raise NotFoundError(f"Vehicle {vehicle_id} not found")
    vehicle, _, days, _, _ = row

    _manager_of_dealership(session, data.manager_id, vehicle.dealership_id)

    threshold = settings.aging_threshold_days
    if not is_aging(days, vehicle.sold_on, threshold):
        reason = "it is sold" if vehicle.sold_on else f"it has been in stock {days} days (aging is > {threshold})"
        raise BusinessRuleError(f"Actions can only be recorded for aging vehicles; vehicle {vehicle_id} is not aging: {reason}")

    action = VehicleAction(
        vehicle_id=vehicle.id,
        manager_id=data.manager_id,
        action_type=data.action_type,
        note=data.note,
    )
    session.add(action)
    session.commit()
    session.refresh(action)  # load created_at set by the database

    logger.info(
        "vehicle_action_recorded",
        extra={
            "action_id": action.id,
            "vehicle_id": vehicle.id,
            "dealership_id": vehicle.dealership_id,
            "manager_id": action.manager_id,
            "action_type": action.action_type.value,
        },
    )
    return ActionRead.from_model(action)


def remove_action(session: Session, vehicle_id: int, action_id: int, manager_id: int) -> ActionRead:
    action = action_repo.get_action(session, action_id, for_update=True)
    if action is None or action.vehicle_id != vehicle_id:
        raise NotFoundError(f"Action {action_id} not found for vehicle {vehicle_id}")
    if action.is_removed:
        raise ConflictError(f"Action {action_id} was already removed at {action.removed_at.isoformat()}")

    _manager_of_dealership(session, manager_id, action.vehicle.dealership_id)

    # Soft delete: keep the row so the history shows what was planned and who withdrew it
    action.removed_at = func.now()
    action.removed_by_manager_id = manager_id
    session.commit()
    session.refresh(action)

    logger.info(
        "vehicle_action_removed",
        extra={
            "action_id": action.id,
            "vehicle_id": vehicle_id,
            "dealership_id": action.vehicle.dealership_id,
            "manager_id": manager_id,
            "action_type": action.action_type.value,
        },
    )
    return ActionRead.from_model(action)


def vehicle_history(session: Session, vehicle_id: int) -> list[ActionRead]:
    if session.get(Vehicle, vehicle_id) is None:
        raise NotFoundError(f"Vehicle {vehicle_id} not found")
    return [ActionRead.from_model(a) for a in action_repo.vehicle_history(session, vehicle_id)]


def list_actions(session: Session, params: ActionListParams) -> Page[ActionRead]:
    actions, total = action_repo.list_actions(session, params)
    items = [ActionRead.from_model(a) for a in actions]
    return Page[ActionRead].build(items, total, params.page, params.page_size)
