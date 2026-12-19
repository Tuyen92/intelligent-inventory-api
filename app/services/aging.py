"""Pure business rules for inventory aging. No database access here, so they are easy to unit test."""
from datetime import date, datetime
from enum import Enum
from zoneinfo import ZoneInfo


class VehicleStatus(str, Enum):
    IN_STOCK = "in_stock"
    SOLD = "sold"


def local_today(timezone: str, now: datetime | None = None) -> date:
    """Today's date in the dealership's own timezone (a car's age changes at local midnight)."""
    tz = ZoneInfo(timezone)
    return (now.astimezone(tz) if now else datetime.now(tz)).date()


def days_in_stock(stocked_on: date, today: date, sold_on: date | None = None) -> int:
    """Days the vehicle has been (or was) in stock. Stops counting once sold."""
    end = sold_on if sold_on is not None else today
    return (end - stocked_on).days


def status_of(sold_on: date | None) -> VehicleStatus:
    return VehicleStatus.SOLD if sold_on is not None else VehicleStatus.IN_STOCK


def is_aging(days: int, sold_on: date | None, threshold_days: int) -> bool:
    """A vehicle is aging when it is still unsold and has been in stock MORE than the threshold."""
    return sold_on is None and days > threshold_days


# Age bands for the dashboard histogram: (label, min_days, max_days or None for open-ended).
# The 90-day aging threshold falls on a band edge.
AGE_BUCKETS: list[tuple[str, int, int | None]] = [
    ("0-30", 0, 30),
    ("31-60", 31, 60),
    ("61-90", 61, 90),
    ("91-180", 91, 180),
    ("181+", 181, None),
]
