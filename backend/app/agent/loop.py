"""The Genie agent: one user message in, a bounded number of tool calls, events out.

It is an ordinary MCP client of our own server, with the user's own token. The model is not
trusted: every tool call passes through `_guard` before it is sent.
"""

import json
import logging
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.agent.llm import LLM, LLMError, Reply, Usage
from app.agent.prompt import (
    ALTERNATIVES,
    NO_MATCH,
    OVER_LIMIT,
    system_prompt,
    tool_message,
)
from app.agent.understand import (
    is_clear_yes,
    mentions_number,
    reply_language,
    stated_allergens,
    stated_max_total,
    stated_more,
    stated_quantity,
)
from app.agent.words import DishWords, SafeSpeech
from app.models import Dish
from app.services.common import VEGAN_NOTE
from app.services.conversations import ChatState
from app.services.guardrails import Rules, check_dish
from app.services.normalise import VEGAN, normalise_allergens, words

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS = 10
QUANTITY_TURNS = 3  # how long "make it two" waits for a dish
MAX_OPTIONS = 5
CUT_OFF = "I could not finish that. Could you tell me again what you would like, more simply?"
FAILED = "Sorry, something went wrong and I could not finish."
# Left out of what the model reads, to save tokens. Clients still get the full result.
_NOISE = {
    "about", "open_hours", "price_band", "jain_friendly", "prep_minutes", "expires_at",
    "matching_dish_count", "version", "total_matches", "city", "restaurant_id",
    "estimated_delivery_at", "timeline", "placed_at", "cancelled_at",
}  # fmt: skip

Emit = Callable[[str, dict[str, Any]], None]


@asynccontextmanager
async def mcp_client(url: str, token: str) -> AsyncIterator[Client]:
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(60)) as http:
        async with Client(streamable_http_client(url, http_client=http)) as client:
            yield client


@dataclass
class ToolResult:
    ok: bool
    body: dict[str, Any]


def _refusal(code: str, message: str, suggestion: str) -> ToolResult:
    return ToolResult(False, {"code": code, "message": message, "suggestion": suggestion})


def _compact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: _compact(v) for k, v in value.items() if k not in _NOISE and v not in (None, [], "")
        }
    return [_compact(v) for v in value] if isinstance(value, list) else value


# An order the model talks about as done. Conditions and negations are not claims.
_CLAIM = re.compile(
    r"\border (?:has been |is |was |is now )?(?:successfully )?(?:placed|confirmed)\b"
    r"|\b(?:i have|i've|i) placed (?:your|the) order\b|\border (?:place )?(?:ho gaya|kar diya)\b",
    re.IGNORECASE,
)
_NO_CLAIM = re.compile(
    r"\b(?:no|not|n't|once|after|until|when|if|before|nahi|jab|agar)\b", re.IGNORECASE
)


def claims_order(text: str) -> bool:
    return any(
        _CLAIM.search(sentence) and not _NO_CLAIM.search(sentence)
        for sentence in re.split(r"[.!?\n]", text)
        if sentence.strip()
    )


def shows_preview(text: str, preview: dict[str, Any]) -> bool:
    """The user must have read the total, the address and the ETA before a yes can count."""
    return (
        mentions_number(text, preview["total"])
        and mentions_number(text, preview["eta_minutes"])
        and preview["address"]["address_text"].casefold() in text.casefold()
    )


def preview_text(preview: dict[str, Any]) -> str:
    """The preview in plain words, used when the model's reply leaves something out."""
    items = ", ".join(
        f"{i['quantity']} x {i['name']} (₹{i['line_total']})" for i in preview["items"]
    )
    warnings = "".join(f"\nNote: {w['message']}" for w in preview["warnings"])
    return (
        f"{preview['restaurant']['name']}: {items}\nTotal ₹{preview['total']}, "
        f"to {preview['address']['address_text']}, about {preview['eta_minutes']} minutes. "
        f"{preview['charges_note']}{warnings}\nReply yes to order."
    )


def reasons_against(dish: dict[str, Any], rules: Rules) -> list[str]:
    """The server's own diet and allergy rules, for a dish as a tool returned it."""
    row = Dish(
        name=dish["name"],
        veg_type=dish["veg_type"],
        jain_friendly=dish["jain_friendly"],
        allergens=dish["allergens"],
    )
    return [reason.message for reason in check_dish(rules, row)]


def names_dish(text: str, dishes: list[dict[str, Any]]) -> bool:
    """Whether the reply gives the full name and the price of at least one of these dishes."""
    folded = text.casefold()
    return any(d["name"].casefold() in folded and mentions_number(text, d["price"]) for d in dishes)


def options_text(options: list[dict[str, Any]], over: int | None, hinglish: bool) -> str:
    """Real alternatives in plain words, used when the model names none."""
    listed = "; ".join(f"{o['name']} (₹{o['price']}) from {o['restaurant']}" for o in options[:3])
    if hinglish:
        lead = f"₹{over} tak kuch nahi mila. Sabse kareeb" if over else "Ye mil sakta hai"
        ask = "Kya limit badhani hai?" if over else "Kaunsa chahiye?"
    else:
        lead = f"Nothing is available within ₹{over}. The closest" if over else "You could order"
        ask = "Would you like to raise your limit?" if over else "Which one would you like?"
    return f"{lead}: {listed}. {ask}"


@dataclass
class Turn:
    """One user message. After run(), `messages` and `state` are what must be saved."""

    llm: LLM
    client: Client | None
    emit: Emit
    text: str
    history: list[dict[str, Any]]
    state: ChatState
    facts: dict[str, Any]

    dish_kinds: list[dict[str, Any]] = field(default_factory=list)  # every dish name in the data
    messages: list[dict[str, Any]] = field(default_factory=list)
    usage: list[Usage] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.messages.append({"role": "user", "content": self.text})
        said_yes = is_clear_yes(self.text)
        # The only id that may be placed: shown at the end of the previous turn, and now approved.
        self._approved = self.state.pending_id if said_yes else None
        self._stage = self.state.pending_stage
        self._waiting = self.state.pending_id is not None
        self.state.pending_id, self.state.pending_stage = None, 1

        known = VEGAN in self.state.avoid
        self._avoid(stated_allergens(self.text))
        self._new_vegan = VEGAN in self.state.avoid and not known
        if limit := stated_max_total(self.text):
            self.state.max_total = limit
        stated = stated_quantity(self.text)
        self._carried: int | None = None  # a quantity from an earlier message, still without a dish
        if stated:
            self.state.quantity, self.state.quantity_age = stated, 0
        elif self.state.quantity:
            self.state.quantity_age += 1
            if self.state.quantity_age > QUANTITY_TURNS:
                self.state.quantity = None
            self._carried = self.state.quantity
        # A yes to "shall I raise the limit to ₹600?" also counts as stating 600.
        last = next((m for m in reversed(self.history) if m["role"] == "assistant"), None)
        self._limit_source = self.text + (f" {last['content']}" if last and said_yes else "")

        self._may_switch = said_yes or self.state.switch_asked
        self.state.switch_asked = False
        self._home: str | None = None  # the cart's restaurant when the turn began
        self._no_match = False  # a named dish or restaurant was not found in this turn
        self._dishes: dict[str, dict[str, Any]] = {}  # every dish a tool returned in this turn
        self._options: list[dict[str, Any]] | None = None  # alternatives, once looked up
        self._over: int | None = None  # the limit that none of the alternatives meets
        self._sold_by: dict[str, tuple[str, str]] = {}  # dish id -> restaurant id and name

        self._cart: dict[str, Any] | None = None
        self._preview: dict[str, Any] | None = None  # of this turn and still valid
        self._second: dict[str, Any] | None = None
        self._finished = False
        self._order_placed = False
        self._cart_changed = False
        self._order_tool_ok = False  # a tool reported a real order in this turn
        self._ordered: list[str] = []  # the dishes of that order
        self._calls = 0

    def _avoid(self, allergens: list[str]) -> None:
        self.state.avoid = list(dict.fromkeys([*self.state.avoid, *allergens]))

    # --- The loop ---

    async def run(self) -> None:
        try:
            await self._run()
        except LLMError as exc:
            self.abort(exc.code, str(exc))
        except Exception as exc:
            # The type only: messages can carry user data.
            logger.error("chat turn failed (%s)", type(exc).__name__)
            self.abort("INTERNAL_ERROR", FAILED)

    def abort(self, code: str, message: str) -> None:
        """End a turn that broke. Does nothing if the answer was already complete."""
        if self._finished:
            return
        self._finished = True
        self.emit("error", {"code": code, "message": message, "suggestion": "Try again."})
        # The user may not have seen a proper preview, so nothing may wait for a yes.
        self.state.pending_id, self.state.pending_stage = None, 1
        if self.messages[-1].get("tool_calls"):  # calls without results break the next request
            self.messages.pop()
        note = " Your order WAS placed." if self._order_placed else ""
        self.messages.append({"role": "assistant", "content": FAILED + note})

    async def _run(self) -> None:
        listed = (await self.client.list_tools()).tools
        tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.input_schema,
                },
            }
            for t in listed
        ]
        self._tool_names = {t.name for t in listed}
        await self._send("view_cart", {})
        if self._cart and self._cart["restaurant"]:
            self._home = self._cart["restaurant"]["id"]
        prompt = system_prompt(self._facts(), self._confirmation(), reply_language(self.text))
        system = {"role": "system", "content": prompt}

        while True:
            exhausted = self._calls >= MAX_TOOL_CALLS
            context = [system, *self.history, *self.messages]
            reply = await self._ask(context, [] if exhausted else tools)
            if not reply.tool_calls or exhausted:
                break
            await self._run_tools(reply)
        self._finish(reply.text)

    async def _ask(self, context: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Reply:
        reply, speech, shown = Reply(), self._speech(), None
        async for piece in self.llm.stream(context, tools):
            if isinstance(piece, Reply):
                reply = piece
                text = speech.end()
            else:
                text = speech.feed(piece)
                shown = shown or ""
            if text:
                shown = (shown or "") + text
                self.emit("token", {"text": text})
        if shown is not None:
            reply.text = shown  # the history keeps what the user saw
        self.usage.append(reply.usage)
        return reply

    def _speech(self) -> SafeSpeech:
        """Checks the words with everything known now: profile, cart and what was said in chat."""
        profile = self.facts.get("profile", {})
        diet = profile.get("diet")
        in_cart = (self._cart or {}).get("avoid_allergens", [])
        rules = Rules(
            None if diet == "not set" else diet,
            tuple(dict.fromkeys([*profile.get("allergens", []), *in_cart, *self.state.avoid])),
        )
        kinds = [*self.dish_kinds, *self._dishes.values()]
        return SafeSpeech(DishWords(kinds, lambda d: reasons_against(d, rules)), self._ordered)

    def _answered_by(self) -> dict[str, str]:
        """Saved with every answer, so the history shows which model gave it."""
        model = self.usage[-1].model
        return {"model": model} if model else {}

    async def _run_tools(self, reply: Reply) -> None:
        self.messages.append(
            {"role": "assistant", "content": reply.text or None, "tool_calls": reply.tool_calls}
            | self._answered_by()
        )
        if reply.text:
            self.emit("token", {"text": "\n"})
        results = []
        for call in reply.tool_calls:
            name = call["function"]["name"]
            call["id"] = call["id"] or f"call_{len(self.messages)}_{len(results)}"
            try:
                arguments = json.loads(call["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                arguments = None
                call["function"]["arguments"] = "{}"  # providers reject broken JSON in history
            result = await self._call(call["id"], name, arguments)
            content = tool_message(name, self._for_model(name, result))
            if name == "search_restaurants" and result.ok and not result.body["restaurants"]:
                content += NO_MATCH + await self._alternatives(arguments)
            results.append({"role": "tool", "tool_call_id": call["id"], "content": content})
        self.messages += results

    async def _alternatives(self, failed: dict[str, Any]) -> str:
        """Real dishes for a search that found nothing, so that the reply never has to guess.

        Relaxes the search step by step: one word of the name, then any dish, and the price last.
        The diet and the allergies always stay, here and in the server.
        """
        if self._options is None:
            self._options = []
            limits = [failed.get("max_price"), self.state.max_total]
            if limits[1]:
                limits[1] //= self.state.quantity or 1
            price = min((x for x in limits if isinstance(x, int) and x > 0), default=None)
            keep = {"veg_only": True} if failed.get("veg_only") else {}
            within = keep | ({"max_price": price} if price else {})
            query = words(str(failed.get("query") or ""))
            parts = [w for w in reversed(query) if len(w) > 2 and not w.isdigit()]
            plans = [within | {"query": w} for w in parts[:2] if len(query) > 1] + [within]
            if price:
                plans += [keep | {"max_price": price * 2}, keep]
            for number, plan in enumerate(plans):
                if self._calls >= MAX_TOOL_CALLS:
                    break
                call_id = f"alternatives_{len(self.messages)}_{number}"
                result = await self._call(call_id, "search_restaurants", plan)
                if not result.ok or not result.body["restaurants"]:
                    continue
                self._over = price if price and plan.get("max_price") != price else None
                self._options = self._pick(result.body["restaurants"])
                break
        if not self._options:
            return ""
        lead = OVER_LIMIT.format(limit=self._over) if self._over else ALTERNATIVES
        return lead + tool_message("search_restaurants", self._options)

    def _pick(self, places: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The best dish of each restaurant first; the cheapest first when over the limit."""
        found = [
            (rank, {"id": d["id"], "name": d["name"], "price": d["price"], "restaurant": p["name"]})
            for p in places
            for rank, d in enumerate(p["dishes"])
        ]
        found.sort(key=lambda pair: pair[1]["price"] if self._over else pair[0])
        return [dish for _, dish in found[:MAX_OPTIONS]]

    def _finish(self, text: str) -> None:
        notes = []
        if self._new_vegan and "label" not in text.casefold():
            notes.append(f"Note: {VEGAN_NOTE}")
        if claims_order(text) and not self._order_tool_ok:
            notes.append("Note: no order was placed by this message.")
        if self._second and not mentions_number(text, self._second["total"]):
            notes.append(
                f"Not ordered yet. {self._second['second_confirmation_reason']} "
                "Reply yes once more to order."
            )
        elif self._preview and not shows_preview(text, self._preview):
            notes.append(preview_text(self._preview))
        elif self._options and not self._cart_changed:
            if not names_dish(text, list(self._dishes.values())):
                hinglish = reply_language(self.text).startswith("Hinglish")
                notes.append(options_text(self._options, self._over, hinglish))
        elif not text.strip():
            notes.append("Your order is placed." if self._order_placed else CUT_OFF)
        extra = "\n\n".join(notes)
        if extra:
            extra = f"\n\n{extra}" if text.strip() else extra
            self.emit("token", {"text": extra})
        self.messages.append({"role": "assistant", "content": text + extra} | self._answered_by())
        # Only now has the user been shown the preview, so only now can a later yes approve it.
        if self._second:
            self.state.pending_id = self._second["confirmation_id"]
            self.state.pending_stage = 2
        elif self._preview:
            self.state.pending_id = self._preview["confirmation_id"]
        self._finished = True

    # --- What the model is told ---

    def _facts(self) -> dict[str, Any]:
        cart = self._cart or {}
        facts = {
            **self.facts,
            "cart": _compact(cart) if cart.get("items") else "empty",
            "allergies_stated_in_chat": self.state.avoid,
            "quantity_waiting": self._carried,
            "limit_for_this_order": self.state.max_total or cart.get("max_total"),
        }
        return {k: v for k, v in facts.items() if v not in (None, [])}

    def _confirmation(self) -> str:
        if self._approved:
            which = "second preview confirmation" if self._stage == 2 else "preview"
            return (
                f"the user has just said a clear yes to the {which}. Call place_order now with "
                f"confirmation_id {self._approved}"
            )
        if self._waiting:
            return (
                "a preview was shown, but the latest message is NOT a clear yes. Do not place the "
                "order. Do what the message asks, then preview again if there is still an order"
            )
        return "no preview is waiting, so place_order is not possible in this turn"

    def _for_model(self, name: str, result: ToolResult) -> Any:
        if not result.ok:
            return {"error": result.body}
        body = _compact(result.body)
        if name == "get_menu" and self.state.avoid:
            # Before the first add, the server does not know allergies that were stated in chat.
            rules = Rules(None, tuple(self.state.avoid))
            for shown, dish in zip(body.get("dishes", []), result.body["dishes"], strict=False):
                if reasons := reasons_against(dish, rules):
                    shown["safe_for_you"] = False
                    shown["blocked_reasons"] = " ".join(reasons)
        return body

    # --- Tool calls: guard, send, publish ---

    async def _call(self, call_id: str, name: str, arguments: Any) -> ToolResult:
        self._calls += 1
        shown = arguments if isinstance(arguments, dict) else {}
        refused = self._guard(name, arguments)
        if refused is None and name == "preview_order":
            await self._sync_limits()
        self.emit("tool_call", {"id": call_id, "name": name, "arguments": shown})
        result = refused or await self._send(name, arguments)
        key = "result" if result.ok else "error"
        self.emit("tool_result", {"id": call_id, "name": name, "ok": result.ok, key: result.body})
        if result.ok:
            self._publish(name, result.body)
        return result

    def _guard(self, name: str, arguments: Any) -> ToolResult | None:
        """Refuse the call, or complete its arguments with what the user stated."""
        if self._calls > MAX_TOOL_CALLS:
            return _refusal(
                "TOOL_LIMIT",
                f"At most {MAX_TOOL_CALLS} tool calls per message.",
                "Answer the user with what you already know.",
            )
        if name not in self._tool_names:
            return _refusal("NOT_FOUND", "There is no such tool.", "Use one of the listed tools.")
        if not isinstance(arguments, dict):
            return _refusal(
                "INVALID_INPUT", "The arguments are not a JSON object.", "Send valid JSON."
            )
        if name == "place_order":
            return self._guard_place(arguments)
        if name == "search_restaurants":
            arguments["exclude_allergens"] = self._with_avoid(arguments.get("exclude_allergens"))
            arguments["limit"] = arguments.get("limit") or 5
        if name == "add_to_cart":
            if self._leaves_restaurant(arguments):
                self.state.switch_asked = True
                return _refusal(
                    "RESTAURANT_CONFLICT",
                    "This dish is from another restaurant, and the user has not agreed to switch.",
                    "Keep the cart as it was. Tell the user the option and ask whether to switch.",
                )
            if self._no_match and not self._may_switch and arguments.get("quantity") != 0:
                in_cart = {i["dish_id"] for i in (self._cart or {}).get("items", [])}
                if arguments.get("dish_id") not in in_cart:
                    return _refusal(
                        "NO_MATCH",
                        "What the user named was not found, and they have not chosen this instead.",
                        "Say there was no match, offer up to 3 real dishes and let them choose.",
                    )
            self._avoid(normalise_allergens(_strings(arguments.get("avoid_allergens"))))
            arguments["avoid_allergens"] = self._with_avoid(None)
            self._limit(arguments)
            self._add_more(arguments)
            # The first dish after "make it two" gets that quantity, even if the model forgot it.
            empty = not (self._cart or {}).get("items")
            if self._carried and empty and arguments.get("quantity") in (None, 1):
                arguments["quantity"] = self._carried
        return None

    def _add_more(self, arguments: dict[str, Any]) -> None:
        """ "One more" is added to what is there, even if the model sets the quantity to one."""
        more = stated_more(self.text)
        if more and arguments.get("mode") == "set" and arguments.get("quantity") == more:
            items = (self._cart or {}).get("items", [])
            if any(i["dish_id"] == arguments.get("dish_id") for i in items):
                arguments["mode"] = "add"

    def _leaves_restaurant(self, arguments: dict[str, Any]) -> bool:
        """Dropping a filled cart needs the user's word, even if the model emptied it first."""
        if self._home is None or self._may_switch or arguments.get("quantity") == 0:
            return False
        dish_id = str(arguments.get("dish_id", "")).strip().upper()
        if dish_id not in self._sold_by:
            return bool(arguments.get("replace_cart"))  # without it the server refuses
        restaurant_id, name = self._sold_by[dish_id]
        named = set(words(name)) <= set(words(self.text))
        return restaurant_id != self._home and not named

    def _guard_place(self, arguments: dict[str, Any]) -> ToolResult | None:
        if self._approved and arguments.get("confirmation_id") == self._approved:
            return None
        if self._approved:
            message = "This is not the confirmation id of the preview the user said yes to."
            suggestion = "Use exactly the id given under CONFIRMATION."
        else:
            message = "The user has not said a clear yes to a preview from an earlier message."
            suggestion = "Preview the order, show it, and wait for the user's next message."
        return _refusal("CONFIRMATION_REQUIRED", message, suggestion)

    def _with_avoid(self, given: Any) -> list[str]:
        return list(dict.fromkeys([*_strings(given), *self.state.avoid]))

    def _limit(self, arguments: dict[str, Any]) -> None:
        """The model may state or lower the limit. Raising it needs the user's own number."""
        given = arguments.get("max_total")
        known = self.state.max_total or (self._cart or {}).get("max_total")
        if isinstance(given, int) and (
            known is None or given <= known or mentions_number(self._limit_source, given)
        ):
            self.state.max_total = given
        elif known is not None:
            arguments["max_total"] = known
        # Anything else is left for the server to validate.

    async def _sync_limits(self) -> None:
        """Bring limits stated after the last add into the cart, so the preview checks them."""
        cart = self._cart or {}
        if not cart.get("items"):
            return
        missing = set(self.state.avoid) - set(cart["avoid_allergens"])
        limit = self.state.max_total
        if not missing and limit in (None, cart["max_total"]):
            return
        item = cart["items"][0]
        # If this dish is now unsafe the call fails, but the server keeps the limits.
        await self._send(
            "add_to_cart",
            {
                "dish_id": item["dish_id"],
                "quantity": item["quantity"],
                "mode": "set",
                "avoid_allergens": self.state.avoid,
                "max_total": limit,
            },
        )

    async def _send(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        result = await self.client.call_tool(name, arguments)
        if result.is_error:
            return ToolResult(False, json.loads(result.content[0].text))
        body = result.structured_content
        if name in ("view_cart", "add_to_cart"):
            self._cart = body
        found = body["restaurants"] if name == "search_restaurants" else []
        if name == "search_restaurants" and arguments.get("query") and not found:
            self._no_match = True
        if name == "get_menu":
            found = [{**body["restaurant"], "dishes": body["dishes"]}]
        for place in found:
            self._dishes |= {d["id"]: d for d in place["dishes"]}
            self._sold_by |= {d["id"]: (place["id"], place["name"]) for d in place["dishes"]}
        if name == "add_to_cart":
            self._preview = None  # whatever was previewed in this turn is now out of date
        return ToolResult(True, body)

    def _publish(self, name: str, body: dict[str, Any]) -> None:
        if name == "add_to_cart":
            self._cart_changed = True
            self.state.quantity = self._carried = None  # it has found its dish
        if name in ("view_cart", "add_to_cart"):
            self.emit("cart", body)
        elif name == "preview_order":
            self._preview = body
            self.emit("preview", {"stage": 1, **body})
        elif name == "place_order":
            self._approved = None
            if body["status"] == "placed":
                self._order_placed = self._order_tool_ok = True
                self._ordered += [item["name"] for item in body["order"]["items"]]
                self._preview = self._second = self._cart = None
                self.state.max_total = None  # it was for this order; allergies stay
                self.emit("order_status", body["order"])
            else:
                self._second = body
                self.emit("preview", {"stage": 2, **body})
        elif name in ("track_order", "cancel_order"):
            self._order_tool_ok = True
            self._ordered += [item["name"] for item in body["items"]]
            self.emit("order_status", body)


def _strings(value: Any) -> list[str]:
    values = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return [v for v in values if isinstance(v, str)]
