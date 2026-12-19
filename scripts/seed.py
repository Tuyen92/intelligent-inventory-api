"""Seed demo data. WARNING: deletes all existing rows (only the API request log is kept).

Run from the project root:  python -m scripts.seed
"""
import random
import string
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete

from app.db import SessionLocal
from app.models import ActionType, Dealership, Manager, Vehicle, VehicleAction, VehicleChange

SEED = 42
VIN_CHARS = "".join(c for c in string.ascii_uppercase + string.digits if c not in "IOQ")

CATALOG = {
    "Toyota": ["Camry", "Corolla", "Vios"],
    "Honda": ["Civic", "CR-V", "City"],
    "Hyundai": ["Tucson", "Accent"],
    "Ford": ["Ranger", "Everest"],
    "Mazda": ["CX-5", "Mazda3"],
}

# Fixed ages so that the 90 / 91 day boundary is always present in the data.
BOUNDARY_AGES = [1, 30, 89, 90, 91, 92, 150, 240]
RANDOM_VEHICLES_PER_DEALERSHIP = 22

DEALERSHIPS = [
    {
        "name": "Saigon Central Motors",
        "timezone": "Asia/Ho_Chi_Minh",
        "managers": ["Nguyen Van An", "Tran Thi Binh"],
    },
    {
        "name": "Singapore Prime Motors",
        "timezone": "Asia/Singapore",
        "managers": ["Le Minh Chau"],
    },
]

NOTES = [
    "Discuss with sales team",
    "Waiting for regional approval",
    "Review again next month",
    None,
]


def make_vin(rng: random.Random, used: set[str]) -> str:
    while True:
        vin = "".join(rng.choice(VIN_CHARS) for _ in range(17))
        if vin not in used:
            used.add(vin)
            return vin


def seed() -> None:
    rng = random.Random(SEED)
    used_vins: set[str] = set()
    now_utc = datetime.now(timezone.utc)

    with SessionLocal() as session:
        # Delete in foreign key order
        for table in (VehicleChange, VehicleAction, Vehicle, Manager, Dealership):
            session.execute(delete(table))

        for spec in DEALERSHIPS:
            dealership = Dealership(name=spec["name"], timezone=spec["timezone"])
            session.add(dealership)
            managers = [Manager(name=n, dealership=dealership) for n in spec["managers"]]
            session.add_all(managers)

            today = datetime.now(ZoneInfo(spec["timezone"])).date()
            ages = [(a, True) for a in BOUNDARY_AGES] + [
                (rng.randint(1, 300), False) for _ in range(RANDOM_VEHICLES_PER_DEALERSHIP)
            ]

            total = aging = 0
            for age, is_boundary in ages:
                make = rng.choice(list(CATALOG))
                stocked_on = today - timedelta(days=age)

                sold_on = None
                if not is_boundary and rng.random() < 0.1:
                    sold_on = stocked_on + timedelta(days=rng.randint(1, age))

                vehicle = Vehicle(
                    dealership=dealership,
                    vin=make_vin(rng, used_vins),
                    make=make,
                    model=rng.choice(CATALOG[make]),
                    year=rng.randint(2021, 2026),
                    price=Decimal(rng.randrange(450, 1800)) * 1_000_000,
                    stocked_on=stocked_on,
                    sold_on=sold_on,
                )
                session.add(vehicle)
                total += 1

                is_aging = sold_on is None and age > 90
                if is_aging:
                    aging += 1

                # Only unsold aging vehicles get planned actions, matching the business rule
                if is_aging and rng.random() < 0.6:
                    count = rng.randint(1, 3)
                    for i in range(count):
                        session.add(
                            VehicleAction(
                                vehicle=vehicle,
                                manager=rng.choice(managers),
                                action_type=rng.choice(list(ActionType)),
                                note=rng.choice(NOTES),
                                created_at=now_utc - timedelta(days=(count - i) * 5),
                            )
                        )

            print(f"{spec['name']}: {total} vehicles, {aging} aging")

        session.commit()


if __name__ == "__main__":
    seed()