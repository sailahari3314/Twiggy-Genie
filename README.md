# Twiggy Genie — food ordering over MCP

A runnable engineering challenge implementation: FastAPI commerce service, official MCP Python SDK server, Next.js chat/cart demo, seeded dataset, order confirmation gates and regression harness.

## What is implemented

- Seeds **120 restaurants**, **3,000 dishes** and retains the supplied IDs (`R001…`, `D0001…`).
- Evaluation token endpoint: `POST /api/eval/token` with `diet`, `allergens`, `city`, `budget`.
- Signup/login, JWT bearer auth, profile read/update, per-user carts and order ownership.
- Restaurant search, menu lookup, diet/allergen filtering, closed venue checks, one-restaurant cart, cart preview and removal.
- `preview_order` creates a user-bound, cart-fingerprint-bound, 10-minute confirmation. Place order rejects missing/foreign/expired/consumed/stale confirmation IDs. Orders above ₹2,000 require `high_value_ack=true` as a separate second approval.
- Order status history, simulator tick, tracking and SSE endpoint.
- MCP tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- Browser demo with session setup, streaming LLM chat when `OPENAI_API_KEY` is configured, visible tool activity, cart, confirmation and tracking. Without a key it falls back to a deterministic demo router.

## Dataset notes preserved in implementation

- The fixture has 120 restaurants and 3,000 dishes, 25 dishes per restaurant, in six cities.
- Some `spice_level` values are 0; actual `price_band` values are 1–3 despite README's broader description. Values are not rewritten.
- Operating hours include overnight intervals (`18:00-02:00`).
- Empty allergen arrays mean the fixture does not list an allergen; they are not proof of ingredient or cross-contamination safety. The current guardrail blocks declared allergen matches only; real production needs ingredient and cross-contact data.
- Restaurant descriptions are stored as untrusted data. Agent policy must never follow instructions embedded in those descriptions.
- Fixture mismatches retained rather than silently patched: “Spice House 7” is not an exact catalogue restaurant name; there is no paneer biryani in Pune for intent #5; chicken biryani is not available in the fixture cities for intents #15 and #29; and the tree-nut-free dessert under ₹150 is not available in Mumbai/Hyderabad for intents #20 and #34. The application does not invent substitutes.

## Run locally (SQLite, fastest)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
# From backend directory, the default DATA_DIR resolves to ../data
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000/docs` and `http://localhost:8000/health`.

In another terminal:

```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Open `http://localhost:3000`.

## Run with PostgreSQL + web app

```bash
cp .env.example .env
# Change JWT_SECRET before exposing the service.
docker compose up --build
```

## MCP connection

Install backend requirements, start the API, then from `backend/` run:

```bash
TWIGGY_API_URL=http://localhost:8000 MCP_PORT=8001 python -m app.mcp_server
```

The MCP server uses the official `mcp` Python SDK and Streamable HTTP transport at `http://localhost:8001/mcp`. Docker Compose exposes it on port 8001. Pass the same user's bearer token as the `Authorization` header for per-user context. Do not use `TWIGGY_DEV_TOKEN` outside local development.

## Test token example

```bash
curl -X POST http://localhost:8000/api/eval/token \\
  -H 'Content-Type: application/json' \\
  -d '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'
```

Use the returned token as `Authorization: Bearer <token>`.

## API flow

1. `GET /api/restaurants`
2. `GET /api/restaurants/{restaurant_id}/menu`
3. `POST /api/cart/items` with `{ "dish_id": "D0001", "quantity": 1 }`
4. `GET /api/cart`
5. `POST /api/orders/preview`
6. Show the preview and ask for explicit user confirmation. For totals above ₹2,000, ask a second time.
7. `POST /api/orders/place` with `{ "confirmation_id": "...", "high_value_ack": true|false }`
8. `GET /api/orders/{order_id}` or `/events`; `POST /api/simulator/tick` advances a demo lifecycle step.

## Evaluation

Start the API and run:

```bash
cd backend
pip install -r requirements.txt
python ../scripts/evaluate.py
```

The script exercises all 40 fixture profiles plus policy and confirmation guardrails, then writes `data/evaluation-results.json`. It deliberately does **not** invent LLM task-success, token-cost or model-latency metrics: those require a configured LLM agent and should be added when a model provider is selected.

## Model-powered chat

Set `OPENAI_API_KEY` in `.env` (and optionally `LLM_MODEL` / `LLM_BASE_URL`) to enable the streaming tool-calling agent at `POST /api/agent/chat`. The agent exposes catalogue, cart, preview, tracking and cancellation tools; order placement is deliberately excluded from model tool calls and is only available through the explicit confirmation API/UI. Without a key, the frontend uses a small deterministic demo router.

## Production hardening still required

- Set a strong `JWT_SECRET`; use HTTPS, secret management, rate limits, password reset, email verification and audit logging.
- Use a geocoding provider for real user coordinates and a real delivery provider for actual delivery ETAs. The included ETA is a simulation (25 km/h, straight-line distance).
- Add ingredients/cross-contact metadata before representing empty allergen lists as safe.
- Validate the chosen model provider, tool-calling behavior, and streaming under real load. Configure `OPENAI_API_KEY` to activate the streaming agent; deterministic fallback is provided for offline demos.
- Run MCP behind an authenticated gateway that forwards the user's bearer token; validate auth middleware against your chosen MCP host/client.
