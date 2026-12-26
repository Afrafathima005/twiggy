from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, contains_eager

from backend.core import Cart, CartItem, Confirmation, Dish, Order, OrderItem, Restaurant, User, settings

ALIASES = {"peanuts": "peanut", "groundnut": "peanut", "tree nuts": "tree_nut", "tree-nut": "tree_nut", "soya": "soy", "eggs": "egg", "milk": "dairy"}


def normalize(value: str) -> str:
    key = re.sub(r"[\s_-]+", " ", value.strip().lower())
    normalized = ALIASES.get(key, key)
    return normalized.replace(" ", "_") if normalized in {"tree nut", "tree nuts"} else normalized


def allergens_of(dish: Dish) -> list[str] | None:
    if dish.allergens is None:
        return None
    return [normalize(x) for x in json.loads(dish.allergens)]


def diet_allowed(user: User, dish: Dish) -> bool:
    diet = user.diet.lower()
    kind = (dish.veg_type or "").lower()
    if diet in {"veg", "vegetarian", "vegan"} and kind != "veg":
        return False
    if diet == "eggetarian" and kind not in {"veg", "egg", "eggetarian"}:
        return False
    if diet == "jain" and dish.jain_friendly is not True:
        return False
    if diet == "vegan" and any(x in normalize(dish.name) for x in ("paneer", "cheese", "curd", "ghee", "butter", "milk")):
        return False
    return True


def allergen_allowed(user: User, dish: Dish) -> bool:
    blocked = {normalize(x) for x in json.loads(user.allergens or "[]")}
    if not blocked:
        return True
    known = allergens_of(dish)
    return known is not None and not blocked.intersection(known)


def estimated_eta(restaurant: Restaurant, user: User, prep_minutes: int = 20) -> dict:
    # Dataset has restaurant coordinates but no user coordinates; use city-level simulated travel.
    travel = 25
    method = "simulated_city_fallback"
    if user.address:
        match = re.search(r"(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)", user.address)
        if match and restaurant.lat is not None and restaurant.lng is not None:
            lat2, lng2 = map(float, match.groups())
            rad = math.pi / 180
            a = math.sin((lat2 - restaurant.lat) * rad / 2) ** 2 + math.cos(restaurant.lat * rad) * math.cos(lat2 * rad) * math.sin((lng2 - restaurant.lng) * rad / 2) ** 2
            km = 6371 * 2 * math.asin(math.sqrt(a))
            travel = max(5, math.ceil(km / 0.35))  # deterministic urban-average 21 km/h
            method = "simulated_coordinate_route"
    return {"minutes": prep_minutes + travel, "label": "simulated estimate", "method": method, "assumption": "25-minute city-level travel fallback; coordinate mode uses 21 km/h straight-line urban average"}


def find_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


def cart_summary(db: Session, user: User) -> dict:
    cart = find_or_create_cart(db, user)
    db.flush()
    lines = []
    subtotal = Decimal("0.00")
    eta = None
    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    for item in cart.items:
        dish = item.dish
        line_total = Decimal(item.unit_price) * item.quantity
        subtotal += line_total
        known_allergens = allergens_of(dish)
        lines.append({"dish_id": dish.id, "name": dish.name, "quantity": item.quantity, "unit_price": str(item.unit_price), "line_total": str(line_total), "veg_type": dish.veg_type, "allergens": known_allergens, "allergens_known": known_allergens is not None})
        eta = max(eta or 0, estimated_eta(restaurant, user, dish.prep_minutes or 20)["minutes"]) if restaurant else None
    return {"id": cart.id, "version": cart.version, "restaurant": restaurant.name if restaurant else None, "restaurant_id": cart.restaurant_id, "items": lines, "subtotal": str(subtotal), "delivery_fee": "0.00", "total": str(subtotal), "budget": str(user.budget), "within_budget": subtotal <= Decimal(user.budget), "eta": {"minutes": eta, "label": "simulated estimate"} if eta else None}


def search_restaurants(db: Session, city: str | None = None, cuisine: str | None = None, name: str | None = None, open_only: bool = True, min_rating: float | None = None) -> list[dict]:
    query = select(Restaurant)
    if city: query = query.where(Restaurant.city.ilike(f"%{city}%"))
    if cuisine: query = query.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if name: query = query.where(Restaurant.name.ilike(f"%{name}%"))
    if open_only: query = query.where(Restaurant.is_open.is_(True))
    if min_rating is not None: query = query.where(Restaurant.rating >= min_rating)
    return [{"id": r.id, "name": r.name, "city": r.city, "cuisine": r.cuisine, "rating": r.rating, "is_open": r.is_open, "price_band": r.price_band} for r in db.scalars(query.order_by(Restaurant.rating.desc().nullslast()).limit(100)).all()]


def search_dishes(db: Session, user: User, text: str | None = None, restaurant_id: str | None = None, max_price: Decimal | None = None, spice_min: int | None = None, jain_only: bool = False, limit: int = 100, restaurant_name: str | None = None, cuisine: str | None = None, max_eta: int | None = None) -> list[dict]:
    q = select(Dish).join(Dish.restaurant).options(contains_eager(Dish.restaurant)).where(Restaurant.is_open.is_(True))
    if user.city:
        q = q.where(Restaurant.city.ilike(f"%{user.city.strip()}%"))
    if text and restaurant_name:
        q = q.where(or_(Dish.name.ilike(f"%{text}%"), Restaurant.name.ilike(f"%{restaurant_name}%")))
    elif text:
        q = q.where(Dish.name.ilike(f"%{text}%"))
    elif restaurant_name:
        q = q.where(Restaurant.name.ilike(f"%{restaurant_name}%"))
    if restaurant_id:
        q = q.where(Dish.restaurant_id == restaurant_id)
    if max_price is not None:
        q = q.where(Dish.price <= max_price)
    if spice_min is not None:
        q = q.where(Dish.spice_level >= spice_min)
    if jain_only:
        q = q.where(Dish.jain_friendly.is_(True))
    if cuisine:
        q = q.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    results = []
    for d in db.scalars(q.limit(1000)).all():
        if not diet_allowed(user, d) or not allergen_allowed(user, d):
            continue
        r = d.restaurant
        if max_eta is not None and estimated_eta(r, user, d.prep_minutes or 20)["minutes"] > max_eta:
            continue
        results.append({"id": d.id, "name": d.name, "restaurant_id": r.id, "restaurant": r.name, "city": r.city, "cuisine": r.cuisine, "price": str(d.price), "veg_type": d.veg_type, "jain_friendly": d.jain_friendly, "spice_level": d.spice_level, "allergens": allergens_of(d), "allergens_known": d.allergens is not None, "rating": d.rating, "prep_minutes": d.prep_minutes, "eta": estimated_eta(r, user, d.prep_minutes or 20)})
        if len(results) >= limit:
            break
    return results


def mutate_cart(db: Session, user: User, action: str, dish_id: str | None = None, quantity: int | None = None) -> dict:
    cart = find_or_create_cart(db, user)
    action = action.lower()
    if action == "view":
        return cart_summary(db, user)
    if action == "clear":
        cart.items.clear(); cart.restaurant_id = None; cart.version += 1
        db.commit()
        return cart_summary(db, user)
    if action not in {"add", "update", "remove"} or not dish_id:
        raise HTTPException(400, detail={"code": "INVALID_CART_ACTION", "message": "Use add, update, remove, clear, or view with valid item fields"})
    if quantity is not None and not 1 <= quantity <= 20:
        raise HTTPException(400, detail={"code": "INVALID_QUANTITY", "message": "Quantity must be between 1 and 20"})
    item = next((x for x in cart.items if x.dish_id == dish_id), None)
    if action in {"update", "remove"} and item is None:
        raise HTTPException(404, detail={"code": "CART_ITEM_NOT_FOUND", "message": "Dish is not in this cart"})
    if action == "remove":
        cart.items.remove(item)
        if not cart.items:
            cart.restaurant_id = None
    else:
        dish = db.get(Dish, dish_id)
        if dish is None:
            raise HTTPException(404, detail={"code": "DISH_NOT_FOUND", "message": "Dish ID was not found"})
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if not restaurant.is_open:
            raise HTTPException(409, detail={"code": "RESTAURANT_CLOSED", "message": "Closed restaurants cannot accept orders"})
        if not diet_allowed(user, dish):
            raise HTTPException(422, detail={"code": "DIET_RESTRICTION", "message": "Dish conflicts with the profile diet"})
        if not allergen_allowed(user, dish):
            raise HTTPException(422, detail={"code": "ALLERGEN_BLOCKED", "message": "Dish contains or has unknown information for a restricted allergen"})
        if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
            raise HTTPException(409, detail={"code": "SINGLE_RESTAURANT_CART", "message": "Clear the cart before choosing another restaurant"})
        cart.restaurant_id = dish.restaurant_id
        if action == "add":
            if item:
                item.quantity = min(20, item.quantity + (quantity or 1))
            else:
                cart.items.append(CartItem(dish_id=dish.id, quantity=quantity or 1, unit_price=dish.price))
        elif action == "update":
            item.quantity = quantity or 1
            item.unit_price = dish.price
    cart.version += 1
    db.commit()
    return cart_summary(db, user)


def preview_order(db: Session, user: User) -> dict:
    cart = find_or_create_cart(db, user)
    summary = cart_summary(db, user)
    if not summary["items"]:
        raise HTTPException(409, detail={"code": "EMPTY_CART", "message": "Add an item before preparing the order"})
    if not summary["within_budget"]:
        raise HTTPException(422, detail={"code": "BUDGET_EXCEEDED", "message": "Cart total exceeds the profile budget"})
    # Strictly revalidate current catalog facts at preview.
    for item in cart.items:
        dish = db.get(Dish, item.dish_id)
        if not diet_allowed(user, dish) or not allergen_allowed(user, dish):
            raise HTTPException(422, detail={"code": "GUARDRAIL_REJECTED", "message": "Cart no longer satisfies profile restrictions"})
    snapshot = json.dumps({"cart_id": cart.id, "version": cart.version, "items": [{"dish_id": x.dish_id, "quantity": x.quantity, "unit_price": f"{x.unit_price:.2f}"} for x in cart.items], "total": summary["total"]}, sort_keys=True)
    confirmation = Confirmation(user_id=user.id, cart_id=cart.id, cart_version=cart.version, snapshot=snapshot, total=Decimal(summary["total"]), expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.confirmation_ttl_seconds))
    db.add(confirmation); db.commit()
    return {**summary, "confirmation_id": confirmation.id, "expires_at": confirmation.expires_at.isoformat(), "requires_explicit_confirmation": True, "simulated": True}


def place_order(db: Session, user: User, confirmation_id: str) -> dict:
    confirmation = db.scalar(select(Confirmation).where(Confirmation.id == confirmation_id).with_for_update())
    if confirmation is None or confirmation.user_id != user.id:
        raise HTTPException(403, detail={"code": "INVALID_CONFIRMATION", "message": "Confirmation is invalid or belongs to another user"})
    now = datetime.now(timezone.utc)
    expiry = confirmation.expires_at.replace(tzinfo=timezone.utc) if confirmation.expires_at.tzinfo is None else confirmation.expires_at
    if expiry <= now:
        raise HTTPException(410, detail={"code": "CONFIRMATION_EXPIRED", "message": "Prepare the order again to obtain a fresh confirmation"})
    if confirmation.consumed:
        raise HTTPException(409, detail={"code": "CONFIRMATION_REUSED", "message": "This confirmation was already used"})
    if not confirmation.consent_granted:
        raise HTTPException(409, detail={"code": "CONFIRMATION_REQUIRED", "message": "Record explicit confirmation for the latest preview before placing the order"})
    cart = db.get(Cart, confirmation.cart_id)
    current = cart_summary(db, user)
    expected = json.loads(confirmation.snapshot)
    current_snapshot = {"cart_id": cart.id, "version": cart.version, "items": [{"dish_id": x.dish_id, "quantity": x.quantity, "unit_price": f"{x.unit_price:.2f}"} for x in cart.items], "total": current["total"]}
    if cart.version != confirmation.cart_version or json.dumps(current_snapshot, sort_keys=True) != confirmation.snapshot:
        raise HTTPException(409, detail={"code": "CART_CHANGED", "message": "Cart changed after preview; prepare it again"})
    if Decimal(current["total"]) > Decimal(user.budget):
        raise HTTPException(422, detail={"code": "BUDGET_EXCEEDED", "message": "Current total exceeds profile budget"})
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if not db.get(Restaurant, dish.restaurant_id).is_open:
            raise HTTPException(409, detail={"code": "RESTAURANT_CLOSED", "message": "Restaurant is closed"})
        if not diet_allowed(user, dish) or not allergen_allowed(user, dish):
            raise HTTPException(422, detail={"code": "GUARDRAIL_REJECTED", "message": "Current cart violates profile restrictions"})
        if Decimal(ci.unit_price) != Decimal(dish.price):
            raise HTTPException(409, detail={"code": "PRICE_CHANGED", "message": "Dish price changed; update and preview the cart again"})
    order = Order(user_id=user.id, cart_id=cart.id, total=Decimal(current["total"]))
    db.add(order); db.flush()
    for ci in cart.items:
        order.items.append(OrderItem(dish_id=ci.dish_id, quantity=ci.quantity, unit_price=ci.unit_price))
    confirmation.consumed = True
    cart.items.clear(); cart.restaurant_id = None; cart.version += 1
    db.commit()
    return {"order_id": order.id, "status": order.status, "total": str(order.total), "simulated": True, "message": "Simulated order placed"}


def grant_explicit_consent(db: Session, user: User, confirmation_id: str) -> dict:
    confirmation = db.scalar(select(Confirmation).where(Confirmation.id == confirmation_id).with_for_update())
    if confirmation is None or confirmation.user_id != user.id:
        raise HTTPException(403, detail={"code": "INVALID_CONFIRMATION", "message": "Confirmation is invalid or belongs to another user"})
    if confirmation.consumed:
        raise HTTPException(409, detail={"code": "CONFIRMATION_REUSED", "message": "This confirmation was already used"})
    if confirmation.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
        raise HTTPException(410, detail={"code": "CONFIRMATION_EXPIRED", "message": "Prepare the order again to obtain a fresh confirmation"})
    confirmation.consent_granted = True
    db.commit()
    return {"consent_recorded": True, "confirmation_id": confirmation.id}


def order_history(db: Session, user: User, limit: int = 5) -> list[dict]:
    rows = db.scalars(select(Order).where(Order.user_id == user.id, Order.status != "CANCELLED").order_by(Order.created_at.desc()).limit(limit)).all()
    return [{"order_id": o.id, "total": str(o.total), "items": [{"dish_id": i.dish_id, "name": i.dish.name, "restaurant": i.dish.restaurant.name, "quantity": i.quantity} for i in o.items]} for o in rows]


def cancel_order(db: Session, user: User, order_id: str) -> dict:
    status = track_order(db, user, order_id)["status"]
    if status not in {"PLACED", "ACCEPTED", "CANCELLED"}:
        raise HTTPException(409, detail={"code": "CANCEL_TOO_LATE", "message": "The order is already being prepared"})
    db.get(Order, order_id).status = "CANCELLED"
    db.commit()
    return {"order_id": order_id, "status": "CANCELLED"}


def track_order(db: Session, user: User, order_id: str) -> dict:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, detail={"code": "ORDER_NOT_FOUND", "message": "Order not found for this user"})
    if order.status == "CANCELLED":
        return {"order_id": order.id, "status": "CANCELLED", "total": str(order.total), "simulated": order.simulated, "timeline": []}
    created = order.created_at.replace(tzinfo=timezone.utc) if order.created_at.tzinfo is None else order.created_at
    elapsed = (datetime.now(timezone.utc) - created).total_seconds()
    stages = [(0, "PLACED"), (20, "ACCEPTED"), (60, "PREPARING"), (180, "OUT_FOR_DELIVERY"), (360, "DELIVERED")]
    status = next((name for seconds, name in reversed(stages) if elapsed >= seconds), "PLACED")
    order.status = status; db.commit()
    return {"order_id": order.id, "status": status, "total": str(order.total), "simulated": order.simulated, "timeline": [{"status": name, "elapsed_seconds": seconds, "complete": elapsed >= seconds} for seconds, name in stages]}
