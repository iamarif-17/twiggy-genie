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
