import os
from datetime import datetime
from types import SimpleNamespace as NS
from fastapi.testclient import TestClient
from app.db import Base, engine
from app.main import app
from app.rules import is_open

def test_closed_restaurant_and_midnight():
    r = NS(open_hours="18:00-02:00", is_open=True)
    assert is_open(r, datetime(2026, 1, 1, 1, 0))
    assert not is_open(r, datetime(2026, 1, 1, 12, 0))
    assert not is_open(NS(open_hours="10:00-23:00", is_open=False), datetime(2026, 1, 1, 12, 0))

def test_login_locks_after_five_failures():
    body = {"email": f"{os.urandom(4).hex()}@x.in", "password": "wrongpass1"}
    Base.metadata.create_all(engine)
    c = TestClient(app)  # no lifespan: MCP can start only once per process
    codes = [c.post("/auth/login", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]

def test_readme_test_login_works():
    from app.api import ensure_test_login
    from app.db import Session
    from app.seed import seed
    seed()
    with Session.begin() as s:
        ensure_test_login(s)
    r = TestClient(app).post("/auth/login", json={"email": "test@example.com", "password": "testpass123"})
    assert r.status_code == 200
