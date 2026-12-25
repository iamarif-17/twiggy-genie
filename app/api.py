import secrets, time
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from app import service
from app.auth import current_user, get_db, hash_password, issue_token, verify_password
from app.db import Restaurant, User

router = APIRouter()
FAILED: dict[str, list[float]] = {}  # failed logins per email, in memory
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

class Profile(BaseModel):
    diet: Diet
    allergens: list[str] = []
    city: str
    budget: int | None = Field(None, gt=0)
    address: str = ""

class Signup(Profile):
    email: str = Field(pattern=EMAIL)
    password: str = Field(min_length=8)

class Login(BaseModel):
    email: str
    password: str

class ProfileUpdate(BaseModel):
    diet: Diet | None = None
    allergens: list[str] | None = None
    city: str | None = None
    budget: int | None = Field(None, gt=0)
    address: str | None = None

def _centre(s, city: str):
    """Canonical city name plus the average location of its restaurants."""
    row = s.execute(
        select(Restaurant.city, func.avg(Restaurant.lat), func.avg(Restaurant.lng))
        .where(func.lower(Restaurant.city) == city.strip().lower())
        .group_by(Restaurant.city)).first()
    if not row:
        known = sorted(s.scalars(select(Restaurant.city).distinct()))
        raise HTTPException(400, f"Unknown city. Known cities: {known}")
    return row[0], float(row[1]), float(row[2])

def _public(u: User) -> dict:
    return {"id": u.id, "email": u.email, "diet": u.diet, "allergens": u.allergens,
            "budget": u.budget, "city": u.city, "address": u.address}

def _create(s, email: str, password_hash: str, p: Profile) -> User:
    city, lat, lng = _centre(s, p.city)
    u = User(email=email, password_hash=password_hash, diet=p.diet,
             allergens=list(p.allergens), budget=p.budget, city=city,
             address=p.address or f"{city} city centre", lat=lat, lng=lng)
    s.add(u)
    s.flush()
    return u

def ensure_test_login(s):
    """The public test account promised in the README. Recreated or reset at every start."""
    if not s.scalar(select(Restaurant.id).where(Restaurant.city == "Bengaluru").limit(1)):
        return  # database not seeded yet
    profile = Profile(diet="veg", allergens=["peanuts"], city="Bengaluru", budget=500)
    u = s.scalar(select(User).where(User.email == "test@example.com"))
    if not u:
        _create(s, "test@example.com", hash_password("testpass123"), profile)
    else:
        u.password_hash = hash_password("testpass123")
        u.diet, u.allergens, u.budget = profile.diet, list(profile.allergens), profile.budget

@router.post("/auth/signup", status_code=201)
def signup(body: Signup, s=Depends(get_db)):
    email = body.email.strip().lower()
    if s.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    u = _create(s, email, hash_password(body.password), body)
    return {"token": issue_token(s, u.id), "user": _public(u)}

@router.post("/auth/login")
def login(body: Login, s=Depends(get_db)):
    key = body.email.strip().lower()
    recent = [t for t in FAILED.get(key, []) if time.time() - t < 300]
    if len(recent) >= 5:
        raise HTTPException(429, "Too many failed logins. Try again in 5 minutes")
    u = s.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not u or not verify_password(body.password, u.password_hash):
        FAILED[key] = recent + [time.time()]
        raise HTTPException(401, "Wrong email or password")
    return {"token": issue_token(s, u.id), "user": _public(u)}

@router.post("/api/eval/token")
def eval_token(body: Profile, s=Depends(get_db)):
    """Fresh user with the given profile. Used by AccioJob's automated tests."""
    u = _create(s, f"eval-{secrets.token_hex(8)}@eval.invalid", "", body)
    return {"token": issue_token(s, u.id)}

@router.get("/me")
def me(u=Depends(current_user)):
    return _public(u)

@router.patch("/me")
def update_me(body: ProfileUpdate, u=Depends(current_user), s=Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    city = data.pop("city", None)
    if city:
        u.city, u.lat, u.lng = _centre(s, city)
    for key, value in data.items():
        if value is None and key != "budget":
            continue
        setattr(u, key, list(value) if key == "allergens" else value)
    return _public(u)

# ---- commerce routes: thin wrappers, all rules live in service.py ----
class CartAdd(BaseModel):
    dish_id: str
    qty: int = Field(1, ge=0, le=50)

class Place(BaseModel):
    confirmation_id: str
    confirm_large: bool = False

class Preview(BaseModel):
    max_total: int | None = Field(None, gt=0)

@router.get("/restaurants")
def restaurants(cuisine: str | None = None, query: str | None = None, veg_only: bool = False,
                max_price: int | None = None, min_rating: float = 0, max_eta: int | None = None,
                min_spice: int | None = None, u=Depends(current_user), s=Depends(get_db)):
    return service.search(s, u, cuisine, max_price, min_rating, max_eta, veg_only, query, min_spice)

@router.get("/restaurants/{rid}/menu")
def menu(rid: str, u=Depends(current_user), s=Depends(get_db)):
    return service.menu(s, u, rid)

@router.get("/cart")
def cart(u=Depends(current_user), s=Depends(get_db)):
    return service.view_cart(s, u)

@router.post("/cart/items")
def cart_add(body: CartAdd, u=Depends(current_user), s=Depends(get_db)):
    return service.add_to_cart(s, u, body.dish_id, body.qty)

@router.post("/orders/preview")
def order_preview(body: Preview, u=Depends(current_user), s=Depends(get_db)):
    return service.preview_order(s, u, body.max_total)

@router.post("/orders", status_code=201)
def order_place(body: Place, u=Depends(current_user), s=Depends(get_db)):
    return service.place_order(s, u, body.confirmation_id, body.confirm_large)

@router.get("/orders/{oid}")
def order_track(oid: int, u=Depends(current_user), s=Depends(get_db)):
    return service.track_order(s, u, oid)

@router.post("/orders/{oid}/cancel")
def order_cancel(oid: int, u=Depends(current_user), s=Depends(get_db)):
    return service.cancel_order(s, u, oid)
