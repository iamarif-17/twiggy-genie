# Twiggy Genie

Order food from any AI assistant over MCP. Live: https://twiggy-genie-m09g.onrender.com

- MCP server (Streamable HTTP): `/mcp`, header `Authorization: Bearer <token>`
- Test token: `POST /api/eval/token` with `{"diet","allergens","city","budget"}`
- Chat UI: `/`
- Design: [ARCHITECTURE.md](ARCHITECTURE.md)

## Features

- Hinglish chat and voice input and output (browser speech APIs)
- "Order my usual" from the last order
- Live order status over server-sent events
- Login locks for 5 minutes after 5 failed tries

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

## Connect an MCP client

```
curl -X POST https://twiggy-genie-m09g.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

In MCP Inspector (`npx @modelcontextprotocol/inspector`), choose Streamable HTTP, use the URL
`https://twiggy-genie-m09g.onrender.com/mcp` and add the header `Authorization: Bearer <token>`.

## Setup

Python 3.13. See `.env.example`, then export the values (the app reads environment variables, not the file).

## Test login

Click **Try demo** on the live site, or use `test@example.com` / `testpass123`.

## Feature status

| Item | Status |
|---|---|
| M1-M6 | built; M6 results below |
| G1 | tool trace streams live; each reply arrives whole |
| G2 | repeats your last order |
| G3 | order status over SSE |
| Voice, Hinglish | built (voice depends on browser support) |
| Group orders, time or weather suggestions | not built |

## AI usage log

| Date | What AI (Claude) did | What I did |
|---|---|---|
| 21 Dec | planned; wrote models, seed and ordering rules | set up repo, Neon, Render |
| 22 Dec | wrote auth and allergen normalising | ran tests, pushed, deployed |
| 23-24 Dec | wrote MCP server, REST routes, agent, web page, evals, docs | ran evals, tested live and in MCP Inspector, reported failures |
| 25 Dec | wrote code that creates the test login | ran tests and evals, checked the login live |

Claude wrote most of the code. I ran, tested and deployed it.

## Failure found and fixed

Eval 5: an order above 2000 rupees was placed after a single yes. The agent now needs a second confirmation.

## Eval results

Model `gemini-3.5-flash-lite`. **40/40 passed** (0 of 40 not run).

Checks read the cart and tool results, not the wording of replies. 7 runs ended with an empty cart, where cart safety checks pass trivially.

| metric | value |
|---|---|
| task success | 40/40 |
| constraint violations | 0 |
| average tool calls | 4.5 |
| average latency (includes retries) | 20.3 s |
| total cost at paid rates ($0.30 in, $2.50 out per 1M tokens) | $0.1680 |

