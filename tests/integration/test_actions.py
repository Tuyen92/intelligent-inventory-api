import pytest


def record(client, vehicle, manager, action_type="PRICE_REDUCTION_PLANNED", note=None):
    return client.post(
        f"/vehicles/{vehicle.id}/actions",
        json={"action_type": action_type, "manager_id": manager.id, "note": note},
    )


def remove(client, vehicle, action_id, manager):
    return client.delete(f"/vehicles/{vehicle.id}/actions/{action_id}", params={"manager_id": manager.id})


# ---------- record ----------


def test_record_action_for_aging_car(client, data):
    r = record(client, data["ranger"], data["manager"], note="Cut 5%")
    assert r.status_code == 201, r.text
    body = r.json()
    # [car info, action type, recorder, time]
    assert body["vehicle"] == {
        "id": data["ranger"].id, "vin": data["ranger"].vin, "make": "Ford", "model": "Ranger", "year": 2021
    }
    assert body["action_type"] == "PRICE_REDUCTION_PLANNED"
    assert body["manager_id"] == data["manager"].id and body["manager_name"] == "Test Manager"
    assert body["created_at"] is not None
    assert body["note"] == "Cut 5%" and body["is_removed"] is False

    car = client.get(f"/vehicles/{data['ranger'].id}").json()
    assert car["current_action"]["id"] == body["id"]


@pytest.mark.parametrize("car", ["camry", "civic", "sold"])  # 10 days, exactly 90 days, sold
def test_record_rejected_for_non_aging_car(client, data, car):
    r = record(client, data[car], data["manager"])
    assert r.status_code == 422
    assert "not aging" in r.json()["detail"]


def test_record_rejected_for_manager_of_other_dealership(client, data):
    assert record(client, data["ranger"], data["other_manager"]).status_code == 422


def test_record_rejected_for_unknown_manager(client, data):
    r = client.post(
        f"/vehicles/{data['ranger'].id}/actions",
        json={"action_type": "UNDER_REVIEW", "manager_id": 999_999_999},
    )
    assert r.status_code == 422


def test_record_validation(client, data):
    url = f"/vehicles/{data['ranger'].id}/actions"
    m = data["manager"].id
    assert client.post(url, json={"action_type": "MADE_UP", "manager_id": m}).status_code == 422
    assert client.post(url, json={"manager_id": m}).status_code == 422
    assert client.post(url, json={"action_type": "UNDER_REVIEW"}).status_code == 422
    # time is set by the server, the client cannot backdate it
    assert client.post(
        url, json={"action_type": "UNDER_REVIEW", "manager_id": m, "created_at": "2020-01-01T00:00:00Z"}
    ).status_code == 422


def test_record_for_unknown_vehicle(client, data):
    r = client.post("/vehicles/999999999/actions", json={"action_type": "UNDER_REVIEW", "manager_id": data["manager"].id})
    assert r.status_code == 404


def test_latest_action_becomes_current(client, data):
    first = record(client, data["ranger"], data["manager"], "UNDER_REVIEW").json()
    second = record(client, data["ranger"], data["manager"], "AUCTION_PLANNED").json()
    car = client.get(f"/vehicles/{data['ranger'].id}").json()
    assert car["current_action"]["id"] == second["id"]
    assert [a["id"] for a in car["actions"]] == [second["id"], first["id"]]


# ---------- remove ----------


def test_remove_action_is_soft_delete(client, data):
    crv, action_id = data["crv"], data["crv_action"].id
    r = remove(client, crv, action_id, data["manager"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_removed"] is True
    assert body["removed_at"] is not None
    assert body["removed_by_manager_id"] == data["manager"].id
    assert body["removed_by_name"] == "Test Manager"

    car = client.get(f"/vehicles/{crv.id}").json()
    assert car["current_action"] is None and car["actions"] == []

    history = client.get(f"/vehicles/{crv.id}/actions").json()
    assert [(a["id"], a["is_removed"]) for a in history] == [(action_id, True)]


def test_removing_latest_restores_previous_as_current(client, data):
    first = record(client, data["ranger"], data["manager"], "UNDER_REVIEW").json()
    second = record(client, data["ranger"], data["manager"], "AUCTION_PLANNED").json()
    remove(client, data["ranger"], second["id"], data["manager"])
    car = client.get(f"/vehicles/{data['ranger'].id}").json()
    assert car["current_action"]["id"] == first["id"]


def test_remove_twice_conflicts(client, data):
    remove(client, data["crv"], data["crv_action"].id, data["manager"])
    r = remove(client, data["crv"], data["crv_action"].id, data["manager"])
    assert r.status_code == 409


def test_remove_errors(client, data):
    action_id = data["crv_action"].id
    # action belongs to a different car
    assert remove(client, data["ranger"], action_id, data["manager"]).status_code == 404
    assert remove(client, data["crv"], 999_999_999, data["manager"]).status_code == 404
    assert remove(client, data["crv"], action_id, data["other_manager"]).status_code == 422
    # manager_id is required
    assert client.delete(f"/vehicles/{data['crv'].id}/actions/{action_id}").status_code == 422


# ---------- history and filter ----------


def test_history_newest_first_including_removed(client, data):
    a = record(client, data["ranger"], data["manager"], "UNDER_REVIEW").json()
    b = record(client, data["ranger"], data["manager"], "PROMOTION_PLANNED").json()
    remove(client, data["ranger"], a["id"], data["manager"])
    history = client.get(f"/vehicles/{data['ranger'].id}/actions").json()
    assert [(h["id"], h["is_removed"]) for h in history] == [(b["id"], False), (a["id"], True)]


def test_history_unknown_vehicle(client):
    assert client.get("/vehicles/999999999/actions").status_code == 404


def test_filter_actions_by_type(client, data):
    dealer = data["dealer"].id
    record(client, data["ranger"], data["manager"], "AUCTION_PLANNED")
    record(client, data["crv"], data["manager"], "PRICE_REDUCTION_PLANNED")

    def types(**params):
        r = client.get("/actions", params={"dealership_id": dealer, **params})
        assert r.status_code == 200, r.text
        return sorted(i["action_type"] for i in r.json()["items"])

    assert types() == ["AUCTION_PLANNED", "PRICE_REDUCTION_PLANNED", "UNDER_REVIEW"]
    assert types(action_type="AUCTION_PLANNED") == ["AUCTION_PLANNED"]
    assert types(action_type=["AUCTION_PLANNED", "UNDER_REVIEW"]) == ["AUCTION_PLANNED", "UNDER_REVIEW"]

    remove(client, data["crv"], data["crv_action"].id, data["manager"])
    assert types(action_type="UNDER_REVIEW") == []
    assert types(action_type="UNDER_REVIEW", include_removed=True) == ["UNDER_REVIEW"]


def test_filter_actions_by_vehicle_and_manager(client, data):
    record(client, data["ranger"], data["manager"], "AUCTION_PLANNED")
    r = client.get("/actions", params={"vehicle_id": data["ranger"].id})
    assert [i["vehicle"]["id"] for i in r.json()["items"]] == [data["ranger"].id]
    r = client.get("/actions", params={"manager_id": data["other_manager"].id})
    assert r.json()["total"] == 0


def test_filter_actions_invalid_type(client):
    assert client.get("/actions", params={"action_type": "NOPE"}).status_code == 422
