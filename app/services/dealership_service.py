"""Use cases for looking up dealerships and the managers who can record actions."""
from sqlalchemy.orm import Session

from app.errors import BusinessRuleError, NotFoundError
from app.models import Dealership, Manager
from app.repositories import dealership_repo


def list_dealerships(session: Session) -> list[Dealership]:
    return dealership_repo.list_dealerships(session)


def get_dealership(session: Session, dealership_id: int) -> Dealership:
    dealership = dealership_repo.get_dealership(session, dealership_id)
    if dealership is None:
        raise NotFoundError(f"Dealership {dealership_id} not found")
    return dealership


def list_managers(session: Session, dealership_id: int) -> list[Manager]:
    get_dealership(session, dealership_id)  # 404 for an unknown dealership, not an empty list
    return dealership_repo.list_managers(session, dealership_id)


def require_manager(session: Session, manager_id: int, dealership_id: int) -> Manager:
    """The manager, if they work at this dealership (the one that owns the vehicle)."""
    manager = dealership_repo.get_manager(session, manager_id)
    if manager is None or manager.dealership_id != dealership_id:
        # Same message for "does not exist" and "other dealership": do not reveal other dealers' staff
        raise BusinessRuleError(f"Manager {manager_id} is not a manager of this vehicle's dealership")
    return manager
