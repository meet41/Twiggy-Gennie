# Twiggy Commerce API

Twiggy Genie is a food-ordering application with an authenticated commerce API,
a Streamable HTTP MCP server, and a Gemini-powered chat UI. The API seeds its
restaurant and dish catalog from the Twiggy Genie dataset.

## Run locally

From the `backend` directory, create and activate a virtual environment, then
install the development requirements:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

Start the API:

```powershell
uvicorn app.main:app --reload
```

Configure Gemini from the repository root before starting the API:

```powershell
if (-not (Test-Path ..\.env)) {
    Copy-Item ..\.env.example ..\.env
}
```

Set `GEMINI_API_KEY` in `..\.env` to your Google AI Studio key. The optional
`GEMINI_MODEL` setting defaults to `gemini-3.1-flash-lite`. The root `.env` is
ignored by Git; never commit or share the key. Install `requirements-dev.txt`
after changing dependencies, then restart Uvicorn.

The default dataset location is `../Dataset/twiggy_genie_v1`. Set the
`TWIGGY_DATA_DIR` environment variable to use another directory.
User records are stored in `data/twiggy.db` by default. Set `TWIGGY_DB_PATH`
to choose a different SQLite file.

## Endpoints

- `GET /genie` opens the Genie chat and cart UI.
- `GET /health` reports API status and loaded record counts.
- `GET /restaurants` lists the seeded restaurants.
- `GET /restaurants/search` filters open restaurants by city, cuisine, vegetarian
  dishes, dish price, restaurant rating, and delivery ETA.
- `GET /restaurants/{restaurant_id}/menu` returns a restaurant and its dishes.
- `POST /api/eval/token` creates a fresh eval user and returns its bearer token.
- `POST /api/auth/signup` creates an email/password account and returns a token.
- `POST /api/auth/login` verifies credentials and returns a token.
- `GET /api/me` returns the authenticated user's profile.
- `PUT /api/me` replaces the authenticated user's profile fields.
- `POST /api/genie/chat` streams authenticated Gemini replies and commerce-tool
  activity as server-sent events.
- `POST /api/genie/confirm-order` places an order after the user confirms its
  preview in the Genie UI.
- `GET /api/cart` views the authenticated user's cart.
- `POST /api/cart/items` adds a dish or increments its quantity.
- `DELETE /api/cart/items/{dish_id}` removes a dish from that user's cart.
- `POST /api/orders/preview` previews the cart and returns a five-minute
  confirmation ID.
- `POST /api/orders` places an order using that confirmation ID.
- `GET /api/orders/history` returns the authenticated user's past orders and
  most frequently ordered dishes (`usual_dishes`).
- `GET /api/orders/{order_id}/events` streams live order-status updates as
  server-sent events until the order is `DELIVERED` or `CANCELLED`.
- `GET /api/orders/{order_id}/track` returns and advances the simulator status.
- `POST /api/orders/{order_id}/cancel` cancels an order before delivery begins.
- `POST /mcp` is the authenticated Streamable HTTP MCP endpoint.

The MCP server exposes `search_restaurants`, `get_menu`, `add_to_cart`,
`view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`, and
`get_order_history`.
It uses the same catalog, user profile, cart, order, and safety logic as the
REST API. Every MCP HTTP request requires the user's bearer token:

```text
http://127.0.0.1:8000/mcp
Authorization: Bearer <token from /api/eval/token>
```

In an MCP client or MCP Inspector, choose Streamable HTTP, enter that URL, and
set the `Authorization` header to `Bearer <token>`. Generate a test token using
the PowerShell example above. For deployment behind a public hostname, configure
the MCP SDK's transport security allowlist for that hostname and serve the
endpoint over HTTPS.

Cart endpoints require the bearer token. Adding a dish checks the user's diet
and allergens and rejects dishes from closed restaurants. Cart items are stored
per user; each response includes quantities and rupee totals.

Sign-up requires a valid email, a password of at least eight characters, and
the user's profile. Passwords are stored as Argon2 hashes. Use the returned
bearer token with `/api/me`, cart, and order endpoints. The eval-token endpoint
remains available for automated test profiles.

Order placement rejects missing, expired, reused, or another user's confirmation
IDs, and rejects a cart changed since its preview. Orders over ₹2,000 require
`high_value_confirmed: true` in addition to the preview confirmation.
The order simulator advances through one lifecycle stage every 15 seconds when
the authenticated user requests tracking. Cancellation is rejected once the
order reaches `OUT_FOR_DELIVERY` or `DELIVERED`.

Create a test token with PowerShell:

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

Use the returned token as `Authorization: Bearer <token>` when calling
`GET /api/me`. Eval token creation is for test profiles; password-based
sign-up and login are a separate step.

Interactive API documentation is available at `/docs`.

The Genie page currently includes account sign-in/sign-up and a live cart
connected to the commerce API. The authenticated chat uses Gemini function
calling and the existing MCP tools. Genie cannot call `place_order` itself:
the UI shows a preview and requires an explicit confirmation, with a second
confirmation for totals above ₹2,000. Chat history stays in the current browser
tab and is sent with the latest request; Twiggy does not persist it. The recent
chat turns and the profile's city, diet, allergens, and budget are sent to
Google Gemini. Email, address, and the bearer token are not included in the
model prompt. Interactions are sent with `store=false`; review Google's current
Gemini API terms before using real customer data, especially on the free tier.

Restaurant search estimates travel at 20 km/h and adds that travel time to the
prep time of the fastest matching dish. If delivery coordinates are omitted,
the search uses the average restaurant coordinates in the requested city as an
approximate starting point. Pass both `user_latitude` and `user_longitude` for
an address-level estimate.

## Live evaluations

With the API running and `GEMINI_API_KEY` configured, run at least 25 sample
intents from the `backend` directory:

```powershell
python scripts\run_evals.py --limit 25 --output eval-results.json
```

The JSON report includes task success rate, constraint violations, average tool
calls, average latency, token usage, and an estimated standard paid-tier cost.
The default estimate uses the rates in `scripts\run_evals.py`; actual billing
depends on the Google account's pricing tier. For another model, pass both
`--input-price-usd-per-million` and `--output-price-usd-per-million`.

Latest live run (`backend/eval-results.json`, `gemini-3.1-flash-lite`):
25 intents, **20 successful tasks (80.0%)**, **0 detected constraint
violations**, **1.12** average tool calls, and **12.117 seconds** average
latency. Reported usage was **547,723** input tokens and **2,972** output
tokens.

Estimated standard paid-tier cost: **$0.14138875 USD** (complete across all 25
intents; rates `$0.25/M` input, `$1.50/M` output). Five intents were
unsuccessful with 0 constraint violations. Note: `genie_agent.py` trims
`search_restaurants` payloads sent to Gemini (top 5 restaurants × top 5 dishes,
reducing a sample Bengaluru search from ~81 KB to ~8 KB without changing the
REST/MCP contract); restart the server before re-running evals if not using
auto-reload.

## Tests

From the `backend` directory, run:

```powershell
python -m pytest
```
