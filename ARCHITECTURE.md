# Architecture

One Python server holds all rules. The web app, Genie and outside MCP clients are only different doors to it.

## System

```mermaid
flowchart LR
    person([Person]) --> web["Web app<br/>Next.js on Vercel"]
    client["Outside MCP client<br/>Inspector, Cursor, Claude"] -- "bearer token" --> mcp

    subgraph server["Backend: one FastAPI process on Render"]
        rest["REST routes<br/>/api"]
        genie["Genie agent<br/>/api/chat"]
        mcp["MCP server<br/>/mcp, 8 tools"]
        services["Services<br/>catalog, cart, guardrails, orders"]
        ticker["Ticker<br/>saves order status"]
        genie -- "MCP client,<br/>user's own token" --> mcp
        rest --> services
        mcp --> services
        ticker --> services
    end

    web -- "session cookie becomes<br/>bearer token" --> rest
    web -- "chat, live events" --> genie
    genie <--> llm["AI model<br/>any OpenAI-compatible API"]
    rest -. "city centre only" .-> weather["Open-Meteo"]
    services --> db[("Postgres on Neon<br/>SQLite in tests")]
```

- **One place for rules.** REST routes and MCP tools call the same functions in `backend/app/services`. A rule cannot
  hold in one door and be missing in another.
- **Genie has no private way in.** It calls the public `/mcp` with the user's token (`agent/loop.py`), so it can do
  nothing that another client could not do.
- **The web app has no business rules.** Its server keeps the token in an httpOnly cookie and forwards only a fixed
  list of calls (`frontend/app/api/backend/[...path]/route.ts`). Preview and place are not on that list, so the web
  app can order only through the chat and its checks.
- **The MCP server keeps no session.** Each HTTP request is authenticated on its own, so a revoked token stops at once.

## Data model

```mermaid
erDiagram
    users ||--|| profiles : has
    users ||--o{ api_tokens : "logs in with"
    users ||--o{ carts : owns
    users ||--o{ conversations : owns
    conversations ||--o{ messages : contains
    restaurants ||--o{ dishes : sells
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : "is in"
    carts ||--o{ confirmations : "is previewed as"
    confirmations ||--o| orders : "is used by at most one"
    orders ||--|{ order_items : contains
    orders ||--|{ order_events : "goes through"

    profiles {
        string diet
        json allergens
        int default_budget
        string address_text
    }
    carts {
        int version "plus 1 on every change"
        json avoid_allergens
        int max_total
        string status "active or ordered"
    }
    confirmations {
        string id PK "random, 192 bits"
        string cart_hash
        int stage "1 or 2"
        datetime expires_at
        datetime used_at
    }
    orders {
        string confirmation_id UK
        string status
        int total
        datetime placed_at
    }
```

The full list of columns is in [models.py](backend/app/models.py). What matters:

- **The database backs up the code.** One active cart per user, and one order per confirmation id, are unique indexes.
- **Orders keep copies** of names, prices and address, so later changes do not rewrite history.
- **Secrets are stored as hashes:** passwords with argon2, tokens and recovery codes with SHA-256 (they are long and random).
- **Money is whole rupees, times are UTC.**
- **Restaurant descriptions are untrusted.** Eight contain planted instructions. The column is not loaded by normal
  queries, and reading it raises an error.
