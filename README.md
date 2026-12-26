# Twiggy Genie

A dataset-driven food ordering assistant for the Twiggy Commerce challenge. FastAPI and a React dashboard share SQLAlchemy-backed commerce services; the official MCP Python SDK exposes those same services over Streamable HTTP. Orders and delivery estimates are clearly labeled simulations.

## Current project state

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for verified status. The supplied dataset is present at [twiggy_genie_v1/README.md](twiggy_genie_v1/README.md); its verified counts are 120 restaurants, 3,000 dishes (25 per restaurant), and 40 sample intents. Dataset redistribution terms are not specified in its README. Do not publish the data files publicly until the challenge owner grants redistribution permission. The repository ignore rules exclude environment secrets and local DB files; dataset publishing still requires a human review.

## Features

- Signup/login, bcrypt password hashing, JWT bearer auth, profile diet/allergens/city/address/budget, and isolated evaluation tokens at `POST /api/eval/token`.
- Idempotent CSV/JSON ingestion retaining challenge IDs.
- Restaurant/dish search, diet/Jain/allergen filters, profile-city limiting, coordinate/city fallback ETA, cart, secure preview confirmation and simulated order lifecycle/tracking.
- Eight named MCP tools at `/mcp`, protected by the caller's bearer token.
- Responsive React/Tailwind-style dashboard with live API-driven discovery, profile, cart, confirmation, order history, and streamed chat responses.

## Architecture

```mermaid
flowchart LR
  U[User] --> UI[React + Vite dashboard]
  UI --> API[FastAPI REST + SSE]
  API --> G[Genie conversational service]
  G --> MCPC[MCP client integration point]
  MCPC --> M[Official MCP Streamable HTTP server]
  X[External MCP client] -->|Bearer JWT| M
  M --> S[Shared commerce services]
  API --> S
  S --> DB[(SQLAlchemy: SQLite local / PostgreSQL deployment)]
  S --> DS[Official restaurant and dish dataset]
```

## Technology and no-cost plan

Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic, bcrypt/JWT, MCP Python SDK, React, TypeScript, Vite, Tailwind CSS, Pytest. Gemini integration requires an API key that is free-tier eligible for your account; no billing is enabled here. When it is absent, REST commerce still works and the chat uses a deterministic catalog-backed fallback. No API key is checked into this repository.

Render lists Free web compute but warns about free service limitations and bandwidth; Supabase Free lists PostgreSQL with 500 MB and possible inactivity pausing; Vercel Hobby lists a $0 plan for static frontend. Plans change, verify current terms before deploying and don't enable an upgrade. Render free Postgres has been unstable/limited historically and official current Render pricing shows free Postgres, but not persistence duration in that fetched summary. Use Supabase Free Postgres for long-lived app data; local SQLite is only for development.

## Local setup (Windows PowerShell)

From the workspace root:

1. Create and activate a virtual environment, then install `requirements.txt`.
2. Copy `.env.example` to `.env`; set a random `JWT_SECRET` and optionally `DATABASE_URL` (defaults to local SQLite). Example secret generation: `$bytes = New-Object byte[] 48; [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes); [Convert]::ToBase64String($bytes)`. Leave `GEMINI_API_KEY` and `GEMINI_MODEL` blank for the deterministic fallback. If enabling Gemini, create a key in Google AI Studio and set the exact model ID shown as available to your account that supports function calling; free-tier model access varies. Never commit a real key.
3. Start API: `uvicorn backend.main:app --reload`.
4. In another PowerShell window: `Set-Location frontend; Copy-Item .env.example .env; npm ci; npm run dev`.
5. Open the Vite URL shown in the terminal. Dataset ingestion on API startup is idempotent; to manually ingest: `python backend/scripts/ingest_dataset.py --restaurants twiggy_genie_v1/restaurants.csv --dishes twiggy_genie_v1/dishes.csv` (use the selected venv's Python executable if `python` is not your environment).

API docs: http://localhost:8000/docs ; health: http://localhost:8000/health ; MCP: http://localhost:8000/mcp.

## Dataset ingestion

`backend/ingest.py` reads JSON arrays or CSV headers. Required restaurant fields: `id,name,city,cuisine`; required dish fields: `id,restaurant_id,name,price`. Extra challenge columns map to coordinates, rating, open hours, open status, price band, veg type, Jain flag, spice, allergens, prep minutes, and rating. Missing allergen data remains unknown (`null`). Re-import upserts by source IDs. Rejected rows and reasons appear in ingestion summary. The challenge uses rupee prices in whole units; database values use Decimal.

## Authentication

- `POST /api/auth/signup`: `{ "email": "...", "password": "at least 8 chars", "display_name": "..." }` returns JWT and profile.
- `POST /api/auth/login`: email/password, returns JWT.
- `GET/PATCH /api/profile` requires `Authorization: Bearer <token>`.
- `POST /api/eval/token`: `{ "diet":"veg", "allergens":["peanuts"], "city":"Chennai", "budget":500 }` returns a fresh isolated `token` accepted by REST and `/mcp`.

## MCP

Connect an official MCP client to the backend `/mcp` endpoint and pass `Authorization: Bearer <token>`. Discovery and tool names are checked via the official SDK test client. Tools: `get_user_profile`, `search_restaurants`, `search_dishes`, `get_delivery_estimate`, `manage_cart`, `prepare_order`, `place_order`, `track_order`. Example client config for MCP Inspector: URL `http://localhost:8000/mcp`, transport Streamable HTTP, Authorization header `Bearer <eval token>`. Get an eval token from `/api/eval/token` first. The order tool requires an application-recorded explicit-consent flag; do not treat an LLM boolean as consent.

See [docs/mcp-tools.md](docs/mcp-tools.md) for I/O and error behavior. Remote MCP endpoint host validation allows localhost and `*.onrender.com`; configure `BACKEND_URL` for any other host and test before going public.

## Guardrails and ETA limitations

Allergen aliases normalize case and common aliases; when a user has specified allergens, missing allergen metadata is not treated as safe. Diet and allergy are revalidated on add, preview, and placement. Jain requires dataset `jain_friendly=true`. Closed restaurants reject cart additions. Carts are single-restaurant. Profile budget is enforced against cart totals. Confirmation IDs bind user, cart, exact version/contents/total, and TTL; consent and use are checked server-side.

Dataset provides restaurant coordinates but not customer coordinates. If the profile address contains `latitude, longitude`, the estimate uses straight-line distance and deterministic 21 km/h travel assumption plus preparation time; otherwise a 25-minute city fallback is used. Both are simulated, not courier quotes. This dataset has no verified live restaurant-hours clock, so `is_open` is the only order-availability field.

## Tests and evaluations

Run `python -m pytest backend/tests -q`. Run `python evals/run_evals.py` for 40 provided intent cases; report is written to `evals/results.json` and `evals/results.csv`. The runner reports deterministic backend intents, not live Gemini E2E. It does not claim token usage or LLM success. Do not report a success score until the command was actually run and reviewed. Gemini key/model availability has not been verified for any user's account; actual model usage/cost therefore remains unknown.

## Deployment (manual account authorization required)

No service account was authorized and no public deployment was performed; there are no public links to report. No domain or GitHub repository has been created.

1. Create a Supabase Free project without enabling a paid plan. Copy its PostgreSQL connection URI and configure `DATABASE_URL` with SQLAlchemy's `postgresql+psycopg://...` prefix (`psycopg[binary]` is already in `requirements.txt`). If the dataset is excluded from the public repo, seed Supabase from the local workspace by temporarily setting `DATABASE_URL` in PowerShell and running `backend/scripts/ingest_dataset.py` with the local dataset file paths. Do not put this database URL in frontend configuration or commit it.
2. Push the code to a newly created public GitHub repository only after dataset redistribution permissions are confirmed. Exact commands: `git init; git add .; git commit -m "Build Twiggy Genie challenge app"; git branch -M main; git remote add origin https://github.com/<YOUR_ACCOUNT>/twiggy-genie.git; git push -u origin main`. Review `git status` and `git diff --cached` for credentials/data first.
3. Render dashboard -> New -> Web Service -> connect repository -> set root `/`, build `pip install -r requirements.txt`, start `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, plan Free. Set `DATABASE_URL`, `JWT_SECRET` (random), `FRONTEND_URL`, and optionally `GEMINI_API_KEY` and `GEMINI_MODEL`. Set health path `/health`. Free web services may sleep; confirm all shown limits and $0 plan selection.
4. Vercel -> Add New Project -> import repo -> set Root Directory `frontend`, framework Vite, build `npm ci && npm run build`, output `dist`, env `VITE_API_BASE_URL=https://<render-host>`. Vercel Hobby is intended for personal use; verify current eligibility.
5. Set backend `FRONTEND_URL` to the exact frontend HTTPS origin, and `BACKEND_URL` to backend origin. Redeploy and verify HTTPS health, `/docs`, `/mcp` initialize/discovery/tool call, CORS and persistence by creating data then restarting service.
6. Do not enable paid plans/add-ons or configure spend-consuming services. If any UI asks for a card/payment, stop; deployment cannot proceed under the $0 requirement.

## Known limitations (current implementation)

- No deployment, GitHub push, Gemini key, or user-account authorization has been supplied. No links are fabricated.
- The web chat uses deterministic search/fallback and does not yet call Gemini or route agent actions through an authenticated remote MCP client. Chat's stream endpoint emits a single SSE event (frontend can read it, but this is not token-by-token streaming).
- User explicit consent is implemented in the manual preview/checkout REST interface, but a polished MCP consent handoff and rich autonomous multi-turn tool orchestration are not yet completed.
- Simulated order status advances based on elapsed time at polling, not background jobs.
- The optional Gemini function-calling path and authenticated official MCP client are implemented, but no key/model entitlement was provided, so live Gemini behavior, quota handling, token usage, and cost are unverified. Deterministic fallback remains available.
- Chat currently emits one SSE event rather than token-by-token streamed generation. Richer conversational cart edits depend on the Gemini path; the dashboard cart controls are deterministic.
- MCP transport has been locally protocol tested; public hostname, browser CORS, DB persistent connectivity require deployment verification.
- Existing challenge data README doesn't state redistribution license; dataset should stay out of a public repo until permission is confirmed.

## Demo

Sign up, open food preferences, set a diet/allergy/budget, add catalog dishes, adjust quantities, inspect budget and ETA, click Review, check the order summary and explicitly confirm, then open My orders and track. Test a blocked allergen and closed restaurant. MCP discovery can be checked with Inspector at `/mcp` using a fresh eval bearer token.

## MCP quick start
Endpoint: `http://localhost:8000/mcp/` (Streamable HTTP, bearer token).
Get a test token:

    curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'

Tools: search_restaurants, search_dishes, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order, get_order_history.

Trade-off: the server checks the confirmation id, but cannot prove that an external MCP client really asked the user.

## AI usage log
AI assistance (Claude) was used for: the agent loop, added MCP tools and schemas, fast search, cart fixes, voice input, styling and tests.
