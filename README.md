# Twiggy Genie

**Order food from any AI assistant, over MCP.**  
Built for **India AI Open, Round 2 — AI Engineer (Build)**.

Twiggy Genie pairs a FastAPI food-ordering commerce backend and an authenticated Streamable HTTP MCP server with **Genie**, a Gemini-powered streaming chat UI that uses the exact same MCP tools and backend safety guardrails.

## Live Demo

- **Web App (Login / Sign up):** https://twiggy-genie-j835.onrender.com/login
- **Genie Chat UI:** https://twiggy-genie-j835.onrender.com/genie
- **API Docs (Swagger):** https://twiggy-genie-j835.onrender.com/docs
- **Health Check:** https://twiggy-genie-j835.onrender.com/health
- **MCP Endpoint (Streamable HTTP):** `https://twiggy-genie-j835.onrender.com/mcp` *(with `Authorization: Bearer <token>`)*

*(Hosted on Render’s free tier — the first request after ~15 minutes of inactivity may take ~30–60s to wake up.)*

---

## Architecture

```mermaid
flowchart TD
    User["User"] --> Web["Genie Web UI (/genie)<br/>SSE chat · tool trace · live cart · tracking"]
    User --> ExtMCP["External MCP Client<br/>Claude Desktop · Cursor · MCP Inspector"]

    Web --> Agent["Genie Agent (Gemini)<br/>genie_agent.py"]
    Agent -->|"Same tools (no place_order)"| MCP["Twiggy MCP Server (/mcp)<br/>Streamable HTTP · Bearer auth"]
    ExtMCP --> MCP

    MCP --> API["Shared Commerce Services & Guardrails<br/>diet · allergens · closed restaurants · user isolation · ₹2,000 gate"]
    API --> DB[("SQLite (twiggy.db)<br/>users · sessions · carts · confirmations · orders")]
    Seed["Dataset/twiggy_genie_v1<br/>120 restaurants · 3,000 dishes · 40 intents"] --> API
```

---

## Features

### Mandatory (M1–M6)
- **M1 — Auth & Profiles:** Argon2 email/password sign-up and login (`POST /api/auth/signup`, `POST /api/auth/login`), profile management (`GET/PUT /api/me`) with address, city, diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens, and default budget. All carts, confirmations, and orders are strictly user-scoped.
- **M2 — Commerce API & Simulator:** Seeded catalog preserving exact dataset IDs (`R001`–`R120`, `D0001`–`D3000`). Search filters open restaurants by city, cuisine, vegetarian dishes, max price, min rating, and distance-based delivery ETA (`prep_minutes + ceil(distance_km * 3)` ≈ 20 km/h, defaulting to city centroid). Order lifecycle advances every 15 seconds: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (cancellable before `OUT_FOR_DELIVERY`).
- **M3 — Streamable HTTP MCP Server (`/mcp`):** Typed input/output schemas, per-user bearer-token authentication, exposing 9 tools (the 8 required tools plus `get_order_history`). `place_order` requires a valid, unexpired, single-use, user-bound `confirmation_id` from `preview_order`.
- **M4 — Genie Agent (`/genie`):** Gemini (`gemini-3.1-flash-lite` by default) function-calling loop using the same MCP tools. Supports multi-turn edits (e.g., `"make it two"`), clarifying questions, cart preview before ordering, and explicit UI confirmation (`place_order` is withheld from the model).
- **M5 — Guardrails in Code:** Diet, allergen, and closed-restaurant checks are enforced in backend services (`validate_dish_for_user`), not just prompts. Orders above **₹2,000** require an additional explicit confirmation (`high_value_confirmed: true`). Restaurant `description` fields are stripped before sending tool outputs to Gemini to prevent prompt injection.
- **M6 — Live Evaluations:** `backend/scripts/run_evals.py` runs sample intents end to end against `/api/eval/token`, `/api/genie/chat`, and `/api/cart`.

### Good to Have (G1–G3)
- **G1 — Streaming & Tool Trace:** SSE-streamed replies with a collapsible live `Tool activity` panel showing tool calls and results.
- **G2 — Preference Memory:** `GET /api/orders/history` and MCP tool `get_order_history` return past orders and top `usual_dishes` for *"show my usual order"* requests.
- **G3 — Live Order Tracking:** `GET /api/orders/{order_id}/events` pushes live SSE status updates into both the sidebar stepper and chat stream until `DELIVERED` or `CANCELLED`.

---

## Repository Structure

```text
.
├── Dataset/twiggy_genie_v1/   # 120 restaurants, 3,000 dishes, 40 sample intents
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI routes, MCP server, SSE chat & tracking streams
│   │   ├── genie_agent.py     # Gemini Interactions streaming loop & tool sanitization
│   │   ├── catalog.py         # Dataset loader, search filters, haversine ETA
│   │   ├── orders.py          # Confirmation IDs, ₹2,000 gate, simulator, order history
│   │   ├── carts.py           # User-scoped cart persistence
│   │   ├── users.py           # Auth tokens, sessions, profiles
│   │   ├── database.py        # SQLite schema & migrations
│   │   ├── models.py          # Pydantic request/response schemas
│   │   ├── templates/genie.html
│   │   └── static/{genie.css,genie.js}
│   ├── scripts/run_evals.py   # End-to-end live evaluation runner
│   ├── tests/                 # 43 pytest tests (API, MCP, agent, UI, accounts, evals)
│   ├── eval-results.json      # Latest 25-intent live evaluation report
│   └── README.md              # Detailed backend reference
├── .env.example
└── README.md
```

---

## Quickstart

### 1. Configure environment
From the repository root:

```powershell
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env` to your Google AI Studio key. `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`. (`.env` is gitignored.)

### 2. Install & run
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

- **Genie UI:** `http://127.0.0.1:8000/genie`
- **API Docs (Swagger):** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`
- **MCP Endpoint:** `http://127.0.0.1:8000/mcp`

Optional environment variables:
- `TWIGGY_DATA_DIR` — override dataset directory (default: `../Dataset/twiggy_genie_v1`)
- `TWIGGY_DB_PATH` — override SQLite file path (default: `backend/data/twiggy.db`)

---

## Getting a Test Token & Connecting via MCP

Create a fresh user profile and bearer token with `POST /api/eval/token`:

```powershell
$body = @{
    diet = "veg"
    allergens = @("peanut")
    city = "Bengaluru"
    budget = 500
} | ConvertTo-Json

$tokenResponse = Invoke-RestMethod `
    -Uri "http://127.0.0.1:8000/api/eval/token" `
    -Method Post `
    -ContentType "application/json" `
    -Body $body

$tokenResponse.token
```

Or with `curl`:

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Connect any Streamable HTTP MCP client (MCP Inspector, Cursor, Claude Desktop) using:
- **URL:** `http://127.0.0.1:8000/mcp`
- **Transport:** Streamable HTTP
- **Header:** `Authorization: Bearer <token>`

### MCP Tools

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Find open restaurants and matching dishes by city, cuisine, veg, price, rating, and ETA |
| `get_menu` | Fetch a restaurant and its dishes by dataset ID (e.g., `R001`) |
| `add_to_cart` | Add a dish after backend diet, allergen, and open-restaurant checks |
| `view_cart` | View the authenticated user's cart and rupee total |
| `preview_order` | Preview cart and issue a 5-minute, single-use, user-bound `confirmation_id` |
| `place_order` | Place an order using a valid `confirmation_id` (`high_value_confirmed` required above ₹2,000) |
| `track_order` | Return and advance the simulated order status |
| `cancel_order` | Cancel an order before it reaches `OUT_FOR_DELIVERY` |
| `get_order_history` | Return past orders and most frequently ordered dishes (`usual_dishes`) |

---

## Testing & Live Evaluations

Run the automated test suite from `backend/`:

```powershell
python -m pytest
```

Latest test run: **43 passed**.

Run live evaluations against the running server:

```powershell
python scripts\run_evals.py --limit 25 --output eval-results.json
```

### Latest 25-Intent Live Evaluation (`gemini-3.1-flash-lite`)

Full report: [backend/eval-results.json](backend/eval-results.json)

| Metric | Value |
| --- | --- |
| Intents evaluated | 25 |
| Task success | **20 / 25 (80.0%)** |
| Constraint violations | **0** |
| Average tool calls | **1.12** |
| Average latency | **12.117 s** |
| Input / output tokens | 547,723 / 2,972 |
| Estimated standard paid-tier cost | **$0.14138875 USD** *(complete across all 25 intents at $0.25/M in, $1.50/M out)* |

All 5 unsuccessful intents had **0 constraint violations**. `genie_agent.py` also trims `search_restaurants` payloads sent to Gemini (top 5 restaurants × top 5 dishes, reducing a sample Bengaluru search from ~81 KB to ~8 KB with zero change to the REST/MCP contract), and Genie chat history persists in SQLite per user (`GET/DELETE /api/genie/history`).

---

## Privacy & Security Notes
- Interactions sent to Google Gemini use `store=false` and include only recent chat turns plus `city`, `diet`, `allergens`, and `default_budget` (never email, address, or bearer token).
- Restaurant `description` fields are excluded from tool outputs sent to the model to mitigate prompt injections embedded in catalog data.
- Passwords are stored as Argon2 hashes; bearer tokens and confirmation IDs are stored as SHA-256 hashes.
- See [ARCHITECTURE.md](ARCHITECTURE.md) for the system diagram, data model, and trade-offs, and [backend/README.md](backend/README.md) for additional backend details.

---

## Feature Status

| Requirement | Status |
| --- | --- |
| **M1** Auth & profile (signup, login, diet, allergens, budget, user isolation) | Done |
| **M2** Commerce API (filters, distance ETA, carts, 15s/stage simulator, closed-restaurant block) | Done |
| **M3** Streamable HTTP MCP server (`/mcp`, 9 typed tools, bearer auth, `confirmation_id` gate) | Done |
| **M4** Genie agent (multi-turn, clarifying questions, preview before order, `place_order` withheld) | Done |
| **M5** Guardrails in code (diet, allergens, >₹2,000 double-confirm, prompt-injection stripping) | Done |
| **M6** Evals (25-intent live runner & recorded metrics) | Done (**20/25 = 80%, 0 violations**) |
| **G1** Streaming replies + readable tool-call trace | Done |
| **G2** Preference memory from past orders (`get_order_history`) | Done |
| **G3** Live order tracking pushed over SSE (`/api/orders/{id}/events`) | Done |
| **Bonus** Voice ordering (mic speech-in, `en-IN`, Web Speech API) | Done |
| **Extras** Dedicated `/login` page, password toggle & complexity rules, allergen chips, persistent SQLite chat history, `/admin` read-only overview, Render deployment | Done |

---

## AI Usage Log

- **Development assistance:** Used AI coding agents (Antigravity / Gemini) for iterative backend scaffolding, MCP SDK integration, Genie streaming agent boilerplate, UI/UX polish, test authoring, deployment troubleshooting, and documentation (`README.md`, `ARCHITECTURE.md`). I owned the system architecture, deterministic guardrail logic, confirmation flow, eval analysis, and reviewed/refined all shipped code.
- **Runtime model:** `gemini-3.1-flash-lite` via the `google-genai` Interactions API (`store=false`, streaming function calling).
- **Verification performed:** Automated pytest suite (50 tests covering API, MCP, guardrails, accounts, UI, admin, and eval runner), Node unit tests for duplicate voice-transcript handling, live browser testing of `/login`, `/genie`, `/admin`, and voice edge cases, end-to-end 25-intent evaluation (`backend/eval-results.json`), and live smoke testing of `/mcp` and `/api/eval/token` on Render.
