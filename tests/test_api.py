"""
API tests using an in-memory SQLite database.
No Postgres or Redis needed — just run: pytest tests/ -v
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db.models import Base
from app.db.session import get_db

engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def create_user(email="test@example.com"):
    r = client.post("/api/v1/users/", json={"email": email})
    assert r.status_code == 201
    return r.json()


def create_alert(user_id: int, **kwargs):
    payload = {
        "origin": "DUB",
        "destination": "BCN",
        "threshold_price": 49.99,
        **kwargs,
    }
    r = client.post(f"/api/v1/users/{user_id}/alerts/", json=payload)
    return r


# ---------------------------------------------------------------------------
# User tests
# ---------------------------------------------------------------------------

class TestUsers:
    def test_create_user(self):
        r = client.post("/api/v1/users/", json={"email": "new@example.com"})
        assert r.status_code == 201
        assert r.json()["email"] == "new@example.com"

    def test_duplicate_email_rejected(self):
        client.post("/api/v1/users/", json={"email": "dupe@example.com"})
        r = client.post("/api/v1/users/", json={"email": "dupe@example.com"})
        assert r.status_code == 409

    def test_get_user(self):
        user = create_user("get@example.com")
        r = client.get(f"/api/v1/users/{user['id']}")
        assert r.status_code == 200
        assert r.json()["email"] == "get@example.com"

    def test_get_missing_user(self):
        assert client.get("/api/v1/users/9999").status_code == 404

    def test_delete_user(self):
        user = create_user("del@example.com")
        assert client.delete(f"/api/v1/users/{user['id']}").status_code == 204
        assert client.get(f"/api/v1/users/{user['id']}").status_code == 404


# ---------------------------------------------------------------------------
# Alert tests
# ---------------------------------------------------------------------------

class TestAlerts:
    def test_create_basic_alert(self):
        user = create_user()
        r = create_alert(user["id"])
        assert r.status_code == 201
        data = r.json()
        assert data["origin"] == "DUB"
        assert data["destination"] == "BCN"
        assert data["threshold_price"] == 49.99
        assert data["is_active"] is True
        assert data["departure_date"] is None
        assert data["max_duration_hours"] is None

    def test_create_alert_with_all_fields(self):
        user = create_user("full@example.com")
        r = create_alert(
            user["id"],
            origin="LHR",
            destination="JFK",
            threshold_price=299.0,
            departure_date="2025-12-20",
            max_duration_hours=8.5,
            currency="GBP",
        )
        assert r.status_code == 201
        data = r.json()
        assert data["departure_date"] == "2025-12-20"
        assert data["max_duration_hours"] == 8.5
        assert data["currency"] == "GBP"

    def test_iata_codes_uppercased(self):
        user = create_user("upper@example.com")
        r = create_alert(user["id"], origin="dub", destination="lhr")
        assert r.status_code == 201
        assert r.json()["origin"] == "DUB"
        assert r.json()["destination"] == "LHR"

    def test_invalid_iata_code_rejected(self):
        user = create_user("bad_iata@example.com")
        r = create_alert(user["id"], origin="DUBLIN")
        assert r.status_code == 422

    def test_negative_threshold_rejected(self):
        user = create_user("neg@example.com")
        r = create_alert(user["id"], threshold_price=-10)
        assert r.status_code == 422

    def test_list_alerts(self):
        user = create_user("list@example.com")
        create_alert(user["id"], destination="BCN")
        create_alert(user["id"], destination="AMS")
        r = client.get(f"/api/v1/users/{user['id']}/alerts/")
        assert r.status_code == 200
        assert len(r.json()) == 2

    def test_update_threshold(self):
        user = create_user("upd@example.com")
        alert = create_alert(user["id"]).json()
        r = client.patch(
            f"/api/v1/users/{user['id']}/alerts/{alert['id']}",
            json={"threshold_price": 35.0},
        )
        assert r.status_code == 200
        assert r.json()["threshold_price"] == 35.0

    def test_pause_alert(self):
        user = create_user("pause@example.com")
        alert = create_alert(user["id"]).json()
        r = client.patch(
            f"/api/v1/users/{user['id']}/alerts/{alert['id']}",
            json={"is_active": False},
        )
        assert r.status_code == 200
        assert r.json()["is_active"] is False

    def test_delete_alert(self):
        user = create_user("delal@example.com")
        alert = create_alert(user["id"]).json()
        assert client.delete(f"/api/v1/users/{user['id']}/alerts/{alert['id']}").status_code == 204
        assert client.get(f"/api/v1/users/{user['id']}/alerts/{alert['id']}").status_code == 404

    def test_alert_for_missing_user(self):
        r = create_alert(9999)
        assert r.status_code == 404

    def test_create_return_alert(self):
        user = create_user("return@example.com")
        r = create_alert(
            user["id"],
            trip_type="return",
            departure_date="2025-08-15",
            return_date="2025-08-22",
            threshold_price=149.99,
        )
        assert r.status_code == 201
        data = r.json()
        assert data["trip_type"] == "return"
        assert data["return_date"] == "2025-08-22"

    def test_return_trip_without_return_date_rejected(self):
        user = create_user("noreturn@example.com")
        r = create_alert(user["id"], trip_type="return")
        assert r.status_code == 422

    def test_return_date_before_departure_rejected(self):
        user = create_user("baddate@example.com")
        r = create_alert(
            user["id"],
            trip_type="return",
            departure_date="2025-08-22",
            return_date="2025-08-15",
        )
        assert r.status_code == 422

    def test_invalid_trip_type_rejected(self):
        user = create_user("badtrip@example.com")
        r = create_alert(user["id"], trip_type="round_trip")
        assert r.status_code == 422

    def test_one_way_default(self):
        user = create_user("oneway@example.com")
        r = create_alert(user["id"])
        assert r.status_code == 201
        assert r.json()["trip_type"] == "one_way"
        assert r.json()["return_date"] is None


        user = create_user("hist@example.com")
        alert = create_alert(user["id"]).json()
        r = client.get(f"/api/v1/users/{user['id']}/alerts/{alert['id']}/prices")
        assert r.status_code == 200
        assert r.json() == []

    def test_notifications_empty_initially(self):
        user = create_user("notif@example.com")
        alert = create_alert(user["id"]).json()
        r = client.get(f"/api/v1/users/{user['id']}/alerts/{alert['id']}/notifications")
        assert r.status_code == 200
        assert r.json() == []


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

def test_health():
    assert client.get("/health").json() == {"status": "ok"}
