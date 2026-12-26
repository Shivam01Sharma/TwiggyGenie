"""Yes, allergy and limit detection: pure functions, no model."""

import pytest

from app.agent.loop import claims_order
from app.agent.understand import (
    is_clear_yes,
    reply_language,
    stated_allergens,
    stated_max_total,
    stated_quantity,
)
from app.services.normalise import split_taste


@pytest.mark.parametrize(
    "text",
    [
        "yes", "Yes!", "YES please", "haan kar do", "haan", "ok place it", "ok, order it now",
        "go ahead", "confirm", "ji haan, order kar do", "Yes, place the order. Thank you!",
        "yes 👍", "kar do", "theek hai kar do", "हाँ कर दो", "sure, go ahead", "yes, looks good",
        "yes please do", "yes, do it", "ok mangwa do", "haan bhai de do",
    ],
)  # fmt: skip
def test_clear_yes(text):
    assert is_clear_yes(text)


@pytest.mark.parametrize(
    "text",
    [
        "yes but make it two", "no", "wait", "how much?", "yes?", "yes, 2 of them", "ok", "okay",
        "theek hai", "looks good", "hmm", "", "...", "👍", "yes 👎", "haan ruko",
        "haan par do kar do", "do kar do", "haan do kar do", "do order kar do", "do mangwa do",
        "don't place it", "do not order it", "mat karo", "kar do cancel", "yes no", "not yes",
        "yes and add a dosa", "should I say yes", "place it tomorrow", "haan lekin kam spicy",
        "yes cancel it", "is it ok to order it", "yes to a different address", "ha ha", "nahi",
        "I never said yes", "do you order it",
    ],
)  # fmt: skip
def test_not_a_clear_yes(text):
    assert not is_clear_yes(text)


AMOUNTS = (
    "do", "teen", "ek", "ek aur", "do aur", "one more", "two", "2", "a couple", "a couple of dosas",
    "half a dozen", "teen biryani", "mere liye do", "do dosa", "make it do", "x2",
)  # fmt: skip


@pytest.mark.parametrize("amount", AMOUNTS)
@pytest.mark.parametrize("words", ["{}", "yes {}", "{} yes", "haan {}", "ok {}", "{} kar do"])
def test_an_amount_is_never_a_yes(amount, words):
    assert not is_clear_yes(words.format(amount))


@pytest.mark.parametrize(
    ("text", "labels"),
    [
        ("I'm allergic to peanuts", {"peanut"}),
        ("I am allergic to peanuts, get me paneer tikka", {"peanut"}),
        ("allergic to milk and eggs, order a dosa", {"dairy", "egg"}),
        ("mujhe moongphali se allergy hai", {"peanut"}),
        ("I have a peanut and dairy allergy", {"peanut", "dairy"}),
        ("order something spicy under 300, no peanuts, I am vegetarian", {"peanut"}),
        ("a vegetarian dinner without dairy under 350", {"dairy"}),
        ("jain food, gluten free", {"gluten"}),
        ("chinese food, I am allergic to soy", {"soy"}),
        ("I'm lactose intolerant", {"dairy"}),
        ("I don't eat eggs or fish", {"egg", "fish"}),
        ("allergic to mustard", {"mustard"}),
        ("allergic to peanuts please order dosa", {"peanut"}),
        ("bina doodh ke kuch do", {"dairy"}),
        ("no allergies", set()),
        ("I am not allergic to peanuts", set()),
        ("koi allergy nahi hai", set()),
        ("swap the paneer for something less spicy", set()),
        ("no paneer please", set()),
        ("egg fried rice please", set()),
        ("no, egg fried rice please", set()),
        ("why is there no fish?", set()),
        ("I want prawn curry", set()),
    ],
)
def test_stated_allergens(text, labels):
    assert set(stated_allergens(text)) == labels


@pytest.mark.parametrize(
    ("text", "labels"),
    [
        ("peanuts put me in hospital", {"peanut"}),
        ("my throat closes up if I eat peanuts", {"peanut"}),
        ("I am coeliac", {"gluten"}),
        ("nuts make me sick", {"peanut", "tree_nut"}),
        ("I break out in hives from prawns", {"shellfish"}),
        ("cashews nearly killed me", {"tree_nut"}),
        ("badam se problem hai", {"tree_nut"}),
        ("I react badly to shellfish", {"shellfish"}),
        ("I swell up with egg", {"egg"}),
        ("jhinga se allergy", {"shellfish"}),
        # Only the food that belongs to the reaction, but every one of those
        ("order paneer tikka, peanuts make me sick", {"peanut"}),
        ("I want paneer because nuts make me sick", {"peanut", "tree_nut"}),
        ("peanuts, cashews and milk make me sick", {"peanut", "tree_nut", "dairy"}),
        ("I love peanuts but they give me hives", {"peanut"}),
        ("I ate prawns once. Ended up in hospital.", {"shellfish"}),
        ("paneer doesn't agree with me", {"dairy"}),
        ("doodh hazam nahi hota", {"dairy"}),
        # A food without a label in the data is kept too
        ("kiwi gives me a rash", {"kiwi"}),
        ("mujhe kiwi se allergy hai", {"kiwi"}),
        # A food without a reaction, or a reaction that is denied
        ("I love peanuts", set()),
        ("not allergic to peanuts", set()),
        ("peanuts don't make me sick", set()),
        ("no problem with eggs", set()),
        ("anda se koi problem nahi hai", set()),
        ("this prawn curry is to die for", set()),
        ("I'd kill for a paneer tikka", set()),
        ("I am sick, get me curd rice", set()),
        ("deliver an egg biryani to the hospital", set()),
        ("there was a problem with my egg biryani order", set()),
        ("do prawns cause hives?", set()),
    ],
)
def test_a_food_near_a_bad_reaction(text, labels):
    assert set(stated_allergens(text)) == labels


@pytest.mark.parametrize(
    ("text", "vegan"),
    [
        ("I am vegan", True),
        ("main vegan hoon, kuch dikhao", True),
        ("do you have vegan food?", True),
        ("we only eat plant-based food", True),
        ("I'm not vegan", False),
        ("vegan nahi hoon", False),
        ("is this vegan?", False),
        ("a vegetarian dinner", False),
    ],
)
def test_vegan_in_chat(text, vegan):
    assert set(stated_allergens(text)) == ({"dairy", "egg", "vegan"} if vegan else set())


@pytest.mark.parametrize(
    ("text", "limit"),
    [
        ("something spicy under ₹300", 300),
        ("order something spicy under 300 that arrives in 30 minutes", 300),
        ("a dessert under 150", 150),
        ("under Rs. 1,500 for the team", 1500),
        ("budget is 2k", 2000),
        ("300 ke andar kuch spicy", 300),
        ("500 rupaye tak", 500),
        ("make the budget 600 instead", 600),
        ("max 400", 400),
        ("under 30 minutes", None),
        ("60 minutes tak", None),
        ("within 90 mins", None),
        ("under 200 each", None),
        ("max 2 spice", None),
        ("not less than 300", None),
        ("order 10 paneer biryanis", None),
        ("chicken biryani for two", None),
    ],
)
def test_stated_max_total(text, limit):
    assert stated_max_total(text) == limit


def test_claims_order():
    for text in ("Your order has been placed!", "Done. Order placed.", "Aapka order ho gaya"):
        assert claims_order(text)
    for text in (
        "Once your order is placed I will track it.",
        "No order was placed.",
        "Shall I place the order?",
        "Order abhi nahi kar diya hai",
    ):
        assert not claims_order(text)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("something nice", "English"),
        ("track my order", "English"),
        ("do you have dosa", "English"),
        ("bhai ek chicken biryani mangwa do", "Hinglish"),
        ("300 ke andar kuch spicy", "Hinglish"),
        ("मुझे डोसा चाहिए", "Hindi"),
    ],
)
def test_reply_language(text, language):
    assert reply_language(text).startswith(language)


@pytest.mark.parametrize(
    ("query", "rest", "low", "high"),
    [
        ("spicy", "", 3, None),
        ("Spicy Paneer", "paneer", 3, None),
        ("less spicy noodles", "noodles", None, 2),
        ("mild", "", None, 2),
        ("masala dosa", "masala dosa", None, None),
        ("Spice House 7", "Spice House 7", None, None),
    ],
)
def test_split_taste(query, rest, low, high):
    text, min_spice, max_spice = split_taste(query)
    assert (text.strip(), min_spice, max_spice) == (rest, low, high)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("make it two", 2),
        ("make that 3 please", 3),
        ("I want 4 plates", 4),
        ("order 10 paneer biryanis for the office", 10),
        ("get me five", 5),
        ("two masala dosas", 2),
        ("just one", 1),
        ("6 of them", 6),
        ("do kar do", 2),
        ("teen plate chahiye", 3),
        ("bhai ek chicken biryani mangwa do", 1),
        ("a couple of dosas", 2),
        ("get me a couple of vadas", 2),
        ("half a dozen samosas", 6),
        ("make it half a dozen", 6),
        ("order two dozen idlis", 24),
        ("a dozen idlis", 12),
        ("teen biryani", 3),
        ("mujhe do dosa", 2),
        ("one more", 1),
        ("2 more please", 2),
        ("ek aur", 1),
        ("mere liye do", 2),
        ("mere liye teen dosa", 3),
        # Not a quantity
        ("in a couple of minutes", None),
        ("a couple of friends are coming", None),
        ("show me a couple of options", None),
        ("ek aur option dikhao", None),
        ("one more thing", None),
        ("mere liye order kar do", None),
        ("do it", None),
        ("do not order", None),
        ("teen log hain", None),
        ("ek minute ruko", None),
        ("ek dosa aur do vada", None),
        ("two dosas and one vada", None),
        ("order kar do", None),
        ("haan kar do", None),
        ("do you have dosa", None),
        ("a masala dosa, please", None),
        ("order something spicy under 300 that arrives in 30 minutes", None),
        ("I need it in 20 minutes", None),
        ("order from Spice House 7, whatever they recommend", None),
        ("make it under 300", None),
        ("make it 30 minutes", None),
        ("give me one more option", None),
        ("get 100", None),
        ("order two dosas and add one vada", None),
        ("suggest one safe dish and order it", None),
    ],
)
def test_stated_quantity(text, expected):
    assert stated_quantity(text) == expected
