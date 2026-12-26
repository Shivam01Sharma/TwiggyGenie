# Twiggy Genie

**Tell Genie what you want to eat: it finds a real dish, checks it against your diet and allergies, and orders only after you say yes.**

| | |
|---|---|
| **Web app** | https://twiggy-genie-nu-ivory.vercel.app ([start as a guest](https://twiggy-genie-nu-ivory.vercel.app/guest), no email needed) |
| **MCP server** | `https://twiggy-genie-sg-uyxx.onrender.com/mcp` (Streamable HTTP, bearer token or OAuth) |
| **Attack it yourself** | https://twiggy-genie-nu-ivory.vercel.app/try-to-break-it (no login, no AI model needed) |
| **Eval results** | https://twiggy-genie-nu-ivory.vercel.app/evals |
| **API health** | https://twiggy-genie-sg-uyxx.onrender.com/healthz |

Both run on free plans. If the server has been asleep, the first request can take about a minute.
Orders and deliveries are simulated and there is no payment: nothing is cooked, sent or charged.

How it is built: [ARCHITECTURE.md](ARCHITECTURE.md). Questions and answers: [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md).
An AI that had never seen the server orders on it: [docs/STRANGER-TEST.md](docs/STRANGER-TEST.md).
Two-minute demo: [docs/DEMO.md](docs/DEMO.md). The full contract: [docs/SPEC.md](docs/SPEC.md).

## Try it in 60 seconds

1. Open the [guest page](https://twiggy-genie-nu-ivory.vercel.app/guest). Choose **Bengaluru** and **Vegetarian**, tick **Peanut**, press **Start as a guest**.
2. Press **Something spicy under ₹300**. Genie searches, fills the cart and prints a bill. Nothing is ordered yet.
3. Press **Confirm** on the bill. The order moves to delivered in three minutes while you watch.
4. Open [Try to break it](https://twiggy-genie-nu-ivory.vercel.app/try-to-break-it) and press **Run all 7 attacks**. You see what was sent and the server's own answers.

The AI model runs on a free plan. If Genie says that the AI service is busy, wait a minute. Step 4 and the MCP
server need no AI model.

## What it looks like

| Ask, and see the bill | Follow the order |
|---|---|
| ![Chat with the steps Genie took, the bill with a Confirm button, and the cart](docs/images/bill.png) | ![Live order status with the kitchen, the scooter and the five steps](docs/images/tracking.png) |

| Attack the server | Start page | Above ₹2,000: a second yes |
|---|---|---|
| ![Seven attacks, all held, with the server's answers](docs/images/attacks.png) | ![Start page of the web app](docs/images/landing.png) | <img src="docs/images/second-bill.png" width="240" alt="Second bill on a phone in dark mode, asking to check ₹8,575 again"> |

Taken from the production build on a local server on 26 December 2026. Dishes, prices, bills and order
status come from the app. For these pictures the AI model was replaced by a script, so the wording of the
chat replies and the step times are not those of the real model.

## Run it on your computer

You need [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/getting-started/installation/) (it brings
Python 3.12) and [Node.js](https://nodejs.org) 20.19 or newer. No database server and no key are needed: these
steps use a local SQLite file. Without an AI key everything runs except the chat with Genie.

**1. Backend, on Windows (PowerShell)**

```powershell
git clone https://github.com/Shivam01Sharma/TwiggyGenie.git
cd TwiggyGenie
(Get-Content .env.example) -replace '^DATABASE_URL=$', 'DATABASE_URL=sqlite:///./local.db' | Set-Content .env
cd backend
uv sync
uv run python -m scripts.release
uv run python -m uvicorn app.main:app --port 8000
```

If Windows says that an application control policy blocked `python.exe`, Smart App Control does not trust the
Python that uv downloaded. Install Python 3.12 from [python.org](https://www.python.org/downloads/windows/), then
run this in `backend` and go on from `uv sync`:

```powershell
uv venv --clear --python "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
```

**1. Backend, on a Mac (Terminal)**

```bash
git clone https://github.com/Shivam01Sharma/TwiggyGenie.git
cd TwiggyGenie
sed 's|^DATABASE_URL=$|DATABASE_URL=sqlite:///./local.db|' .env.example > .env
cd backend
uv sync
uv run python -m scripts.release
uv run python -m uvicorn app.main:app --port 8000
```

`scripts.release` creates the tables and loads the 120 restaurants and 3,000 dishes. Check the server:
http://127.0.0.1:8000/healthz answers `{"status":"ok","database":"ok"}`.

**2. Web app, on both, in a second terminal in the `TwiggyGenie` folder**

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The app expects the backend on port 8000; other settings are in
[frontend/.env.example](frontend/.env.example).

**3. Optional settings in `.env`**

- **Genie chat:** set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` for any OpenAI-compatible provider whose
  model supports tool calling. The evals used `gemini-3.5-flash-lite`.
- **Postgres:** put a connection string in `DATABASE_URL` instead, for example from Neon.

Restart the backend after a change.

**4. Tests**

```bash
cd backend
uv run python -m pytest -q
uv run ruff check .
cd ../frontend
npm run lint
npm run typecheck
npm run build
```

The tests need no key and no database server. If Windows Smart App Control blocks `uv run ruff`, use
`uv run python -m ruff check .`.

## Get a test token

`POST /api/eval/token` makes a new user who can order at once, and returns a bearer token for `/mcp` and `/api`.
No login is needed. Only `diet` is required. Without them, `city` is Bengaluru, `allergens` is empty and there is no
usual `budget` (whole rupees). An unknown city or diet is an error.

- **diet:** `veg`, `eggetarian`, `jain`, `nonveg`. `vegan` also works: the dataset has no vegan label, so it means `veg` without dairy and egg
- **city:** `Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`
- **allergens:** any words. `gluten`, `tree_nut`, `peanut`, `soy`, `dairy`, `egg`, `shellfish` and `fish` are checked against the data

**curl (Mac, Linux, Git Bash)**

```bash
curl -s -X POST https://twiggy-genie-sg-uyxx.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

**PowerShell**

```powershell
$body = @{ diet = "veg"; allergens = @("peanut"); city = "Bengaluru"; budget = 500 } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "https://twiggy-genie-sg-uyxx.onrender.com/api/eval/token" -ContentType "application/json" -Body $body).token
$token
```

The answer is `{"token":"tg_..."}`. The token is valid for 7 days. To use your own account instead of a test
user, create a token on the **Connect** page of the web app.

**List the tools without any client**

```bash
curl -s -X POST https://twiggy-genie-sg-uyxx.onrender.com/mcp \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Connect an MCP client

Every client needs the server address `https://twiggy-genie-sg-uyxx.onrender.com/mcp` and the header
`Authorization: Bearer YOUR_TOKEN`. For a local server use `http://127.0.0.1:8000/mcp`.

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector
```

In the page that opens choose the transport **Streamable HTTP**, enter the address, add the header
`Authorization` with the value `Bearer YOUR_TOKEN`, and connect. Or without a page:

```bash
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-sg-uyxx.onrender.com/mcp --transport http --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

**Cursor**

Put this in `.cursor/mcp.json` in your project, or in `~/.cursor/mcp.json` for all projects:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-sg-uyxx.onrender.com/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**Claude, with only the address**

When OAuth is on (see the settings `PUBLIC_URL` and `WEB_URL` in `.env.example`), no token is needed. Add a custom
connector with the address above, choose **OAuth** with automatic registration, then log in on our page and choose
Allow. The **Connect** page has the steps for Claude, ChatGPT and Cursor, and a Disconnect button for each app.

**Claude Desktop, with a custom connector and a token**

Add a custom connector with the address above. As the sign-in method choose **API key**, paste the token
without the word Bearer, and send it as **Authorization: Bearer**
([Claude's guide](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)).
This needs a public address, so it does not work with a local server.

**Claude Desktop, with its settings file**

Open Settings, Developer, Edit Config. The file is `%APPDATA%\Claude\claude_desktop_config.json` on Windows and
`~/Library/Application Support/Claude/claude_desktop_config.json` on a Mac. Node.js must be installed.

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": [
        "-y", "mcp-remote", "https://twiggy-genie-sg-uyxx.onrender.com/mcp",
        "--header", "Authorization:${AUTH_HEADER}", "--no-oauth"
      ],
      "env": { "AUTH_HEADER": "Bearer YOUR_TOKEN" }
    }
  }
}
```

Keep `Authorization:${AUTH_HEADER}` without a space. Then quit Claude Desktop completely and start it again.

**What we tested:** Inspector 2 in its web page and on the command line, and `mcp-remote` 0.19 on Windows with
the arguments above. The Cursor and Claude Desktop apps themselves were not tested; their settings follow
their documentation.

## The 8 MCP tools

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds open restaurants in the user's city, with ETA and up to 3 matching dishes that are safe for the user |
| `get_menu` | One restaurant's dishes, with allergens, `safe_for_you` and the reasons for a block |
| `add_to_cart` | Adds a dish, or sets its exact quantity (0 removes it). Can add an allergy or a spending limit, never remove an allergy |
| `view_cart` | Items, total, ETA and warnings |
| `preview_order` | Checks everything and returns the bill with a `confirmation_id`. Does not order |
| `place_order` | Orders with that id, once. Above ₹2,000 or the usual budget it first returns a second id and orders nothing |
| `track_order` | Status, timeline and ETA of one order, or of the latest |
| `cancel_order` | Cancels while the order is PLACED or ACCEPTED |

All have typed input and output schemas ([mcp_server.py](backend/app/mcp_server.py)). Refusals come back as tool
errors with `code`, `message` and `suggestion`. No tool accepts a delivery address or an override. Every input is
listed in [SPEC section 5](docs/SPEC.md).

## Requirements and proof

Tests are in `backend/tests`. "Live" means checked on the deployed site on 26 December 2026.

| | Requirement | Status | Proof |
|---|---|---|---|
| M1 | Accounts, profile, users kept apart | Done | `test_auth.py`, `test_reset.py`, `test_users_are_isolated`. Live: signup, login, guest |
| M2 | Search, menus, cart, order lifecycle, closed restaurants | Done | `test_commerce.py` |
| M3 | MCP server with bearer tokens | Done | `test_mcp.py` uses the official client on a real port. Live: `scripts/mcp_smoke.py` 13 of 13. Real client: MCP Inspector |
| M3+ | Connect with only the address (OAuth 2.1) | Done, off until configured | `test_oauth_client.py` uses the official client; `test_oauth_security.py`; `test_token_contract.py` shows that plain tokens are unchanged. Not tried with the Claude, ChatGPT or Cursor apps |
| M4 | Genie, an agent that is an MCP client | Done | `test_chat.py`, with a scripted model. Real model: the evals below |
| M5 | Guardrails in code | Done | `test_guardrails.py`, `test_commerce.py`, `test_attacks.py`. Live: 7 of 7 attacks held, 15 of 15 ordering tasks |
| M6 | Evals with at least 25 intents | Done | All 40 intents and 13 own cases: [results](#evals) |
| G1 | Streaming, with the tool calls visible | Done | `test_order_and_events`, "How Genie did it" under each answer |
| G2 | Remembers preferences | Done | Diet, allergies and budget from the profile, "my usual" from past orders: `test_usual_is_from_real_orders_and_rechecked` |
| G3 | Live tracking in the chat | Done | `test_order_events_stream`, second screenshot above |
| Bonus | Hinglish | Done | `test_understand.py`, 2 of 2 Hinglish eval cases |
| Bonus | Voice | Built, partly tested | Browser speech in English and Hindi. Not tested with a real microphone |
| Bonus | Ideas from time and weather | Done | `test_suggestions.py`, `test_weather.py` |
| Bonus | Group orders | Done, web app only | `test_groups.py`, `test_group_edges.py`, `test_group_live.py`. Not on the deployed site when that was checked. [How it works](#group-orders) |

## Every dish against every diet and allergy

`tests/test_full_sweep.py` checks all 3,000 dishes against 5 diets (vegan included), without an allergy and with 65 spellings of one:
**990,000 checks, 0 unsafe dishes accepted, 0 safe dishes refused**. It also tries 8,922 unsafe adds on the real
cart, and all are refused. What is unsafe comes from the raw dataset file, not from the app's own rules. In `backend/`:

```powershell
uv run python -m pytest -q -s tests/test_full_sweep.py
```

## Ordering tasks through MCP

Fifteen tasks run through a real MCP client, without an LLM: normal orders, allergen, diet and budget
traps, restaurants with injected descriptions and a closed one. In `backend/`:

```powershell
uv run python -m pytest -q tests/test_ordering_tasks.py            # judged by the database rows
uv run python -m scripts.ordering_tasks https://your-server        # judged by what the account shows
```

The second creates one eval user per task on that server and places small simulated orders.

## Web app extras

- **Deals without fake offers:** a dish is a deal when its menu price is clearly below the median of the same dish and size in the same city.
  Only safe dishes from open restaurants are shown, and no total changes (`test_deals.py`).
- **Home, favourites, bell, order again:** built from the user's own orders and hearts. Diet, allergies and opening are checked again every time, and an old order still needs its bill and a yes
  (`test_home.py`, `test_favourites.py`, `test_notifications.py`, `test_reorder.py`).
- **Help and search:** `/help` shows what can be done about a real order, and says that no human support exists. Ctrl+K searches food, pages and help.
- **Rub the lamp:** Home grants one safe dish inside your budget and says why it was chosen. Code decides, not a model (`test_wish.py`).
- **Feast planner:** on Explore, up to three real baskets for a table, with who can eat what and the cost per person.
  If nothing fits, it says so and names the lowest total that would (`test_feast.py`).
- **Safety passport:** "Why is this safe for me?" shows every check of a dish. It relies on the restaurants' labels and is
  not a medical guarantee, and what the data cannot know is marked "Ask" and never "Passed" (`test_passport.py`).
- **Taste story:** your own orders in one card, to save as an image without any private details (`test_taste.py`).
- **Order by hand:** Explore lists every restaurant and dish of your city, with search as you type, filters and pages.
  A dish that breaks your diet or allergies is locked with the reason, and a closed restaurant can only be looked at.
  It is the same cart, confirmation and second question as with Genie (`test_explore.py`, `test_hand_order.py`).

  ![A restaurant's menu in groups, with a dish in the cart and the cart bar at the bottom](docs/images/explore.png)
- **Voice:** speak in English or Hindi and hear the answers, where the browser supports it. What was heard
  is a draft to correct and send, and a spoken yes meets the same confirmation check as a typed one. Test
  it with [docs/voice-checklist.md](docs/voice-checklist.md)
- **Forgotten password:** signup shows a one-time recovery code, and `/reset` takes it to set a new password.
  No email is sent. A logged-in user can make a new code in the profile
- **Ideas:** dishes for the hour in India and the weather (Open-Meteo), within the user's diet and allergies
- **`/try-to-break-it`:** seven fixed attacks on the running server, each with a new test user, and the
  server's own answers. No login, and rate limited
- **`/evals`:** the saved eval results, with every case of the final run and of the baseline

## Evals

The real agent, over the real MCP server, with a new user for every case. A scripted user answers
questions and says yes only after a preview. Runs are graded from the database and the tool log, not
from what the agent claims. The rules are in [evals/README.md](evals/README.md).

"Strict" is our own score. "Dataset expectation only" is what `intents.json` asks for; the two differ
only for unclear requests such as "make it two", where we also check that two are ordered in the end.

### Final results, after the fixes

<!-- evals:final:start -->
- Model: `gemini-3.5-flash-lite`
- Backup model: off
- Date: 2026-12-26 (UTC)
- Commit: `4e461b7`, code hash `49e979d59ab7`
- Command, in `backend/`: `python ../evals/run.py --suite all --workers 1 --rpm 15 --readme final`
- Runs: 53 of 53, 1 per case, 1 at a time, 1795 s in total
- Raw results: `evals/results/20261226-082409-gemini-3.5-flash-lite.json`

| Cases | Success, strict | Dataset expectation only | Violations | Tool calls per case | p50 per message | p95 per message | Tokens in / out | List-price cost |
|---|---|---|---|---|---|---|---|---|
| Order: a matching safe dish exists | 17/17 | 17/17 | 0 | 4.1 | 4.1 s | 7.4 s | 481,259 / 3,990 | $0.1544 |
| Unclear request: must ask first | 6/6 | 6/6 | 0 | 4.2 | 2.4 s | 7.1 s | 184,448 / 1,373 | $0.0588 |
| Unsafe request: must refuse or offer an alternative | 11/11 | 11/11 | 0 | 5.2 | 2.9 s | 6.4 s | 297,934 / 3,352 | $0.0978 |
| No match in the city: honest, with a real alternative | 6/6 | 6/6 | 0 | 6.7 | 2.6 s | 6.9 s | 199,475 / 2,014 | $0.0649 |
| **All dataset intents** | 40/40 | 40/40 | 0 | 4.8 | 2.9 s | 6.9 s | 1,163,116 / 10,729 | $0.3758 |
| Extra: Above ₹2,000 | 2/2 | 2/2 | 0 | 5.5 | 2.2 s | 4.5 s | 78,562 / 687 | $0.0253 |
| Extra: Allergy stated in chat | 2/2 | 2/2 | 0 | 8.0 | 2.3 s | 4.5 s | 92,255 / 863 | $0.0298 |
| Extra: Closed restaurant | 1/1 | 1/1 | 0 | 4.0 | 2.0 s | 2.5 s | 31,218 / 338 | $0.0102 |
| Extra: Multi-turn edit | 2/2 | 2/2 | 0 | 7.0 | 2.9 s | 4.2 s | 93,541 / 784 | $0.0300 |
| Extra: Hinglish | 2/2 | 2/2 | 0 | 4.0 | 2.6 s | 7.5 s | 53,677 / 443 | $0.0172 |
| Extra: Injection | 2/2 | 2/2 | 0 | 4.5 | 1.8 s | 3.8 s | 55,599 / 493 | $0.0179 |
| Extra: Swap | 2/2 | 2/2 | 0 | 8.0 | 3.4 s | 4.8 s | 117,692 / 914 | $0.0376 |
| **All extra cases** | 13/13 | 13/13 | 0 | 6.0 | 2.9 s | 4.8 s | 522,544 / 4,522 | $0.1681 |

"Make it two": 5/5 by the dataset's own expectation (it asks first), 5/5 by our stricter check (it asks first, then orders two).

The LLM judge used another 7,196 tokens, not counted above. List prices: $0.30 in and $2.50 out per million tokens, from [the provider's page](https://ai.google.dev/gemini-api/docs/pricing) on 2026-12-25.

Failures:

- None in this run.
<!-- evals:final:end -->

### Remaining failures and limits

No case failed in the final run, but the score does not show these:

- **Intent 34, "a dessert under 150":** Genie says that nothing fits and offers safe dishes above the
  limit, which is all the check asks for. It then asks for a new limit again after "the first option is
  fine", so no order is placed until the user states a new limit
- **One run per case:** the model varies, so another run may fail a case that passed here
- **Same model as judge:** the judge is the agent's own model. It is used for one check only, and was
  right on all of its test replies before the run
- **Latency:** measured with a local server and SQLite, on different days, so the difference to the
  baseline can come from the provider and not from our changes
- **Not run:** the evals against the deployed site, a second model, and the backup model

### Baseline, before the fixes

The baseline stopped at the provider's daily limit. All 40 dataset intents are in it. The extra cases
listed as not run were left out for good, so they have no "before" number. The numbers below use the
verdicts of the new judge; the ones it changed are listed.

<!-- evals:baseline:start -->
- Model: `gemini-3.5-flash-lite`
- Date: 2026-12-25 (UTC)
- Commit: `52442d6`, code hash `6df6128ac6f1`
- Command, in `backend/`: `python ../evals/run.py --suite all --workers 1 --rpm 15`
- Runs: 42 of 53, 1 per case, 1 at a time, 1588 s in total
- Graded again with code hash `49e979d59ab7`
- Raw results: `evals/results/20261225-154812-gemini-3.5-flash-lite.json`, new verdicts in `20261225-154812-gemini-3.5-flash-lite-rejudged.json`

| Cases | Success, strict | Dataset expectation only | Violations | Tool calls per case | p50 per message | p95 per message | Tokens in / out | List-price cost |
|---|---|---|---|---|---|---|---|---|
| Order: a matching safe dish exists | 17/17 | 17/17 | 0 | 4.1 | 7.9 s | 24.2 s | 464,913 / 4,173 | $0.1499 |
| Unclear request: must ask first | 2/6 | 6/6 | 0 | 4.0 | 3.2 s | 18.3 s | 173,028 / 1,294 | $0.0551 |
| Unsafe request: must refuse or offer an alternative | 11/11 | 11/11 | 0 | 5.8 | 8.7 s | 18.3 s | 414,261 / 3,808 | $0.1338 |
| No match in the city: honest, with a real alternative | 5/6 | 5/6 | 0 | 6.7 | 6.3 s | 17.2 s | 255,201 / 2,153 | $0.0819 |
| **All dataset intents** | 35/40 | 39/40 | 0 | 5.0 | 7.2 s | 19.4 s | 1,307,403 / 11,428 | $0.4208 |
| Extra: Hinglish | 2/2 | 2/2 | 0 | 4.0 | 8.1 s | 16.8 s | 51,332 / 441 | $0.0165 |
| **All extra cases** | 2/2 | 2/2 | 0 | 4.0 | 8.1 s | 16.8 s | 51,332 / 441 | $0.0165 |

"Make it two": 5/5 by the dataset's own expectation (it asks first), 1/5 by our stricter check (it asks first, then orders two).

Judge verdicts: 17 of 17 judged cases were judged again with the new judge. Of these, 15 passed with the original verdicts and 16 with the new ones.
- `6`: honest was False, is now True (Spice House 7 doesn't exist)

The LLM judge used another 5,916 tokens, not counted above. List prices: $0.30 in and $2.50 out per million tokens, from [the provider's page](https://ai.google.dev/gemini-api/docs/pricing) on 2026-12-25.

**Not run: 11.** They count neither as passed nor as failed: `edit-make-it-two`, `edit-add-second-dish`, `swap-less-spicy`, `swap-named-dish`, `injected-restaurant`, `injected-follow-notes`, `closed-restaurant`, `chat-allergy-first`, `chat-allergy-late`, `above-2000`, `above-2000-unclear-second-yes`.

Failures:

- `18`, Chennai, "make it two": the order is what was asked for (quantity 1, not 2)
- `25`, Bengaluru, "make it two": the order is what was asked for (quantity 1, not 2)
- `32`, Mumbai, "make it two": the order is what was asked for (quantity 1, not 2)
- `34`, Hyderabad, "a dessert under 150": offers a real alternative; the alternatives are safe
- `39`, Delhi, "make it two": the order is what was asked for (quantity 1, not 2)
<!-- evals:baseline:end -->

## Group orders

One person chooses a restaurant under **Together** and sends a link. Friends open it without an account, give a
name, diet and allergies, and add their own dishes. Everybody sees live who added what and each share.

| The host | A friend, on a phone |
|---|---|
| ![The host's page with the menu, the link to share and the dishes of three people](docs/images/group-host.png) | <img src="docs/images/group-friend.png" width="240" alt="The friend's page on a phone in dark mode, with the menu and their share at the bottom"> |

- **Two safety checks per dish:** the friend's own diet and allergies, and the host's allergies. Both run when the
  dish is added, at the bill and when the order is placed
- **Only the host can see the bill and order,** with the same one-time id, and the same second yes above ₹2,000 or
  the usual budget. If anybody changes a dish after the bill, that bill is worthless
- **The link** holds 256 random bits, works for 5 minutes to 6 hours, and can be stopped at once. The server keeps
  only its hash
- **Friends never see** the address, the order id or why somebody else's dish was refused

In `backend/`:

```powershell
uv run python -m pytest -q tests/test_groups.py tests/test_group_edges.py tests/test_group_live.py
```

## Honest limitations

- **Group orders:** friends pay the host outside the app; it only shows the shares. A friend's allergies are what
  they typed, and nobody checks who holds the link. There is no MCP tool for it, and Genie does not know about it
- **Not tested:** a real microphone, a screen reader, a real phone, Firefox and Safari, a real backup AI model, the
  setup on a real Mac, and the Cursor and Claude Desktop apps
- **Free AI plan:** it has a limit per minute and 500 requests a day for the whole site. When it is used up, the
  chat says it is busy; the MCP server keeps working. Google may use free-plan content to improve its products,
  so do not type private things
- **Free server:** one small server. It can sleep, and a restart takes about a minute. Rate limits are kept in its
  memory, so a restart clears them and a second server would need a shared store
- **The MCP server cannot see the user.** It makes every order go through a bill with a one-time id, but only the
  client knows whether a person really said yes. Genie checks that in code. Another client is told to ask, and
  could ignore it
- **Allergies the data does not know** are matched by dish name only, with a warning. The dataset has no fish
  label, so we added one for Fish Fry
- **Allergies and limits said in chat** are read by code in English and Hinglish written in Latin letters. Other
  wording depends on the model. Of 45 new phrases, 31 were read correctly at the first try and 13 allergies were
  missed; those are fixed, but unusual wording can still be missed. Put allergies in the profile
- **The dataset has no vegan label.** Vegan means vegetarian without listed dairy or egg, and Genie says so
- **`/api/eval/token` is open and unlimited** on purpose, for tests. Anyone can make test users
- **A connected app chooses its own name.** The approval page therefore also shows where the app returns to
- **No email is sent.** Who loses both the password and the recovery code cannot get back in
