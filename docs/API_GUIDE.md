# Twiggy Genie — REST API Guide

All endpoints except `/health`, `/api/auth/signup`, `/api/auth/login`, and `/api/eval/token` require `Authorization: Bearer <jwt>`.

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/health` | Public | Liveness check (`{"status": "ok", ...}`) |
| `POST` | `/api/auth/signup` | Public | Create user + profile, returns `access_token` |
| `POST` | `/api/auth/login` | Public | Verify bcrypt password hash, returns `access_token` |
| `POST` | `/api/eval/token` | Public (rate-limited) | Creates isolated eval user + profile, returns `{"token": "..."}` |
| `GET` | `/api/profile` | Bearer | Returns authenticated user's profile & diet/allergens |
| `PUT` | `/api/profile` | Bearer | Updates name, city, diet, allergens, address, lat/lng, budget |
| `GET` | `/api/restaurants` | Bearer | Filter restaurants/dishes by `city`, `cuisine`, `diet`, `jain_only`, `max_budget`, `max_eta`, `min_rating`, `allergens`, `spice`, `q`, `only_open`, `limit` |
| `GET` | `/api/restaurants/{id}` | Bearer | Restaurant summary + full menu annotated with safety checks |
| `GET` | `/api/restaurants/{id}/menu` | Bearer | Same menu payload (explicit route) |
| `GET` | `/api/cart` | Bearer | Current user's single-restaurant cart with backend totals |
| `POST` | `/api/cart/items` | Bearer | Add `dish_id`, `quantity`, optional `clear_existing_cart` |
| `PATCH` | `/api/cart/items/{dish_id}` | Bearer | Update quantity (`0` removes item) |
| `DELETE` | `/api/cart/items/{dish_id}` | Bearer | Remove dish from cart |
| `DELETE` | `/api/cart` | Bearer | Clear cart |
| `POST` | `/api/orders/preview` | Bearer | Validate cart, issue unique expiring `confirmation_id` |
| `POST` | `/api/orders` | Bearer | Atomically place order using `confirmation_id` |
| `GET` | `/api/orders` | Bearer | List authenticated user's orders |
| `GET` | `/api/orders/{order_id}` | Bearer | Track order status (deterministic simulator) |
| `POST` | `/api/orders/{order_id}/cancel` | Bearer | Cancel order if `PLACED`, `ACCEPTED`, or `PREPARING` |
| `POST` | `/api/chat` | Bearer | Send message to LangGraph + Gemini + MCP Genie assistant |
| `GET` | `/api/chat/sessions` | Bearer | List user's persisted chat sessions |
| `GET` | `/api/chat/sessions/{id}` | Bearer | Retrieve full chat history and workflow state |

## Evaluation Token Contract (`POST /api/eval/token`)

Request:
```json
{
  "diet": "veg",
  "allergens": ["peanuts"],
  "city": "Bengaluru",
  "budget": 500
}
```
Response:
```json
{
  "token": "<signed-jwt-usable-as-mcp-bearer-token>"
}
```
Allergen names are normalized internally (e.g., `"peanuts"` → `"peanut"`), so plural inputs match the singular dataset tags safely.
