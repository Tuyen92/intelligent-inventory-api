"""Input the database cannot handle must give a clear 422, never a 500."""
from datetime import timezone

import pytest

TOO_BIG = 2_147_483_648  # one more than a PostgreSQL INTEGER can hold
ACTION = {"action_type": "UNDER_REVIEW", "manager_id": 1}
VIN = "TESTVIN0000000001"


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", f"/vehicles?dealership_id={TOO_BIG}", None),
        ("GET", f"/vehicles?page={TOO_BIG}", None),
        ("GET", f"/vehicles?days_min={TOO_BIG}", None),
        ("GET", f"/vehicles?days_max={TOO_BIG}", None),
        ("GET", f"/vehicles/{TOO_BIG}", None),
        ("PATCH", f"/vehicles/{TOO_BIG}", {"price": 1}),
        ("GET", f"/vehicles/{TOO_BIG}/actions", None),
        ("POST", f"/vehicles/{TOO_BIG}/actions", ACTION),
        ("POST", "/vehicles/1/actions", {**ACTION, "manager_id": TOO_BIG}),
        ("DELETE", f"/vehicles/{TOO_BIG}/actions/1?manager_id=1", None),
        ("DELETE", f"/vehicles/1/actions/{TOO_BIG}?manager_id=1", None),
        ("DELETE", f"/vehicles/1/actions/1?manager_id={TOO_BIG}", None),
        ("GET", f"/actions?dealership_id={TOO_BIG}", None),
        ("GET", f"/actions?vehicle_id={TOO_BIG}", None),
        ("GET", f"/actions?manager_id={TOO_BIG}", None),
        ("GET", f"/actions?page={TOO_BIG}", None),
        ("GET", f"/dashboard/summary?dealership_id={TOO_BIG}", None),
    ],
)
def test_number_too_big(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 422


def test_biggest_allowed_numbers_work(client):
    biggest = TOO_BIG - 1
    assert client.get(f"/vehicles/{biggest}").status_code == 404
    r = client.get("/vehicles", params={"page": biggest, "page_size": 100, "days_max": biggest})
    assert r.status_code == 200 and r.json()["items"] == []


@pytest.mark.parametrize("path", ["/vehicles?q=%00", "/vehicles?make=%00", "/vehicles?model=a%00"])
def test_nul_character_in_query(client, path):
    assert client.get(path).status_code == 422


def test_nul_character_in_body(client, data):
    for path in (f"/vehicles/{data['camry'].id}", f"/vehicles/by-vin/{VIN}"):
        assert client.patch(path, json={"make": "a\x00b"}).status_code == 422
        assert client.patch(path, json={"model": "a\x00b"}).status_code == 422
    body = {"action_type": "UNDER_REVIEW", "manager_id": data["manager"].id, "note": "a\x00b"}
    assert client.post(f"/vehicles/{data['ranger'].id}/actions", json=body).status_code == 422


def test_blank_make_and_model_are_rejected(client, data):
    for path in (f"/vehicles/{data['camry'].id}", f"/vehicles/by-vin/{VIN}"):
        assert client.patch(path, json={"make": "   "}).status_code == 422
        assert client.patch(path, json={"model": "   "}).status_code == 422


def test_surrounding_spaces_are_trimmed(client, data):
    r = client.patch(f"/vehicles/{data['camry'].id}", json={"make": "  Kia ", "model": " K3 "})
    assert r.status_code == 200, r.text
    assert (r.json()["make"], r.json()["model"]) == ("Kia", "K3")


def test_blank_search_is_rejected(client):
    assert client.get("/vehicles", params={"q": "   "}).status_code == 422


def test_time_without_timezone_is_utc(client, data):
    created = data["crv_action"].created_at
    vehicle = {"vehicle_id": data["crv"].id}
    day = created.astimezone(timezone.utc).date()

    def total(start, end):
        r = client.get("/actions", params={**vehicle, "created_from": start, "created_to": end})
        assert r.status_code == 200, r.text
        return r.json()["total"]

    # one bound with a timezone and one without used to crash
    assert total(f"{day}T00:00:00", f"{day}T23:59:59.999999Z") == 1
    assert total(f"{day}T00:00:00Z", f"{day}T23:59:59.999999") == 1
    assert total(f"{day}T00:00:00", f"{day}T23:59:59.999999") == 1
    r = client.get("/actions", params={"created_from": "2026-12-10", "created_to": "2026-12-01T00:00:00Z"})
    assert r.status_code == 422
