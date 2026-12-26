"""Instant answers for plain dish searches, without an LLM round trip.

Only used when every word is understood, so conditions are never silently dropped.
Diet and allergen guardrails still come from search_dishes.
"""
import re

from backend.commerce import search_dishes

DISHES = {"dosa", "biryani", "paneer", "idli", "rice", "chicken"}
FILLER = {"show", "me", "food", "dish", "dishes", "rs", "under", "below", "within", "in", "minutes", "mins",
          "venum", "kaattu", "kaatu", "kulla", "veg", "vegetarian", "spicy", "some"}


def fast_search(message: str, user, db) -> str | None:
    text = message.lower().strip(" .?!")
    words = re.findall(r"[^\W\d_]+", text)
    if not words or not set(words) <= DISHES | FILLER or len(DISHES & set(words)) > 1:
        return None
    price = re.search(r"(?:under|below)\s*(?:₹|rs\.?)?\s*(\d+)(?!\s*min)", text)
    eta = re.search(r"(\d+)\s*(?:minutes|mins)", text)
    # Any number we did not parse means a condition we did not understand.
    if len(re.findall(r"\d+", text)) != bool(price) + bool(eta):
        return None
    dish = next(iter(DISHES & set(words)), None)
    if not (dish or price or eta):
        return None
    found = search_dishes(db, user, text=dish, max_price=int(price[1]) if price else None,
                          max_eta=int(eta[1]) if eta else None, spice_min=3 if "spicy" in words else None)
    if {"veg", "vegetarian"} & set(words):
        found = [d for d in found if d["veg_type"] == "veg"]
    if not found:
        return "No dish matches all of that within your profile. Try a higher budget or more time."
    best = sorted(found, key=lambda d: d["rating"] or 0, reverse=True)[:5]
    return "\n".join(f"{d['name']}, {d['restaurant']}: ₹{d['price']}, about {d['eta']['minutes']} min" for d in best)
