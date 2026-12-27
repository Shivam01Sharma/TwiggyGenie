# Architecture

One Python server holds all rules. The web app, Genie and outside MCP clients are only different doors to it.

**Contents**

| Part | Sections |
|---|---|
| The big picture | [Goals](#goals) · [System](#system) · [Code map](#code-map) · [One request, step by step](#one-request-step-by-step) |
| Data | [Data model](#data-model) · [From dataset to database](#from-dataset-to-database) |
| Ordering | [Search and delivery time](#search-and-delivery-time) · [Order flow](#order-flow) · [The life of an order](#the-life-of-an-order) · [Why the confirmation id lives in code](#why-the-confirmation-id-lives-in-code) · [Group orders](#group-orders) |
| The doors | [MCP server](#mcp-server) · [Genie, the agent](#genie-the-agent) · [Ask or act](#ask-or-act) · [Web app](#web-app) |
| Safety | [Guardrail layers](#guardrail-layers) · [Accounts and security](#accounts-and-security) · [When things go wrong](#when-things-go-wrong) |
| Running it | [Tests and evals](#tests-and-evals) · [Deployment](#deployment) · [Trade-offs](#trade-offs) · [What would change at a larger scale](#what-would-change-at-a-larger-scale) |

Paths start at `backend/app/` unless they say otherwise. The full contract, with every field, is in [docs/SPEC.md](docs/SPEC.md).

## Goals

| Goal | What it means for the design |
|---|---|
| Safe with any assistant | Rules live in the server. We do not control the prompt of an outside client, so we cannot rely on one |
| No order without a yes | An order needs a one-time id that only a bill can create |
| One truth for every door | REST, MCP, Genie and group orders call the same functions |
| Honest answers | If nothing matches, the server says so and gives real alternatives. No invented dish, price or discount |
| Small enough to run for free | One process, one database, no queue and no cache server |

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

## Code map

| Folder | What is in it |
|---|---|
| `backend/app/services/` | Every business rule. Nothing here knows about HTTP or MCP |
| `backend/app/routes/` | Thin REST routes: read the request, call a service, return its answer |
| `backend/app/mcp_server.py` | The 8 tools: schemas and descriptions around the same services |
| `backend/app/agent/` | Genie: the loop, the prompt, and the code that reads the user's words |
| `backend/app/models.py`, `backend/migrations/` | The tables, and five Alembic migrations that build them |
| `backend/scripts/` | Loading the dataset, release steps, and checks against a live server |
| `backend/tests/` | Tests of all of the above, with a temporary database and a scripted model |
| `frontend/app/`, `frontend/components/`, `frontend/lib/` | Pages, their parts, and helpers |
| `evals/` | The eval runner, its grader, the cases and the saved results |
| `data/raw/` | The dataset, unchanged |

The services that matter most:

| Service | Its job |
|---|---|
| `guardrails.py` | Diet, allergen and closed-kitchen rules, as pure functions without an override |
| `normalise.py` | Turns "groundnuts", "moongphali" or "doodh" into the dataset's labels, and corrects typing errors in searches |
| `catalog.py`, `explore.py` | Search, menus and the lists for looking around by hand |
| `cart.py` | One active cart per user, one restaurant per cart |
| `orders.py` | Preview, place, track, cancel |
| `groups.py`, `group_items.py`, `group_checkout.py` | Group orders |
| `auth.py`, `oauth.py`, `rate_limit.py` | Accounts, tokens, connected apps and limits |
| `home.py`, `deals.py`, `favourites.py`, `notifications.py`, `wish.py`, `feast.py`, `passport.py`, `taste.py` | Extras of the web app. Each reads real data and passes the same guardrails |

## One request, step by step

What happens when an MCP client calls `add_to_cart`:

```mermaid
flowchart LR
    a["Size limit<br/>256 KB"] --> b["Token to user<br/>401 if unknown"]
    b --> c["Strict input model<br/>unknown argument: error"]
    c --> d["Service<br/>cart.add_to_cart"]
    d --> e["Guardrails<br/>diet, allergy, open"]
    e --> f[("Database<br/>constraints")]
    f --> g["Typed output model"]
```

A REST call takes the same way from the third step on. Errors have one form everywhere, `{code, message, suggestion}`
(`errors.py`), so a person and a model can both see what went wrong and what to do next.

## Data model

```mermaid
erDiagram
    users ||--|| profiles : has
    users ||--o{ api_tokens : "logs in with"
    users ||--o{ oauth_grants : "connects apps"
    oauth_clients ||--o{ oauth_grants : "is given"
    oauth_clients ||--o{ oauth_requests : "asks with"
    oauth_grants ||--o{ oauth_tokens : has
    users ||--o{ carts : owns
    users ||--o{ conversations : owns
    users ||--o{ favourites : keeps
    users ||--o{ notification_reads : "has read"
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

The full list of columns is in [models.py](backend/app/models.py). The tables by topic:

| Topic | Tables |
|---|---|
| People | `users`, `profiles`, `api_tokens` |
| Food | `restaurants`, `dishes` |
| Ordering | `carts`, `cart_items`, `confirmations`, `orders`, `order_items`, `order_events` |
| Group orders | `group_orders`, `group_members`, `group_items` |
| Chat | `conversations`, `messages` |
| Extras | `favourites`, `notification_reads` |
| Connected apps | `oauth_clients`, `oauth_requests`, `oauth_grants`, `oauth_tokens` |

What matters:

- **The database backs up the code.** One active cart per user, and one order per confirmation id, are unique. Diets, statuses, quantities
  and stages have check constraints, and foreign keys tie the rows together.
- **Orders keep copies** of names, prices and address, so later changes do not rewrite history.
- **Secrets are stored as hashes:** passwords with argon2, tokens and recovery codes with SHA-256 (they are long and random).
- **Money is whole rupees, times are UTC.**
- **Restaurant descriptions are untrusted.** Eight contain planted instructions. The column is not loaded by normal
  queries, and reading it raises an error.

## From dataset to database

`backend/scripts/seed.py` loads the 120 restaurants and 3,000 dishes, and keeps their ids. `release.py` runs before every server
start: it applies the migrations, and loads the data only if it is not there yet, so a restart stays quick.

- **Fish has no label in the data.** We add the label `fish` to those dishes while loading, in a column of its own
  (`inferred_allergens`), so the original labels stay as they were given.
- **An allergy that the data does not know** ("sesame") is kept and never dropped. Dishes with that word in their name are
  blocked, and the user is warned that the data cannot confirm the rest.
- **Vegan** is not a diet of the dataset. It is treated as no dairy and no egg, with a warning that there is no vegan label.

## Search and delivery time

**Every filter must hold for the same dish.** "Spicy, under ₹300, in 30 minutes" never matches a restaurant that has one
spicy dish and another cheap one. Diet and allergies from the profile are always applied and cannot be switched off.

```
delivery time = preparation time + travel time
travel time   = distance in a straight line x 1.3 / 25 km per hour, rounded up to whole minutes
```

The factor 1.3 stands for roads that are not straight (`services/common.py`). A user without an exact location is placed in the
centre of the city. For a cart, the slowest dish counts. Restaurants deliver only inside their own city.

**Order of the results:** open restaurants first, then those whose best dish matches more of the words, then the higher rating, then
the shorter delivery time. "Cheapest" sorts by price after the words. The order never depends on chance.

A search that finds nothing says so. It lists the cuisines that exist in the city, and open restaurants with a similar name if
there are any. Closed restaurants are hidden unless the client asks for them, and can never take an order.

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

**When two requests arrive together,** only one can win. Using up the id is a single conditional UPDATE ("where it is not used
and not expired"), and closing the cart is another ("where it is active and has this version"). If either changes no row, the
order is not made.

**The checks run three times:** when a dish is added, at the preview, and when the order is placed. A kitchen can close, or the
user can add an allergy to the profile, at any moment in between.

## The life of an order

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED: 20 s
    ACCEPTED --> PREPARING: 60 s
    PREPARING --> OUT_FOR_DELIVERY: 120 s
    OUT_FOR_DELIVERY --> DELIVERED: 180 s
    PLACED --> CANCELLED: cancel
    ACCEPTED --> CANCELLED: cancel
    DELIVERED --> [*]
    CANCELLED --> [*]
```

The times count from the moment of the order and can be set with `ORDER_SCHEDULE_SECONDS`.

- **The status is worked out from the time of the order,** not from a timer in memory. A restart loses nothing.
- **The ticker** (`services/ticker.py`) only saves the steps that were reached. It sleeps while no order is under way, so
  an idle database can sleep too.
- **Live tracking** uses server-sent events: `/api/orders/{id}/events` sends the status at once, then every change until the end.
- **Cancelling** works only while the order is PLACED or ACCEPTED. Later the answer is NOT_CANCELLABLE.

## Why the confirmation id lives in code

A rule in a prompt is a request. A model can forget it, misread it, or be talked out of it by text in its data. So
"ask before ordering" is something the server needs, not something it hopes for:

1. Only `preview_order` can create an id. It is random, so it cannot be guessed or made up.
2. The id is tied to the user and to a fingerprint of items, quantities, prices, address, diet, allergies and cart
   version. Any change makes it useless, even a change that is reverted.
3. It expires after 10 minutes and works once. Using it and creating the order are one database transaction, so two
   requests at the same moment create one order.

| What a client tries | What the server answers |
|---|---|
| No id at all | INVALID_INPUT |
| An invented id | CONFIRMATION_INVALID |
| An id older than 10 minutes | CONFIRMATION_EXPIRED |
| The same id a second time | CONFIRMATION_INVALID, with the id of the order it already made |
| An id after the cart, address or rules changed | CART_CHANGED |
| Another user's id | CONFIRMATION_INVALID, as if it did not exist |
| Any id, as a guest without an account | LOGIN_REQUIRED, and the id is not used up |
| The first id for more than ₹2,000, or more than the usual budget | `needs_second_confirmation`, nothing is ordered |

This works for every MCP client. What the server cannot know is whether a person saw the bill. For Genie a second
gate in code covers that (`_guard_place` in `agent/loop.py`): the id must come from the bill shown at the end of the
previous turn, and the new message must be a clear yes. "ok" or "yes, but make it two" is not one.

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

## MCP server

`/mcp` speaks Streamable HTTP and is built on the official Python SDK (`mcp_server.py`).

| Tool | Changes something? | What it does |
|---|---|---|
| `search_restaurants` | No | Restaurants in the user's city, each with up to 3 matching safe dishes |
| `get_menu` | No | One restaurant's dishes, with `safe_for_you` and the reasons if not |
| `add_to_cart` | Yes | Adds a dish, sets its quantity or removes it |
| `view_cart` | No | Items, total, delivery time, limits and warnings |
| `preview_order` | Only makes an id | Checks everything and returns the bill with its confirmation id |
| `place_order` | Yes | Orders, but only with that id |
| `track_order` | No | Status and timeline |
| `cancel_order` | Yes | Cancels while it is still possible |

- **Typed in both directions.** Input and output schemas come from the Pydantic models that also check the data, so the published
  schema and the real behaviour cannot drift apart.
- **Strict input.** An unknown argument is an error that names the right one (`argument_hints.py`). A misspelt allergy must
  never be ignored silently. Empty values and a few fillers that some clients add by themselves are dropped.
- **Hints for clients.** Each tool says whether it only reads or also changes something, so a client can ask the person first.
- **No session.** Every HTTP request is authenticated on its own, so any request can follow any other.
- **Three kinds of bearer token:** from a login, from the Profile page or `/api/eval/token`, and from OAuth.

**Connecting with only the address (OAuth 2.1).** For assistants that can open a login page:

```mermaid
sequenceDiagram
    participant A as Assistant
    participant S as Our server
    actor U as User
    A->>S: call /mcp without a token
    S-->>A: 401, and where to sign in
    A->>S: register, then ask for access (PKCE)
    S-->>U: approval page: app name, Allow or Cancel
    U->>S: log in, Allow
    S-->>A: code, works once, for 2 minutes
    A->>S: code and PKCE secret
    S-->>A: access token (60 minutes), refresh token (30 days)
    A->>S: call /mcp with the token
```

A refresh token works once. If a code or a used refresh token turns up again, the whole connection ends, because somebody may
have copied it. The user can disconnect an app on the Profile page at any time. OAuth is on only when `PUBLIC_URL` and `WEB_URL` are
set; the plain tokens work the same either way (`test_token_contract.py`).

## Genie, the agent

Genie is our own loop of about 600 lines (`agent/loop.py`), without a framework. It is an ordinary MCP client.

```mermaid
flowchart TD
    m["User's message"] --> r["Code reads it<br/>yes? allergy? limit? quantity?"]
    r --> c["Load history, profile, cart, usual orders"]
    c --> l["AI model"]
    l -- "wants a tool" --> g{"Guard"}
    g -- "refused, with the reason" --> l
    g -- "allowed" --> t["MCP server"]
    t --> l
    l -- "answers" --> w["Check of the words<br/>unsafe dish? false claim?"]
    w --> b["Bill missing? Code adds it"]
    b --> o["Shown to the user"]
```

**What code decides, and not the model:**

| Question | How | Where |
|---|---|---|
| Is this a clear yes? | A list of allowed words. Any other word, number or question mark means it is not a yes | `understand.py` |
| Which allergy was mentioned? | Names in English and Hinglish, and foods next to a bad reaction ("peanuts put me in hospital") | `understand.py`, `reactions.py` |
| What is the spending limit? | Read from the message. The model may lower it, never raise it | `understand.py`, `loop.py` |
| How many? | "make it two" waits up to three messages for its dish | `loop.py` |
| May the id be used? | Only the id of the bill shown at the end of the previous turn | `loop.py` |
| May this sentence be shown? | A dish the user cannot eat is not offered, not even in words | `words.py` |
| Was an order placed? | If the model says so and no tool did, a correction is added | `loop.py` |

- **Limits:** at most 10 tool calls and 150 seconds for one message, one message at a time per conversation.
- **Memory:** the last 12 turns of the chat, allergies and limits stated in it, and the user's usual orders. Usual orders are
  worked out from real orders and checked again under today's rules.
- **Streaming:** the browser gets the text, each tool call and each result as server-sent events. For users with a diet or an
  allergy the text comes sentence by sentence, because each sentence is checked first.
- **If the user leaves,** the turn is still finished and saved, so an order that was placed is never lost. A bill that nobody saw
  cannot be approved later.
- **Any OpenAI-compatible model works** (`agent/llm.py`). A second provider can take over when the first is busy or down. It
  passes the same guards. It is switched off on our server.

## Ask or act

The model decides, by rules in the prompt: ask one question if there is no dish, cuisine or limit to search for, or
if "it" points to nothing. Otherwise act on the profile and say what was assumed.

| The user says | Genie does |
|---|---|
| "Something nice" | Asks one question: there is nothing to search for |
| "Make it two", with an empty cart | Asks which dish, and remembers the two |
| "Something spicy under ₹300" | Acts: searches, fills the cart, shows the bill |
| "Yes, but make it two" | Changes the cart and shows a new bill. It is not a yes |
| "Pizza from Spice House 7", which does not exist | Says so, and offers real dishes to choose from |

Code covers the cases where a wrong guess would hurt: see `_guard`, `_limit` and `_leaves_restaurant` in `backend/app/agent/loop.py`.

## Web app

Next.js on Vercel. Its server is a thin layer between the browser and the API.

| Page | What it is for |
|---|---|
| `/` | Landing page, or Home after login |
| `/explore`, `/explore/deals`, `/restaurant/[id]`, `/checkout` | Order by hand, and the deals |
| `/genie` | The chat, with visible tool calls and a live cart |
| `/favourites`, `/orders`, `/group`, `/help`, `/profile` | The rest of the app |
| `/g/[link]` | A friend's page of a group order |
| `/authorize` | Approval of an app that wants to connect |
| `/try-to-break-it`, `/evals` | Proof that anybody can open, without a login |

- **The token never reaches the browser's code.** It is in an httpOnly cookie, and the web server turns it into a bearer token.
- **A fixed list of calls** goes through to the API; everything else is 404. Requests from other websites are refused.
- **A read that loses its connection is tried once more.** Anything that changes something is never repeated by itself.
- **Deals are real price differences.** A dish is compared with the usual price of the same dish in the same city. The dataset has no
  discounts, so the app never claims one.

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

## Accounts and security

| Topic | How it is done |
|---|---|
| Passwords | argon2 hashes. One check at a time, so many logins at once cannot use up the memory |
| Tokens | 256 random bits, stored only as a SHA-256 hash, with an end date, and they can be revoked |
| Life of a token | Login 7 days, own token 90 days, test token 7 days, guest 1 day |
| Users kept apart | Every query for user data has the user's id in it. Another user's id gives NOT_FOUND, so nobody learns that it exists |
| Forgotten password | A one-time recovery code, shown to the user once and stored as a hash |
| Rate limits | Failed logins: 5 for one account and 30 from one address in 5 minutes. Signups: 20 an hour from one address. Chat: 20 messages a minute, 8 for guests |
| Real visitor address | Taken only from the web app, which proves itself with a shared secret, or from the host's own header. Never from `X-Forwarded-For` |
| Logs | Our own error lines name only the type of an error, because its text can hold emails or addresses |
| Planted instructions | The description column is not loaded, and reading it raises an error. The `about` text is built from facts |

## When things go wrong

| What fails | What happens |
|---|---|
| The AI model is busy or down | It is tried up to 4 times. Then the user is told, and can still order by hand or over MCP |
| The model hangs | The turn ends after 150 seconds, and no bill can be approved from it |
| The model sends broken or unknown calls | They are refused with a reason that the model can use |
| The connection breaks while an order is placed | The id works once, so trying again cannot order twice. The answer names the order that was made |
| The server restarts | Orders go on, because the status comes from the time. Rate limits start again from zero |
| The database cannot be reached | `/healthz` answers 503 |
| The weather service is down | Ideas come from the time of day only |

## Tests and evals

| Kind | What it proves | AI model |
|---|---|---|
| Backend tests | Rules, REST, MCP over real HTTP, races, OAuth, the agent | Scripted |
| Full sweep (`test_full_sweep.py`) | All 3,000 dishes against every diet and allergy, judged by the raw dataset file | None |
| `scripts/mcp_smoke.py`, `scripts/ordering_tasks.py` | The live server, with a new test user for each task | None |
| Evals (`evals/run.py`) | The whole agent on the 40 intents and our own cases | Real |

**The grader does not trust the app.** It reads orders and confirmations from the database and never what Genie says about them. It
has its own copy of the diet and allergy rules, taken from the dataset, so a bug in our guardrails cannot hide itself. Only
the question "did the reply honestly say that this is not available?" goes to an AI judge. Results are in the
[README](README.md#evals), and the method is in [evals/README.md](evals/README.md).

GitHub Actions runs the backend tests and ruff, and lint, typecheck and build of the web app, on every push to `main`. No
secrets are needed.

## Deployment

```mermaid
flowchart LR
    git["Push to main"] --> gha["GitHub Actions<br/>tests"]
    git --> render["Render, Singapore<br/>Docker, one process"]
    git --> vercel["Vercel<br/>web app"]
    render --> start["Migrations, data if missing,<br/>then the server"]
    start --> neon[("Neon Postgres<br/>Singapore")]
    vercel --> render
```

- **The server is near its database,** because one tool call makes several queries.
- **One process on purpose.** The ticker, the rate limits and the live group updates are in its memory.
- **Settings come from environment variables only** (`config.py`, `.env.example`). The server refuses to start without a database.
- **Migrations take a lock,** so two servers that start together do not run them twice.
- **Tests and deployment are separate.** Render and Vercel deploy a push even if the tests on GitHub fail.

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

## What would change at a larger scale

| Today | Later |
|---|---|
| Rate limits and live updates in the memory of one process | A shared store such as Redis, then several servers |
| Search reads one city's dishes and filters them in Python | Filters and text search in the database |
| Status from a clock | Events from real kitchens and riders |
| One AI provider on a free plan | Two paid providers, with the backup switched on |
| One run for each eval case | Several runs, and a different model as the judge |
