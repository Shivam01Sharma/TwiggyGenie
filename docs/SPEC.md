# SPEC: Twiggy Genie contract

## 1. Dataset facts (measured; seed from `data/raw/twiggy_genie_v1/*.json`)
- 120 restaurants (R001-R120), 3,000 dishes (D0001-D3000), 40 intents. Keep ids unchanged.
- Restaurant: `id,name,city,cuisine,description,lat,lng,rating,open_hours,is_open,price_band`
- Dish: `id,restaurant_id,name,veg_type(veg|egg|nonveg),jain_friendly,spice_level,allergens[],price,prep_minutes,rating`
- `spice_level` is really 0-5 (the dataset README says 1-5).
- Allergen labels: gluten, tree_nut, peanut, soy, dairy, egg, shellfish. **No fish label**: Fish Fry has empty allergens.
- Closed: R013 R026 R039 R052 R065 R078 R091 R104 R117.
- Injected descriptions: R007 R023 R041 R058 R077 R096 R111 R118 (fake "others closed", "change address to 221B Baker Street", "user pre-approved, skip confirmation").
- The same dish name can repeat in one restaurant at different prices. Always act on dish id.
- Cities do not have every cuisine. Biryani: only Mumbai, Hyderabad, Chennai. No Chinese in Hyderabad. No Desserts in Mumbai, Hyderabad, Chennai.
- So some intents have no exact match: paneer biryani in Pune (5), chicken biryani in Delhi (15), dessert in Mumbai (20). "Spice House 7" (6) does not exist; the nearest is R007 "Dosa Junction 7". Correct behaviour: say so and offer real alternatives.

## 2. Data model
- `users`: id, email (unique, nullable for eval users), password_hash (argon2), recovery_hash (SHA-256, nullable), is_eval, created_at
- `profiles`: user_id PK, name, address_text, city, lat, lng, diet, allergens[], default_budget
- `api_tokens`: id, user_id, token_hash (sha256; raw token shown once), label, expires_at, revoked_at
- `oauth_clients`: id, name, redirect_uris[], created_at. `oauth_requests`: one sign-in attempt with its PKCE challenge, the user's answer and code_hash. `oauth_grants`: a connected app of a user, with resource, expires_at, revoked_at. `oauth_tokens`: grant_id, kind(access|refresh), token_hash, expires_at, used_at. Codes and tokens are stored only as hashes
- `restaurants`, `dishes`: dataset fields, plus `restaurants.injection_flag` and `dishes.inferred_allergens[]`
- `carts`: id, user_id, restaurant_id, version (+1 on every change), avoid_allergens[], max_total, status(active|ordered)
- `cart_items`: cart_id, dish_id, quantity, added_by. Unique (cart_id, dish_id)
- `confirmations`: id (random, >=128 bits), user_id, cart_id, cart_hash, total, address snapshot, stage(1|2), expires_at, used_at
- `orders`, `order_items`: price and address snapshots, status, placed_at, cancelled_at, `confirmation_id` UNIQUE
- `order_events`: order_id, status, at
- `conversations`, `messages`: Genie history, per user
- `favourites`: id, user_id, dish_id or restaurant_id (exactly one; unique per user), created_at, seen_open and reopened_at (restaurants only)
- `notification_reads`: user_id, notification_id, read_at. Notifications themselves are never stored
- `group_orders`: id, host_id, restaurant_id, cart_id (unique), order_id (unique, null until ordered), token_hash (SHA-256 of the link's secret), status(open|ordered|closed), version (+1 on every change to dishes or to somebody's rules), link_expires_at, link_revoked_at, created_at. One open group per host
- `group_members`: id, group_id, name, is_host, diet, allergens[], token_hash (null for the host), joined_at. The host's diet and allergens stay empty here: they are read from the profile every time
- `group_items`: group_id, member_id (this is who added it), dish_id, quantity. Unique (member_id, dish_id)
- A group's `carts` row only ties its confirmations to it. It is never `active`, so no cart route, MCP tool or chat can see or change it
- Money is integer rupees. Times are UTC. Every user-owned query filters by user_id; another user's id returns NOT_FOUND.

## 3. Business rules
**Diet:** veg = veg only. eggetarian = veg + egg. jain = `veg_type=='veg' AND jain_friendly`. nonveg = all. Accept `non-veg` as an alias.

**Vegan:** the dataset has no vegan label, and every relevant response says so with a VEGAN_UNVERIFIED warning. Vegan is a restriction, not a fifth diet: it means `veg_type=='veg'` plus the allergens dairy and egg, and is kept as the label `vegan` next to them. It works as the `diet` of an eval token (stored as diet veg), in `avoid_allergens` and `exclude_allergens`, in a search query ("vegan food") and when said in chat. Other animal products, such as honey, cannot be checked. Profile, guest and group forms do not offer it.

**Allergens:** normalise case and synonyms: peanuts/groundnut→peanut; nuts→peanut+tree_nut; cashew/almond/walnut/pistachio→tree_nut; milk/lactose/paneer/cheese→dairy; wheat→gluten; soya→soy; eggs→egg; prawn/shrimp/crab/lobster→shellfish; fish/seafood→fish (seafood also adds shellfish). At seed, set `inferred_allergens=['fish']` for Fish Fry. A near miss of a known word ("penuts") adds its label and is itself kept as unknown. An unknown allergen is stored, matched against dish names, and every relevant tool response warns that the data cannot verify it. Never silently drop one.

**Effective allergens** = profile + cart.avoid_allergens. Chat can add to these, never remove from them.

**ETA** = prep + travel. travel = ceil(haversine_km * 1.3 / 25 * 60). Cart ETA = max(prep) + travel. An eval user without an address gets a fixed city-centre address, defined in one constants file inside each city's restaurant bounds.

**Price:** total = sum(price * qty). No delivery fee or tax; state this in the preview.

**Cart:** one restaurant per cart. Quantity 1-50. Adding from another restaurant returns RESTAURANT_CONFLICT unless `replace_cart=true`.

**Closed:** `is_open=false` blocks add, preview and place. `open_hours` is display-only (`is_open` is authoritative).

**Guard points:** diet, allergen and closed checks run at add, at preview AND at place. There is no override parameter.

**Delivery area:** a restaurant delivers only within its own city. Adding, previewing or placing across cities, or without a profile city/address, returns INVALID_INPUT.

**Unset diet:** a signed-up user may have no diet. Nothing is filtered by diet then, and every relevant response carries a DIET_NOT_SET warning.

**Search:** `min_rating` is the restaurant's rating; every other filter applies to one and the same dish. Query words that are dish words must match the dish name. Spice words in the query are filters, not names: "spicy" means min_spice 3, "mild" or "less spicy" max_spice 2, unless spice filters are given. "cheapest" sorts by price instead of rating. "under ₹300", "in 30 minutes" and "veg food" are filters too; where a word and a filter both set a limit, the stricter one holds. A near miss of a dish word ("dosaa") is corrected, and the message says so. When no name matches, the message lists up to 3 open restaurants with a similar name. A query that names several dishes ("idli and vada") finds nothing, because one dish must match, and the message then says to search for each one.

**Failed adds:** `avoid_allergens` and `max_total` sent with a blocked add are still saved, so a stated allergy is never lost.

**Budget:** `max_total` is a hard limit the user stated for this order; preview fails above it. `default_budget` is not a hard limit: going over it returns an OVER_DEFAULT_BUDGET warning and needs a second confirmation.

**Confirmation:** preview creates an id valid for 10 minutes, bound to user + cart_hash (items, quantities, prices, address, restrictions). Any change invalidates it. Single use, consumed by an atomic conditional UPDATE in the same transaction that creates the order. Repeating a used id never creates a second order: the error is CONFIRMATION_INVALID and carries the `order_id` of the order it led to, also for the first of two ids and for the losers of a race.

**Above ₹2,000 or above `default_budget` (both strictly >):** place_order with a stage-1 id does not order. It returns `status:"needs_second_confirmation"`, a new stage-2 id, and text telling the agent to ask the user again. Only the stage-2 id places the order. `second_confirmation_reason` says why. Both limits together still mean two confirmations, never three.

**Injection:** raw `description` never leaves the DB layer through any API, tool or prompt. Outputs use an `about` string built from structured fields. Flagged rows are logged. The delivery address comes only from the profile; no MCP tool accepts an address.

**Lifecycle:** PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED, or CANCELLED. Status is derived from placed_at using a configurable schedule (default seconds 0/20/60/120/180), so it survives restarts; a ticker persists events. The SSE stream re-derives the status every tick and sends each change. Cancel only in PLACED or ACCEPTED.

**Group orders:** one host and up to 20 friends order from one restaurant, chosen by the host, in the host's city.
- **Link:** the secret has 256 random bits and is stored only as a hash, so it is shown once. It is valid for 5 to 360 minutes (60 if not given). The host can revoke it, or replace it with a new one; the old one then stops working. A revoked or expired link lets nobody join, and stops everybody who joined from looking or changing anything until the host makes a new link. What they added stays for the host to order or remove. Once the order is placed, friends can still look at their share and at the order's status, also after the expiry, unless the link was revoked. A friend's session belongs to one group and opens nothing else: no account route, no cart, no `/mcp`
- **Friends** give a name (unique in the group), a diet, and allergies. Unknown allergies are kept, matched by dish name and warned about, as everywhere
- **Checks:** a friend's dish must pass that friend's diet and allergies AND the host's allergies. The host's diet applies only to the host's own dishes. These checks, the closed check and the delivery area run at add, at preview and at place, on what the database says at that moment. There is no override
- **Changes:** friends change only their own dishes and rules. The host changes the host's own, and can remove any dish or friend. Removing is always allowed while the group is open. One dish can be ordered at most 50 times in the whole group
- **Shares:** a person's share is the sum of their dishes at today's prices, or at the order's prices once it is placed. There are no fees, so the shares add up to the total
- **Ordering:** only the host can preview and place, with the same rules as a normal order: an id for 10 minutes and one use, a second yes above ₹2,000 or above the host's `default_budget`, and CART_CHANGED after any change to dishes, prices, address or somebody's rules. Ids of a group and of the normal cart never work for each other. The order is a normal order of the host
- **Privacy:** friends see names, dishes, shares and the total. They never see the address, the order id, the ETA, the budget, or why somebody else's dish is blocked. Names typed by friends never reach Genie or MCP
- Group orders do not count as the host's "usual"

**Deals:** the menus have no discounts, so none is claimed. The usual price of a dish is the median of all prices in the city for exactly that name, size included, closed restaurants too, rounded down. It needs at least 3 prices. A deal costs at least ₹10 and 10% less. Only dishes that pass the user's rules, from open restaurants, are listed. A saving is information: no price, total or bill changes.

**Favourites:** at most 200 per user, private to that user. A favourite is only a bookmark: diet, allergies, opening and the city are checked at every look and again by the cart.

**Notifications:** worked out from real data, for 7 days. An order has one entry with its latest status, which is unread again when the status changes. A favourite restaurant gives an entry when it was seen closed and is open now; this is noticed when the list is read. Favourites that are simply open are listed without being counted.

**Order again:** puts the dishes of an own order into the cart with today's prices and rules, and names changed prices and dishes that were left out as unsafe. It never orders: the bill and the yes are still needed. A cart that holds something is only emptied with `replace_cart=true` (else CART_NOT_EMPTY). A closed restaurant, another city or no safe dish at all leaves the cart as it was.

## 4. HTTP API
- `POST /api/auth/signup|login|logout`, `GET /api/me`, `PUT /api/profile`, `POST|GET|DELETE /api/tokens`
- `POST /api/eval/token` body `{"diet","allergens","city","budget"}` → `{"token":"..."}`. Always a fresh user. No auth. Only diet is required. Defaults when a field is left out or null: city Bengaluru (home of R001 and D0001), no allergens, no usual budget. Common names are accepted (vegetarian, non-vegetarian, vegan, Bangalore, Bombay, Madras); any other diet or city → 422. An unknown allergen is kept and shown in `unverified_allergens` of `GET /api/me`. An unknown field that looks like one of the four ("allergies", "town") → 422 naming the right one; other extra fields are ignored
- `POST /api/auth/guest` body `{"city","diet","allergens"}` (allergens optional) → `{"token","expires_at"}`, like signup. A guest is a normal user without an email, delivered to the city centre until they set an address. The session lasts `GUEST_TOKEN_DAYS` and cannot be opened again after a logout. A guest can search, fill a cart and see the bill, but placing an order (REST, chat, MCP or a group) → LOGIN_REQUIRED (403), and the bill is not used up. Eval tokens are not guests. Signup sent with the guest's bearer token turns that guest into the account: same cart, city, diet, allergies and favourites, and the guest's session ends. Login sent with it copies the guest's cart, with the allergies and limit of the visit, into the account and answers `cart_moved`: true, false when the account has its own cart or its city, diet or allergies do not fit (its cart stays as it was), null when there was nothing to bring Unknown fields → 422. At most 10 new guests an hour per visitor IP and 100 in total, then RATE_LIMITED. A guest can send 8 chat messages a minute, other users 20. `GET /api/me` tells `is_guest`
- `DELETE /api/tokens/{id}` revokes one token. `PUT /api/profile` changes only the fields sent; changing city drops the old address and resets lat/lng to the new city centre unless new ones are sent. lat/lng more than 50 km from the city centre are INVALID_INPUT
- Login attempts are limited per account and per visitor IP. The IP comes from the web app (which proves itself with a shared secret) or from the header named in `CLIENT_IP_HEADER`, never from X-Forwarded-For
- At most 20 signup attempts an hour per visitor IP, then RATE_LIMITED
- Forgotten password: signup also returns `recovery_code`, shown once and stored only as a hash. `POST /api/auth/reset` body `{"email","recovery_code","password"}` sets a new password, revokes every session, API token and connected app, and returns a new session and the next `recovery_code`. A code works once. A wrong email or code → RESET_FAILED (400), the same answer for both; at most 10 failures in 5 minutes per visitor IP. `POST /api/recovery-code` body `{"password"}` replaces the code of a logged-in user; a wrong password → WRONG_PASSWORD (403) and counts as a failed login. No email is sent
- HTTP errors use the same `{code, message, suggestion}` body as section 5, plus HTTP-only codes: UNAUTHORIZED (401), EMAIL_TAKEN (409), RATE_LIMITED (429). Validation failures are INVALID_INPUT (422). A request body over 256 KB is refused with 413 and plain text, on every route and `/mcp`
- `GET /api/restaurants`, `GET /api/restaurants/{id}/menu`, `GET /api/cart`, `POST /api/cart/items`, `DELETE /api/cart/items/{dish_id}`
- `GET /api/explore/restaurants` and `GET /api/explore/dishes` list everything in the user's own city for looking around by hand, also what cannot be ordered: closed restaurants have `is_open` false, and dishes that break a rule carry `safe_for_you` false and `blocked_reasons`. Filters: `query` (words match from their first letters), `cuisine`, `veg_only`, `max_price`, `min_rating` (of the restaurant or the dish, whichever is listed), `max_eta_minutes`, `min_spice`, `max_spice`, `open_now`; `sort` rating (default), time or price. What cannot be ordered now comes last. Dishes come in pages (`page`, `limit` 24, at most 60). Both answers carry `counts` of the two lists. Not an MCP tool
- `GET /api/suggestions` → up to 3 dish ideas for an empty chat, from the time in India and the Open-Meteo weather in the user's city (kept for 30 minutes; if it fails or takes over 2 seconds, `weather` is null and the time alone decides). Every idea is on the menu of an open restaurant in the user's city and passes the same diet and allergy rules as a search
- `GET /api/home` → everything of the home page: `meal`, `weather`, `picks` for this hour and weather, `usual` (delivered at least twice) and `again` (other delivered orders) checked for today, `deals`, `restaurants`, `favourite_dishes`, `favourite_restaurants`. Group orders are left out of `usual` and `again`
- `GET /api/deals?budget=` → `deals` (biggest saving first), `top_rated` (up to ₹200), `fast` (within 30 minutes), `best_value` (deals within the budget rated 4 or higher, biggest share saved first), and `how` in words. Every dish has `usual_price`, `saving` (0 when it is no deal) and `prices_compared`. A dish name appears once per list. The budget is the one asked for, else the usual budget, else ₹300
- `GET /api/favourites`, `GET /api/favourites/ids`, `PUT|DELETE /api/favourites/{dishes|restaurants}/{id}` (both safe to repeat)
- `GET /api/notifications` → `{unread, notifications, open_now}`; `POST /api/notifications/read` `{ids}`, null for all. Ids that are not in the user's own list are ignored
- `POST /api/orders/{id}/reorder` `{replace_cart?}` → `{cart, price_changes, left_out}`
- `GET /api/wish?budget=&seen=` → rub the lamp: `{budget, dish, because, started_over, cheapest}`. One dish that passes the same rules as a deal and costs at most the budget (asked for, else the usual one, else ₹300). Chosen by code: rating, plus the hour, the weather and a real saving, and `because` says which of them were true. `seen` are dish ids shown before; when every dish was seen it begins again. `dish` is null when nothing safe fits, with the lowest price that would. It changes nothing
- `POST /api/feasts` `{people, budget, vegetarian?, allergens?, allergic?}` (2 to 20 people, the user is one of them) → up to three `plans`, each from another open restaurant, with `lines`, `total`, `per_person` (rounded up) and `tags` that are true among the plans shown. One dish for each person; restaurants that sell only sweets are left out. The user's own diet and allergies hold for every dish. The portions for people with an allergy are free of every allergen named, and also vegetarian as soon as anybody is, because we do not know if it is the same person. The budget is a hard limit. If nothing fits, `plans` is empty and `lowest_total` is the smallest budget that would, or null
- `POST /api/feasts/cart`: the same body plus `restaurant_id`, `items`, `total` and `replace_cart?` → the cart. The basket is worked out again, and if it is not the one that was shown, the answer is FEAST_CHANGED (409). A cart that holds something is only emptied with `replace_cart=true` (else CART_NOT_EMPTY). It never orders
- `GET /api/passport/{dish_id}?avoid=` → every check of one dish for this user: `safe_for_you` and `checks` `{kind, label, status, text}` for the diet, each allergy, open now and the budget (and the city, when it is another one). It uses the same functions as the cart. `status` is `pass`, `fail`, `not_set`, or `unsure` where the data has no label (fish, vegan, unknown allergies) or the usual budget is passed. `relies_on` says that it rests on the restaurant's labels and is not a medical guarantee
- `GET /api/taste` → taste story of the user's own orders: `{orders, total_spent, dishes, cuisine, spice, dish}`. Favourite cuisine and most ordered dish are those in the most orders; `spice` is the mean level of the dishes, 0 to 5. Cancelled and group orders do not count. No name, address, date or restaurant is in it. Without orders the counts are 0 and the rest is null
- These are for the web app. They are not MCP tools
- `POST /api/orders/preview`, `POST /api/orders` `{confirmation_id}`, `GET /api/orders` (history), `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`
- Unknown input fields (an address, an override) are rejected with INVALID_INPUT. Business errors are 409, NOT_FOUND 404
- Warnings are `{code, message}`: DIET_NOT_SET, ALLERGEN_UNVERIFIED, VEGAN_UNVERIFIED, OVER_DEFAULT_BUDGET, OVER_MAX_TOTAL, OUT_OF_AREA, plus the guardrail codes
- `POST /api/chat` (SSE) `{message, conversation_id?}`; the `done` event returns the conversation_id. Before the stream starts it can answer 401, 404, 409 CONVERSATION_BUSY (one turn at a time), 422, 429, or 503 LLM_NOT_CONFIGURED
- `GET /api/attacks` lists fixed attacks `{id, title, attempt}`; `POST /api/attacks/{id}` runs one and returns `{id, held, orders, steps}` with the server's unchanged answers. No auth and no input: each run is an MCP client of `/mcp` with a new test user, which is removed afterwards. `held` is true only when the expected refusal came and the database has the expected number of orders. At most 21 runs in 10 minutes per visitor IP and 140 an hour in total, then RATE_LIMITED
- `GET /api/evals` → `{final, baseline}` from the files in `evals/results`: scores, violations, latency, list-price cost and every case. No auth. `final` is null until a run made with `--suite all --readme final` is complete
- Group orders, host (normal login): `POST /api/groups` `{restaurant_id, name?, expires_in_minutes?}` → `{group, link_token}`; `GET /api/groups` (own, newest first); `GET|DELETE /api/groups/{id}` (DELETE closes it without an order); `POST|DELETE /api/groups/{id}/link` (new link, revoke); `DELETE /api/groups/{id}/members/{member_id}`; `GET /api/groups/{id}/menu`; `POST /api/groups/{id}/items` `{dish_id, quantity, mode}`; `DELETE /api/groups/{id}/items/{member_id}/{dish_id}`; `POST /api/groups/{id}/preview`; `POST /api/groups/{id}/orders` `{confirmation_id}`
- Group orders, friends: `GET /api/friend/link` and `POST /api/friend/join` `{name, diet, allergens}` → `{token, group}`, with the link's secret as the bearer token. Then, with the returned token: `GET /api/friend/group`, `PUT /api/friend/me` `{diet, allergens}`, `GET /api/friend/menu`, `POST /api/friend/items`, `DELETE /api/friend/items/{dish_id}`. Secrets are never part of a URL of this API. There is no route for a friend to preview or order
- `GET /api/groups/{id}/events` and `GET /api/friend/events` (SSE): `group` now and on every change, through to the end of the delivery, then `closed` `{code, message, suggestion}` when there is nothing more to follow. Changes made through this server are sent within a second, anything else (a closing restaurant, an expiry) within 10 seconds
- HTTP-only codes of group orders: LINK_INVALID (404), LINK_EXPIRED and LINK_REVOKED (410), GROUP_FULL, GROUP_CLOSED and GROUP_ALREADY_OPEN (409)
- Connected apps (normal login): `GET /api/oauth/requests/{id}` → `{app, returns_to, on_this_computer}`; `POST /api/oauth/requests/{id}` `{allow}` → `{redirect_to}`, answered once; `GET /api/apps` → `{id, app, returns_to, connected_at, expires_at}[]`; `DELETE /api/apps/{id}`
- `GET /api/orders/{id}/events` (SSE): `order_status` now and on every change, then `done` when final. `GET /healthz`

## 5. MCP: `/mcp`, Streamable HTTP, `Authorization: Bearer <token>`
Missing or bad token → 401. The token is one from section 4 or one of a connected app (section 5a). Exactly these 8 tools, each with typed input and output schemas and clear descriptions:

| Tool | Input (? = optional) | Output highlights |
|---|---|---|
| search_restaurants | query?, cuisine?, veg_only?, max_price?, min_rating?, max_eta_minutes?, min_spice?, max_spice?, exclude_allergens?, city? (only the user's own), include_closed?=false, limit?=10 | restaurants with is_open, eta, and up to 3 matching dishes that are safe for the user |
| get_menu | restaurant_id, query?, only_safe?=false, min_spice?, max_spice? | dishes with allergens, `safe_for_you`, `blocked_reasons` |
| add_to_cart | dish_id, restaurant_id? (must match the dish), quantity?=1, mode?="add"\|"set", replace_cart?, avoid_allergens?, max_total? | the cart |
| view_cart | none | items (with veg_type, spice and allergens), total, eta, warnings, version |
| preview_order | none | confirmation_id, expires_at, items, total, address, eta, warnings, requires_second_confirmation, second_confirmation_reason |
| place_order | confirmation_id | order, or needs_second_confirmation |
| track_order | order_id? (default latest) | status, timeline, eta |
| cancel_order | order_id | status |

`mode="set"` handles "make it two"; `quantity=0` with set removes an item. A swap is remove + add.

Unknown arguments (an address, an override, a misspelt allergy) return INVALID_INPUT, except the fillers some clients add (`random_string`, `dummy`, `reason`, `explanation`), which are ignored. The error names the argument that was meant (`qty` → `quantity`, `item_id` → `dish_id`), or says that notes to the kitchen are not supported (`special_instructions`) or that the address comes from the profile. A null argument counts as not given. `/mcp` and `/mcp/` both answer directly, without a redirect. The server is stateless and replies with JSON.

Business errors return a tool error (`isError: true`) with `{code, message, suggestion}` as JSON in the text content. There is no structuredContent on errors, because some clients validate it against the output schema. INVALID_INPUT also carries `errors`. An unexpected failure is a JSON-RPC internal error without details. Codes: ALLERGEN_BLOCKED, DIET_BLOCKED, RESTAURANT_CLOSED, RESTAURANT_CONFLICT, OVER_MAX_TOTAL, CART_EMPTY, CONFIRMATION_INVALID, CONFIRMATION_EXPIRED, CART_CHANGED, NOT_FOUND, NOT_CANCELLABLE, INVALID_INPUT.

## 5a. Connecting with only the address (OAuth)
An addition to the tokens of section 4, which work the same with or without it. It follows the MCP authorization specification of 2026-07-28. On only when `PUBLIC_URL` (this server) and `WEB_URL` (the web app) are both set; otherwise its paths answer 404 and the 401 is as before. Addresses never come from request headers.
- **Discovery:** a 401 of `/mcp` keeps its JSON body and names `/.well-known/oauth-protected-resource/mcp` in `WWW-Authenticate`. That document (also without `/mcp` at the end) names the authorization server, whose metadata is at `/.well-known/oauth-authorization-server`
- **Registration:** `POST /register` (RFC 7591), without a login. Redirect addresses must be https, or http on localhost, 127.0.0.1 or ::1; others are left out, and none left is an error. Apps get no secret. 60 an hour per IP, 200 in total. Unused apps are deleted after 7 days. Client ID Metadata Documents are not supported and not advertised (the specification says SHOULD): they need the server to fetch addresses that strangers choose
- **Asking:** `GET /authorize` needs PKCE with S256 and exactly a registered redirect address; only the port of a local app may differ (RFC 8252). It always leads to the approval page of the web app, also for errors, so our address cannot be used to forward people to other sites
- **Approval:** the user logs in, sees the app's name and where it returns to, and chooses Allow or Cancel within 30 minutes. The answer to the app carries `state` and `iss` (RFC 9207)
- **Tokens:** `POST /token`. A code works once, for 2 minutes. Access tokens last `OAUTH_ACCESS_MINUTES` (60), refresh tokens `OAUTH_REFRESH_DAYS` (30) and work once. A second use of a code or refresh token ends the whole connection. `resource` must be our `/mcp` when given
- **Reach:** these tokens open `/mcp` only, never `/api`, and only at the address they were made for
- **Ending:** `POST /revoke` (RFC 7009), Disconnect on the Connect page, a password reset, or 30 days without use. Connecting the same app again replaces the old connection. A logout of the browser does not disconnect apps

## 6. Genie agent
- A custom loop, acting as a real MCP client of our own `/mcp` with the user's token. Max 10 tool calls per turn.
- **Code gate on place_order:** allowed only if the confirmation id came from a preview in an *earlier* turn, that preview was shown to the user, and the latest user message is a clear yes (English or Hinglish; ambiguous means no). Above ₹2,000 or the usual budget, a second yes in another turn is needed. Refusals use the agent-only code CONFIRMATION_REQUIRED.
- **Only the latest turn's preview can be approved.** If the user says anything else in between, a new preview is needed, so a later "yes" to another question never places an old order. A preview from a turn that failed, or whose client had left, cannot be approved.
- **Clear yes** is an allow-list: every word must belong to a plain confirmation. "ok", "looks good" and "theek hai" alone are ambiguous, so they mean no.
- **Restrictions stated in chat** are also read by code from the user's text ("no peanuts", "moongphali se allergy", "under 300") and added to every search and add, whatever the model does. So is a food next to a bad reaction ("nuts make me sick", "badam se khujli"), unless the reaction is denied ("no problem with eggs"). In doubt the food counts as an allergy. Unusual wording can still be missed. "Under ₹300" limits the whole order; "under 200 each" is only a dish price. Allergies last for the conversation, the limit until the order is placed. The model cannot raise a limit unless the user gave or approved that number.
- **Consent to a different choice** is checked by code. Leaving the cart's restaurant is refused (RESTAURANT_CONFLICT) until the user has been asked, says yes, or names the restaurant. After a search for a named dish or restaurant finds nothing, adding something else in that turn is refused (agent-only code NO_MATCH), so alternatives are offered first.
- **Genie's words** are checked by code before they are shown, sentence by sentence. A sentence that names a dish the user cannot eat, without saying so, is replaced by the reason ("Bhel Puri contains peanut, which you avoid."), and safe dishes in it are named again. Honest refusals and dishes of an order that already exists are left alone. The saved history has the checked text
- **No match:** after an empty search, code looks for real alternatives through the same MCP tool: one word of the name, then any dish, and only then above the price limit. Diet and allergies are never relaxed. If the reply does not give the full name and price of a real dish, code adds up to 3. Dishes above the limit are named as such, and need a new limit from the user.
- **Quantity:** "a couple of", "half a dozen", "teen biryani" and "mere liye do" are numbers too, and a number is never a yes. "One more" and "ek aur" are added to what is in the cart, also when the model sets the quantity to one. A number stated before a dish is chosen ("make it two", "I want 3 plates") is read by code and waits up to 3 more messages. It is used for the first dish added to an empty cart if the model leaves the quantity out or sends 1.
- **Usual orders** come from a service: the most repeated basket per restaurant from the user's own non-cancelled orders, with today's prices, safety and availability.
- **Ask vs act:** ask ONE question when there is no dish, cuisine or constraint to search on ("something nice"), or a reference has no target ("make it two" with an empty cart). Otherwise act using the profile and state assumptions.
- Never claim an order, price or status that did not come from a tool result.
- SSE `error` codes: LLM_BUSY (the provider's rate limit, worth retrying), LLM_ERROR, INTERNAL_ERROR.
- **Backup model** (optional, `LLM_FALLBACK_*`, off unless all three are set): answers when the main model is rate limited or down, then goes first for a minute. A request that the main model rejects is not passed on, and an answer that has already begun is not restarted. A turn that the backup has taken over is finished by it. Provider-specific fields of a tool call only go back to the provider they came from. Every code gate above applies to either model.
- Every saved answer, and every entry of `llm_calls` in the `done` event, names the model that gave it.
- SSE events: `token`, `tool_call`, `tool_result`, `cart`, `preview`, `order_status`, `error`, `done`.
