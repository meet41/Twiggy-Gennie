Here’s a Mermaid design showing both **what Genie looks like** and **how the full system works**. The model provider stays configurable until you choose one.

## Genie web app layout

```mermaid
flowchart LR
    subgraph Browser["Genie — browser view"]
        direction TB
        Header["Twiggy Genie header · city · profile"]
        Chat["Chat<br/>You: spicy, vegetarian, under ₹300<br/>Genie: I found a matching option…"]
        Trace["Tool activity<br/>search_restaurants → get_menu"]
        Input["Message box · Send"]
        Cart["Live cart<br/>Items · quantities · total · ETA"]
        Preview["Order preview<br/>Address · items · total<br/>Confirm / Edit"]
        Tracking["Order tracking<br/>Placed → Accepted → Preparing<br/>→ Out for delivery → Delivered"]

        Header --- Chat
        Chat --- Trace
        Trace --- Input
        Chat --- Cart
        Cart --- Preview
        Preview -. "After confirmation" .-> Tracking
    end
```

## System architecture and request flow

```mermaid
flowchart TD
    User["User"] -->|Signs up / logs in| Web["Genie web app<br/>Jinja + HTMX"]
    User -->|Connects an MCP client| Client["External MCP client<br/>Claude Desktop / Cursor / Inspector"]

    Web --> Agent["Genie agent<br/>Conversation + tool trace"]
    Agent -->|Uses the same tools| MCP["Twiggy MCP server<br/>Streamable HTTP · bearer auth"]
    Client -->|Calls tools| MCP

    MCP --> Auth["Authenticate token<br/>resolve user + profile"]
    Auth --> Tools["Typed MCP tools<br/>search · menu · cart · preview<br/>place · track · cancel"]
    Tools --> Services["Commerce services<br/>Shared business rules + safety checks"]
    Services --> DB[("Database<br/>users · profiles · restaurants<br/>dishes · carts · orders · confirmations")]
    Seed["Dataset<br/>restaurants · dishes · sample intents"] -->|Seed / load| DB

    Services --> Guard{"Validate request<br/>diet · allergens · budget<br/>restaurant open · user ownership"}
    Guard -->|Invalid| Reject["Reject safely<br/>or ask for clarification"]
    Guard -->|Valid| Results["Return tool result"]
    Results --> MCP
    MCP --> Agent
    Agent --> Web

    Results --> PreviewStep["preview_order<br/>Create user-bound, expiring confirmation ID"]
    PreviewStep -->|Show cart preview; wait for explicit yes| UserConfirm{"User confirms?"}
    UserConfirm -->|No / edit| Agent
    UserConfirm -->|Yes + valid confirmation ID| Place["place_order"]
    Place --> Order["Create order"]
    Order --> Simulator["Order simulator<br/>PLACED → ACCEPTED → PREPARING<br/>→ OUT_FOR_DELIVERY → DELIVERED"]
    Simulator -->|Status updates| Tracking["Chat / live order tracking"]

    Eval["Eval runner<br/>sample intents end to end"] -->|Gets fresh profile token| Token["POST /api/eval/token"]
    Token --> Auth
    Eval -->|Measures success, violations,<br/>tool calls, latency, cost| Results
```

The key safety boundary is in the **shared commerce services**, not just in Genie’s prompt. Both Genie and external MCP clients go through the same authentication, validation, cart, and order logic; `place_order` only proceeds with a valid confirmation from `preview_order`.