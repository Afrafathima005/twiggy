import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import core
from backend.core import Base, Cart, CartItem, Dish, Restaurant, User
from backend.main import app
from backend.core import get_db
from backend.ingest import ingest


@pytest.fixture()
def client(tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)
    def override_db():
        db = TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override_db
    original_session = core.SessionLocal
    core.SessionLocal = TestingSession
    # API startup auto seeding is disabled for this isolated fixture.
    test_client = TestClient(app, raise_server_exceptions=True)
    yield test_client, TestingSession
    test_client.close()
    app.dependency_overrides.clear()
    core.SessionLocal = original_session
    Base.metadata.drop_all(engine)


def seed(db):
    db.add(Restaurant(id="R001", name="Test Kitchen", city="Chennai", cuisine="South Indian", description="", lat=13.0, lng=80.0, rating=4.5, open_hours="10-23", is_open=True, price_band=1))
    db.add(Restaurant(id="R002", name="Closed Kitchen", city="Chennai", cuisine="South Indian", is_open=False))
    db.flush()
    db.add(Dish(id="D0001", restaurant_id="R001", name="Masala Dosa", veg_type="veg", jain_friendly=True, spice_level=4, allergens=json.dumps(["peanut"]), price=Decimal("120"), prep_minutes=10, rating=4.4))
    db.add(Dish(id="D0002", restaurant_id="R001", name="Idli", veg_type="veg", jain_friendly=True, spice_level=1, allergens=json.dumps([]), price=Decimal("80"), prep_minutes=8, rating=4.2))
    db.add(Dish(id="D0003", restaurant_id="R002", name="Paneer", veg_type="veg", jain_friendly=True, spice_level=1, allergens=json.dumps([]), price=Decimal("150"), prep_minutes=8, rating=4.0))
    db.commit()


def create_eval(client, diet="veg", allergens=None, budget=500):
    response = client.post("/api/eval/token", json={"diet": diet, "allergens": allergens or [], "city": "Chennai", "budget": budget})
    assert response.status_code == 200
    client.headers.update({"Authorization": f"Bearer {response.json()['token']}"})


def test_signup_login_profile_and_eval(client):
    c, _ = client
    result = c.post("/api/auth/signup", json={"email": "a@example.com", "password": "verysecure", "display_name": "A"})
    assert result.status_code == 200
    c.headers.update({"Authorization": f"Bearer {result.json()['token']}"})
    assert c.get("/api/profile").status_code == 200
    assert c.post("/api/auth/login", json={"email": "a@example.com", "password": "verysecure"}).status_code == 200
    c.headers.clear()
    create_eval(c, allergens=["peanuts"])
    assert c.get("/api/profile").json()["allergens"] == ["peanuts"]


def test_seed_and_allergen_guardrail_cart_preview_confirmation(client):
    c, Factory = client
    db = Factory(); seed(db); db.close()
    create_eval(c, allergens=["peanuts"], budget=500)
    assert c.get("/api/dishes").status_code == 200
    blocked = c.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
    assert blocked.status_code == 422
    add = c.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 2})
    assert add.status_code == 200 and add.json()["total"] == "160.00"
    preview = c.post("/api/cart/preview").json()
    assert preview["requires_explicit_confirmation"]
    assert c.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}).status_code == 409
    assert c.post("/api/orders/consent", json={"confirmation_id": preview["confirmation_id"]}).status_code == 200
    order = c.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]})
    assert order.status_code == 200 and order.json()["simulated"]
    repeated = c.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]})
    assert repeated.status_code in {403, 409}


def test_closed_restaurant_and_user_isolation(client):
    c, Factory = client
    db = Factory(); seed(db); db.close()
    create_eval(c)
    assert c.post("/api/cart/items", json={"dish_id": "D0003"}).status_code == 409
    preview = c.post("/api/cart/preview")
    assert preview.status_code == 409
    c.headers.clear(); create_eval(c)
    assert c.get("/api/orders/not-an-order").status_code == 404


def test_idempotent_dataset_ingestion(client):
    _, Factory = client
    db = Factory()
    root = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    first = ingest(db, root / "restaurants.json", root / "dishes.json")
    second = ingest(db, root / "restaurants.json", root / "dishes.json")
    assert first["restaurants_imported"] == 120 and first["dishes_imported"] == 3000
    assert second["restaurants_imported"] == 120 and second["dishes_imported"] == 3000
    assert db.query(Restaurant).count() == 120 and db.query(Dish).count() == 3000
    db.close()
