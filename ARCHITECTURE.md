# Architecture

One FastAPI service serves the REST API, the MCP server, the chat agent and the web page.

```
web page -> /api/chat -> agent (Gemini) -> MCP tools --+
external AI client ----> /mcp (bearer token) ----------+-> service.py + rules.py -> Postgres
REST client -------------------------------------------+
```

## Guardrails live in code
- `rules.py` filters diet and allergens; allergen wording is normalised ("peanuts" to "peanut").
- `service.py` enforces them for every caller.
- `place_order` needs a confirmation id from `preview_order`: single use, 5 minutes, exact cart.
- The agent also blocks `place_order` unless the user's latest message is a yes, and needs a
  second yes above 2000 rupees. External MCP clients get the id and `confirm_large_order` checks,
  but the server cannot see what their user typed.
- Restaurant descriptions are never returned by tools, so injected text never reaches the model.

## Choices and limits
- A plain tool loop and one static page: less code to run and explain.
- One restaurant per cart.
- Order status is computed from elapsed time, so no background worker is needed.
- Chat history is in memory and is lost on restart. Carts and orders are in the database.
