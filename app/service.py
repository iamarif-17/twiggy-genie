"""Cart and order logic. REST and MCP both call this, so rules cannot be skipped."""
import hashlib, json, secrets
from datetime import timedelta
from sqlalchemy import delete, select, update
from app.db import CartItem, Dish, Order, Preview, Restaurant, now
from app.rules import LARGE_ORDER, RuleError, eta, is_open, violation

STAGES = [(0, "PLACED"), (1, "ACCEPTED"), (3, "PREPARING"), (8, "OUT_FOR_DELIVERY"), (15, "DELIVERED")]

def search(s, user, cuisine=None, max_price=None, min_rating=0, max_eta=None,
           veg_only=False, query=None, min_spice=None):
    """Restaurants in the user's city with at least one dish that is safe for them."""
    q = (select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
         .where(Restaurant.city == user.city, Restaurant.rating >= min_rating))
    if cuisine: q = q.where(Restaurant.cuisine.ilike(cuisine))
    if max_price: q = q.where(Dish.price <= max_price)
    if veg_only: q = q.where(Dish.veg_type == "veg")
    if min_spice: q = q.where(Dish.spice_level >= min_spice)
    for word in (query or "").lower().split():
        if word in ("veg", "vegetarian"):  # a diet, not part of a name: "Paneer Biryani" is veg too
            q = q.where(Dish.veg_type == "veg")
            continue
        like = f"%{word}%"  # every word must match, so "veg biryani" finds "Veg Dum Biryani"
        q = q.where(Dish.name.ilike(like) | Restaurant.name.ilike(like) | Restaurant.cuisine.ilike(like))
    out = {}
    for d, r in s.execute(q.order_by(Dish.price)):
        minutes = eta(user, r, d.prep_minutes)
        if not is_open(r) or violation(user, d) or (max_eta and minutes > max_eta):
            continue
        row = out.setdefault(r.id, {"id": r.id, "name": r.name, "cuisine": r.cuisine,
                                    "rating": r.rating, "eta_minutes": minutes, "dishes": []})
        row["eta_minutes"] = min(row["eta_minutes"], minutes)
        if len(row["dishes"]) < 3:
            row["dishes"].append({"id": d.id, "name": d.name, "price": d.price,
                                  "spice_level": d.spice_level, "eta_minutes": minutes})
    return sorted(out.values(), key=lambda x: (-x["rating"], x["eta_minutes"]))[:10]

def menu(s, user, restaurant_id):
    r = s.get(Restaurant, restaurant_id)
    if not r or r.city != user.city:
        raise RuleError("No such restaurant in your city")
    dishes = s.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id))
    return [{"id": d.id, "name": d.name, "price": d.price, "spice_level": d.spice_level,
             "allergens": d.allergens} for d in dishes if not violation(user, d)]

def view_cart(s, user):
    rows = s.execute(select(CartItem, Dish).join(Dish, CartItem.dish_id == Dish.id)
                     .where(CartItem.user_id == user.id).order_by(Dish.id)).all()
    items = [{"dish_id": d.id, "name": d.name, "qty": c.qty, "price": d.price} for c, d in rows]
    return {"restaurant_id": rows[0][1].restaurant_id if rows else None, "items": items,
            "total": sum(i["qty"] * i["price"] for i in items)}

def add_to_cart(s, user, dish_id, qty):
    """qty sets the quantity; 0 removes the dish."""
    if qty <= 0:
        s.execute(delete(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
        return view_cart(s, user)
    d = s.get(Dish, dish_id)
    if not d or s.get(Restaurant, d.restaurant_id).city != user.city:
        raise RuleError("No such dish in your city")
    if qty > 50: raise RuleError("Maximum 50 of one dish")
    if why := violation(user, d): raise RuleError(why)
    if not is_open(s.get(Restaurant, d.restaurant_id)): raise RuleError("Restaurant is closed")
    current = view_cart(s, user)["restaurant_id"]
    if current and current != d.restaurant_id: raise RuleError("Cart has another restaurant. Empty it first")
    s.merge(CartItem(user_id=user.id, dish_id=dish_id, qty=qty))
    s.flush()
    return view_cart(s, user)

def _check(s, user):
    cart = view_cart(s, user)
    if not cart["items"]: raise RuleError("Cart is empty")
    for i in cart["items"]:
        if why := violation(user, s.get(Dish, i["dish_id"])): raise RuleError(why)
    if not is_open(s.get(Restaurant, cart["restaurant_id"])): raise RuleError("Restaurant is closed")
    digest = hashlib.sha256(json.dumps([cart, user.address, user.lat, user.lng]).encode()).hexdigest()
    return cart, digest

def preview_order(s, user, max_total=None):
    cart, digest = _check(s, user)
    if max_total and cart["total"] > max_total:
        raise RuleError(f"Cart total \u20b9{cart['total']} is above the limit of \u20b9{max_total}")
    p = Preview(id=secrets.token_urlsafe(16), user_id=user.id, cart_hash=digest,
                expires_at=now() + timedelta(minutes=5))
    s.add(p)
    return {**cart, "confirmation_id": p.id, "needs_large_order_confirmation": cart["total"] > LARGE_ORDER,
            "over_budget": bool(user.budget and cart["total"] > user.budget)}

def place_order(s, user, confirmation_id, confirm_large=False):
    cart, digest = _check(s, user)
    if cart["total"] > LARGE_ORDER and not confirm_large:
        raise RuleError(f"Order is above ₹{LARGE_ORDER}. Ask the user again, then set confirm_large")
    claimed = s.execute(update(Preview).where(
        Preview.id == confirmation_id, Preview.user_id == user.id, Preview.cart_hash == digest,
        Preview.used_at.is_(None), Preview.expires_at > now()).values(used_at=now()))
    if claimed.rowcount != 1: raise RuleError("Invalid or expired confirmation id. Preview again")
    o = Order(user_id=user.id, restaurant_id=cart["restaurant_id"], items=cart["items"],
              total=cart["total"], address=user.address, created_at=now())
    s.add(o)
    s.execute(delete(CartItem).where(CartItem.user_id == user.id))
    s.flush()
    return track_order(s, user, o.id)

def _own(s, user, order_id):
    o = s.get(Order, order_id)
    if not o or o.user_id != user.id: raise RuleError("No such order")
    return o

def track_order(s, user, order_id):
    o = _own(s, user, order_id)
    minutes = (now() - o.created_at).total_seconds() / 60
    status = "CANCELLED" if o.cancelled else [n for m, n in STAGES if minutes >= m][-1]
    return {"order_id": o.id, "status": status, "items": o.items, "total": o.total}

def cancel_order(s, user, order_id):
    if track_order(s, user, order_id)["status"] not in ("PLACED", "ACCEPTED"):
        raise RuleError("Too late to cancel")
    _own(s, user, order_id).cancelled = True
    return track_order(s, user, order_id)
