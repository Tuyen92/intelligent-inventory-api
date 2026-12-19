"""Database queries for dealerships and their managers."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dealership, Manager


def list_dealerships(session: Session) -> list[Dealership]:
    return list(session.scalars(select(Dealership).order_by(Dealership.name, Dealership.id)))


def get_dealership(session: Session, dealership_id: int) -> Dealership | None:
    return session.get(Dealership, dealership_id)


def list_managers(session: Session, dealership_id: int) -> list[Manager]:
    stmt = (
        select(Manager)
        .where(Manager.dealership_id == dealership_id)
        .order_by(Manager.name, Manager.id)
    )
    return list(session.scalars(stmt))


def get_manager(session: Session, manager_id: int) -> Manager | None:
    return session.get(Manager, manager_id)
