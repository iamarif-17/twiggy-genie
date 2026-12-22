import hashlib, secrets
from datetime import timedelta
from fastapi.testclient import TestClient
from app.db import ApiToken, Base, Restaurant, Session, engine, now
from app.main import app

assert engine.url.get_backend_name() == "sqlite", "tests must never run against Postgres"
client = TestClient(app)
CITY = "Testville"
PROFILE = {"diet": "eggetarian", "allergens": ["dairy", "tree nuts"], "city": CITY, "budget": 500}

def setup_module():
    Base.metadata.create_all(engine)
    with Session.begin() as s:
        for rid, lat, lng in (("TEST-R1", 12.0, 77.0), ("TEST-R2", 14.0, 79.0)):
            s.merge(Restaurant(id=rid, name=rid, city=CITY, cuisine="South Indian",
                               description="x", lat=lat, lng=lng, rating=4.0,
                               open_hours="09:00-22:00", is_open=True, price_band=2))

def auth(token):
    return {"Authorization": f"Bearer {token}"}

def test_signup_login_and_me():
    email = f"u{secrets.token_hex(4)}@test.com"
    body = {"email": email, "password": "password123", "diet": "jain",
            "allergens": ["peanuts"], "city": CITY, "budget": 400}
    r = client.post("/auth/signup", json=body)
    assert r.status_code == 201
    me = client.get("/me", headers=auth(r.json()["token"])).json()
    assert me["diet"] == "jain" and me["allergens"] == ["peanuts"] and me["budget"] == 400
    assert client.post("/auth/signup", json=body).status_code == 409
    assert client.post("/auth/login", json={"email": email, "password": "password123"}).status_code == 200
    assert client.post("/auth/login", json={"email": email, "password": "wrong-pass"}).status_code == 401

def test_eval_token_creates_separate_users_with_profile():
    t1 = client.post("/api/eval/token", json=PROFILE).json()["token"]
    t2 = client.post("/api/eval/token", json={**PROFILE, "city": CITY.upper()}).json()["token"]
    m1 = client.get("/me", headers=auth(t1)).json()
    m2 = client.get("/me", headers=auth(t2)).json()
    assert t1 != t2 and m1["id"] != m2["id"]
    assert m1["diet"] == "eggetarian" and m1["allergens"] == ["dairy", "tree nuts"]
    assert m1["budget"] == 500 and m2["city"] == CITY

def test_bad_profile_is_rejected():
    assert client.post("/api/eval/token", json={**PROFILE, "diet": "carnivore"}).status_code == 422
    assert client.post("/api/eval/token", json={**PROFILE, "city": "Nowhere"}).status_code == 400

def test_token_required():
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers=auth("not-a-token")).status_code == 401

def test_expired_token_is_rejected():
    t = client.post("/api/eval/token", json=PROFILE).json()["token"]
    with Session.begin() as s:
        s.get(ApiToken, hashlib.sha256(t.encode()).hexdigest()).expires_at = now() - timedelta(minutes=1)
    assert client.get("/me", headers=auth(t)).status_code == 401

def test_raw_token_is_not_stored():
    t = client.post("/api/eval/token", json=PROFILE).json()["token"]
    with Session() as s:
        assert s.get(ApiToken, t) is None
        assert s.get(ApiToken, hashlib.sha256(t.encode()).hexdigest()) is not None

def test_patch_me():
    t = client.post("/api/eval/token", json=PROFILE).json()["token"]
    r = client.patch("/me", json={"diet": "veg", "allergens": ["soy"], "budget": 300}, headers=auth(t))
    assert r.status_code == 200
    assert r.json()["diet"] == "veg" and r.json()["allergens"] == ["soy"] and r.json()["budget"] == 300
