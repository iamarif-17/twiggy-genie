import asyncio
from app import agent

def test_yes_detection():
    assert agent.said_yes("Yes, place it") and agent.said_yes("haan")
    for text in ["no", "yes but add a coke", "don't place it", "biryani please"]:
        assert not agent.said_yes(text), text

def test_order_is_blocked_without_yes(monkeypatch):
    replies = [{"role": "model", "parts": [{"functionCall": {"name": "place_order", "args": {"confirmation_id": "x"}}}]},
               {"role": "model", "parts": [{"text": "Please confirm."}]}]
    async def fake(contents, tools):
        return replies.pop(0)
    monkeypatch.setattr(agent, "ask_gemini", fake)
    async def run():
        return [e async for e in agent.run_turn(999999, "order biryani")]
    events = asyncio.run(run())
    result = next(e for e in events if e["type"] == "result")
    assert not result["ok"] and "yes" in result["error"]
    assert any(e["type"] == "reply" for e in events)

def test_large_order_needs_a_second_yes(monkeypatch):
    call = {"role": "model", "parts": [{"functionCall": {"name": "place_order",
            "args": {"confirmation_id": "big", "confirm_large_order": True}}}]}
    done = {"role": "model", "parts": [{"text": "ok"}]}
    replies, placed = [call, done, call, done], []
    async def fake(contents, tools):
        return replies.pop(0)
    async def fake_tool(name, args):
        placed.append(name) if name == "place_order" else None
        return {}
    monkeypatch.setattr(agent, "ask_gemini", fake)
    monkeypatch.setattr(agent, "call_tool", fake_tool)
    agent.CHATS[5] = {"history": [], "large": {"big"}, "warned": set()}
    async def say():
        return [e async for e in agent.run_turn(5, "yes")]
    asyncio.run(say())
    assert placed == []
    asyncio.run(say())
    assert placed == ["place_order"]

def fake_model(monkeypatch, *replies):
    queue = list(replies)
    async def fake(contents, tools):
        return queue.pop(0)
    monkeypatch.setattr(agent, "ask_gemini", fake)

def call(name, **args):
    return {"role": "model", "parts": [{"functionCall": {"name": name, "args": args}}]}

DONE = {"role": "model", "parts": [{"text": "ok"}]}

def turn(uid, text):
    async def run():
        return [e async for e in agent.run_turn(uid, text)]
    return asyncio.run(run())

def test_retry_in_the_same_turn_cannot_skip_second_yes(monkeypatch):
    order = call("place_order", confirmation_id="big", confirm_large_order=True)
    fake_model(monkeypatch, order, order, DONE)
    placed = []
    async def tool(name, args):
        placed.append(name) if name == "place_order" else None
        return {}
    monkeypatch.setattr(agent, "call_tool", tool)
    agent.CHATS[6] = {"history": [], "large": {"big"}, "warned": set()}
    turn(6, "yes")
    assert placed == []

def test_budget_reading():
    assert agent.budget_in("a dessert under 150") == 150
    assert agent.budget_in("dinner within Rs. 1,200") == 1200
    assert agent.budget_in("food within 30 minutes") is None
    assert agent.budget_in("add 2 rotis") is None

def test_dish_above_budget_is_removed_again(monkeypatch):
    cart = {}
    async def tool(name, args):
        if name == "add_to_cart":
            cart[args["dish_id"]] = args["quantity"]
        items = [{"dish_id": d, "qty": q} for d, q in cart.items() if q]
        return {"items": items, "total": 272 * sum(cart.values())}
    monkeypatch.setattr(agent, "call_tool", tool)
    fake_model(monkeypatch, call("add_to_cart", dish_id="D1", quantity=1), DONE)
    events = turn(7, "a dessert under 150")
    assert not next(e for e in events if e["type"] == "result")["ok"]
    assert cart == {"D1": 0}

def test_no_dish_from_another_city():
    import pytest
    from types import SimpleNamespace as NS
    from sqlalchemy import select
    from app import service
    from app.db import Dish, Restaurant, Session
    from app.rules import RuleError
    from app.seed import seed
    seed()
    with Session() as s:
        dish = s.scalars(select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
                         .where(Restaurant.city == "Pune")).first()
        user = NS(id=1, city="Delhi", diet="nonveg", allergens=[])
        with pytest.raises(RuleError):
            service.add_to_cart(s, user, dish.id, 1)

def test_hinglish_yes():
    assert agent.said_yes("haan kar do") and not agent.said_yes("haan nahi")
