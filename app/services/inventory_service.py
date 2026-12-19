"""Use cases for inventory visualization and aging stock identification."""
import logging
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.errors import BusinessRuleError, NotFoundError
from app.models import Dealership, Vehicle, VehicleAction, VehicleChange
from app.repositories import vehicle_repo
from app.schemas.action import ActionRead
from app.schemas.common import Page
from app.schemas.dealership import DealershipRead
from app.schemas.vehicle import (
    ActionTypeCount,
    AgeBucket,
    DashboardSummary,
    FieldChange,
    MakeCount,
    VehicleChangeRead,
    VehicleDetail,
    VehicleListParams,
    VehicleSummary,
    VehicleUpdate,
)
from app.services import dealership_service
from app.services.aging import AGE_BUCKETS, is_aging, local_today, status_of

logger = logging.getLogger("app.vehicles")


def _summary_fields(
    vehicle: Vehicle, dealership: Dealership, days: int, current: VehicleAction | None
) -> dict:
    return dict(
        id=vehicle.id,
        vin=vehicle.vin,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
        price=vehicle.price,
        stocked_on=vehicle.stocked_on,
        sold_on=vehicle.sold_on,
        dealership_id=dealership.id,
        dealership_name=dealership.name,
        status=status_of(vehicle.sold_on),
        days_in_stock=days,
        is_aging=is_aging(days, vehicle.sold_on, settings.aging_threshold_days),
        current_action=ActionRead.from_model(current) if current else None,
    )


def list_vehicles(session: Session, params: VehicleListParams) -> Page[VehicleSummary]:
    rows, total = vehicle_repo.list_vehicles(session, params, settings.aging_threshold_days)
    items = [VehicleSummary(**_summary_fields(v, d, days, cur)) for v, d, days, cur, _ in rows]
    return Page[VehicleSummary].build(items, total, params.page, params.page_size)


def _to_detail(row) -> VehicleDetail:
    vehicle, dealership, days, current, _ = row
    return VehicleDetail(
        **_summary_fields(vehicle, dealership, days, current),
        dealership=DealershipRead.model_validate(dealership),
        actions=[ActionRead.from_model(a) for a in vehicle.actions if not a.is_removed],
    )


def get_vehicle(session: Session, vehicle_id: int) -> VehicleDetail:
    row = vehicle_repo.get_vehicle(session, vehicle_id)
    if row is None:
        raise NotFoundError(f"Vehicle {vehicle_id} not found")
    return _to_detail(row)


def _normalise_vin(vin: str) -> str:
    return vin.strip().upper()


def get_vehicle_by_vin(session: Session, vin: str) -> VehicleDetail:
    vin = _normalise_vin(vin)
    row = vehicle_repo.get_vehicle_by_vin(session, vin)
    if row is None:
        raise NotFoundError(f"Vehicle with VIN {vin} not found")
    return _to_detail(row)


def _history_value(value):
    """How a field value is written in the change history (JSON)."""
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, date):
        return value.isoformat()
    return value


def _apply_update(
    session: Session, row, data: VehicleUpdate, manager_id: int | None
) -> VehicleDetail:
    """Validate and save an edit together with its history entry.
    `row` must have been loaded with for_update=True."""
    vehicle, dealership = row[0], row[1]
    if manager_id is not None:
        dealership_service.require_manager(session, manager_id, dealership.id)

    changes = data.model_dump(exclude_unset=True)
    stocked_on = changes.get("stocked_on", vehicle.stocked_on)
    sold_on = changes.get("sold_on", vehicle.sold_on)
    today = local_today(dealership.timezone)

    if stocked_on > today:
        raise BusinessRuleError("stocked_on cannot be in the future")
    if sold_on is not None:
        if sold_on < stocked_on:
            raise BusinessRuleError(f"sold_on ({sold_on}) cannot be before stocked_on ({stocked_on})")
        if sold_on > today:
            raise BusinessRuleError("sold_on cannot be in the future")

    diff = {
        field: {"old": _history_value(getattr(vehicle, field)), "new": _history_value(value)}
        for field, value in changes.items()
        if getattr(vehicle, field) != value
    }
    for field, value in changes.items():
        setattr(vehicle, field, value)
    if diff:
        session.add(VehicleChange(vehicle_id=vehicle.id, manager_id=manager_id, changes=diff))
    session.commit()  # one transaction: an edit can never be saved without its history

    if diff:
        logger.info(
            "vehicle_updated",
            extra={"vehicle_id": vehicle.id, "manager_id": manager_id, "changes": diff},
        )

    return get_vehicle(session, vehicle.id)


def update_vehicle(
    session: Session, vehicle_id: int, data: VehicleUpdate, manager_id: int | None = None
) -> VehicleDetail:
    # Lock the row so two managers editing at once cannot interleave their checks
    row = vehicle_repo.get_vehicle(session, vehicle_id, for_update=True)
    if row is None:
        raise NotFoundError(f"Vehicle {vehicle_id} not found")
    return _apply_update(session, row, data, manager_id)


def update_vehicle_by_vin(
    session: Session, vin: str, data: VehicleUpdate, manager_id: int | None = None
) -> VehicleDetail:
    vin = _normalise_vin(vin)
    row = vehicle_repo.get_vehicle_by_vin(session, vin, for_update=True)
    if row is None:
        raise NotFoundError(f"Vehicle with VIN {vin} not found")
    return _apply_update(session, row, data, manager_id)


def vehicle_changes(session: Session, vehicle_id: int) -> list[VehicleChangeRead]:
    if session.get(Vehicle, vehicle_id) is None:
        raise NotFoundError(f"Vehicle {vehicle_id} not found")
    return [
        VehicleChangeRead(
            id=c.id,
            vehicle_id=c.vehicle_id,
            manager_id=c.manager_id,
            manager_name=c.manager.name if c.manager else None,
            created_at=c.created_at,
            changes=[FieldChange(field=f, **v) for f, v in c.changes.items()],
        )
        for c in vehicle_repo.list_changes(session, vehicle_id)
    ]


def dashboard_summary(session: Session, dealership_id: int | None) -> DashboardSummary:
    threshold = settings.aging_threshold_days
    t = vehicle_repo.summary_totals(session, dealership_id, threshold)

    return DashboardSummary(
        dealership_id=dealership_id,
        aging_threshold_days=threshold,
        total_in_stock=t.total_in_stock,
        aging_count=t.aging_count,
        aging_ratio=round(t.aging_count / t.total_in_stock, 4) if t.total_in_stock else 0.0,
        inventory_value=Decimal(t.inventory_value),
        aging_value=Decimal(t.aging_value),
        avg_days_in_stock=round(float(t.avg_days_in_stock), 1) if t.avg_days_in_stock is not None else None,
        max_days_in_stock=t.max_days_in_stock,
        aging_without_action=t.aging_without_action,
        age_buckets=[
            AgeBucket(label=label, min_days=lo, max_days=hi, count=getattr(t, f"bucket_{i}"))
            for i, (label, lo, hi) in enumerate(AGE_BUCKETS)
        ],
        aging_by_make=[
            MakeCount(make=make, count=count)
            for make, count in vehicle_repo.aging_by_make(session, dealership_id, threshold)
        ],
        aging_by_action_type=[
            ActionTypeCount(action_type=action_type, count=count)
            for action_type, count in vehicle_repo.aging_by_action_type(session, dealership_id, threshold)
        ],
    )
