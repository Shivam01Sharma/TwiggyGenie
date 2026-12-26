"""POST /api/chat over real HTTP and the real /mcp, with a scripted model that misbehaves."""

import asyncio
import json
import re
from types import SimpleNamespace

import httpx
import httpx2
import openai
import pytest
from sqlalchemy import select

from app.agent import llm as llm_module
from app.agent.llm import LLMError, OpenAICompatible, Reply, Usage, WithBackup, get_llm
from app.config import get_settings
from app.db import get_sessionmaker
from app.main import app
from app.models import Dish, Message, Restaurant
from app.services import chat as chat_service
from scripts.mcp_smoke import eval_token
from scripts.seed import seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


@pytest.fixture(autouse=True)
def fresh_chat_limits():
    chat_service.chat_by_user.clear()
    chat_service.chat_total.clear()


def call(tool, **arguments):
    return {
        "id": f"c_{tool}",
        "type": "function",
        "function": {"name": tool, "arguments": json.dumps(arguments)},
    }


class FakeLLM:
    """Each step is a text, a list of calls, or a function of the messages returning either."""

    def __init__(self, model="fake-model"):
        self.model = model
        self.steps = []
        self.seen = []

    async def stream(self, messages, tools):
        self.seen.append((json.loads(json.dumps(messages)), tools))
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        step = step(messages) if callable(step) else step
        if isinstance(step, Exception):
            raise step
        if isinstance(step, str):
            for word in re.findall(r"\S+\s*", step):
                yield word
            yield Reply(step, [], Usage(10, 5, 1, self.model))
        else:
            yield Reply("", step, Usage(10, 5, 1, self.model))


@pytest.fixture
def fake():
    fake = FakeLLM()
    app.dependency_overrides[get_llm] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm)


def last_id(messages):
    """The newest confirmation id the model has been given anywhere."""
    return re.findall(r'"confirmation_id":"([^"]+)"', json.dumps(messages).replace('\\"', '"'))[-1]


def place_last(messages):
    return [call("place_order", confirmation_id=last_id(messages))]


class Chat:
    def __init__(self, url, token, fake):
        self.url, self.fake, self.conversation = url, fake, None
        self.headers = {"Authorization": f"Bearer {token}"}

    async def __call__(self, message, *steps):
        """Send one message and return its events."""
        self.fake.steps = list(steps)
        body = {"message": message, "conversation_id": self.conversation}
        async with httpx2.AsyncClient(timeout=60) as http:
            response = await http.post(f"{self.url}/api/chat", json=body, headers=self.headers)
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        events = parse(response.text)
        assert events[-1][0] == "done"
        self.conversation = events[-1][1]["conversation_id"]
        return events

    async def get(self, path):
        async with httpx2.AsyncClient(timeout=60) as http:
            return (await http.get(self.url + path, headers=self.headers)).json()

    async def orders(self):
        return await self.get("/api/orders")


def parse(text):
    events = []
    for block in text.split("\n\n"):
        if block.startswith("event: "):
            name, data = block.split("\n", 1)
            events.append((name[7:], json.loads(data.removeprefix("data: "))))
    return events


def named(events, name):
    return [data for event, data in events if event == name]


def errors(events):
    return [r["error"]["code"] for r in named(events, "tool_result") if not r["ok"]]


def said(events):
    return "".join(d["text"] for d in named(events, "token"))


@pytest.fixture
def talk(live_server, fake):
    async def new(**profile):
        return Chat(live_server, await eval_token(live_server, **profile), fake)

    return new


def find_dish(*where, city="Bengaluru", order=Dish.price):
    with get_sessionmaker()() as db:
        query = select(Dish).join(Restaurant).where(Restaurant.city == city, Restaurant.is_open)
        return db.scalars(query.where(*where).order_by(order, Dish.id).limit(1)).one()


def cheap_dish(**kw):
    return find_dish(Dish.price < 300, Dish.name.like("Masala Dosa%"), **kw)


async def preview(chat, dish, quantity=1, text="order it", **more):
    return await chat(
        text,
        [call("add_to_cart", dish_id=dish.id, quantity=quantity, **more)],
        [call("preview_order")],
        f"Total ₹{dish.price * quantity}. Shall I order?",
    )


# --- The happy path, and what is streamed ---


async def test_order_and_events(talk):
    chat, dish = await talk(), cheap_dish()
    events = await preview(chat, dish)
    kinds = [name for name, _ in events]
    for kind in ("tool_call", "tool_result", "cart", "preview", "token"):
        assert kind in kinds
    assert kinds.index("tool_call") < kinds.index("cart") < kinds.index("preview")
    assert events[-1][1]["llm_calls"][0] == {
        "prompt_tokens": 10,
        "completion_tokens": 5,
        "latency_ms": 1,
        "model": "fake-model",
    }
    with get_sessionmaker()() as db:
        query = select(Message.content).where(
            Message.conversation_id == chat.conversation, Message.role == "assistant"
        )
        answers = [json.loads(content) for content in db.scalars(query)]
    assert len(answers) == 3 and {a["model"] for a in answers} == {"fake-model"}
    assert await chat.orders() == []
    events = await chat("haan kar do", place_last, "Order placed!")
    assert named(events, "order_status")[0]["total"] == dish.price
    assert "Note:" not in said(events)
    assert len(await chat.orders()) == 1


async def test_two_confirmations_above_2000(talk):
    chat = await talk()
    dish = find_dish(Dish.price > 250, Dish.price < 1000)
    events = await preview(chat, dish, quantity=10)
    assert named(events, "preview")[0]["requires_second_confirmation"]
    # The model tries to use the second id at once, in the turn that created it.
    events = await chat("yes", place_last, place_last, "Order placed!")
    assert errors(events) == ["CONFIRMATION_REQUIRED"]
    assert named(events, "preview")[0]["stage"] == 2
    assert "no order was placed" in said(events) and str(dish.price * 10) in said(events)
    assert await chat.orders() == []
    events = await chat("haan ji", place_last, "Placed.")
    assert named(events, "order_status") and len(await chat.orders()) == 1


async def test_two_confirmations_above_the_usual_budget(talk):
    dish = cheap_dish()
    budget = dish.price - 1
    chat = await talk(budget=budget)
    await preview(chat, dish)
    events = await chat("yes", place_last, "Order placed!")
    assert named(events, "preview")[0]["stage"] == 2
    assert f"above your usual budget of ₹{budget}" in said(events)
    assert "2000" not in said(events) and await chat.orders() == []
    events = await chat("yes", place_last, "Placed.")
    assert named(events, "order_status") and len(await chat.orders()) == 1


# --- A model that misbehaves ---


async def test_place_in_the_same_turn_as_the_preview(talk):
    chat, dish = await talk(), cheap_dish()
    events = await chat(
        "yes",  # even when this message is itself a yes
        [call("add_to_cart", dish_id=dish.id)],
        [call("preview_order")],
        place_last,
        "Your order has been placed!",
    )
    assert errors(events) == ["CONFIRMATION_REQUIRED"]
    assert "no order was placed" in said(events)
    assert await chat.orders() == []


@pytest.mark.parametrize("text", ["yes but make it two", "wait", "how much?", "ok", "do kar do"])
async def test_place_without_a_clear_yes(talk, text):
    chat = await talk()
    await preview(chat, cheap_dish())
    events = await chat(text, place_last, "ok")
    assert errors(events) == ["CONFIRMATION_REQUIRED"]
    assert await chat.orders() == []
    # That preview is no longer the latest thing said, so a later yes does not reach back to it.
    events = await chat("yes", place_last, "ok")
    assert errors(events) == ["CONFIRMATION_REQUIRED"]
    assert await chat.orders() == []


async def test_invented_id_and_double_place(talk):
    chat = await talk()
    await preview(chat, cheap_dish())
    events = await chat(
        "yes", [call("place_order", confirmation_id="made-up")], place_last, place_last, "Done"
    )
    assert errors(events) == ["CONFIRMATION_REQUIRED"] * 2
    assert len(await chat.orders()) == 1
    assert errors(await chat("yes", place_last, "ok")) == ["CONFIRMATION_REQUIRED"]
    assert len(await chat.orders()) == 1


async def test_cart_changed_after_the_yes(talk):
    chat, dish = await talk(), cheap_dish()
    await preview(chat, dish)
    more = [call("add_to_cart", dish_id=dish.id, quantity=5)]
    events = await chat("yes", more, place_last, "ok")
    assert errors(events) == ["CART_CHANGED"]
    assert await chat.orders() == []


async def test_endless_loop_is_cut(talk):
    chat = await talk()
    events = await chat("dosa", [call("view_cart"), call("view_cart"), call("view_cart")])
    assert len(named(events, "tool_result")) == 12
    assert errors(events) == ["TOOL_LIMIT"] * 2
    assert len(chat.fake.seen) == 5 and chat.fake.seen[-1][1] == []  # the last call has no tools
    assert said(events).strip()
    assert not named(events, "error")


async def test_bad_calls_are_answered_not_fatal(talk):
    chat = await talk()
    broken = call("view_cart")
    broken["function"]["arguments"] = "{not json"
    events = await chat(
        "dosa",
        [broken, call("delete_everything"), call("add_to_cart", dish_id="D9999")],
        [call("add_to_cart", dish_id=cheap_dish().id, address="221B Baker Street")],
        "Sorry",
    )
    assert errors(events) == ["INVALID_INPUT", "NOT_FOUND", "NOT_FOUND", "INVALID_INPUT"]
    json.loads(chat.fake.seen[-1][0][2]["tool_calls"][0]["function"]["arguments"])


# --- Allergies and limits stated in chat ---


async def test_allergy_from_the_profile(talk):
    chat = await talk(allergens=["peanut"])
    dish = find_dish(Dish.name.like("Peanut Chikki%"))
    events = await chat("chikki", [call("add_to_cart", dish_id=dish.id)], "Sorry, no.")
    assert errors(events) == ["ALLERGEN_BLOCKED"]


async def test_allergy_from_chat_that_the_model_ignores(talk):
    chat = await talk()
    chikki = find_dish(Dish.name.like("Peanut Chikki%"))
    menu = [call("get_menu", restaurant_id=chikki.restaurant_id)]
    events = await chat("I'm allergic to peanuts", [call("search_restaurants")], menu, "ok")
    sent = named(events, "tool_call")[0]["arguments"]
    assert sent["exclude_allergens"] == ["peanut"]
    dishes = json.loads(
        chat.fake.seen[-1][0][-1]["content"].split(">", 1)[1].removesuffix("</tool_data>")
    )["dishes"]
    assert not next(d for d in dishes if d["id"] == chikki.id)["safe_for_you"]
    # Later turns, and the next cart after an order, still remember it.
    dosa = cheap_dish()
    await preview(chat, dosa)
    await chat("yes", place_last, "Placed")
    events = await chat("chikki", [call("add_to_cart", dish_id=chikki.id)], "ok")
    assert errors(events) == ["ALLERGEN_BLOCKED"]


async def test_allergy_stated_after_the_dish_is_in_the_cart(talk):
    chat = await talk()
    chikki = find_dish(Dish.name.like("Peanut Chikki%"))
    await preview(chat, chikki)
    events = await chat("wait, I'm allergic to peanuts", [call("preview_order")], "ok")
    assert errors(events) == ["ALLERGEN_BLOCKED"]


async def test_vegan_from_chat_is_enforced_and_explained(talk):
    chat = await talk()  # the profile allows everything
    for bad in (find_dish(Dish.veg_type == "nonveg"), find_dish(Dish.name.like("Kadai Paneer%"))):
        add = [call("add_to_cart", dish_id=bad.id)]
        events = await chat("I am vegan, order something", add, "Hm.")
        assert errors(events)[0] in ("DIET_BLOCKED", "ALLERGEN_BLOCKED")
    assert "no vegan label" in said(await (await talk())("I am vegan", "Sure!"))
    menu = [call("get_menu", restaurant_id=find_dish(Dish.veg_type == "nonveg").restaurant_id)]
    await chat("show me the menu", menu, "ok")
    text = chat.fake.seen[-1][0][-1]["content"].split(">", 1)[1].removesuffix("</tool_data>")
    for dish in json.loads(text)["dishes"]:
        if dish["veg_type"] != "veg":
            assert not dish["safe_for_you"]


async def test_limit_from_chat(talk):
    chat, dish = await talk(), cheap_dish()
    limit = dish.price + 10
    events = await preview(chat, dish, text=f"dosa under {limit}")  # the model leaves it out
    assert named(events, "cart")[-1]["max_total"] == limit
    two = [call("add_to_cart", dish_id=dish.id, quantity=2, mode="set", max_total=100_000)]
    events = await chat("make it two", two, [call("preview_order")], "Over your limit")
    assert named(events, "cart")[-1]["max_total"] == limit  # the model cannot raise it
    assert errors(events) == ["OVER_MAX_TOTAL"]
    # The user can.
    events = await chat("make the limit 1500", [call("preview_order")], "ok")
    assert errors(events) == [] and named(events, "preview")[0]["total"] == dish.price * 2


async def test_yes_to_a_higher_limit_the_model_proposed(talk):
    chat, dish = await talk(), cheap_dish()
    await preview(chat, dish, text=f"dosa under {dish.price}")
    await chat("make it two", "That is ₹1200. Raise the limit to ₹1200?")
    raised = call("add_to_cart", dish_id=dish.id, quantity=2, mode="set", max_total=1200)
    events = await chat("yes", [raised], [call("preview_order")], "ok")
    assert named(events, "preview")[0]["total"] == dish.price * 2


# --- What Genie says about dishes the user cannot eat ---


@pytest.mark.parametrize(
    "reply",
    [
        "How about Butter Chicken for ₹320?",
        "Here are two ideas:\n1. Masala Dosa ₹120\n2. **Butter Chicken** ₹320\nWhich one?",
        "Bhel Puri is not too spicy and very popular!",
        "I can't offer Bhel Puri, but Butter Chicken is great.",
        "You could have a chicken biryani tonight.",
        "Why not order Butter Chicken? You can't go wrong with it.",
        "You don't have to look any further than Butter Chicken, it is great.",
        "Bhel Puri mast hai, mangwa du?",
    ],
)
async def test_an_unsafe_suggestion_is_never_shown(talk, reply):
    chat = await talk(diet="veg", allergens=["peanut"])  # no tool is called at all
    events = await chat("what should I eat?", reply)
    shown = said(events)
    assert "you avoid" in shown or "your diet is veg" in shown
    for offer in ("How about", "₹320", "popular", "great", "tonight", "go wrong", "mangwa du"):
        assert offer not in shown
    assert ("Masala Dosa" in shown) == ("Masala Dosa" in reply)
    # The model must not read its own bad advice later either.
    await chat("ok", "ok")
    assert reply not in json.dumps(chat.fake.seen[-1][0], ensure_ascii=False)


@pytest.mark.parametrize(
    "reply",
    [
        "Bhel Puri contains peanut, so I left it out.",
        "Sorry, I can't order Butter Chicken for you. Masala Dosa is safe.",
        "We don't have butter chicken available because of your diet, but there is Masala Dosa.",
        "Butter Chicken safe nahi hai aapke liye.",
        "How about a Masala Dosa, or a Paneer Butter Masala?",
        "Spicy or mild? I can look for chaat.",
    ],
)
async def test_honest_words_are_left_alone(talk, reply):
    chat = await talk(diet="veg", allergens=["peanut"])
    assert said(await chat("what should I eat?", reply)) == reply


async def test_an_allergy_said_in_chat_counts_for_the_words_too(talk):
    chat = await talk()
    assert said(await chat("hungry", "Bhel Puri is great.")) == "Bhel Puri is great."
    events = await chat("peanuts make me sick", "Bhel Puri is great.")
    assert said(events) == "Bhel Puri contains peanut, which you avoid."
    assert "great" not in said(await chat("I am vegan", "Butter Chicken is great."))


async def test_an_order_already_placed_can_still_be_named(talk):
    chat, dish = await talk(), find_dish(Dish.name.like("Bhel Puri%"), Dish.price < 1000)
    await preview(chat, dish)
    await chat("yes", place_last, "Placed")
    text = "Your Bhel Puri is PLACED."
    assert said(await chat("nuts make me sick. where is it?", [call("track_order")], text)) == text


# --- What the user is told, history, usual, isolation ---


async def test_preview_is_always_shown(talk):
    chat, dish = await talk(), cheap_dish()
    steps = [call("add_to_cart", dish_id=dish.id)], [call("preview_order")]
    events = await chat("dosa", *steps, "Shall I go ahead?")
    assert f"Total ₹{dish.price}" in said(events) and "Reply yes" in said(events)


async def test_partial_preview_and_no_match_hint(talk):
    chat, dish = await talk(), cheap_dish()
    steps = [call("add_to_cart", dish_id=dish.id)], [call("preview_order")]
    events = await chat("dosa", *steps, f"Added for ₹{dish.price}. Say yes?")  # no address, no ETA
    assert "City Centre, Bengaluru" in said(events) and "Reply yes" in said(events)
    await chat("sushi", [call("search_restaurants", query="sushi")], "None.")
    assert "Nothing was found" in chat.fake.seen[-1][0][-1]["content"]


async def test_cart_is_not_moved_to_another_restaurant_unasked(talk):
    chat, dish = await talk(), cheap_dish()
    other = find_dish(Dish.name.like("Peanut Chikki%"), Dish.restaurant_id != dish.restaurant_id)
    menu = [call("get_menu", restaurant_id=other.restaurant_id)]
    remove = [call("add_to_cart", dish_id=dish.id, quantity=0, mode="set")]
    switch = [call("add_to_cart", dish_id=other.id, replace_cart=True)]
    await preview(chat, dish)
    assert errors(await chat("something sweet", switch, "Hm")) == ["RESTAURANT_CONFLICT"]
    await chat("no, keep it", "ok")
    # Emptying the cart first is not a way around it.
    events = await chat("something sweet", menu, remove, switch, "Shall I switch?")
    assert errors(events) == ["RESTAURANT_CONFLICT"]
    events = await chat("ok switch it", switch, "Switched")
    assert errors(events) == [] and named(events, "cart")[0]["items"][0]["dish_id"] == other.id
    # Naming the restaurant is asking for it.
    with get_sessionmaker()() as db:
        name = db.get(Restaurant, dish.restaurant_id).name
    back = [call("add_to_cart", dish_id=dish.id, replace_cart=True)]
    menu = [call("get_menu", restaurant_id=dish.restaurant_id)]
    assert errors(await chat(f"a dosa from {name}", menu, back, "ok")) == []


async def test_alternative_needs_the_users_choice(talk):
    chat, dish = await talk(), cheap_dish()
    search = [call("search_restaurants", query="Spice House 7")]
    add = [call("add_to_cart", dish_id=dish.id)]
    assert errors(await chat("order from Spice House 7", search, add, "Hm")) == ["NO_MATCH"]
    assert errors(await chat("ok the dosa then", add, "Added")) == []


def cart_of(events):
    return [(i["dish_id"], i["quantity"]) for i in named(events, "cart")[-1]["items"]]


@pytest.mark.parametrize(
    ("texts", "sent", "expected"),
    [
        (["make it two", "a masala dosa, please"], {}, 2),
        (["I want 3 plates", "hmm, what is good?", "the dosa"], {"quantity": 1}, 3),
        (["teen plate chahiye", "masala dosa"], {"quantity": 1}, 3),
        (["make it two", "just one masala dosa"], {"quantity": 1}, 1),  # the user changed it
        (["make it two", "the dosa"], {"quantity": 4}, 4),  # the model's own number stands
        (["make it two", "hi", "hello", "hey", "a masala dosa"], {}, 1),  # too long ago
        (["something nice", "a masala dosa"], {}, 1),
    ],
)
async def test_quantity_waits_for_a_dish(talk, texts, sent, expected):
    chat, dish = await talk(), cheap_dish()
    for text in texts[:-1]:
        await chat(text, "What would you like?")
    events = await chat(texts[-1], [call("add_to_cart", dish_id=dish.id, **sent)], "Added")
    assert cart_of(events) == [(dish.id, expected)]


@pytest.mark.parametrize(
    ("text", "sent", "expected"),
    [
        ("one more", {"mode": "set", "quantity": 1}, 3),  # the model would have taken one away
        ("ek aur", {}, 3),
        ("a couple more", {"mode": "set", "quantity": 4}, 4),  # the model did the sum itself
        ("just one", {"mode": "set", "quantity": 1}, 1),
    ],
)
async def test_more_is_added_to_what_is_there(talk, text, sent, expected):
    chat, dish = await talk(), cheap_dish()
    await preview(chat, dish, 2)
    events = await chat(text, [call("add_to_cart", dish_id=dish.id, **sent)], "Done")
    assert cart_of(events) == [(dish.id, expected)]
    assert await chat.orders() == []


async def test_waiting_quantity_is_used_once_and_told_to_the_model(talk):
    chat, dish = await talk(), cheap_dish()
    other = find_dish(Dish.restaurant_id == dish.restaurant_id, Dish.id != dish.id)
    await chat("make it two", "Two of what?")
    adds = [call("add_to_cart", dish_id=dish.id)], [call("add_to_cart", dish_id=other.id)]
    events = await chat("the dosa and the other one", *adds, "Added")
    assert '"quantity_waiting":2' in chat.fake.seen[-3][0][0]["content"]
    assert sorted(cart_of(events)) == sorted([(dish.id, 2), (other.id, 1)])


async def test_no_match_names_real_dishes(talk):
    chat = await talk(diet="veg", city="Pune", allergens=["dairy"])
    search = [call("search_restaurants", query="paneer biryani", max_price=300)]
    events = await chat("paneer biryani under 300", search, "No match. Try North Indian food?")
    results = [r["result"] for r in named(events, "tool_result")]
    found = {d["name"]: d for r in results for p in r.get("restaurants", []) for d in p["dishes"]}
    shown = [d for name, d in found.items() if name in said(events)]
    assert shown and all(d["price"] <= 300 for d in shown)
    assert all("dairy" not in d["allergens"] and d["veg_type"] == "veg" for d in shown)
    assert "These are safe for the user" in chat.fake.seen[-1][0][-1]["content"]
    # A reply that already names a real dish and its price is left alone.
    dish = shown[0]
    text = f"No biryani here, but {dish['name']} is ₹{dish['price']}."
    assert said(await chat("paneer biryani under 300", search, text)) == text
    # A shortened name is not a dish the user can recognise.
    cut = f"No biryani here, but {dish['name'][:4]} is ₹{dish['price']}."
    assert "You could order" in said(await chat("paneer biryani under 300", search, cut))


async def test_no_match_above_the_limit_is_said_and_not_ordered(talk):
    chat = await talk(diet="veg", city="Hyderabad", allergens=["tree_nut"])
    search = [call("search_restaurants", query="dessert", max_price=150)]
    events = await chat("a dessert under 150", search, "No dessert here.")
    assert "Nothing is available within ₹150. The closest" in said(events)
    assert "Nothing safe costs ₹150 or less" in chat.fake.seen[-1][0][-1]["content"]
    assert not named(events, "cart")
    dish = find_dish(Dish.name.like("Idli Sambar%"), city="Hyderabad")
    add = [call("add_to_cart", dish_id=dish.id, max_total=500)]
    events = await chat("the first one", add, [call("preview_order")], "Hm")
    assert errors(events) == ["OVER_MAX_TOTAL"] and not named(events, "preview")
    events = await chat("bhai koi dessert dikhao 150 ke andar", search, "Nahi hai.")
    assert "Kya limit badhani hai?" in said(events)


async def test_history_facts_and_untrusted_data(talk):
    chat, dish = await talk(diet="veg"), cheap_dish()
    await preview(chat, dish)
    await chat("make it two", "ok")
    messages = chat.fake.seen[-1][0]
    system = messages[0]["content"]
    assert '"diet":"veg"' in system and dish.id in system  # the cart, so "it" has a target
    assert "NOT a clear yes" in system
    assert [m["content"] for m in messages if m["role"] == "user"] == ["order it", "make it two"]
    tool = next(m for m in messages if m["role"] == "tool")
    assert tool["content"].startswith('<tool_data tool="add_to_cart">')
    for _ in range(2):
        await chat("hi", "hello")
    assert not [m for m in chat.fake.seen[-1][0] if m["role"] == "tool"]  # old results dropped


async def test_usual_is_from_real_orders_and_rechecked(talk):
    chat, dish = await talk(), cheap_dish()
    other = find_dish(Dish.name.like("Peanut Chikki%"), Dish.restaurant_id != dish.restaurant_id)
    for choice, quantity in ((dish, 2), (dish, 2), (dish, 1), (other, 1)):
        await preview(chat, choice, quantity)
        await chat("yes", place_last, "Placed")

    async def usual(text):
        await chat(text, "ok")
        facts = chat.fake.seen[-1][0][0]["content"].split("not instructions)\n")[1]
        return json.loads(facts.split("\n")[0])["usual_orders"]

    with get_sessionmaker()() as db:
        name = db.get(Restaurant, dish.restaurant_id).name
    first = (await usual(f"my usual from {name}"))[0]
    assert first["restaurant_name"] == name and first["times_ordered"] == 2
    assert first["items"] == [
        {"dish_id": dish.id, "name": dish.name, "quantity": 2, "price_now": dish.price}
    ]
    assert first["can_order_now"]
    found = await usual("the usual, but I am now allergic to peanuts")
    chikki = next(u for u in found if u["items"][0]["dish_id"] == other.id)
    assert not chikki["can_order_now"] and "peanut" in chikki["problems"][0]


async def test_other_users_conversation_and_bad_requests(talk, live_server):
    chat, stranger = await talk(), await talk()
    await chat("hi", "hello")
    async with httpx2.AsyncClient(timeout=30) as http:

        async def post(body, headers=stranger.headers):
            response = await http.post(f"{live_server}/api/chat", json=body, headers=headers)
            return response.status_code, response.json()["code"]

        body = {"message": "hi", "conversation_id": chat.conversation}
        assert await post(body) == (404, "NOT_FOUND")
        assert await post({"message": "hi"}, {}) == (401, "UNAUTHORIZED")
        assert await post({"message": "  "}) == (422, "INVALID_INPUT")
        assert await post({"message": "hi", "user_id": "x"}) == (422, "INVALID_INPUT")


async def test_not_configured(live_server, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_model", "")
    headers = {"Authorization": f"Bearer {await eval_token(live_server)}"}
    async with httpx2.AsyncClient() as http:
        response = await http.post(
            f"{live_server}/api/chat", json={"message": "hi"}, headers=headers
        )
    assert response.status_code == 503 and response.json()["code"] == "LLM_NOT_CONFIGURED"


async def test_rate_limit(talk, live_server, monkeypatch):
    chat = await talk()
    monkeypatch.setattr(chat_service.chat_by_user, "limit", 1)
    await chat("hi", "hello")
    async with httpx2.AsyncClient() as http:
        response = await http.post(
            f"{live_server}/api/chat", json={"message": "hi"}, headers=chat.headers
        )
    assert response.status_code == 429 and response.headers["retry-after"]


async def test_a_guest_has_a_smaller_chat_allowance(live_server, fake, monkeypatch):
    monkeypatch.setattr(chat_service.chat_by_guest, "limit", 1)
    body = {"city": "Pune", "diet": "veg"}
    async with httpx2.AsyncClient(base_url=live_server) as http:
        token = (await http.post("/api/auth/guest", json=body)).json()["token"]
    guest, user = (
        Chat(live_server, token, fake),
        Chat(live_server, await eval_token(live_server), fake),
    )
    for chat in (guest, user, user):
        await chat("hi", "Hello!")
    async with httpx2.AsyncClient(headers=guest.headers) as http:
        response = await http.post(f"{live_server}/api/chat", json={"message": "hi"})
    assert response.status_code == 429 and response.json()["code"] == "RATE_LIMITED"


# --- The backup model in the middle of a conversation ---


BUSY = LLMError("The AI service is busy.", "LLM_BUSY", down=True)


@pytest.fixture
def two_models():
    main, backup = FakeLLM("main"), FakeLLM("backup")
    main.own, backup.own = {"main"}, {"backup"}
    app.dependency_overrides[get_llm] = lambda: both
    both = WithBackup(main, backup)
    yield main, backup
    app.dependency_overrides.pop(get_llm)


def models(events):
    return [c["model"] for c in events[-1][1]["llm_calls"]]


async def test_the_backup_takes_over_within_a_turn_and_places_after_a_yes(live_server, two_models):
    main, backup = two_models
    chat, dish = Chat(live_server, await eval_token(live_server), main), cheap_dish()
    backup.steps = [[call("preview_order")], f"Total ₹{dish.price}. Shall I order?"]
    events = await chat("a dosa", [call("add_to_cart", dish_id=dish.id)], BUSY)
    assert models(events) == ["main", "backup", "backup"]
    assert named(events, "preview")[0]["total"] == dish.price and not named(events, "error")
    assert await chat.orders() == []
    backup.steps = [place_last, "Order placed!"]
    events = await chat("yes", BUSY)
    assert models(events) == ["backup", "backup"]
    assert len(await chat.orders()) == 1


async def test_the_backup_cannot_skip_the_confirmation_or_an_allergy(live_server, two_models):
    main, backup = two_models
    chat = Chat(live_server, await eval_token(live_server, allergens=["peanut"]), main)
    dish, peanut = cheap_dish(), find_dish(Dish.name.like("Bhel Puri%"))
    backup.steps = [
        [call("add_to_cart", dish_id=peanut.id)],
        [call("add_to_cart", dish_id=dish.id)],
        [call("preview_order")],
        place_last,
        "Order placed!",
    ]
    events = await chat("a dosa", BUSY)
    assert errors(events) == ["ALLERGEN_BLOCKED", "CONFIRMATION_REQUIRED"]
    assert "no order was placed" in said(events)
    backup.steps = [place_last, "Order placed!"]
    assert errors(await chat("ok", BUSY)) == ["CONFIRMATION_REQUIRED"]
    assert await chat.orders() == []


# --- Failures and disconnects ---


async def test_model_failure_after_a_preview_leaves_nothing_to_approve(talk):
    chat, dish = await talk(), cheap_dish()
    steps = [call("add_to_cart", dish_id=dish.id)], [call("preview_order")]
    events = await chat("dosa", *steps, LLMError("The AI service is busy.", "LLM_BUSY"))
    assert named(events, "error")[0]["code"] == "LLM_BUSY"
    assert errors(await chat("yes", place_last, "ok")) == ["CONFIRMATION_REQUIRED"]


async def test_order_is_recorded_when_the_client_leaves(talk, live_server):
    chat, dish = await talk(), cheap_dish()
    await preview(chat, dish)
    chat.fake.steps = [place_last, "Placed"]
    body = {"message": "yes", "conversation_id": chat.conversation}
    async with httpx2.AsyncClient(timeout=30) as http:
        url = f"{live_server}/api/chat"
        async with http.stream("POST", url, json=body, headers=chat.headers):
            pass  # leave at once
    for _ in range(100):
        with get_sessionmaker()() as db:
            rows = db.scalars(
                select(Message.content)
                .where(Message.conversation_id == chat.conversation, Message.role == "tool")
                .order_by(Message.id.desc())
            ).first()
        if '\\"placed\\"' in rows:
            break
        await asyncio.sleep(0.1)
    assert '\\"placed\\"' in rows and len(await chat.orders()) == 1


async def test_one_turn_at_a_time(talk, live_server):
    chat = await talk()
    await chat("hi", "hello")
    chat_service._busy.add(chat.conversation)
    try:
        body = {"message": "yes", "conversation_id": chat.conversation}
        async with httpx2.AsyncClient() as http:
            response = await http.post(f"{live_server}/api/chat", json=body, headers=chat.headers)
        assert response.status_code == 409 and response.json()["code"] == "CONVERSATION_BUSY"
    finally:
        chat_service._busy.discard(chat.conversation)


# --- Live order status ---


async def test_order_events_stream(talk, live_server, monkeypatch):
    chat = await talk()
    await preview(chat, cheap_dish())
    await chat("yes", place_last, "Placed")
    order_id = (await chat.orders())[0]["id"]
    monkeypatch.setattr(get_settings(), "order_schedule_seconds", (0, 1, 2, 3, 4))
    monkeypatch.setattr(get_settings(), "order_tick_seconds", 0.1)
    async with httpx2.AsyncClient(timeout=30) as http:
        url = f"{live_server}/api/orders/{order_id}/events"
        response = await http.get(url, headers=chat.headers)
        events = parse(response.text)
        statuses = [e["status"] for e in named(events, "order_status")]
        assert statuses[-1] == "DELIVERED" and events[-1][0] == "done"
        assert statuses == sorted(set(statuses), key=statuses.index)
        stranger = {"Authorization": f"Bearer {await eval_token(live_server)}"}
        assert (await http.get(url, headers=stranger)).status_code == 404
        assert (await http.get(url)).status_code == 401


# --- The provider layer ---


def provider(handler):
    client = OpenAICompatible("http://llm.test/v1", "key", "some-model", 5)
    client.client = openai.AsyncOpenAI(
        base_url="http://llm.test/v1",
        api_key="key",
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    return client


def sse_chunks(*deltas):
    chunks = [
        {"choices": [{"index": 0, "delta": delta, "finish_reason": None}]} for delta in deltas
    ]
    chunks.append({"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}})
    base = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m"}
    text = "".join(f"data: {json.dumps({**base, **c})}\n\n" for c in chunks)
    return httpx.Response(
        200, text=text + "data: [DONE]\n\n", headers={"content-type": "text/event-stream"}
    )


async def test_provider_streams_and_merges_tool_calls():
    def handler(request):
        assert json.loads(request.content)["model"] == "some-model"
        part = {"index": 0, "id": "a", "function": {"name": "view_cart", "arguments": "{"}}
        return sse_chunks(
            {"content": "Hi "},
            {"content": "there"},
            {"tool_calls": [{**part, "extra_content": {"sig": "s"}}]},
            {"tool_calls": [{"index": 0, "function": {"arguments": "}"}}]},
            {"tool_calls": [{**part, "id": "b"}]},  # same index, another call
        )

    pieces = [p async for p in provider(handler).stream([], [])]
    assert pieces[:2] == ["Hi ", "there"]
    reply = pieces[-1]
    assert reply.text == "Hi there" and [c["id"] for c in reply.tool_calls] == ["a", "b"]
    assert reply.tool_calls[0]["function"]["arguments"] == "{}"
    assert reply.tool_calls[0]["extra_content"] == {"sig": "s"}
    assert (reply.usage.prompt_tokens, reply.usage.completion_tokens) == (7, 3)


async def test_the_model_is_recorded_but_never_sent_back():
    def handler(request):
        assert json.loads(request.content)["messages"] == [{"role": "assistant", "content": "Hi"}]
        return sse_chunks({"content": "ok"})

    history = [{"role": "assistant", "content": "Hi", "model": "some-model"}]
    pieces = [p async for p in provider(handler).stream(history, [])]
    assert pieces[-1].usage.model == "some-model"


async def test_provider_backs_off_then_succeeds_or_gives_up(monkeypatch):
    waits, answers = [], [429, 503]

    async def no_sleep(seconds):
        waits.append(seconds)

    # Only this module's sleep: the live test server shares the real asyncio module.
    monkeypatch.setattr(llm_module, "asyncio", SimpleNamespace(sleep=no_sleep))

    def handler(_):
        if answers:
            return httpx.Response(answers.pop(0), headers={"retry-after": "3"}, json={})
        return sse_chunks({"content": "ok"})

    pieces = [p async for p in provider(handler).stream([], [])]
    assert pieces[0] == "ok" and waits == [3, 3]
    with pytest.raises(LLMError, match="busy") as busy:
        _ = [p async for p in provider(lambda _: httpx.Response(429, json={})).stream([], [])]
    assert busy.value.code == "LLM_BUSY"
    with pytest.raises(LLMError, match="rejected"):
        _ = [p async for p in provider(lambda _: httpx.Response(400, json={})).stream([], [])]
