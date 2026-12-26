# MCP tools

Connection: Streamable HTTP to `https://<backend-host>/mcp`; include `Authorization: Bearer <JWT>`. Generate a fresh challenge token using `POST /api/eval/token`. Tool inputs and outputs are JSON with schema inferred by the official Python SDK. All errors include an actionable code/message where returned from commerce services; missing authentication is rejected.

| Name | Purpose | Input | Output | Example |
|---|---|---|---|---|
| `get_user_profile` | Authenticated diet/allergen/city/budget | `{}` | Profile fields | `tools/call(get_user_profile,{})` |
| `search_restaurants` | Open restaurants by city/cuisine/name/rating | optional `city,cuisine,name,min_rating` | `restaurants[]` | `tools/call(search_restaurants,{"city":"Chennai"})` |
| `search_dishes` | Open catalog, current user's diet/allergens/city enforced | optional `text,restaurant_id,max_price,spice_min,jain_only` | `dishes[]` with actual price, allergen certainty and simulated ETA | `tools/call(search_dishes,{"text":"Idli","max_price":200})` |
| `get_delivery_estimate` | Estimate from data/explicit simulation fallback | `restaurant_id` | `minutes,label,method,assumption` | `tools/call(get_delivery_estimate,{"restaurant_id":"R001"})` |
| `manage_cart` | view/add/update/remove/clear | required `action`; optional `dish_id,quantity` | Cart lines and budget calculation | `tools/call(manage_cart,{"action":"add","dish_id":"D0001","quantity":1})` |
| `prepare_order` | Validate and create expiring secure preview | `{}` | Full order preview and confirmation ID | `tools/call(prepare_order,{})` |
| `place_order` | Place only after recorded user consent for preview | `confirmation_id` | simulated order ID/status | Consent must be recorded by the authenticated application before calling. |
| `track_order` | Track owner-scoped simulated order | `order_id` | status/timeline | `tools/call(track_order,{"order_id":"..."})` |

Prices are rupees sourced from dataset; estimates are simulations. For allergen profiles, unknown allergen data is filtered out. A user has to explicitly confirm a displayed preview in the app; MCP does not accept a boolean from a model as consent. Error codes include `AUTH_REQUIRED`, `INVALID_TOKEN`, `RESTAURANT_CLOSED`, `DIET_RESTRICTION`, `ALLERGEN_BLOCKED`, `SINGLE_RESTAURANT_CART`, `EMPTY_CART`, `BUDGET_EXCEEDED`, `CONFIRMATION_EXPIRED`, `CONFIRMATION_REUSED`, `CART_CHANGED`, and `ORDER_NOT_FOUND`.
