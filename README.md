# Twiggy Genie

Order food in natural language from our web chat or from any MCP client. Safety rules (diet, allergens, confirmation) are enforced in code.

- **Live app:** https://twiggy-red.vercel.app
- **API:** https://twiggy-2-8ar2.onrender.com (`/health`)
- **MCP endpoint (Streamable HTTP):** https://twiggy-2-8ar2.onrender.com/mcp/
- Free hosting sleeps when idle, so the first request can take about a minute.

## Get a test token

    curl -X POST https://twiggy-2-8ar2.onrender.com/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanut"],"city":"Chennai","budget":500}'

Use it as `Authorization: Bearer <token>` on the MCP endpoint. In the web app, sign up with any email and password.

## Features
| Requirement | Status |
|---|---|
| Sign up, login, profile (diet, allergens, address, budget) | Done |
| Commerce API with filters, ETA, closed-restaurant rule, order lifecycle | Done (ETA and status are simulated) |
| MCP server with per-user auth and confirmation flow | Done |
| Agent with tool calls, preview and "yes" confirmation | Done; multi-turn edits depend on the LLM |
| Allergen, diet, budget and above-Rs-2,000 guardrails | Done in code |
| Evals | Done, see below |
| Tool-call streaming | Done; replies are not streamed word by word |
| Order history ("my usual") | Done |
| Voice input and output (Chrome/Edge), Hinglish and Tanglish replies, time-of-day suggestion | Implemented |
| Live tracking | Polling, not SSE/WebSocket |

## Architecture and stack
FastAPI, SQLAlchemy (SQLite locally, PostgreSQL on Supabase), official MCP Python SDK, Gemini function calling, React + TypeScript + Vite. Deployed on Render (API) and Vercel (web). The web agent, REST API and external MCP clients share the same commerce rules. See [ARCHITECTURE.md](ARCHITECTURE.md) for details.

```mermaid
flowchart TD
  U[User: text or voice, English / Hinglish / Tanglish] --> UI[React web app on Vercel]
  UI --> API[FastAPI on Render]
  API -->|plain search| F[Fast search, no LLM]
  API -->|other requests| A[Gemini agent]
  A -->|bearer token| M[MCP server /mcp]
  X[External MCP client] -->|bearer token| M
  F --> C[Commerce rules: diet, allergen, budget, confirmation]
  M --> C
  API -->|cart, orders, yes| C
  C --> DB[(PostgreSQL on Supabase)]
```

## Data, guardrails and ETA
- The dataset (`twiggy_genie_v1/`: 120 restaurants, 3,000 dishes, 40 intents) is ingested on startup.
- When a user has allergens, dishes with unknown allergen data are not treated as safe. A cart holds one restaurant and must fit the profile budget.
- ETA is preparation time plus travel: straight-line distance if the address holds `latitude, longitude`, otherwise a 25-minute city estimate. Orders and delivery are simulated; no real payment.

## MCP tools
Required: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
Extra: `search_dishes`, `get_user_profile`, `get_delivery_estimate`, `manage_cart`, `prepare_order`, `get_order_history`.

`place_order` needs an unexpired, unused confirmation id that matches the current cart. Above Rs 2,000 it also needs `confirm_high_value=true`.

## Evaluation
`python evals/run_evals.py` (backend running) sends the 40 dataset intents to the real agent and inspects the cart and orders.

**Best run (Run 2): 39/40 passed, 0 unanswered, 0 constraint violations.** All three runs are shown below; the latest (Run 3) scored 38/40.

| Metric | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Passed (of 40) | 35 | 39 | 38 |
| Not answered | 5 | 0 | 1 |
| Constraint violations | 0 | 0 | 0 |
| Average tool calls | 3.05 | 3.52 | 3.12 |
| Average latency (s) | 8.22 | 8.61 | 5.54 |
| Input tokens | 230,963 | 314,676 | 291,710 |
| Output tokens | 2,223 | 2,737 | 2,817 |

Cost: not calculated (multiply the tokens by the current Gemini price).

Limitations: the pass rule is lenient (answered, no violation, plus checks for clarification and high-value cases), so it does not prove the best dish was chosen. The agent changed after run 3 and was not re-evaluated.

One failure: "order 10 paneer biryanis" hit the tool-step limit. The last step now runs without tools, and the agent is told to ask before a large order.

## Local setup

    cp .env.example .env
    python -m venv .venv
    pip install -r requirements.txt
    python -m backend
    npm install
    npm run dev

Set `DATABASE_URL`, `JWT_SECRET`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `BACKEND_URL`, `FRONTEND_URL` for the backend and `VITE_API_BASE_URL` for the frontend. Tests: `python -m pytest backend/tests -q`.

## Security notes
bcrypt password hashing, JWT auth, per-user queries, 5 failed logins lock an email for 5 minutes (in memory). The server cannot verify that an external MCP client really asked its user before `place_order`.

## AI usage log
I also used GitHub Copilot and ChatGPT as coding assistants.

Claude was used for debugging, the agent loop, added MCP tools and schemas, guardrail and cart fixes, fast search, voice and chat UI, the eval script, tests, deployment help and this README.

See [ARCHITECTURE.md](ARCHITECTURE.md).
