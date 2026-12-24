# Twiggy Genie — Database Schema

Twiggy Genie uses **PostgreSQL** (hosted on Supabase in production) managed via **SQLAlchemy 2.0** models in `backend/app/models/` and **Alembic** migrations in `backend/migrations/`. Plain SQLAlchemy `JSON` columns allow identical ORM execution against SQLite during isolated local `pytest` runs.

## Tables (11 total)

1. **`users`** — `id` (PK), `email` (unique, indexed), `password_hash` (bcrypt), `is_eval`, `created_at`
2. **`user_profiles`** — `id` (PK), `user_id` (unique FK → `users.id`), `name`, `delivery_address`, `delivery_lat`, `delivery_lng`, `city`, `diet`, `allergens` (JSON list), `default_budget`, `updated_at`
3. **`restaurants`** — `id` (string PK, e.g. `R001`), `name`, `city` (indexed), `cuisine` (indexed), `description`, `lat`, `lng`, `rating` (indexed), `open_hours`, `is_open` (indexed), `price_band` (actual dataset values: 1–3)
4. **`dishes`** — `id` (string PK, e.g. `D0001`), `restaurant_id` (FK → `restaurants.id`, indexed), `name` (indexed), `veg_type` (indexed), `jain_friendly` (indexed), `spice_level` (0–5), `allergens` (JSON list), `price` (indexed), `prep_minutes`, `rating`
5. **`carts`** — `id` (PK), `user_id` (unique FK → `users.id`), `restaurant_id` (nullable FK → `restaurants.id`), `version` (incremented on every mutation), `updated_at`
6. **`cart_items`** — `id` (PK), `cart_id` (FK → `carts.id`), `dish_id` (FK → `dishes.id`), `quantity` (`CHECK quantity > 0`), unique(`cart_id`, `dish_id`)
7. **`orders`** — `id` (string PK, e.g. `ORD-AB12CD34`), `user_id` (FK → `users.id`, indexed), `restaurant_id` (FK → `restaurants.id`), `restaurant_name`, `status` (indexed), `subtotal`, `delivery_fee`, `tax`, `total_amount`, `delivery_address`, `delivery_lat`, `delivery_lng`, `eta_minutes`, `eta_note`, `placed_at`, `updated_at`, `cancelled_at`, `cancellation_reason`
8. **`order_items`** — `id` (PK), `order_id` (FK → `orders.id`), `dish_id` (FK → `dishes.id`), `dish_name`, `unit_price`, `quantity` (`CHECK quantity > 0`), `line_total`, `veg_type`, `jain_friendly`, `spice_level`, `allergens` (JSON)
9. **`order_confirmations`** — `id` (string PK, e.g. `CNF-...`), `user_id` (FK → `users.id`, indexed), `cart_id` (FK → `carts.id`), `cart_version`, `restaurant_id`, `snapshot_hash` (SHA-256), `subtotal`, `delivery_fee`, `tax`, `total_amount`, `eta_minutes`, `eta_note`, `high_value_approval_required`, `expires_at`, `consumed_at`, `consumed_order_id`, `created_at`
10. **`chat_sessions`** — `id` (string PK, e.g. `SES-...`), `user_id` (FK → `users.id`, indexed), `title`, `workflow_state` (JSON), `created_at`, `updated_at`
11. **`chat_messages`** — `id` (PK), `session_id` (FK → `chat_sessions.id`, indexed), `role` (`user` | `assistant`), `content`, `tool_calls` (JSON), `preview_data` (JSON nullable), `created_at`

## Key Indexes & Constraints

- `ix_restaurants_city_cuisine_open` on `(city, cuisine, is_open)`
- `ix_dishes_rest_veg_price` on `(restaurant_id, veg_type, price)`
- `ck_cart_items_quantity_positive` (`quantity > 0`) and `uq_cart_dish` (`cart_id, dish_id`)
- `ck_order_items_quantity_positive` (`quantity > 0`)

## Seeding & Verification

```powershell
python backend/scripts/seed_db.py      # Idempotent upsert from JSON (120 restaurants, 3,000 dishes)
python backend/scripts/verify_seed.py  # Confirms counts, IDs R001/D0001, 0 orphan dishes
```
