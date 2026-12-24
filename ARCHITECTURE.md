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

## Data model
```mermaid
erDiagram
  users ||--o{ api_tokens : has
  users ||--o{ cart_items : holds
  users ||--o{ previews : requests
  users ||--o{ orders : places
  restaurants ||--o{ dishes : serves
  dishes ||--o{ cart_items : "added as"
```
Orders keep a copy of item names and prices, so history does not change with the menu.

## Trade-offs
- Tables are created at startup; there are no migrations.
- The failed-login counter and chat history are per process, which suits one instance.
- A profile budget is a warning, not a block, so a large office order can still be confirmed.

## What can go wrong

| Risk | Handling |
|---|---|
| Instructions hidden in restaurant descriptions | tools never return descriptions |
| Model orders without consent | confirmation id in the server; yes-check in the chat agent |
| Same confirmation used twice | marked used on the first order |
| Cart changed after preview | cart hash no longer matches |
| Allergy typed as a phrase | wording is mapped to dataset tags |
| External client confirms a large order by itself | not preventable on the server; it cannot see the user |
