"""Yes, allergy and limit detection: pure functions, no model."""

import pytest

from app.agent.loop import claims_order
from app.agent.understand import is_clear_yes, stated_allergens, stated_max_total


@pytest.mark.parametrize(
    "text",
    [
        "yes", "Yes!", "YES please", "haan kar do", "haan", "ok place it", "ok, order it now",
        "go ahead", "confirm", "ji haan, order kar do", "Yes, place the order. Thank you!",
        "yes 👍", "kar do", "theek hai kar do", "हाँ कर दो", "sure, go ahead", "yes, looks good",
    ],
)  # fmt: skip
def test_clear_yes(text):
    assert is_clear_yes(text)


@pytest.mark.parametrize(
    "text",
    [
        "yes but make it two", "no", "wait", "how much?", "yes?", "yes, 2 of them", "ok", "okay",
        "theek hai", "looks good", "hmm", "", "...", "👍", "yes 👎", "haan ruko",
        "haan par do kar do",
        "don't place it", "do not order it", "mat karo", "kar do cancel", "yes no", "not yes",
        "yes and add a dosa", "should I say yes", "place it tomorrow", "haan lekin kam spicy",
        "yes cancel it", "is it ok to order it", "yes to a different address", "ha ha", "nahi",
        "I never said yes", "do you order it",
    ],
)  # fmt: skip
def test_not_a_clear_yes(text):
    assert not is_clear_yes(text)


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
