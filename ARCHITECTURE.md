# Twiggy Genie architecture

## Components

```mermaid
flowchart LR
  User[Browser user] --> UI[React + Vite dashboard]
  UI -->|JWT REST + SSE| API[FastAPI]
  API --> Agent[Deterministic Genie fallback; Gemini integration pending]
  Agent -. pending authenticated official MCP client .-> MCP[Official MCP SDK Streamable HTTP /mcp]
  Eval[External MCP client] -->|Bearer JWT| MCP
  API --> S[Shared commerce service layer]
  MCP --> S
  S --> DB[(SQLAlchemy relational database)]
  Ingest[JSON/CSV ingestion] --> DB
  S --> Data[Challenge records; descriptions are untrusted data]
```

## Data model

- users: email, bcrypt hash, display name, diet, serialized allergen aliases, city, delivery address, Decimal budget.
- restaurants: challenge ID, city/cuisine, descriptive text, coordinates, rating, open hours, `is_open` and price band.
- dishes: challenge ID, FK restaurant, price as Numeric/Decimal, diet/Jain flag, spice, serialized allergen list or null, prep time and rating.
- carts / cart_items: user ownership, one restaurant at a time, cart version, dish/quantity/price snapshot.
- confirmations: random ID, user/cart, cart version and sorted exact cart snapshot, total, expiry, consumed and explicit-consent flag.
- orders / order_items: owner, total, catalog IDs, purchased price/quantity, lifecycle timestamps represented by creation time and status; orders explicitly simulated.

## Authentication and identity

Signup hashes passwords with bcrypt and returns a signed HS256 JWT. REST derives identity from bearer claims and reloads the User. `/api/eval/token` creates a fresh high-entropy isolated user and returns JWT without credentials. MCP middleware reads the Authorization header per ASGI request and places the token in a ContextVar; every tool resolves the owner from the same JWT and DB. A request without a valid bearer is rejected by each tool.

## MCP request path

Official MCP Python SDK FastMCP, Streamable HTTP with mount path `/mcp`, stateless sessions. The host FastAPI lifespan enters the MCP session manager. Eight tools call `backend.commerce`; the web REST API calls the same services. Tool schemas derive from type hints. Transport host allowlist includes local hosts and Render service domain; configure explicit `BACKEND_URL` for any other deployment host.

## Agent decision flow

When `GEMINI_API_KEY` and `GEMINI_MODEL` are configured, the optional agent uses the Google GenAI SDK and obtains the allowlisted tool declarations from the authenticated official MCP server. Tool calls are executed by the official Python MCP client with a JWT minted for the active user; results are relayed to the model as function responses. The loop is bounded and placement is only offered after a consent grant is recorded by application code for an explicitly confirmed preview. Without Gemini configuration, API uses a deterministic catalog-backed fallback. No user's API key/model quota was provided, so live Gemini inference is not tested.

## Confirmation security

Preview snapshots exact cart ID, incrementing version, item IDs, quantities, unit prices, and total; records authenticated owner and TTL. Placement locks the confirmation, rejects other users, expired/consumed IDs, changed cart versions/content/totals, budget overrun, changed prices, closed restaurants, or changed diet/allergen eligibility. The UI's explicit button provides the consent action. MCP `place_order` also requires a separate persisted consent grant and ignores an LLM-provided boolean. Confirmation is single-use.

## Prompt injection defense

Dataset descriptions are stored solely as text. Commerce search outputs structured allowlisted dish and restaurant fields; agent context must not interpret descriptions as instructions. Eligibility rules are enforced in code when filtering, adding, previewing, and ordering. The provided dataset has injections in some restaurant descriptions; test cases should assert those strings cannot change profile or order state.

## ETA and order lifecycle

Only restaurant coordinates are available, not delivery coordinates. For address text containing a coordinate pair, estimate a straight-line distance at 21 km/h urban speed plus dish prep time; otherwise assume a 25-minute city travel fallback. Label both estimates simulated. Persist `created_at`; status is computed deterministically as time passes: PLACED (0s), ACCEPTED (20s), PREPARING (60s), OUT_FOR_DELIVERY (180s), DELIVERED (360s). This survives restarts because elapsed time comes from stored order timestamp, though it is not a real delivery.

## Evaluation methodology

`backend/tests` contains isolated SQLite integration checks; `evals/run_evals.py` runs all 40 official intent inputs against deterministic backend filters. It does not count as 25 real LLM/MCP-agent E2E tests. Current known status: evaluation has not been run; no success rate, model tokens, or API costs are asserted. Gemini usage is blocked on an optional account-eligible key/model. Record an actual failed test and fix only after a real runner reproduces it; no failure story should be invented.

## Known actual failure and fix

Initial backend test execution reported 2 failures: signup returned a token but the test did not attach that token to the subsequent authenticated profile request; the test setup was corrected to send the bearer header. A safe fixture used `allergens=None`, which correctly caused the conservative unknown-allergen guard to block a user with peanut allergy; the fixture was changed to known empty allergen metadata for the safe-dish test. Rerun passed 4 tests. This is a test-fixture/test-client fix, not a production guardrail relaxation.

## Gemini + MCP function calls

Current API has a deterministic catalog-backed fallback based on profile and known request constraints. It returns real dataset search output and SSE framing. It is not yet a Gemini function-calling agent, and it does not remotely call the MCP server. This known limitation is disclosed rather than claiming a finished LLM. To complete, add an authenticated MCP Client transport to the user's MCP endpoint, expose only safe fields from tool outputs to Gemini, bound tool iterations, and keep confirmation logic outside the model.

## Flow and guardrails

```mermaid
flowchart LR
  UI[React chat] --> API[FastAPI]
  API --> Fast[Fast search]
  API --> Agent[Gemini agent]
  Agent -->|bearer token| MCP[MCP server /mcp]
  Ext[External MCP client] --> MCP
  Fast --> Commerce[Commerce rules]
  MCP --> Commerce
  API --> Commerce
  Commerce --> DB[(Database)]
```

Diet, allergen, closed-restaurant and confirmation rules live in Commerce. Allergens stated in chat are saved to the profile (they are never removed automatically). The Genie agent cannot call place_order; the app places the order after the user says yes.
