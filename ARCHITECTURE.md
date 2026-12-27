# Architecture

One Python server holds all rules. The web app, Genie and outside MCP clients are only different doors to it.

## System

```mermaid
flowchart LR
    person([Person]) --> web["Web app<br/>Next.js on Vercel"]
    friend([Friend with a link]) --> web
    client["Outside MCP client<br/>Inspector, Cursor, Claude"] -- "bearer token, or OAuth" --> mcp

    subgraph server["Backend: one FastAPI process on Render"]
        rest["REST routes<br/>/api"]
        genie["Genie agent<br/>/api/chat"]
        mcp["MCP server<br/>/mcp, 8 tools"]
        services["Services<br/>catalog, cart, guardrails, orders, groups"]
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
  list of calls (`frontend/app/api/backend/[...path]/route.ts`). An order by hand (`/explore`,
  `/restaurant/[id]`, `/checkout`) uses the same cart, preview and place as Genie, so the same ids and second yes
  apply. A group order has its own preview and place, for the host alone. Friends go through a second small list (`frontend/app/api/g/[link]/[...path]/route.ts`).
- **A connected app can only order.** OAuth tokens live in their own tables and are checked only by `/mcp`, so an app
  can never reach the account, its tokens or its profile. The protocol is the official SDK's (`app/oauth.py`), the
  decisions are in `services/oauth.py`.
- **The MCP server keeps no session.** Each HTTP request is authenticated on its own, so a revoked token stops at once.

## Data model

```mermaid
erDiagram
    users ||--|| profiles : has
    users ||--o{ api_tokens : "logs in with"
    users ||--o{ oauth_grants : "connects apps"
    oauth_grants ||--o{ oauth_tokens : has
    users ||--o{ carts : owns
    users ||--o{ conversations : owns
    users ||--o{ favourites : keeps
    conversations ||--o{ messages : contains
    restaurants ||--o{ dishes : sells
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : "is in"
    carts ||--o{ confirmations : "is previewed as"
    confirmations ||--o| orders : "is used by at most one"
    orders ||--|{ order_items : contains
    orders ||--|{ order_events : "goes through"
    users ||--o{ group_orders : hosts
    restaurants ||--o{ group_orders : "is chosen for"
    group_orders ||--|{ group_members : "is joined by"
    group_members ||--o{ group_items : adds
    dishes ||--o{ group_items : "is in"
    group_orders |o--o| orders : becomes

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

## Order flow

```mermaid
sequenceDiagram
    actor U as User
    participant G as Genie
    participant S as MCP server
    participant D as Database
    U->>G: something spicy under 300
    G->>S: search_restaurants, add_to_cart
    G->>S: preview_order
    S->>S: diet, allergy, open, area and limit checks
    S->>D: save confirmation id with the cart's fingerprint
    S-->>G: bill and id
    G-->>U: shows the bill and stops
    U->>G: yes
    G->>G: is it a clear yes to the bill just shown?
    G->>S: place_order(id)
    S->>S: all checks again, fingerprint still the same?
    S->>D: in one transaction: use up the id, close the cart, save the order
    alt above ₹2,000 or above the usual budget, first yes
        S-->>G: nothing ordered, second id
        G-->>U: asks once more
    else
        S-->>G: order placed
        G-->>U: live status
    end
```

The status (PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED) is worked out from the time of the order, not
from a timer in memory. A restart loses nothing. The ticker only saves the steps that were reached.

## Group orders

```mermaid
sequenceDiagram
    actor H as Host
    actor F as Friend
    participant S as Backend
    H->>S: start a group for one restaurant
    S-->>H: link, shown once
    H->>F: sends the link
    F->>S: join with name, diet, allergies
    S-->>F: own token, kept in an httpOnly cookie
    F->>S: add a dish
    S->>S: friend's diet and allergies, host's allergies, open, same restaurant
    S-->>H: live: who added what, each share
    H->>S: preview
    S->>S: all checks again, for every person
    S-->>H: bill per person and one-time id
    H->>S: place(id)
    S->>S: all checks again, nothing changed since the bill?
    S-->>H: order placed, or a second id above the limit
    S-->>F: live: ordered
```

- **The same rules, not a copy.** Dishes pass `services/guardrails.py`, and the order passes the same steps in
  `services/orders.py` as a normal one. Only the list of people is new (`services/group_items.py`,
  `services/group_checkout.py`).
- **Two kinds of secret.** The link lets somebody join. Joining gives a personal token that works for that one group
  and only for that friend's own dishes and rules. The database has only hashes. A stopped or expired link also stops
  the friends who joined.
- **A friend cannot order.** Friend routes have no preview or place, and a friend's token is not a login.
- **Changes at the same moment** go through the group's version number. It rises with every dish, rule or
  removed person, and is part of the bill's fingerprint. So an order never contains a dish the host did not see.
- **Live updates** use the same event stream as order tracking. They end when there is nothing left to follow, so a
  forgotten tab does not keep the database awake.
- **Normal carts are untouched.** Groups have their own three tables, and the migration changes no existing one.

## Why the confirmation id lives in code

A rule in a prompt is a request. A model can forget it, misread it, or be talked out of it by text in its data. So
"ask before ordering" is something the server needs, not something it hopes for:

1. Only `preview_order` can create an id. It is random, so it cannot be guessed or made up.
2. The id is tied to the user and to a fingerprint of items, quantities, prices, address, diet, allergies and cart
   version. Any change makes it useless, even a change that is reverted.
3. It expires after 10 minutes and works once. Using it and creating the order are one database transaction, so two
   requests at the same moment create one order.

This works for every MCP client. What the server cannot know is whether a person saw the bill. For Genie a second
gate in code covers that (`_guard_place` in `agent/loop.py`): the id must come from the bill shown at the end of the
previous turn, and the new message must be a clear yes. "ok" or "yes, but make it two" is not one.

## Guardrail layers

| Layer | What it stops | Where |
|---|---|---|
| 1. Input | Unknown arguments, an address, an override, a misspelt allergy, bodies over 256 KB | `schemas_commerce.py`, `mcp_server.py`, `main.py` |
| 2. Data | Planted instructions in descriptions | `models.py`, `services/common.py` |
| 3. Rules | Wrong diet, allergens, closed kitchens, other cities, over the limit. Checked at add, preview and place | `services/guardrails.py`, `services/cart.py`, `services/orders.py` |
| 4. Confirmation | Orders without a bill, twice, or after a change | `services/orders.py` |
| 5. Database | Two orders for one id, two active carts, even if the code above is wrong | `models.py` |
| 6. Agent | Ordering without a clear yes, forgetting an allergy said in chat, raising the limit, changing restaurant unasked, claiming an order that does not exist, offering a dish the user cannot eat | `agent/loop.py`, `agent/understand.py` |
| 7. Prompt | Helps the model to behave well. Safety never depends on it | `agent/prompt.py` |

Around them: every query for user data filters by user id, another user's id answers NOT_FOUND, and logins, signups,
guests, password resets, attacks and chat messages have rate limits (`services/rate_limit.py`, `services/chat.py`).

## Ask or act

The model decides, by rules in the prompt: ask one question if there is no dish, cuisine or limit to search for, or
if "it" points to nothing. Otherwise act on the profile and say what was assumed. Code covers the cases where a wrong
guess would hurt: see `_guard`, `_limit` and `_leaves_restaurant` in `backend/app/agent/loop.py`.

## Trade-offs

| Choice | Gain | Price |
|---|---|---|
| Own agent loop, no framework | Every tool call passes one guard that is easy to read and test | We maintain the loop ourselves |
| Genie calls its own server over HTTP | The same path as for judges' clients is tested all the time | A little extra time per call |
| Yes, allergies and limits read by code | A model cannot skip them | Only English and Latin-letter Hinglish are covered. An unusual yes is asked again |
| Checks run three times | Nothing slips in between preview and order | More queries |
| Status worked out from time | Survives restarts, no job queue | A simulation: real kitchens would send events |
| Rate limits in memory, one process | No extra service | Cleared by a restart. A second server needs a shared store |
| One password check at a time | A burst of logins cannot use up the 512 MB of the server | Logins wait for each other |
| Recovery code instead of email | No email service, no address to verify | Losing both password and code means losing the account |
| Friends get a link, not an account | Nobody has to sign up to eat | Who has the link can join, until the host stops it |
| Free hosting | Costs nothing | Cold starts and a daily AI limit |
