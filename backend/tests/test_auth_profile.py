from fastapi.testclient import TestClient
from backend.main import app
from uuid import uuid4


def test_signup_login_and_profile_update():
    with TestClient(app) as client:
        created = client.post("/api/auth/signup", json={"email": f"profile-{uuid4().hex}@example.com", "password": "safe-password", "display_name": "Test"})
        assert created.status_code == 200
        token = created.json()["token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        changed = client.patch("/api/profile", json={"diet": "jain", "allergens": ["peanuts"], "city": "Chennai", "budget": 450})
        assert changed.status_code == 200
        assert changed.json()["diet"] == "jain" and changed.json()["budget"] == "450.00"
        client.headers.clear()
        login = client.post("/api/auth/login", json={"email": created.json()["user"]["email"], "password": "safe-password"})
        assert login.status_code == 200
        assert client.get("/api/profile").status_code == 401
