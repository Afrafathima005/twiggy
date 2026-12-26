from __future__ import annotations

import asyncio
import json
import queue
import threading
from types import SimpleNamespace
import time
from contextvars import ContextVar
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import Cart, CartItem, Confirmation, Dish, Order, Restaurant, SessionLocal, User, create_token, current_user, get_db, hash_password, init_db, settings, verify_password
from backend.schemas import CartAddIn, CartQuantityIn, ChatIn, CheckoutIn, EvalTokenIn, LoginIn, ProfileIn, SignupIn
from backend.commerce import cancel_order, cart_summary, grant_explicit_consent, mutate_cart, place_order, preview_order, search_dishes, search_restaurants, track_order
from backend.ingest import ingest
from backend.mcp_server import auth_context_middleware, mcp, mcp_app


explicit_consent: ContextVar[bool] = ContextVar("explicit_consent", default=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    data = Path(__file__).resolve().parent.parent / "twiggy_genie_v1"
    db = SessionLocal()
    try:
        if db.scalar(select(Restaurant.id).limit(1)) is None and (data / "restaurants.json").exists():
            ingest(db, data / "restaurants.json", data / "dishes.json")
    finally:
        db.close()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie API", version="1.0.0", description="Dataset-backed simulated food ordering with REST and MCP", lifespan=lifespan)
init_db()
_seed_db = SessionLocal()
try:
    _dataset_dir = Path(__file__).resolve().parent.parent / "twiggy_genie_v1"
    if _seed_db.scalar(select(Restaurant.id).limit(1)) is None and (_dataset_dir / "restaurants.json").exists():
        ingest(_seed_db, _dataset_dir / "restaurants.json", _dataset_dir / "dishes.json")
finally:
    _seed_db.close()
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url, "http://localhost:5173", "http://127.0.0.1:5173"], allow_origin_regex=r"http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?", allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"status": "ok", "ai_available": bool(settings.gemini_api_key and settings.gemini_model), "mcp": "/mcp"}


# Failed logins per email; in memory, so it resets on restart.
_failed_logins: dict[str, list[float]] = {}


def _stream_agent(message, history, user):
    """Run the agent in a thread and send each tool call as soon as it starts."""
    events: queue.Queue = queue.Queue()

    def work():
        try:
            from backend.agent import on_tool, run_gemini_chat, run_groq_chat
            on_tool.set(lambda name: events.put({"progress": name}))
            runner = run_groq_chat if settings.groq_api_key and settings.groq_model else run_gemini_chat
            events.put(asyncio.run(runner(message, history, user, None)))
        except Exception as exc:
            while getattr(exc, "exceptions", None):  # unwrap ExceptionGroup to the real error
                exc = exc.exceptions[0]
            print(f"AGENT ERROR {type(exc).__name__}: {str(exc)[:300]}", flush=True)
            events.put({"message": f"AI is temporarily unavailable ({type(exc).__name__}). Try a simple search like 'dosa under 200'.", "tool_trace": [], "confirmation_id": None})

    threading.Thread(target=work, daemon=True).start()
    while True:
        event = events.get()
        yield f"data: {json.dumps(event)}\n\n"
        if "message" in event:
            break
    yield "data: [DONE]\n\n"


@app.post("/api/auth/signup")
def signup(body: SignupIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, detail={"code": "EMAIL_EXISTS", "message": "An account with this email already exists"})
    user = User(email=email, password_hash=hash_password(body.password), display_name=body.display_name)
    db.add(user); db.commit(); db.refresh(user)
    return {"token": create_token(user.id), "user": profile_data(user)}


@app.post("/api/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    email, now = body.email.lower(), time.monotonic()
    recent = [t for t in _failed_logins.get(email, []) if now - t < 300]
    if len(recent) >= 5:
        raise HTTPException(429, detail={"code": "TOO_MANY_ATTEMPTS", "message": "Too many attempts. Try again in 5 minutes."})
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(body.password, user.password_hash):
        _failed_logins[email] = recent + [now]
        raise HTTPException(401, detail={"code": "LOGIN_FAILED", "message": "Email or password is incorrect"})
    return {"token": create_token(user.id), "user": profile_data(user)}


def profile_data(user):
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "diet": user.diet, "allergens": json.loads(user.allergens), "city": user.city, "address": user.address, "budget": str(user.budget)}


@app.get("/api/profile")
def get_profile(user: User = Depends(current_user)):
    return profile_data(user)


@app.patch("/api/profile")
def update_profile(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    values = body.model_dump(exclude_unset=True)
    if "diet" in values and values["diet"] not in {"veg", "jain", "eggetarian", "nonveg", "vegan"}:
        raise HTTPException(422, detail={"code": "INVALID_DIET", "message": "Unsupported diet value"})
    for key, value in values.items():
        if key == "allergens": user.allergens = json.dumps(value)
        elif key == "budget" and value is not None: user.budget = value
        elif value is not None: setattr(user, key, value)
    db.commit(); db.refresh(user)
    return profile_data(user)


@app.post("/api/eval/token")
def eval_token(body: EvalTokenIn, db: Session = Depends(get_db)):
    if body.diet not in {"veg", "jain", "eggetarian", "nonveg", "vegan"}:
        raise HTTPException(422, detail={"code": "INVALID_DIET", "message": "Unsupported diet value"})
    user = User(email=f"eval-{uuid4().hex}@twiggy.invalid", password_hash="!evaluation-only", display_name="Evaluation user", diet=body.diet, allergens=json.dumps(body.allergens), city=body.city, budget=body.budget)
    db.add(user); db.commit(); db.refresh(user)
    return {"token": create_token(user.id)}


@app.get("/api/restaurants")
def restaurants(city: str | None = None, cuisine: str | None = None, name: str | None = None, min_rating: float | None = None, open_only: bool = True, db: Session = Depends(get_db)):
    return search_restaurants(db, city, cuisine, name, open_only, min_rating)


@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None: raise HTTPException(404, detail={"code": "RESTAURANT_NOT_FOUND", "message": "Restaurant not found"})
    return {"restaurant": {"id": restaurant.id, "name": restaurant.name, "city": restaurant.city, "cuisine": restaurant.cuisine, "rating": restaurant.rating, "is_open": restaurant.is_open}, "dishes": search_dishes(db, user, restaurant_id=restaurant_id)}


@app.get("/api/dishes")
def dishes(text: str | None = None, restaurant_id: str | None = None, restaurant_name: str | None = None, cuisine: str | None = None, max_price: Decimal | None = None, jain_only: bool = False, veg_only: bool = False, min_rating: float | None = None, max_eta: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    found = search_dishes(db, user, text, restaurant_id, max_price, jain_only=jain_only, restaurant_name=restaurant_name, cuisine=cuisine, max_eta=max_eta, limit=1000)
    return [d for d in found if (not veg_only or d["veg_type"] == "veg") and (min_rating is None or (d["rating"] or 0) >= min_rating)][:100]


@app.get("/api/cart")
def get_cart(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return cart_summary(db, user)


@app.post("/api/cart/items")
def add_cart(body: CartAddIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return mutate_cart(db, user, "add", body.dish_id, body.quantity)


@app.patch("/api/cart/items/{dish_id}")
def update_cart(dish_id: str, body: CartQuantityIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return mutate_cart(db, user, "update", dish_id, body.quantity)


@app.delete("/api/cart/items/{dish_id}")
def remove_cart(dish_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return mutate_cart(db, user, "remove", dish_id)


@app.post("/api/cart/preview")
def preview(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return preview_order(db, user)


@app.post("/api/orders/consent")
def record_order_consent(body: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return grant_explicit_consent(db, user, body.confirmation_id)


@app.post("/api/orders")
def create_order(body: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return place_order(db, user, body.confirmation_id)


@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return cancel_order(db, user, order_id)


@app.get("/api/orders/{order_id}")
def get_order(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return track_order(db, user, order_id)


@app.post("/api/chat/stream")
def chat_stream(body: ChatIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    # Tool-backed deterministic conversational fallback. Gemini remains optional and never bypasses guardrails.
    message = body.message.strip()
    from backend.allergy import remember_allergens
    remember_allergens(message, user, db)
    # "yes" right after a preview places the order in code; the model never can.
    last = body.history[-1] if body.history else {}
    pending = last.get("confirmation_id")
    word = message.lower().strip(" .!")
    if pending and word in {"yes", "confirm", "place it", "aama", "haan", "yes confirm high value"}:
        record = db.get(Confirmation, pending)
        keep = None
        if record and record.user_id == user.id and record.total > 2000 and word != "yes confirm high value":
            reply, keep = "This order is above ₹2,000. Type 'yes confirm high value' to place it.", pending
        else:
            try:
                grant_explicit_consent(db, user, pending)
                reply = f"Simulated order placed. Order ID: {place_order(db, user, pending)['order_id']}"
            except HTTPException as exc:
                reply = exc.detail["message"]
        data = {"message": reply, "tool_trace": [{"tool": "place_order", "status": "completed"}], "confirmation_id": keep}
        return StreamingResponse(iter([f"data: {json.dumps(data)}\n\n", "data: [DONE]\n\n"]), media_type="text/event-stream")
    from backend.fast import fast_search
    quick = fast_search(message, user, db)
    if quick:
        data = {"message": quick, "tool_trace": [{"tool": "search_dishes", "status": "completed"}], "confirmation_id": None}
        return StreamingResponse(iter([f"data: {json.dumps(data)}\n\n", "data: [DONE]\n\n"]), media_type="text/event-stream")
    if (settings.groq_api_key and settings.groq_model) or (settings.gemini_api_key and settings.gemini_model):
        return StreamingResponse(_stream_agent(message, body.history, SimpleNamespace(id=user.id)), media_type="text/event-stream")
    else:
        fallback_notice = "AI is not configured; using catalog search and deterministic safeguards."
    lowered = message.lower()
    if lowered in {"yes", "confirm", "confirm order", "place it", "place order"}:
        previous = next((x.get("confirmation_id") for x in reversed(body.history) if x.get("confirmation_id")), None)
        if not previous:
            reply = "I don't have a current order preview to confirm. Please prepare the cart first."
        else:
            try: result = place_order(db, user, previous); reply = f"Your simulated order is placed. Order ID: {result['order_id']}. You can track it from the Orders panel."
            except HTTPException as exc: reply = str(exc.detail)
    elif any(k in lowered for k in ("track", "where is my order", "status of my order")):
        order = db.scalar(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc()))
        if not order: reply = "There are no orders to track yet."
        else:
            result = track_order(db, user, order.id); reply = f"Your simulated order {order.id} is currently {result['status'].replace('_', ' ').lower()}."
    else:
        # Parse a simple conversational request and search actual dataset records.
        budget_match = __import__("re").search(r"(?:under|below|within)\s*[₹rs. ]*([0-9]+)", lowered)
        max_price = Decimal(budget_match.group(1)) if budget_match else None
        keyword = next((x for x in ("dosa", "biryani", "paneer", "chicken", "rice", "dessert", "idli", "meal") if x in lowered), None)
        cuisine = next((x for x in ("south indian", "north indian", "chinese", "biryani", "seafood") if x in lowered), None)
        candidates = search_dishes(db, user, text=keyword, max_price=max_price, jain_only=user.diet == "jain", limit=6, cuisine=cuisine)
        if not candidates:
            reply = "I couldn't find a matching available dish within your profile's dietary and allergen restrictions. Try adjusting the dish or budget."
        else:
            rendered = "; ".join(f"{x['name']} at {x['restaurant']} (₹{x['price']}, simulated ETA {x['eta']['minutes']} min)" for x in candidates[:4])
            reply = f"Here are matching dishes from the actual menu data: {rendered}. Select one by its dish ID using the cart, or tell me a dish name. I won't place an order without showing a preview and getting your explicit confirmation."
    data = {"message": f"{fallback_notice} {reply}", "tool_trace": [{"tool": "search_dishes", "status": "completed"}] if not lowered in {"yes", "confirm", "confirm order", "place it", "place order"} else [], "confirmation_id": None}
    return StreamingResponse(iter([f"data: {json.dumps(data)}\n\n", "data: [DONE]\n\n"]), media_type="text/event-stream")


@app.get("/api/orders")
def list_orders(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
    return [{"order_id": o.id, "status": o.status, "total": str(o.total), "simulated": o.simulated} for o in rows]


# Serve the official MCP SDK Streamable HTTP app at exactly /mcp.
app.mount("/mcp", mcp_app)
