import json
from decimal import Decimal
from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from backend.core import Base, Confirmation, Dish, Restaurant, User
from backend.commerce import grant_explicit_consent, mutate_cart, place_order, preview_order


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close(); Base.metadata.drop_all(engine)


def setup(db):
    u = User(email="u@example.com", password_hash="x", diet="veg", allergens="[]", city="Chennai", budget=500)
    r = Restaurant(id="R01", name="Open", city="Chennai", cuisine="South Indian", is_open=True)
    db.add_all([u, r]); db.flush()
    d = Dish(id="D01", restaurant_id="R01", name="Idli", veg_type="veg", jain_friendly=True, allergens=json.dumps([]), price=Decimal("50"))
    db.add(d); db.commit()
    return u, d


def test_placement_requires_granted_consent_and_cross_user_rejected(db):
    user, dish = setup(db)
    mutate_cart(db, user, "add", dish.id, 1)
    pv = preview_order(db, user)
    c = db.get(Confirmation, pv["confirmation_id"])
    with pytest.raises(HTTPException) as err: place_order(db, user, c.id)
    assert err.value.detail["code"] == "CONFIRMATION_REQUIRED"
    other = User(email="other@example.com", password_hash="x", diet="veg", allergens="[]", city="Chennai", budget=500)
    db.add(other); db.commit()
    with pytest.raises(HTTPException) as err: grant_explicit_consent(db, other, c.id)
    assert err.value.status_code == 403
    grant_explicit_consent(db, user, c.id)
    assert place_order(db, user, c.id)["simulated"]
