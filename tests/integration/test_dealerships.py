def test_list_dealerships(client, data):
    r = client.get("/dealerships")
    assert r.status_code == 200, r.text
    dealer = data["dealer"]
    assert {"id": dealer.id, "name": "Test Motors", "timezone": "UTC"} in r.json()
    assert len({d["id"] for d in r.json()}) == len(r.json())


def test_get_dealership(client, data):
    r = client.get(f"/dealerships/{data['dealer'].id}")
    assert r.status_code == 200
    assert r.json() == {"id": data["dealer"].id, "name": "Test Motors", "timezone": "UTC"}


def test_list_managers_only_of_that_dealership(client, data):
    r = client.get(f"/dealerships/{data['dealer'].id}/managers")
    assert r.status_code == 200
    assert r.json() == [
        {"id": data["manager"].id, "name": "Test Manager", "dealership_id": data["dealer"].id}
    ]


def test_listed_manager_can_record_action(client, data):
    manager = client.get(f"/dealerships/{data['dealer'].id}/managers").json()[0]
    r = client.post(
        f"/vehicles/{data['ranger'].id}/actions",
        json={"action_type": "UNDER_REVIEW", "manager_id": manager["id"]},
    )
    assert r.status_code == 201, r.text


def test_unknown_dealership(client):
    for path in ("/dealerships/999999999", "/dealerships/999999999/managers"):
        r = client.get(path)
        assert r.status_code == 404
        assert r.json()["detail"] == "Dealership 999999999 not found"


def test_invalid_dealership_id(client):
    for bad in ("0", "abc", "2147483648"):
        assert client.get(f"/dealerships/{bad}").status_code == 422
        assert client.get(f"/dealerships/{bad}/managers").status_code == 422
