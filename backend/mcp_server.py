"""Official MCP Python SDK server. Tool handlers delegate to backend commerce services."""
from __future__ import annotations

import json
from contextvars import ContextVar
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

from fastapi import HTTPException
from jose import JWTError, jwt
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.orm import Session

from backend.core import SessionLocal, User, authenticate_token, settings
from backend.commerce import cancel_order, order_history, cart_summary, mutate_cart, preview_order, search_dishes, search_restaurants, track_order


class Result(BaseModel):
    """Common shape: refusals arrive in `error`; extra keys are kept."""
    model_config = ConfigDict(extra="allow")
    error: dict[str, Any] | None = None


class DishList(Result):
    dishes: list[dict[str, Any]] | None = None


class CartOut(Result):
    items: list[dict[str, Any]] | None = None
    total: str | None = None
    within_budget: bool | None = None


class PreviewOut(CartOut):
    confirmation_id: str | None = None
    expires_at: str | None = None


class OrderOut(Result):
    order_id: str | None = None
    status: str | None = None
    total: str | None = None


class JWTVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
            subject = claims.get("sub")
            if not subject:
                return None
            db = SessionLocal()
            try:
                if db.get(User, subject) is None:
                    return None
            finally:
                db.close()
            return AccessToken(token=token, client_id=subject, subject=subject, scopes=["twiggy"], expires_at=int(claims["exp"]), claims=claims)
        except (JWTError, KeyError, TypeError, ValueError):
            return None


_current_bearer: ContextVar[str | None] = ContextVar("mcp_bearer", default=None)
mcp = FastMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
    transport_security=TransportSecuritySettings(
        allowed_hosts=["localhost:*", "127.0.0.1:*", "testserver", "testserver:*", "*.onrender.com", *([urlparse(settings.backend_url).netloc] if settings.backend_url else [])],
        allowed_origins=["http://localhost:5173", "http://127.0.0.1:5173", settings.frontend_url],
    ),
    token_verifier=JWTVerifier(),
    auth=AuthSettings(issuer_url="https://twiggy-genie.local", resource_server_url="https://twiggy-genie.local", validate_token_resource=False),
)


def _identity() -> tuple[Session, User]:
    access_token = get_access_token()
    if access_token is None:
        raise ValueError("AUTH_REQUIRED: provide Authorization: Bearer <token>")
    token = access_token.token
    db = SessionLocal()
    try:
        user = authenticate_token(token, db)
        return db, user
    except Exception:
        db.close(); raise


@mcp.tool(name="search_restaurants")
def search_restaurants_tool(city: str | None = None, cuisine: str | None = None, name: str | None = None, min_rating: float | None = None) -> dict[str, Any]:
    """Search actual restaurants by city, cuisine, name and minimum rating."""
    db, _user = _identity()
    try: return {"restaurants": search_restaurants(db, city, cuisine, name, True, min_rating)}
    finally: db.close()


@mcp.tool(name="search_dishes")
def search_dishes_tool(text: str | None = None, restaurant_id: str | None = None, max_price: float | None = None, spice_min: int | None = None, jain_only: bool = False, cuisine: str | None = None, max_eta_minutes: int | None = None) -> DishList:
    """Search available dishes, enforcing the authenticated user's diet and allergens."""
    db, user = _identity()
    try: return {"dishes": search_dishes(db, user, text, restaurant_id, Decimal(str(max_price)) if max_price is not None else None, spice_min, jain_only, limit=15, cuisine=cuisine, max_eta=max_eta_minutes)}
    finally: db.close()


@mcp.tool(name="get_user_profile")
def get_user_profile() -> dict[str, Any]:
    """Get the authenticated user's food preferences and budget."""
    db, user = _identity()
    try: return {"diet": user.diet, "allergens": json.loads(user.allergens), "city": user.city, "budget": str(user.budget), "address": user.address}
    finally: db.close()


@mcp.tool(name="get_delivery_estimate")
def get_delivery_estimate(restaurant_id: str) -> dict[str, Any]:
    """Return a clearly marked simulated delivery estimate for a restaurant."""
    from backend.core import Restaurant
    from backend.commerce import estimated_eta
    db, user = _identity()
    try:
        restaurant = db.get(Restaurant, restaurant_id)
        if restaurant is None: return {"error": {"code": "RESTAURANT_NOT_FOUND", "message": "Restaurant not found"}}
        return estimated_eta(restaurant, user)
    finally: db.close()


@mcp.tool(name="manage_cart")
def manage_cart(action: str, dish_id: str | None = None, quantity: int | None = None) -> dict[str, Any]:
    """Manage the authenticated user's cart: create, add, update, remove, clear, or view."""
    db, user = _identity()
    try: return mutate_cart(db, user, action, dish_id, quantity)
    finally: db.close()


@mcp.tool(name="prepare_order")
def prepare_order() -> dict[str, Any]:
    """Validate and preview the current cart; returns a short-lived confirmation ID."""
    db, user = _identity()
    try: return preview_order(db, user)
    finally: db.close()


@mcp.tool(name="place_order")
def place_order(confirmation_id: str, confirm_high_value: bool = False) -> OrderOut:
    """Place a simulated order. Call only after the user said yes to the preview.
    Above 2000 rupees, ask the user a second time, then set confirm_high_value=true."""
    from backend.core import Confirmation
    from backend.commerce import place_order as create_order, grant_explicit_consent

    def go(db, user):
        record = db.get(Confirmation, confirmation_id)
        if record and record.user_id == user.id:
            if record.total > 2000 and not confirm_high_value:
                return {"error": {"code": "HIGH_VALUE_CONFIRMATION_REQUIRED", "message": "Total is above 2000 rupees. Ask the user again."}}
            grant_explicit_consent(db, user, confirmation_id)
        return create_order(db, user, confirmation_id)
    return _run(go)


@mcp.tool(name="track_order")
def track_order_tool(order_id: str) -> OrderOut:
    """Track an order owned by the authenticated user."""
    db, user = _identity()
    try: return track_order(db, user, order_id)
    finally: db.close()


def _run(fn):
    """Run fn as the authenticated user; return guardrail refusals as data."""
    db, user = _identity()
    try:
        return fn(db, user)
    except HTTPException as exc:
        return {"error": exc.detail}
    finally:
        db.close()


@mcp.tool(name="get_menu")
def get_menu_tool(restaurant_id: str) -> DishList:
    """Menu of one restaurant, filtered by the user's diet and allergens."""
    return _run(lambda db, u: {"dishes": search_dishes(db, u, restaurant_id=restaurant_id)})


@mcp.tool(name="add_to_cart")
def add_to_cart_tool(dish_id: str, quantity: int = 1) -> CartOut:
    """Add a dish to the cart. Diet, allergen and closed-restaurant rules are enforced."""
    return _run(lambda db, u: mutate_cart(db, u, "add", dish_id, quantity))


@mcp.tool(name="view_cart")
def view_cart_tool() -> CartOut:
    """Show the current cart."""
    return _run(lambda db, u: cart_summary(db, u))


@mcp.tool(name="preview_order")
def preview_order_tool() -> PreviewOut:
    """Preview the cart and get a confirmation_id. Show it to the user and wait for a yes."""
    return _run(lambda db, u: preview_order(db, u))


@mcp.tool(name="cancel_order")
def cancel_order_tool(order_id: str) -> OrderOut:
    """Cancel an order that is not yet being prepared."""
    return _run(lambda db, u: cancel_order(db, u, order_id))


@mcp.tool(name="get_order_history")
def get_order_history_tool() -> dict[str, Any]:
    """The user's recent orders. Use for 'my usual' or 'same as last time'."""
    return _run(lambda db, u: {"orders": order_history(db, u)})


def auth_context_middleware(app):
    """ASGI middleware copying per-request bearer token into tool context safely."""
    async def wrapped(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        headers = {key.lower(): value.decode("latin1") for key, value in scope.get("headers", [])}
        header = headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else None
        context_token = _current_bearer.set(token)
        try:
            await app(scope, receive, send)
        finally:
            _current_bearer.reset(context_token)
    return wrapped


mcp_app = auth_context_middleware(mcp.streamable_http_app())
