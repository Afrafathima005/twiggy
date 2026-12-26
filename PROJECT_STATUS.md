# Project Status

## Completed
- Inspected the workspace and official dataset README, JSON and CSV samples; verified with PowerShell: 120 restaurants, 3,000 unique dishes, 25 dishes per restaurant, and 40 intent cases.
- Added FastAPI/SQLAlchemy schema, bcrypt password hashing, JWT, profile CRUD, isolated `/api/eval/token`, and local SQLite default.
- Added idempotent ingestion for JSON/CSV, challenge dataset auto-seed, restaurant/dish search, diet/allergen filters, cart, budget checks, confirmations, simulated order timeline, and tracking.
- Added official MCP SDK Streamable HTTP server with eight named tool schemas; wrote an official SDK in-memory protocol test and HTTP test.
- Added React/Vite/TypeScript responsive dashboard, auth, preferences, search, live cart, preview/confirm, order list and SSE-consumer chat.
- Added README, architecture, MCP docs, deployment checklist, demo script, ignore rules, env examples and Render blueprint.

## Current test results (verified)
- Complete backend and official MCP protocol tests: 13 passed, 0 failed (pytest; one Starlette/AnyIO deprecation warning).
- Frontend TypeScript production build: passed; Vite emitted `dist` bundle.
- Dataset ingestion: JSON and CSV each imported 120 restaurants and 3,000 dishes with 0 rejected rows; re-import remained at 120/3,000.
- Local smoke test: eval-token endpoint returned 200, profile returned 200, city restaurant search returned 19 results, and filtered dish search returned 100 results (first 100 API cap).
- Evaluation runner: not run. `evals/results.json` remains the explicit unrun placeholder. No evaluation score or Gemini end-to-end results are claimed.
- Gemini SDK is installed and optional MCP-backed function-calling code is present; no user API key/model entitlement was provided, so live inference/quota behavior is unverified.

## Remaining features / blockers
- Actual 40-intent evaluation has not been run; live LLM test cases require a free-tier Gemini key/model available to the user and real API quota.
- Dataset redistribution permission is unknown; public dataset commit is blocked pending permission.
- No service credentials, external authorization, GitHub repo creation, or public deployment. No actual public URLs.

## Deployment status
Not deployed. Account authorization, Supabase database URL, provider account confirmation of free tiers, and a newly created GitHub repo are required. No paid products were selected.
