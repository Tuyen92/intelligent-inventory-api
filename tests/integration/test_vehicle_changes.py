from datetime import timedelta

import pytest


def history(client, car):
    r = client.get(f"/vehicles/{car.id}/changes")
    assert r.status_code == 200, r.text
    return r.json()


def test_edit_is_recorded_with_old_and_new_values(client, data):
    camry, manager = data["camry"], data["manager"]
    r = client.patch(
        f"/vehicles/{camry.id}", params={"manager_id": manager.id}, json={"price": 850000000, "year": 2023}
    )
    assert r.status_code == 200, r.text
    [entry] = history(client, camry)
    assert entry["vehicle_id"] == camry.id
    assert (entry["manager_id"], entry["manager_name"]) == (manager.id, "Test Manager")
    assert entry["created_at"]
    assert sorted(entry["changes"], key=lambda c: c["field"]) == [
        {"field": "price", "old": "900000000.00", "new": "850000000.00"},
        {"field": "year", "old": 2024, "new": 2023},
    ]


def test_manager_is_optional(client, data):
    client.patch(f"/vehicles/{data['camry'].id}", json={"price": 1})
    [entry] = history(client, data["camry"])
    assert entry["manager_id"] is None and entry["manager_name"] is None


def test_edit_by_vin_is_recorded(client, data):
    client.patch(f"/vehicles/by-vin/{data['camry'].vin}", json={"model": "Vios"})
    assert history(client, data["camry"])[0]["changes"] == [{"field": "model", "old": "Camry", "new": "Vios"}]


def test_newest_first_with_dates_and_null(client, data):
    car, today = data["camry"], str(data["today"])
    client.patch(f"/vehicles/{car.id}", json={"sold_on": today})
    client.patch(f"/vehicles/{car.id}", json={"sold_on": None})
    assert [e["changes"] for e in history(client, car)] == [
        [{"field": "sold_on", "old": today, "new": None}],
        [{"field": "sold_on", "old": None, "new": today}],
    ]


def test_unchanged_values_are_not_recorded(client, data):
    car = data["camry"]
    client.patch(f"/vehicles/{car.id}", json={"price": 900000000})  # same price: no entry
    assert history(client, car) == []
    client.patch(f"/vehicles/{car.id}", json={"price": 900000000, "year": 2020})
    assert [c["field"] for c in history(client, car)[0]["changes"]] == ["year"]


@pytest.mark.parametrize("who", ["other_manager", None])
def test_wrong_manager_is_rejected_and_nothing_changes(client, data, who):
    car = data["camry"]
    manager_id = data[who].id if who else 999_999_999
    r = client.patch(f"/vehicles/{car.id}", params={"manager_id": manager_id}, json={"price": 1})
    assert r.status_code == 422
    assert client.get(f"/vehicles/{car.id}").json()["price"] == "900000000.00"
    assert history(client, car) == []


def test_rejected_edit_is_not_recorded(client, data):
    future = str(data["today"] + timedelta(days=1))
    client.patch(f"/vehicles/{data['camry'].id}", json={"price": 1, "sold_on": future})
    assert history(client, data["camry"]) == []


def test_unknown_vehicle(client):
    assert client.get("/vehicles/999999999/changes").status_code == 404
