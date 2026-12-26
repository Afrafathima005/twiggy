from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import Dish, Restaurant

RESTAURANT_FIELDS = {"id", "name", "city", "cuisine"}
DISH_FIELDS = {"id", "restaurant_id", "name", "price"}


def read_records(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".json":
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        return raw if isinstance(raw, list) else raw.get("data", [])
    if path.suffix.lower() == ".csv":
        import csv
        with path.open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))
    raise ValueError(f"Unsupported dataset file: {path}")


def _boolean(value):
    if value is None or value == "": return None
    if isinstance(value, bool): return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def _float(value):
    return None if value in (None, "") else float(value)


def _allergens(value):
    if value is None or value == "": return None
    if isinstance(value, list): return json.dumps(value)
    if isinstance(value, str) and value.lstrip().startswith("["):
        return json.dumps(json.loads(value))
    return json.dumps([x.strip() for x in str(value).split(";") if x.strip()])


def ingest(db: Session, restaurants_file: Path, dishes_file: Path) -> dict:
    restaurants = read_records(restaurants_file)
    dishes = read_records(dishes_file)
    rejected: list[dict] = []
    restaurant_map: dict[str, Restaurant] = {}
    for index, row in enumerate(restaurants, start=2):
        missing = RESTAURANT_FIELDS - row.keys()
        if missing:
            rejected.append({"file": str(restaurants_file), "row": index, "reason": f"missing fields: {sorted(missing)}"}); continue
        try:
            rid = str(row["id"]).strip()
            if not rid or not str(row["name"]).strip() or not str(row["city"]).strip(): raise ValueError("empty ID, name, or city")
            entity = db.get(Restaurant, rid) or Restaurant(id=rid, name=str(row["name"]).strip(), city=str(row["city"]).strip(), cuisine=str(row["cuisine"]).strip())
            entity.name = str(row["name"]).strip(); entity.city = str(row["city"]).strip(); entity.cuisine = str(row["cuisine"]).strip()
            entity.description = str(row.get("description") or "")
            entity.lat = _float(row.get("lat")); entity.lng = _float(row.get("lng")); entity.rating = _float(row.get("rating"))
            entity.open_hours = row.get("open_hours") or None; entity.is_open = bool(_boolean(row.get("is_open")))
            entity.price_band = int(row["price_band"]) if row.get("price_band") not in (None, "") else None
            db.add(entity); restaurant_map[rid] = entity
        except Exception as exc:
            rejected.append({"file": str(restaurants_file), "row": index, "reason": str(exc)})
    db.flush()
    accepted_dishes = 0
    for index, row in enumerate(dishes, start=2):
        missing = DISH_FIELDS - row.keys()
        if missing:
            rejected.append({"file": str(dishes_file), "row": index, "reason": f"missing fields: {sorted(missing)}"}); continue
        try:
            did = str(row["id"]).strip(); rid = str(row["restaurant_id"]).strip()
            if not did or rid not in restaurant_map and db.get(Restaurant, rid) is None: raise ValueError("unknown restaurant ID")
            price = float(row["price"])
            if price < 0: raise ValueError("price must be nonnegative")
            entity = db.get(Dish, did) or Dish(id=did, restaurant_id=rid, name=str(row["name"]).strip(), price=price)
            entity.restaurant_id = rid; entity.name = str(row["name"]).strip(); entity.price = price
            entity.veg_type = row.get("veg_type") or None; entity.jain_friendly = _boolean(row.get("jain_friendly"))
            entity.spice_level = int(row["spice_level"]) if row.get("spice_level") not in (None, "") else None
            entity.allergens = _allergens(row.get("allergens")); entity.prep_minutes = int(row["prep_minutes"]) if row.get("prep_minutes") not in (None, "") else None
            entity.rating = _float(row.get("rating")); db.add(entity); accepted_dishes += 1
        except Exception as exc:
            rejected.append({"file": str(dishes_file), "row": index, "reason": str(exc)})
    db.commit()
    return {"restaurants_read": len(restaurants), "restaurants_imported": len(restaurant_map), "dishes_read": len(dishes), "dishes_imported": accepted_dishes, "rejected_count": len(rejected), "rejected": rejected}
