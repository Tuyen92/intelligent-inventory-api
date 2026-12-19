"""Database queries for vehicle actions."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Manager, Vehicle, VehicleAction
from app.schemas.action import ActionListParams
from app.schemas.common import SortOrder

_LOAD_RELATED = (
    joinedload(VehicleAction.vehicle),
    joinedload(VehicleAction.manager),
    joinedload(VehicleAction.removed_by),
)


def get_manager(session: Session, manager_id: int) -> Manager | None:
    return session.get(Manager, manager_id)


def get_action(session: Session, action_id: int, *, for_update: bool = False) -> VehicleAction | None:
    stmt = select(VehicleAction).where(VehicleAction.id == action_id).options(*_LOAD_RELATED)
    if for_update:
        stmt = stmt.with_for_update(of=VehicleAction)
    return session.scalars(stmt).one_or_none()


def vehicle_history(session: Session, vehicle_id: int) -> list[VehicleAction]:
    """Every action ever recorded for the vehicle, removed ones included, newest first."""
    stmt = (
        select(VehicleAction)
        .where(VehicleAction.vehicle_id == vehicle_id)
        .options(*_LOAD_RELATED)
        .order_by(VehicleAction.created_at.desc(), VehicleAction.id.desc())
    )
    return list(session.scalars(stmt))


def list_actions(session: Session, p: ActionListParams) -> tuple[list[VehicleAction], int]:
    conditions = []
    if p.dealership_id is not None:
        conditions.append(Vehicle.dealership_id == p.dealership_id)
    if p.vehicle_id is not None:
        conditions.append(VehicleAction.vehicle_id == p.vehicle_id)
    if p.manager_id is not None:
        conditions.append(VehicleAction.manager_id == p.manager_id)
    if p.action_type:
        conditions.append(VehicleAction.action_type.in_(p.action_type))
    if not p.include_removed:
        conditions.append(VehicleAction.removed_at.is_(None))
    if p.created_from is not None:
        conditions.append(VehicleAction.created_at >= p.created_from)
    if p.created_to is not None:
        conditions.append(VehicleAction.created_at <= p.created_to)

    filtered = select(VehicleAction).join(VehicleAction.vehicle).where(*conditions)
    total = session.scalar(select(func.count()).select_from(filtered.subquery()))

    if p.order is SortOrder.DESC:
        ordering = (VehicleAction.created_at.desc(), VehicleAction.id.desc())
    else:
        ordering = (VehicleAction.created_at.asc(), VehicleAction.id.asc())
    stmt = (
        filtered.options(*_LOAD_RELATED)
        .order_by(*ordering)
        .offset((p.page - 1) * p.page_size)
        .limit(p.page_size)
    )
    return list(session.scalars(stmt)), total
