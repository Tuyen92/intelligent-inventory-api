import pytest

from app.config import settings
from app.main import app
from app.services import inventory_service


def logs(client, **params):
    r = client.get("/request-logs", params=params)
    assert r.status_code == 200, r.text
    return r.json()["items"]


def call(client, path, request_id, method="GET", **kwargs):
    return client.request(method, path, headers={"X-Request-ID": request_id}, **kwargs)


def test_call_is_recorded(client, data):
    assert call(client, "/vehicles?make=Toyota&page=1", "t-ok").status_code == 200
    [entry] = logs(client, request_id="t-ok")
    assert (entry["method"], entry["path"], entry["query"], entry["status"]) == (
        "GET", "/vehicles", "make=Toyota&page=1", 200
    )
    assert entry["duration_ms"] >= 0 and entry["created_at"]


def test_generated_request_id_matches_response_header(client):
    r = client.get("/dealerships")
    assert len(logs(client, request_id=r.headers["X-Request-ID"])) == 1


def test_failed_calls_are_recorded(client):
    call(client, "/vehicles/999999999", "t-404")
    call(client, "/vehicles/abc", "t-422")
    assert logs(client, request_id="t-404")[0]["status"] == 404
    assert logs(client, request_id="t-422")[0]["status"] == 422


def test_unexpected_error_gives_500_with_request_id_and_is_recorded(client, monkeypatch):
    def boom(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(inventory_service, "get_vehicle", boom)
    r = call(client, "/vehicles/1", "t-500")
    assert r.status_code == 500
    assert r.headers["X-Request-ID"] == "t-500"
    assert r.headers["content-type"].startswith("application/problem+json")
    assert "secret detail" not in r.text
    assert logs(client, request_id="t-500")[0]["status"] == 500


@pytest.mark.parametrize("path", ["/health/live", "/health/ready", "/docs", "/openapi.json", "/request-logs"])
def test_noise_is_not_recorded(client, path):
    assert call(client, path, "t-noise").status_code == 200
    assert logs(client, request_id="t-noise") == []


def test_filters(client):
    call(client, "/dealerships", "t-f")
    call(client, "/vehicles/999999999", "t-f")
    call(client, "/vehicles/999999999", "t-f", method="PATCH", json={"price": 1})
    f = {"request_id": "t-f"}
    assert [e["method"] for e in logs(client, **f)] == ["PATCH", "GET", "GET"]  # newest first
    assert len(logs(client, **f, method="PATCH")) == 1
    assert len(logs(client, **f, path="VEHICLES")) == 2
    assert len(logs(client, **f, path="%")) == 0  # wildcards are literal
    assert len(logs(client, **f, status=200)) == 1
    assert len(logs(client, **f, errors_only=True)) == 2
    assert len(logs(client, **f, created_to="2000-01-01")) == 0
    page = client.get("/request-logs", params={**f, "page": 2, "page_size": 2}).json()
    assert (page["total"], page["pages"], len(page["items"])) == (3, 2, 1)


@pytest.mark.parametrize(
    "query", ["method=FLY", "status=99", "page=0", "path=%00", "color=red", "created_from=2026-12-02&created_to=2026-12-01"]
)
def test_invalid_filters(client, query):
    assert client.get(f"/request-logs?{query}").status_code == 422


def test_call_succeeds_even_if_the_log_cannot_be_saved(client):
    def broken():
        raise ConnectionError("database down")

    app.state.log_session_factory = broken  # the client fixture restores it
    assert client.get("/dealerships").status_code == 200


def test_nul_in_path_does_not_break_the_log(client):
    assert call(client, "/nothing%00here", "t-nul").status_code == 404
    assert logs(client, request_id="t-nul")[0]["path"] == "/nothinghere"


def test_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(settings, "request_log_enabled", False)
    call(client, "/dealerships", "t-off")
    assert logs(client, request_id="t-off") == []
