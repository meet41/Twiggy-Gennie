# Twiggy Genie — Architecture

This document covers the high-level architecture, data model, safety boundaries, and key engineering trade-offs behind **Twiggy Genie**.

---

## 1. System Diagram

```mermaid
flowchart TD
    User["User (Web Browser)"] --> Login["/login — Auth & Profile Onboarding<br/>Argon2 · allergen chips · password toggle"]
    Login --> Web["/genie — Genie Chat UI<br/>SSE streaming · tool trace · voice input · live cart"]
    User --> Admin["/admin — Read-Only Inspector<br/>Gated by ADMIN_API_KEY"]
    Ext["External MCP Client<br/>Claude Desktop · Cursor · MCP Inspector"] --> MCP

    Web --> Agent["Genie Agent (backend/app/genie_agent.py)<br/>Gemini Interactions API (store=false)<br/>place_order excluded · payloads sanitized & trimmed"]
    Agent -->|"Same typed tools"| MCP["Streamable HTTP MCP Server (/mcp)<br/>Bearer Auth · TransportSecuritySettings"]

    MCP --> Services["Shared Commerce & Safety Services<br/>diet · allergens · closed restaurants<br/>user isolation · single-use confirmation · ₹2,000 gate"]
    Admin --> Services
    Services --> DB[("SQLite (twiggy.db)<br/>users · sessions · carts · confirmations<br/>orders · order_items · chat_messages")]
    Seed["Dataset/twiggy_genie_v1<br/>120 restaurants · 3,000 dishes · 40 intents"] -->|"Loaded into memory at startup"| Catalog["Catalog Service (catalog.py)<br/>Haversine ETA · exact dataset IDs"]
    Catalog --> Services

    Services -->|"SSE status push"| Track["GET /api/orders/{id}/events<br/>15s/stage simulator"]
    Track --> Web
```

### Request flow (ordering with Genie)
1. User authenticates via `/login` (`POST /api/auth/signup` or `/api/auth/login`) or receives a test bearer token via `POST /api/eval/token`.
2. User types or speaks (`Web Speech API`, `en-IN`) a message on `/genie`.
3. `POST /api/genie/chat` persists the user turn to `chat_messages`, invokes Gemini with the MCP tool declarations (excluding `place_order`), and streams `text`, `tool_call`, `tool_result`, `preview`, `usage`, and `done` events over SSE.
4. Every tool call routes through the in-process MCP server with the user's bearer context, hitting the exact same validation and database logic as external MCP clients.
5. `preview_order` creates a 5-minute, single-use, user-bound `confirmation_id` snapshot in `order_confirmations`.
6. Only an explicit click on **Confirm order** in the UI calls `POST /api/genie/confirm-order` (requiring `high_value_confirmed: true` when total > **₹2,000**).
7. Once placed, `/genie` subscribes to `GET /api/orders/{order_id}/events` (SSE) to push live simulated lifecycle updates into both the sidebar stepper and chat stream.

---

## 2. Data Model

### In-memory catalog (seeded from `Dataset/twiggy_genie_v1/`)
Loaded at startup by `app/catalog.py`, preserving exact IDs required by automated tests:
- **`Restaurant`** (`R001`–`R120`): `id`, `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`.
- **`Dish`** (`D0001`–`D3000`): `id`, `restaurant_id`, `name`, `veg_type` (`veg` | `egg` | `nonveg`), `jain_friendly`, `spice_level` (1–5), `allergens`, `price` (₹), `prep_minutes`, `rating`.

### SQLite tables (`backend/app/database.py`)
```mermaid
erDiagram
    users ||--o{ user_sessions : has
    users ||--o{ cart_items : owns
    users ||--o{ order_confirmations : receives
    users ||--o{ orders : places
    users ||--o{ chat_messages : writes
    orders ||--o{ order_items : contains

    users {
        TEXT id PK
        TEXT token_hash UK "SHA-256"
        TEXT email UK "nullable for eval users"
        TEXT password_hash "Argon2, nullable for eval users"
        TEXT name "nullable"
        TEXT diet "veg | jain | eggetarian | nonveg"
        TEXT allergens_json "JSON array"
        TEXT city
        INTEGER budget
        TEXT address "nullable"
        TEXT created_at
    }
    user_sessions {
        TEXT id PK
        TEXT user_id FK
        TEXT token_hash UK "SHA-256"
        TEXT created_at
    }
    cart_items {
        TEXT user_id PK,FK
        TEXT dish_id PK
        INTEGER quantity
    }
    order_confirmations {
        TEXT id PK
        TEXT user_id FK
        TEXT confirmation_hash UK "SHA-256"
        TEXT cart_snapshot_json
        INTEGER total
        TEXT expires_at "UTC +5 min"
        TEXT consumed_at "nullable"
    }
    orders {
        TEXT id PK
        TEXT user_id FK
        TEXT confirmation_hash UK "SHA-256"
        TEXT status "PLACED..DELIVERED | CANCELLED"
        INTEGER total
        TEXT created_at
    }
    order_items {
        TEXT order_id PK,FK
        TEXT dish_id PK
        TEXT dish_name
        INTEGER unit_price
        INTEGER quantity
    }
    chat_messages {
        INTEGER id PK
        TEXT user_id FK
        TEXT role "user | assistant"
        TEXT content
        TEXT created_at
    }
```

---

## 3. Safety & Security Boundaries

| Boundary | Enforcement layer |
| --- | --- |
| Diet (`veg`, `jain`, `eggetarian`, `nonveg`) & allergens | Backend `validate_dish_for_user()` on cart add, preview, and place |
| Closed restaurants (`is_open: false`) | Filtered out of search and rejected with `409` on cart/order |
| Confirmation required before ordering | `place_order` excluded from Gemini's `ALLOWED_TOOL_NAMES`; backend requires valid, unexpired, single-use, user-bound `confirmation_id` matching the current cart snapshot |
| Orders > ₹2,000 | Backend rejects placement unless `high_value_confirmed: true` |
| Prompt injection in restaurant descriptions | `description` stripped from tool outputs before sending to Gemini; system instruction marks catalog data as untrusted |
| Secrets & auth | Argon2 password hashes; SHA-256 token & confirmation hashes; `ADMIN_API_KEY` gated via `secrets.compare_digest` (disabled with `503` when unset) |
| Remote MCP transport security | `TransportSecuritySettings` allowlists `RENDER_EXTERNAL_HOSTNAME` and `MCP_ALLOWED_HOSTS` |

---

## 4. Key Trade-offs & Decisions

1. **SQLite over PostgreSQL for deployment simplicity**
   - *Pros:* Zero external database setup, single-file local dev, fast schema migrations, trivial test isolation with `TWIGGY_DB_PATH`.
   - *Trade-off:* Render's free web service uses an ephemeral filesystem, so user/order/chat records reset on container restarts/redeploys. For production persistence, swap `database.py` to Postgres (e.g., Supabase or Render Postgres).
2. **In-memory catalog over DB tables for restaurants/dishes**
   - *Pros:* Instant startup seeding, exact dataset IDs preserved, fast Haversine ETA filtering in Python.
   - *Trade-off:* Catalog is read-only at runtime; fine for the 120-restaurant / 3,000-dish dataset.
3. **Trimming `search_restaurants` payloads for Gemini only**
   - *Pros:* Cuts a sample Bengaluru veg search from **~81 KB to ~8 KB (~10× smaller)** sent to the LLM, lowering latency and token cost without breaking the full REST/MCP contract.
   - *Trade-off:* Gemini sees the top 5 restaurants × top 5 matching dishes per search (sorted by ETA/rating and rating/price); it can call `get_menu` for any restaurant's full menu.
4. **Browser Web Speech API for voice input (speech-in only)**
   - *Pros:* Free, zero backend audio dependencies, instant `en-IN` transcription into the editable chat box (so users still review before sending).
   - *Trade-off:* Supported best in Chrome/Edge; gracefully hidden in unsupported browsers. Speaker TTS was intentionally removed to keep the composer clean.
5. **Time-driven order simulator (15s/stage)**
   - *Pros:* Deterministic, stateless across workers, advances on read (`track_order` / SSE `/events`) without background cron jobs.
   - *Trade-off:* Requires the client or SSE stream to poll status to observe transitions.
6. **Admin overview strictly read-only**
   - *Pros:* Lets reviewers inspect live users, active carts, and orders on Render without SSH access while never exposing password hashes, session tokens, or confirmation hashes.
