import secrets
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from app.auth import current_user, get_db, hash_password, issue_token, verify_password
from app.db import Restaurant, User

router = APIRouter()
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

@router.post("/auth/signup", status_code=201)
def signup(body: Signup, s=Depends(get_db)):
    email = body.email.strip().lower()
    if s.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    u = _create(s, email, hash_password(body.password), body)
    return {"token": issue_token(s, u.id), "user": _public(u)}

@router.post("/auth/login")
def login(body: Login, s=Depends(get_db)):
    u = s.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not u or not verify_password(body.password, u.password_hash):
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
