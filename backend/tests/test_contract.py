from backend.mcp_server import mcp
from backend.commerce import cancel_order, mutate_cart, preview_order, grant_explicit_consent, place_order, track_order
from backend.tests.test_guardrails import db, setup_data  # noqa: F401


def test_required_tool_names():
    names = {t.name for t in mcp._tool_manager.list_tools()}
    assert {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"} <= names


def test_cancelled_order_stays_cancelled(db):
    user, _, dish = setup_data(db)
    mutate_cart(db, user, "add", dish.id, 1)
    cid = preview_order(db, user)["confirmation_id"]
    grant_explicit_consent(db, user, cid)
    oid = place_order(db, user, cid)["order_id"]
    cancel_order(db, user, oid)
    assert track_order(db, user, oid)["status"] == "CANCELLED"


def test_emptying_cart_releases_restaurant(db):
    user, _, dish = setup_data(db)
    mutate_cart(db, user, "add", dish.id, 1)
    assert mutate_cart(db, user, "remove", dish.id)["restaurant_id"] is None


def test_eta_filter(db):
    from backend.commerce import search_dishes
    user, _, _ = setup_data(db)
    assert search_dishes(db, user, max_eta=60)
    assert not search_dishes(db, user, max_eta=10)


def test_fast_search_never_drops_conditions(db):
    from backend.fast import fast_search
    user, _, _ = setup_data(db)
    assert "Lemon Rice" in fast_search("veg rice under 300 in 60 minutes", user, db)
    assert fast_search("rice under 300 no peanuts", user, db) is None
    assert fast_search("make it two", user, db) is None
    assert "No dish" in fast_search("rice under 50", user, db)


def test_login_locks_after_five_failures(db):
    import pytest
    from fastapi import HTTPException
    from backend.main import login
    from backend.schemas import LoginIn
    codes = []
    for _ in range(6):
        with pytest.raises(HTTPException) as error:
            login(LoginIn(email="nobody@example.com", password="wrong-password"), db)
        codes.append(error.value.status_code)
    assert codes == [401] * 5 + [429]


def test_rest_dish_filters(db):
    from backend.main import dishes
    user, _, _ = setup_data(db)
    base = dict(text=None, restaurant_id=None, restaurant_name=None, cuisine=None, max_price=None, jain_only=False, db=db, user=user)
    assert dishes(**base, veg_only=True, min_rating=4.0, max_eta=60)
    assert not dishes(**base, veg_only=True, min_rating=4.9, max_eta=60)
    assert not dishes(**base, veg_only=True, min_rating=None, max_eta=10)


def test_chat_allergy_is_enforced_in_code(db):
    import pytest
    from fastapi import HTTPException
    from backend.allergy import remember_allergens
    user, _, dish = setup_data(db)
    assert remember_allergens("something spicy, no peanuts or soy", user, db) == ["peanut", "soy"]
    assert remember_allergens("I have a dairy allergy", user, db) == ["dairy"]
    assert remember_allergens("egg biryani please", user, db) == []
    dish.allergens = '["peanut"]'
    db.commit()
    with pytest.raises(HTTPException):
        mutate_cart(db, user, "add", dish.id, 1)
