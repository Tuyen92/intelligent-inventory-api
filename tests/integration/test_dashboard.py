from decimal import Decimal


def summary(client, data):
    r = client.get("/dashboard/summary", params={"dealership_id": data["dealer"].id})
    assert r.status_code == 200, r.text
    return r.json()


def test_summary_counts_only_in_stock_cars(client, data):
    s = summary(client, data)
    # in stock: camry 10d, civic 90d, crv 91d, ranger 200d. The sold Vios is excluded.
    assert s["aging_threshold_days"] == 90
    assert s["total_in_stock"] == 4
    assert s["aging_count"] == 2  # crv, ranger (90 days is not aging)
    assert s["aging_ratio"] == 0.5
    assert Decimal(s["inventory_value"]) == Decimal("3500000000")
    assert Decimal(s["aging_value"]) == Decimal("1900000000")
    assert s["avg_days_in_stock"] == 97.8  # (10 + 90 + 91 + 200) / 4 = 97.75
    assert s["max_days_in_stock"] == 200


def test_summary_age_buckets(client, data):
    buckets = {b["label"]: b["count"] for b in summary(client, data)["age_buckets"]}
    assert buckets == {"0-30": 1, "31-60": 0, "61-90": 1, "91-180": 1, "181+": 1}


def test_summary_breakdowns(client, data):
    s = summary(client, data)
    assert s["aging_by_make"] == [{"make": "Ford", "count": 1}, {"make": "Honda", "count": 1}]
    assert s["aging_by_action_type"] == [{"action_type": "UNDER_REVIEW", "count": 1}]
    assert s["aging_without_action"] == 1  # ranger


def test_summary_reacts_to_actions(client, data):
    client.post(
        f"/vehicles/{data['ranger'].id}/actions",
        json={"action_type": "AUCTION_PLANNED", "manager_id": data["manager"].id},
    )
    s = summary(client, data)
    assert s["aging_without_action"] == 0
    assert {a["action_type"]: a["count"] for a in s["aging_by_action_type"]} == {
        "AUCTION_PLANNED": 1, "UNDER_REVIEW": 1
    }


def test_summary_empty_dealership(client):
    s = client.get("/dashboard/summary", params={"dealership_id": 999_999_999}).json()
    assert s["total_in_stock"] == 0 and s["aging_ratio"] == 0.0
    assert s["avg_days_in_stock"] is None


def test_summary_all_dealerships(client):
    assert client.get("/dashboard/summary").status_code == 200
