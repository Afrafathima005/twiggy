# Free deployment checklist

No accounts have been connected and no URLs have been deployed/verified. Review plan limits at provider UI immediately before use; stop if any payment method, paid upgrade, or billing activation is required.

1. Dataset redistribution: obtain permission before including the supplied data in public GitHub. Don't upload it to an unauthorized repo.
2. GitHub: create a new public repo named `twiggy-genie`, after licensing decision. Review staged files and secrets. Push commands are in README.
3. Supabase Free: create a PostgreSQL project (current published quota says 500 MB and possible sleep after inactivity). Configure Render with URI. For SQLAlchemy, use `postgresql+psycopg://...`; add `psycopg[binary]` to requirements before setting this. Verify project persistence and connection pool limits.
4. Render Hobby: choose a free Python Web Service, build `pip install -r requirements.txt`, start `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, health `/health`; set `DATABASE_URL`, `JWT_SECRET`, `FRONTEND_URL`, `BACKEND_URL`; optionally Gemini credentials only if your Google AI Studio account confirms free usage. Free instances can sleep and have quotas.
5. Vercel Hobby: connect repository, root `frontend`, build `npm ci && npm run build`, output `dist`; set `VITE_API_BASE_URL` to Render backend URL. Verify current Hobby eligibility/limits.
6. Update `FRONTEND_URL` and `BACKEND_URL`, redeploy. Verify `/health`, `/docs`, fresh `/api/eval/token`, MCP `/mcp` initialization/discovery, an authenticated search call, browser CORS, DB persistence after restart.
7. Check all dashboard service selections remain $0. Never enable paid plans, extra compute, paid domains, add-ons, or billing.

No external authentication/payment action has been performed in this workspace. Actual deployment URLs should be recorded only after the user completes authorized account actions and we test those returned URLs.
