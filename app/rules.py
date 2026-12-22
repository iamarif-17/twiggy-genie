"""Hard rules. Pure functions, no LLM involved."""
from datetime import datetime
from math import asin, cos, radians, sin, sqrt
from zoneinfo import ZoneInfo

DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"},
         "nonveg": {"veg", "egg", "nonveg"}}
LARGE_ORDER = 2000
SPEED_KMPH = 20  # assumption: straight-line city travel

class RuleError(Exception):
    pass

# Dataset vocabulary: dairy, gluten, soy, peanut, tree_nut, egg, shellfish.
ALIASES = {
    "peanut": "peanut", "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
    "tree_nut": "tree_nut", "tree_nuts": "tree_nut", "treenut": "tree_nut", "treenuts": "tree_nut",
    "nut": "tree_nut", "nuts": "tree_nut",
    "dairy": "dairy", "milk": "dairy", "lactose": "dairy",
    "gluten": "gluten", "wheat": "gluten",
    "egg": "egg", "eggs": "egg",
    "soy": "soy", "soya": "soy", "soybean": "soy", "soybeans": "soy",
    "shellfish": "shellfish", "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish",
    "crab": "shellfish", "seafood": "shellfish",
}

def normalise_allergen(word):
    key = word.strip().lower().replace("-", "_").replace(" ", "_")
    return ALIASES.get(key, key)

def violation(user, dish):
    """Why this user must not get this dish, or None."""
    if dish.veg_type not in DIETS[user.diet] or (user.diet == "jain" and not dish.jain_friendly):
        return f"{dish.name} breaks your {user.diet} diet"
    mine = {normalise_allergen(a) for a in user.allergens if a.strip()}
    hit = mine & set(dish.allergens)
    # Unknown allergen words cannot match a tag, so fall back to the dish name (fail closed).
    known = set(ALIASES.values())
    hit |= {a for a in mine - known if a.replace("_", " ") in dish.name.lower()}
    return f"{dish.name} contains {', '.join(sorted(hit))}" if hit else None

def is_open(r, at=None):
    at = at or datetime.now(ZoneInfo("Asia/Kolkata"))
    start, end = r.open_hours.split("-")
    t = at.strftime("%H:%M")
    within = start <= t < end if start < end else t >= start or t < end
    return r.is_open and within

def eta(user, r, prep_minutes):
    p1, p2 = radians(user.lat), radians(r.lat)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(r.lng - user.lng) / 2) ** 2
    km = 12742 * asin(sqrt(a))
    return round(prep_minutes + km / SPEED_KMPH * 60)
