from sqlalchemy.exc import OperationalError

from app.db import get_session
from app.main import app


class BrokenSession:
    def execute(self, *_):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_live(client):
    r = client.get("/health/live")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_ready_when_database_is_up(client):
    r = client.get("/health/ready")
    assert r.status_code == 200 and r.json() == {"status": "ready"}


def test_database_down_is_not_ready_but_still_live(client):
    app.dependency_overrides[get_session] = lambda: BrokenSession()
    assert client.get("/health/ready").status_code == 503
    assert client.get("/health/live").status_code == 200
