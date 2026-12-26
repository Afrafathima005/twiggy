# Twiggy Genie challenge demo (about 3 minutes)

1. Create an account, set city, diet, allergies, and a budget in Profile.
2. Search a dish or cuisine; show actual dataset prices, available restaurants, known/unknown allergen metadata, and labeled simulated ETA.
3. Add a dish and change quantity in the cart; discuss budget indicator. Try a peanut-containing dish under a peanut allergy; backend must reject it. Try a closed restaurant where the dataset marks one.
4. Review the order. Show restaurant, line items, totals, simulated ETA, secure preview ID; choose Edit cart and demonstrate invalidation by changing quantity. Preview again and explicitly confirm the latest summary.
5. Show simulated order ID and My Orders tracking timeline.
6. For MCP Inspector, call `/api/eval/token`, then connect Streamable HTTP to `http://localhost:8000/mcp` with its bearer token. Discover eight tools and call `get_user_profile` and `search_dishes`.
7. Mention the provided dataset contains untrusted instruction-like descriptions. App uses allowlisted fields and deterministic guardrails.

All displayed order and delivery states are simulations, not live logistics.
