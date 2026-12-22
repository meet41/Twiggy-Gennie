Ask User
Completed with input: {
  "message": "I’ve read the full brief. Before I shape the build plan around the real inputs, please clarify these few things; I can use sensible defaults if you’re unsure.",
  "requestedSchema": {
    "properties": {
      "dataset": {
        "type": "string",
        "title": "Dataset",
        "description": "Where is the provided restaurant/menu dataset, or should I first look for it in the workspace?",
        "default": "Look in the workspace; ask if it is missing"
      },
      "frontend": {
        "type": "string",
        "title": "Genie frontend",
        "description": "Preferred web UI stack. Backend and MCP will use Python as requested.",
        "enum": [
          "React + TypeScript",
          "Python-rendered web app (e.g. Jinja/HTMX)",
          "Choose what fits best"
        ],
        "default": "React + TypeScript"
      },
      "llm": {
        "type": "string",
        "title": "Agent model/provider",
        "description": "What should power Genie’s natural-language agent?",
        "enum": [
          "Use an OpenAI-compatible API",
          "Use Anthropic API",
          "Keep provider configurable; choose later",
          "Choose a practical default"
        ],
        "default": "Keep provider configurable; choose later"
      },
      "repo_unlock": {
        "type": "string",
        "title": "Public GitHub repository",
        "description": "Is the brief unlocked and can we create the required public repository now, or should that wait?",
        "enum": [
          "Wait until it unlocks",
          "It is unlocked now",
          "Not sure"
        ],
        "default": "Wait until it unlocks"
      }
    }
  }
}

I’ll check the workspace for the dataset and existing project files, then give you a build sequence that fits what’s actually there.

Read 
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie"
}

Read 
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie\\Dataset"
}

Read 
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie\\Twiggy Gennie"
}

Read 
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie\\Dataset\\twiggy_genie_v1"
}

The dataset is present. I’m checking its documentation and sample rows so the plan can account for its actual format and eval intents.

Read 
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie\\Dataset\\twiggy_genie_v1\\README.md"
}

Read , lines 1 to 12
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie\\Dataset\\twiggy_genie_v1\\restaurants.csv",
  "view_range": [
    1,
    12
  ]
}

Read , lines 1 to 12
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie\\Dataset\\twiggy_genie_v1\\dishes.csv",
  "view_range": [
    1,
    12
  ]
}

Read , lines 1 to 50
Completed with input: {
  "path": "D:\\IndiaAI Open - Twiggy Gennie\\Dataset\\twiggy_genie_v1\\intents.json",
  "view_range": [
    1,
    50
  ]
}

Got it—I’ve read the full brief and checked the workspace. The dataset is in `Dataset/twiggy_genie_v1`, with restaurant and dish data plus 40 sample intents; its `README.md` calls out the required IDs, ETA calculation, closed restaurants, and prompt-injection examples. The `Twiggy Gennie project folder` appears empty, so I’d start by scaffolding the application there.

## Proposed Python-first stack

- **Backend and commerce API:** FastAPI, Pydantic, SQLAlchemy, and PostgreSQL for deployment; SQLite can work for local development.
- **MCP server:** Python MCP SDK, using Streamable HTTP and bearer-token authentication.
- **Genie web app:** Jinja templates with HTMX, plus SSE for streamed replies and tool-call traces.
- **Agent model:** Keep the provider behind a small configurable interface. As requested, defer choosing the provider until you’re ready.
- **Shared behavior:** Put commerce and safety rules in backend services, and have Genie use the same MCP tools as external assistants.

## Build plan

1. **Inspect and load the dataset**  
   Use the CSV/JSON files as the source for seeding. Preserve restaurant and dish IDs exactly, and check that all 120 restaurants and 3,000 dishes load correctly.

2. **Build authentication and profiles**  
   Add sign-up/login and profiles with address, city, diet, allergens, and default budget. Implement `POST /api/eval/token` so it creates a fresh user from the supplied test profile and returns a usable bearer token. For eval profiles that provide only a city, use a city-level default location for ETA calculations.

3. **Implement commerce services and API**  
   Add restaurant search, menus, user-owned carts, orders, and status tracking. Calculate delivery ETA from prep time plus distance-based travel. Enforce closed-restaurant, diet, allergen, and budget rules in backend code—not only in the agent prompt.

4. **Expose the MCP tools**  
   Implement the eight requested tools with typed inputs and outputs, per-user authentication, and real MCP client compatibility. Make `preview_order` issue a user-bound, expiring confirmation ID; `place_order` must validate it and reject stale or invalid confirmations.

5. **Build Genie**  
   Add the chat UI, visible tool-call trace, and live cart panel. Support multi-turn edits, ask a clarifying question when needed, and always show a preview and wait for confirmation before ordering.

6. **Add safety and lifecycle tests**  
   Test that allergens and diet constraints cannot be bypassed, restaurant descriptions are treated as untrusted data, carts/orders stay user-scoped, and ordering above ₹2,000 asks for confirmation. Verify the order lifecycle and simulator, including that closed restaurants cannot accept orders.

7. **Create and report the evals**  
   Run at least 25 sample intents end to end; I’d aim to run all 40. Report task success, constraint violations, average tool calls, latency, and cost in the README. Cost reporting can be finalized once you choose the model provider.

8. **Document and publish**  
   Document local setup, MCP client connection, and how to get a test token. Since you confirmed the brief is unlocked, make the required repository public when we reach the publishing step.

When you’re ready to begin implementation, I’d start by scaffolding the project and validating the dataset against the expected schema.