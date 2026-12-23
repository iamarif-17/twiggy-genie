# Twiggy Genie

Order food from any AI assistant over MCP. Live: https://twiggy-genie-m09g.onrender.com

- MCP server (Streamable HTTP): `/mcp`, header `Authorization: Bearer <token>`
- Test token: `POST /api/eval/token` with `{"diet","allergens","city","budget"}`
- Chat UI: `/`
- Design: [ARCHITECTURE.md](ARCHITECTURE.md)

## Run

```
pip install -r requirements.txt
python -m app.seed
pytest
uvicorn app.main:app --reload
python -m evals.run
```

Environment: `DATABASE_URL` (defaults to SQLite), `GEMINI_API_KEY`, `GEMINI_MODEL`.

ETA is prep time plus straight-line distance at 20 km/h (an assumption).

## Failure found and fixed

Eval 5: an order above 2000 rupees was placed after a single yes. The agent now needs a second confirmation.

## Eval results

Model `gemini-3.5-flash-lite`. **40/40 passed** (0 of 40 not run).

Checks read the cart and tool results, not the wording of replies. 7 runs ended with an empty cart, where cart safety checks pass trivially.

| id | request | failure |
|---|---|---|
