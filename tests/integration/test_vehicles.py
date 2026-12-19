from datetime import timedelta
from decimal import Decimal

import pytest

def get_list(client, data, **params):
    r = client.get("/vehicles", params={"dealership_id": data["dealer"].id, **params})
    assert r.status_code == 200, r.text
    return r.json()


def vins(body):
    return [item["vin"][-1] for item in body["items"]]


def test_list_returns_all_with_computed_fields(client, data):
    body = get_list(client, data)
    assert body["total"] == 5
    by_vin = {i["vin"]: i for i in body["items"]}
    crv = by_vin[data["crv"].vin]
    assert crv["days_in_stock"] == 91 and crv["is_aging"] is True and crv["status"] == "in_stock"
    civic = by_vin[data["civic"].vin]
    assert civic["days_in_stock"] == 90 and civic["is_aging"] is False
    sold = by_vin[data["sold"].vin]
    assert sold["status"] == "sold" and sold["days_in_stock"] == 20 and sold["is_aging"] is False


def test_filter_aging(client, data):
    assert sorted(vins(get_list(client, data, aging=True))) == ["3", "4"]
    assert sorted(vins(get_list(client, data, aging=False))) == ["1", "2", "5"]


def test_filter_status_make_year_price(client, data):
    assert vins(get_list(client, data, status="sold")) == ["5"]
    assert sorted(vins(get_list(client, data, make=["honda", "Ford"]))) == ["2", "3", "4"]
    assert sorted(vins(get_list(client, data, year_min=2023, year_max=2024))) == ["1", "3"]
    assert sorted(vins(get_list(client, data, price_max=800_000_000))) == ["2", "4", "5"]
    assert sorted(vins(get_list(client, data, days_min=91))) == ["3", "4"]


def test_search(client, data):
    assert vins(get_list(client, data, q="cr-v")) == ["3"]
    assert vins(get_list(client, data, q="TESTVIN0000000004")) == ["4"]
    assert vins(get_list(client, data, q="honda civic")) == ["2"]
    assert get_list(client, data, q="%")["total"] == 0  # wildcards are literal


def test_order(client, data):
    assert vins(get_list(client, data, sort_by="price", order="desc")) == ["3", "1", "4", "2", "5"]
    assert vins(get_list(client, data, sort_by="days_in_stock", order="asc")) == ["1", "5", "2", "3", "4"]


def test_pagination(client, data):
    page1 = get_list(client, data, sort_by="price", page_size=2, page=1)
    page3 = get_list(client, data, sort_by="price", page_size=2, page=3)
    assert page1["total"] == 5 and page1["pages"] == 3
    assert vins(page1) == ["5", "2"]
    assert vins(page3) == ["3"]


def test_invalid_params_return_422(client, data):
    assert client.get("/vehicles", params={"price_min": 10, "price_max": 1}).status_code == 422
    assert client.get("/vehicles", params={"page_size": 1000}).status_code == 422
    assert client.get("/vehicles", params={"sort_by": "vin"}).status_code == 422


def test_detail(client, data):
    r = client.get(f"/vehicles/{data['crv'].id}")
    assert r.status_code == 200
    body = r.json()
    assert body["dealership"]["name"] == "Test Motors"
    assert body["actions"][0]["action_type"] == "UNDER_REVIEW"
    assert body["actions"][0]["manager_name"] == "Test Manager"


def test_detail_not_found(client):
    r = client.get("/vehicles/999999999")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


def test_update_price_and_mark_sold(client, data):
    vid = data["crv"].id
    r = client.patch(f"/vehicles/{vid}", json={"price": "999000000.00", "sold_on": str(data["today"])})
    assert r.status_code == 200, r.text
    body = r.json()
    assert Decimal(body["price"]) == Decimal("999000000")
    assert body["status"] == "sold" and body["is_aging"] is False

    r = client.patch(f"/vehicles/{vid}", json={"sold_on": None})
    assert r.json()["status"] == "in_stock" and r.json()["is_aging"] is True


@pytest.mark.parametrize(
    "payload, status",
    [
        ({}, 422),
        ({"price": None}, 422),
        ({"price": -1}, 422),
        ({"vin": "X"}, 422),
    ],
)
def test_update_validation(client, data, payload, status):
    assert client.patch(f"/vehicles/{data['camry'].id}", json=payload).status_code == status


def test_update_business_rules(client, data):
    vid = data["camry"].id
    before = str(data["today"] - timedelta(days=11))
    future = str(data["today"] + timedelta(days=1))
    assert client.patch(f"/vehicles/{vid}", json={"sold_on": before}).status_code == 422
    assert client.patch(f"/vehicles/{vid}", json={"sold_on": future}).status_code == 422


def test_list_shows_current_action_and_filters_by_it(client, data):
    body = get_list(client, data, aging=True)
    by_vin = {i["vin"]: i for i in body["items"]}
    assert by_vin[data["crv"].vin]["current_action"]["action_type"] == "UNDER_REVIEW"
    assert by_vin[data["ranger"].vin]["current_action"] is None

    assert vins(get_list(client, data, action_type="UNDER_REVIEW")) == ["3"]
    assert vins(get_list(client, data, action_type="AUCTION_PLANNED")) == []
    # aging cars that nobody has planned anything for yet
    assert vins(get_list(client, data, aging=True, has_action=False)) == ["4"]


def test_update_stocked_on_changes_aging(client, data):
    vid = data["camry"].id
    r = client.patch(f"/vehicles/{vid}", json={"stocked_on": str(data["today"] - timedelta(days=100))})
    assert r.status_code == 200, r.text
    assert r.json()["days_in_stock"] == 100 and r.json()["is_aging"] is True


def test_update_stocked_on_validation(client, data):
    future = str(data["today"] + timedelta(days=1))
    assert client.patch(f"/vehicles/{data['camry'].id}", json={"stocked_on": future}).status_code == 422
    # sold car: stocked_on may not move after its sold_on
    sold = data["sold"]
    after_sale = str(sold.sold_on + timedelta(days=1))
    assert client.patch(f"/vehicles/{sold.id}", json={"stocked_on": after_sale}).status_code == 422
    assert client.patch(f"/vehicles/{sold.id}", json={"stocked_on": None}).status_code == 422


def test_get_by_vin(client, data):
    crv = data["crv"]
    r = client.get(f"/vehicles/by-vin/{crv.vin}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == crv.id and body["vin"] == crv.vin
    assert body == client.get(f"/vehicles/{crv.id}").json()  # same detail as lookup by id


def test_get_by_vin_is_case_insensitive(client, data):
    r = client.get(f"/vehicles/by-vin/{data['crv'].vin.lower()}")
    assert r.status_code == 200 and r.json()["id"] == data["crv"].id


def test_get_by_vin_not_found(client):
    r = client.get("/vehicles/by-vin/ZZZZZZZZZZZZZZZZZ")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


@pytest.mark.parametrize("bad_vin", ["SHORT", "TESTVIN00000000012", "TESTVIN-000000001"])
def test_get_by_vin_invalid_format(client, bad_vin):
    assert client.get(f"/vehicles/by-vin/{bad_vin}").status_code == 422


def test_update_by_vin(client, data):
    crv = data["crv"]
    r = client.patch(f"/vehicles/by-vin/{crv.vin.lower()}", json={"price": "950000000.00"})
    assert r.status_code == 200, r.text
    assert r.json()["id"] == crv.id and Decimal(r.json()["price"]) == Decimal("950000000")
    assert Decimal(client.get(f"/vehicles/{crv.id}").json()["price"]) == Decimal("950000000")


def test_update_by_vin_applies_same_rules(client, data):
    vin = data["camry"].vin
    future = str(data["today"] + timedelta(days=1))
    assert client.patch(f"/vehicles/by-vin/{vin}", json={"sold_on": future}).status_code == 422
    assert client.patch(f"/vehicles/by-vin/{vin}", json={}).status_code == 422
    assert client.patch(f"/vehicles/by-vin/{vin}", json={"vin": "X"}).status_code == 422


def test_update_by_vin_not_found_and_bad_format(client):
    assert client.patch("/vehicles/by-vin/ZZZZZZZZZZZZZZZZZ", json={"price": 1}).status_code == 404
    assert client.patch("/vehicles/by-vin/SHORT", json={"price": 1}).status_code == 422
