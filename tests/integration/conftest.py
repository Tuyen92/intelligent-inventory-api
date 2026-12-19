from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import engine, get_session
from app.main import app
from app.models import ActionType, Dealership, Manager, Vehicle, VehicleAction
from app.services.aging import local_today


@pytest.fixture
def db_session():
    """A session inside a transaction that is always rolled back: tests never change real data.
    Commits made by the app become savepoints."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_session] = lambda: db_session
    # The request log opens its own sessions: keep those inside the rolled-back transaction too
    original_factory = app.state.log_session_factory
    app.state.log_session_factory = lambda: Session(
        bind=db_session.get_bind(), join_transaction_mode="create_savepoint"
    )
    try:
        yield TestClient(app)
    finally:
        app.state.log_session_factory = original_factory
        app.dependency_overrides.pop(get_session, None)


TZ = "UTC"


@pytest.fixture
def data(db_session):
    """An isolated dealership with known cars. Every test filters by its id."""
    dealer = Dealership(name="Test Motors", timezone=TZ)
    manager = Manager(name="Test Manager", dealership=dealer)
    other_dealer = Dealership(name="Other Motors", timezone=TZ)
    other_manager = Manager(name="Other Manager", dealership=other_dealer)
    today = local_today(TZ)

    def car(vin, make, model, year, price, age, sold_after=None):
        stocked = today - timedelta(days=age)
        return Vehicle(
            dealership=dealer,
            vin=vin,
            make=make,
            model=model,
            year=year,
            price=Decimal(price),
            stocked_on=stocked,
            sold_on=stocked + timedelta(days=sold_after) if sold_after is not None else None,
        )

    cars = {
        "camry": car("TESTVIN0000000001", "Toyota", "Camry", 2024, 900_000_000, 10),
        "civic": car("TESTVIN0000000002", "Honda", "Civic", 2022, 700_000_000, 90),
        "crv": car("TESTVIN0000000003", "Honda", "CR-V", 2023, 1_100_000_000, 91),
        "ranger": car("TESTVIN0000000004", "Ford", "Ranger", 2021, 800_000_000, 200),
        "sold": car("TESTVIN0000000005", "Toyota", "Vios", 2025, 500_000_000, 150, sold_after=20),
    }
    db_session.add_all([dealer, manager, other_dealer, other_manager, *cars.values()])
    crv_action = VehicleAction(
        vehicle=cars["crv"], manager=manager, action_type=ActionType.UNDER_REVIEW, note="check"
    )
    db_session.add(crv_action)
    db_session.flush()
    return {
        "dealer": dealer,
        "manager": manager,
        "other_manager": other_manager,
        "crv_action": crv_action,
        "today": today,
        **cars,
    }
