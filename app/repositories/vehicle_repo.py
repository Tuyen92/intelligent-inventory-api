"""Database queries for vehicles. Knows SQL, knows nothing about HTTP."""
from sqlalchemy import Date, Integer, Select, and_, cast, func, not_, or_, select, type_coerce
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from app.models import Dealership, Manager, Vehicle, VehicleAction, VehicleChange
from app.schemas.common import SortOrder
from app.schemas.vehicle import SortField, VehicleListParams
from app.services.aging import AGE_BUCKETS, VehicleStatus

# "Today" in each dealership's own timezone, computed by Postgres so filtering and sorting
# by age happen in the database. Must match app.services.aging.days_in_stock.
LOCAL_TODAY = cast(func.timezone(Dealership.timezone, func.now()), Date)
DAYS_IN_STOCK = type_coerce(
    func.coalesce(Vehicle.sold_on, LOCAL_TODAY) - Vehicle.stocked_on, Integer
).label("days_in_stock")

# The vehicle's current action = its latest action that has not been removed.
CurrentAction = aliased(VehicleAction, name="current_action")
CurrentActionManager = aliased(Manager, name="current_action_manager")
_current_action_id = (
    select(VehicleAction.id)
    .where(VehicleAction.vehicle_id == Vehicle.id, VehicleAction.removed_at.is_(None))
    .order_by(VehicleAction.created_at.desc(), VehicleAction.id.desc())
    .limit(1)
    .correlate(Vehicle)
    .scalar_subquery()
)

SORT_COLUMNS = {
    SortField.STOCKED_ON: Vehicle.stocked_on,
    SortField.DAYS_IN_STOCK: DAYS_IN_STOCK,
    SortField.PRICE: Vehicle.price,
    SortField.YEAR: Vehicle.year,
    SortField.MAKE: Vehicle.make,
    SortField.MODEL: Vehicle.model,
}


def aging_condition(threshold_days: int):
    """SQL version of app.services.aging.is_aging."""
    return and_(Vehicle.sold_on.is_(None), DAYS_IN_STOCK > threshold_days)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _with_current_action(stmt: Select) -> Select:
    return stmt.outerjoin(CurrentAction, CurrentAction.id == _current_action_id).outerjoin(
        CurrentActionManager, CurrentActionManager.id == CurrentAction.manager_id
    )


def _base_query() -> Select:
    # CurrentActionManager is selected so CurrentAction.manager resolves without an extra query
    stmt = select(Vehicle, Dealership, DAYS_IN_STOCK, CurrentAction, CurrentActionManager).join(
        Vehicle.dealership
    )
    return _with_current_action(stmt)


def _apply_filters(stmt: Select, p: VehicleListParams, aging_threshold_days: int) -> Select:
    conditions = []

    if p.q:
        pattern = f"%{_escape_like(p.q.strip())}%"
        conditions.append(
            or_(
                Vehicle.vin.ilike(pattern, escape="\\"),
                Vehicle.make.ilike(pattern, escape="\\"),
                Vehicle.model.ilike(pattern, escape="\\"),
                (Vehicle.make + " " + Vehicle.model).ilike(pattern, escape="\\"),
            )
        )

    if p.dealership_id is not None:
        conditions.append(Vehicle.dealership_id == p.dealership_id)
    if p.make:
        conditions.append(func.lower(Vehicle.make).in_([m.lower() for m in p.make]))
    if p.model:
        conditions.append(func.lower(Vehicle.model).in_([m.lower() for m in p.model]))

    if p.status is VehicleStatus.IN_STOCK:
        conditions.append(Vehicle.sold_on.is_(None))
    elif p.status is VehicleStatus.SOLD:
        conditions.append(Vehicle.sold_on.is_not(None))

    if p.aging is not None:
        cond = aging_condition(aging_threshold_days)
        conditions.append(cond if p.aging else not_(cond))

    if p.action_type:
        conditions.append(CurrentAction.action_type.in_(p.action_type))
    if p.has_action is not None:
        conditions.append(CurrentAction.id.is_not(None) if p.has_action else CurrentAction.id.is_(None))

    if p.year_min is not None:
        conditions.append(Vehicle.year >= p.year_min)
    if p.year_max is not None:
        conditions.append(Vehicle.year <= p.year_max)
    if p.price_min is not None:
        conditions.append(Vehicle.price >= p.price_min)
    if p.price_max is not None:
        conditions.append(Vehicle.price <= p.price_max)
    if p.days_min is not None:
        conditions.append(DAYS_IN_STOCK >= p.days_min)
    if p.days_max is not None:
        conditions.append(DAYS_IN_STOCK <= p.days_max)

    return stmt.where(*conditions) if conditions else stmt


def list_vehicles(session: Session, p: VehicleListParams, aging_threshold_days: int):
    """Return (rows, total). Each row is (Vehicle, Dealership, days_in_stock, CurrentAction|None, _)."""
    filtered = _apply_filters(_base_query(), p, aging_threshold_days)

    total = session.scalar(select(func.count()).select_from(filtered.order_by(None).subquery()))

    column = SORT_COLUMNS[p.sort_by]
    direction = column.desc() if p.order is SortOrder.DESC else column.asc()
    # id as tie-breaker so pages are stable (no duplicates / gaps between pages)
    tie_breaker = Vehicle.id.desc() if p.order is SortOrder.DESC else Vehicle.id.asc()
    stmt = (
        filtered.order_by(direction, tie_breaker)
        .offset((p.page - 1) * p.page_size)
        .limit(p.page_size)
    )
    return session.execute(stmt).all(), total


def _get_one(session: Session, condition, *, for_update: bool = False):
    """Return (Vehicle, Dealership, days_in_stock, CurrentAction|None, _) or None.
    All actions with their managers are preloaded."""
    stmt = (
        _base_query()
        .where(condition)
        .options(
            selectinload(Vehicle.actions).options(
                joinedload(VehicleAction.manager), joinedload(VehicleAction.removed_by)
            )
        )
        # Always reload from the database, even if this vehicle (and its actions collection)
        # is already in the session: otherwise actions added since would be missing.
        .execution_options(populate_existing=True)
    )
    if for_update:
        stmt = stmt.with_for_update(of=Vehicle)
    return session.execute(stmt).one_or_none()


def get_vehicle(session: Session, vehicle_id: int, *, for_update: bool = False):
    return _get_one(session, Vehicle.id == vehicle_id, for_update=for_update)


def get_vehicle_by_vin(session: Session, vin: str, *, for_update: bool = False):
    """VINs are stored upper-case; the caller normalises the input. Uses the unique index on vin."""
    return _get_one(session, Vehicle.vin == vin, for_update=for_update)


def list_changes(session: Session, vehicle_id: int) -> list[VehicleChange]:
    stmt = (
        select(VehicleChange)
        .where(VehicleChange.vehicle_id == vehicle_id)
        .options(joinedload(VehicleChange.manager))
        .order_by(VehicleChange.created_at.desc(), VehicleChange.id.desc())
    )
    return list(session.scalars(stmt))


# ---------- dashboard ----------


def _in_stock_scope(dealership_id: int | None) -> list:
    conditions = [Vehicle.sold_on.is_(None)]
    if dealership_id is not None:
        conditions.append(Vehicle.dealership_id == dealership_id)
    return conditions


def summary_totals(session: Session, dealership_id: int | None, threshold_days: int):
    aging = aging_condition(threshold_days)
    bucket_counts = [
        func.count()
        .filter(DAYS_IN_STOCK >= lo, *([DAYS_IN_STOCK <= hi] if hi is not None else []))
        .label(f"bucket_{i}")
        for i, (_, lo, hi) in enumerate(AGE_BUCKETS)
    ]
    stmt = _with_current_action(
        select(
            func.count().label("total_in_stock"),
            func.count().filter(aging).label("aging_count"),
            func.coalesce(func.sum(Vehicle.price), 0).label("inventory_value"),
            func.coalesce(func.sum(Vehicle.price).filter(aging), 0).label("aging_value"),
            func.avg(DAYS_IN_STOCK).label("avg_days_in_stock"),
            func.max(DAYS_IN_STOCK).label("max_days_in_stock"),
            func.count().filter(aging, CurrentAction.id.is_(None)).label("aging_without_action"),
            *bucket_counts,
        )
        .select_from(Vehicle)
        .join(Vehicle.dealership)
    ).where(*_in_stock_scope(dealership_id))
    return session.execute(stmt).one()


def aging_by_make(session: Session, dealership_id: int | None, threshold_days: int):
    stmt = (
        select(Vehicle.make, func.count().label("count"))
        .join(Vehicle.dealership)
        .where(*_in_stock_scope(dealership_id), aging_condition(threshold_days))
        .group_by(Vehicle.make)
        .order_by(func.count().desc(), Vehicle.make)
    )
    return session.execute(stmt).all()


def aging_by_action_type(session: Session, dealership_id: int | None, threshold_days: int):
    stmt = (
        _with_current_action(
            select(CurrentAction.action_type, func.count().label("count"))
            .select_from(Vehicle)
            .join(Vehicle.dealership)
        )
        .where(*_in_stock_scope(dealership_id), aging_condition(threshold_days))
        .where(CurrentAction.id.is_not(None))
        .group_by(CurrentAction.action_type)
        .order_by(func.count().desc(), CurrentAction.action_type)
    )
    return session.execute(stmt).all()
