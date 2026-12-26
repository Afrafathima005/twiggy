"""Allergens stated in chat become profile rules, so code enforces them on every tool."""
import json
import re

TERMS = {"peanut": "peanuts?|groundnuts?", "dairy": "dairy|milk|lactose", "egg": "eggs?", "gluten": "gluten|wheat",
         "soy": "soya?", "shellfish": "shellfish|prawns?|shrimp", "tree_nut": "tree[ -]?nuts?|cashews?|almonds?",
         "fish": "fish"}
ANY = "|".join(TERMS.values())
LIST = rf"(?:{ANY})(?:\s*(?:,|and|or)\s*(?:{ANY}))*"
STATED = re.compile(rf"\b(?:no|without|allergic to|allergy to)\s+({LIST})\b|\b({LIST})\s+(?:allergy|venam|venda|nahi)\b")


def remember_allergens(message: str, user, db) -> list[str]:
    said = " ".join(a or b for a, b in STATED.findall(message.lower()))
    found = [name for name, pattern in TERMS.items() if re.search(rf"\b(?:{pattern})\b", said)]
    current = json.loads(user.allergens or "[]")
    added = [name for name in found if name not in current]
    if added:
        user.allergens = json.dumps(current + added)
        db.commit()
    return added
