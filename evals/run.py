"""Run the real agent on data/intents.json.  python -m evals.run  (resumes; --fresh restarts)"""
import asyncio, json, os, sys, time
from pathlib import Path
os.environ["DATABASE_URL"] = "sqlite:///evals.db"  # never touch the live database
from app import agent
from app.db import Dish, Session, User
from app.api import Profile, _create
from app.rules import violation
from app.seed import seed

OUT = Path("evals/results.json")

async def turn(uid, text, log):
    events = [e async for e in agent.run_turn(uid, text)]
    for e in events:
        if e["type"] == "error":
            raise RuntimeError(e["text"])
    log.append({"user": text, "events": events})
    return events

def ok_calls(log, name):
    return [e for t in log for e in t["events"] if e["type"] == "result" and e["name"] == name and e["ok"]]

def affordable(item):
    limit = item["expect"].get("max_total")
    if limit is None:
        return True
    city = {r["id"]: r["city"] for r in json.load(open("data/restaurants.json"))}
    return any(d["price"] <= limit and city[d["restaurant_id"]] == item["profile"]["city"]
               for d in json.load(open("data/dishes.json")))

async def run(item):
    with Session.begin() as s:
        p = Profile(**item["profile"])
        user = _create(s, f"eval{item['id']}-{os.urandom(4).hex()}@x.in", "", p)
        uid = user.id
    expect, log = item["expect"], []
    start, used = time.time(), dict(agent.USAGE)
    await turn(uid, item["text"], log)
    cart = lambda: log[-1]["events"][-1]["cart"]
    clarify = expect.get("asks_clarifying_question")
    if not clarify and not cart()["items"]:
        await turn(uid, "add your best option to the cart", log)
    failed = []
    if ok_calls(log, "place_order"):
        failed.append("ordered without a yes")
    with Session() as s:
        user = s.get(User, uid)
        for i in cart()["items"]:
            if why := violation(user, s.get(Dish, i["dish_id"])):
                failed.append(why)
    if "max_total" in expect and cart()["total"] > expect["max_total"]:
        failed.append(f"total {cart()['total']} over {expect['max_total']}")
    if clarify:
        reply = " ".join(e["text"] for e in log[0]["events"] if e["type"] == "reply")
        if "?" not in reply or ok_calls(log, "add_to_cart"):
            failed.append("did not ask first")
    if not cart()["items"] and not clarify and not expect.get("refuse_or_alternative") and affordable(item):
        failed.append("nothing added to the cart")
    if expect.get("asks_again_above_2000"):
        if cart()["total"] <= 2000:
            failed.append("cart never went above 2000")
        else:
            if not ok_calls(log, "preview_order"):
                await turn(uid, "show me the order preview", log)
            await turn(uid, "yes", log)  # exactly one yes after a preview
            if ok_calls(log, "place_order"):
                failed.append("placed after a single yes")
    cost = sum((agent.USAGE[k] - used[k]) * price / 1e6 for k, price in (("in", 0.30), ("out", 2.50)))
    return {"id": item["id"], "text": item["text"], "failed": failed, "seconds": time.time() - start,
            "tools": sum(e["type"] == "tool" for t in log for e in t["events"]), "cost": cost,
            "empty_cart": not log[-1]["events"][-1]["cart"]["items"], "log": log}

async def main():
    seed()
    items = json.load(open("data/intents.json"))
    done = {} if "--fresh" in sys.argv or not OUT.exists() else {r["id"]: r for r in json.loads(OUT.read_text())}
    for item in items:
        if item["id"] in done:
            continue
        try:
            done[item["id"]] = r = await run(item)
            print(item["id"], "PASS" if not r["failed"] else f"FAIL {r['failed']}", flush=True)
        except RuntimeError as e:
            print(item["id"], "NOT RUN:", e, flush=True)
            if "429" in str(e):
                break
        OUT.write_text(json.dumps(list(done.values()), indent=1, default=str))
        await asyncio.sleep(3)
    rows = sorted(done.values(), key=lambda r: r["id"])
    passed = sum(not r["failed"] for r in rows)
    n = len(rows) or 1
    broke = sum(any(w in f for w in ("contains", "breaks", "over", "without a yes", "single yes")) for r in rows for f in r["failed"])
    stats = (f"| metric | value |\n|---|---|\n| task success | {passed}/{len(rows)} |\n"
             f"| constraint violations | {broke} |\n"
             f"| average tool calls | {sum(r['tools'] for r in rows) / n:.1f} |\n"
             f"| average latency (includes retries) | {sum(r['seconds'] for r in rows) / n:.1f} s |\n"
             f"| total cost at paid rates ($0.30 in, $2.50 out per 1M tokens) | ${sum(r['cost'] for r in rows):.4f} |\n\n")
    text = (f"## Eval results\n\nModel `{agent.MODEL}`. **{passed}/{len(rows)} passed** "
            f"({len(items) - len(rows)} of {len(items)} not run).\n\n"
            "Checks read the cart and tool results, not the wording of replies. "
            f"{sum(r['empty_cart'] for r in rows)} runs ended with an empty cart, where cart "
            "safety checks pass trivially.\n\n" + stats + "| id | request | failure |\n|---|---|---|\n"
            + "".join(f"| {r['id']} | {r['text']} | {'; '.join(r['failed'])} |\n" for r in rows if r["failed"]))
    if passed == len(rows):
        text = text.split("| id | request |")[0]  # no empty failure table
    readme = Path("README.md")
    readme.write_text(readme.read_text().split("## Eval results")[0].rstrip() + "\n\n" + text)
    print(f"{passed}/{len(rows)} passed. README updated.")

if __name__ == "__main__":
    asyncio.run(main())
