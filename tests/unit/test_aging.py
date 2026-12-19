from datetime import date, datetime, timezone

import pytest

from app.services.aging import VehicleStatus, days_in_stock, is_aging, local_today, status_of

TODAY = date(2026, 12, 19)


@pytest.mark.parametrize("days, expected", [(89, False), (90, False), (91, True), (240, True)])
def test_is_aging_boundary_is_strictly_more_than_threshold(days, expected):
    assert is_aging(days, sold_on=None, threshold_days=90) is expected


def test_sold_vehicle_is_never_aging():
    assert is_aging(300, sold_on=date(2026, 1, 1), threshold_days=90) is False


def test_days_in_stock_counts_until_today_when_unsold():
    assert days_in_stock(date(2026, 12, 9), TODAY) == 10


def test_days_in_stock_stops_at_sold_date():
    assert days_in_stock(date(2026, 1, 1), TODAY, sold_on=date(2026, 1, 31)) == 30


def test_status():
    assert status_of(None) is VehicleStatus.IN_STOCK
    assert status_of(TODAY) is VehicleStatus.SOLD


def test_local_today_uses_dealership_timezone():
    # 18:00 UTC on Dec 19 is already Dec 20 in Ho Chi Minh City (UTC+7)
    now = datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc)
    assert local_today("Asia/Ho_Chi_Minh", now) == date(2026, 12, 20)
    assert local_today("UTC", now) == date(2026, 12, 19)
