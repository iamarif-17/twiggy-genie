import os
os.environ["DATABASE_URL"] = "sqlite:///test.db"
import pytest
from sqlalchemy import select
from app import rules, service
from app.db import Base, Dish, Restaurant, Session, User, engine
from app.seed import seed

@pytest.fixture
def s(monkeypatch):
    Base.metadata.drop_all(engine); seed()
    monkeypatch.setattr(service, "is_open", lambda r: r.is_open)
    with Session() as session:
        yield session

def user(s, diet="nonveg", allergens=()):
    u = User(email=f"{diet}{len(allergens)}@t.in", diet=diet, allergens=list(allergens),
             city="Bengaluru", lat=12.97, lng=77.59)
    s.add(u); s.flush()
    return u

def dish(s, test):
    q = select(Dish).join(Restaurant).where(Restaurant.is_open, Restaurant.city == "Bengaluru")
    return next(d for d in s.scalars(q) if test(d))

def test_allergen_and_diet_blocked(s):
    with pytest.raises(rules.RuleError):
        service.add_to_cart(s, user(s, allergens=["peanut"]), dish(s, lambda d: "peanut" in d.allergens).id, 1)
    with pytest.raises(rules.RuleError):
        service.add_to_cart(s, user(s, "veg"), dish(s, lambda d: d.veg_type == "nonveg").id, 1)

def test_confirmation_single_use(s):
    u, d = user(s), dish(s, lambda d: d.price < 500)
    service.add_to_cart(s, u, d.id, 1)
    cid = service.preview_order(s, u)["confirmation_id"]
    assert service.place_order(s, u, cid)["status"] == "PLACED"
    service.add_to_cart(s, u, d.id, 1)
    with pytest.raises(rules.RuleError):
        service.place_order(s, u, cid)

def test_changed_cart_and_large_order(s):
    u, d = user(s), dish(s, lambda d: d.price > 200)
    service.add_to_cart(s, u, d.id, 1)
    cid = service.preview_order(s, u)["confirmation_id"]
    service.add_to_cart(s, u, d.id, 20)
    with pytest.raises(rules.RuleError, match="above"):
        service.place_order(s, u, cid)
    with pytest.raises(rules.RuleError, match="confirmation"):
        service.place_order(s, u, cid, confirm_large=True)

def test_hours_past_midnight():
    from datetime import datetime
    r = Restaurant(open_hours="18:00-02:00", is_open=True)
    assert rules.is_open(r, datetime(2026, 1, 1, 1, 0))
    assert not rules.is_open(r, datetime(2026, 1, 1, 12, 0))
