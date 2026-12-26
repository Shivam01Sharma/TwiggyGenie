import pytest

from app.constants import normalise_city
from app.services.normalise import (
    CANONICAL_ALLERGENS,
    correct_typos,
    normalise_allergens,
    normalise_diet,
    split_limits,
    unverified_allergens,
    words,
)

SPEC_SYNONYMS = {
    "peanuts": {"peanut"},
    "groundnut": {"peanut"},
    "nuts": {"peanut", "tree_nut"},
    "cashew": {"tree_nut"},
    "almond": {"tree_nut"},
    "walnut": {"tree_nut"},
    "pistachio": {"tree_nut"},
    "milk": {"dairy"},
    "lactose": {"dairy"},
    "paneer": {"dairy"},
    "cheese": {"dairy"},
    "wheat": {"gluten"},
    "soya": {"soy"},
    "eggs": {"egg"},
    "prawn": {"shellfish"},
    "shrimp": {"shellfish"},
    "crab": {"shellfish"},
    "lobster": {"shellfish"},
    "fish": {"fish"},
    "seafood": {"fish", "shellfish"},
}


@pytest.mark.parametrize("word,expected", SPEC_SYNONYMS.items())
def test_spec_synonyms(word, expected):
    for variant in (word, word.upper(), f"  {word.title()} "):
        assert set(normalise_allergens([variant])) == expected


@pytest.mark.parametrize("label", CANONICAL_ALLERGENS)
def test_canonical_labels_are_stable(label):
    assert normalise_allergens([label]) == [label]


@pytest.mark.parametrize("text", ["tree nuts", "Tree-Nut", "TREE_NUTS", "cashews"])
def test_tree_nut_spellings(text):
    assert normalise_allergens([text]) == ["tree_nut"]


@pytest.mark.parametrize(
    ("typed", "labels"),
    [("Sea-food", {"fish", "shellfish"}), ("pea nuts", {"peanut"}), ("ground-nuts", {"peanut"}),
     ("shell fish", {"shellfish"}), ("soy bean", {"soy"}), ("tree_nuts", {"tree_nut"})],
)  # fmt: skip
def test_a_word_written_in_two_parts(typed, labels):
    assert set(normalise_allergens([typed])) == labels


def test_unknown_is_kept_and_reported():
    labels = normalise_allergens(["Mustard", "peanuts"])
    assert labels == ["mustard", "peanut"]
    assert unverified_allergens(labels) == ["mustard"]


def test_partly_known_phrase_keeps_both():
    assert normalise_allergens(["peanut butter"]) == ["peanut", "dairy", "peanut butter"]
    assert normalise_allergens(["roasted tree nuts"]) == ["tree_nut", "roasted tree nuts"]


def test_lookalikes_are_not_matched():
    assert normalise_allergens(["coconut", "eggplant"]) == ["coconut", "eggplant"]


def test_lists_in_one_string_duplicates_and_blanks():
    assert normalise_allergens(["milk, eggs and soya", "dairy", " "]) == ["dairy", "egg", "soy"]


def test_normalising_twice_changes_nothing():
    once = normalise_allergens(["peanut butter", "seafood", "mustard", "tree nuts"])
    assert normalise_allergens(once) == once


@pytest.mark.parametrize(
    "raw,expected",
    [("veg", "veg"), ("Eggetarian", "eggetarian"), ("JAIN", "jain"), ("nonveg", "nonveg"),
     ("non-veg", "nonveg"), ("Non Veg", "nonveg"), ("non_veg", "nonveg")],
)  # fmt: skip
def test_diets(raw, expected):
    assert normalise_diet(raw) == expected


@pytest.mark.parametrize("raw", ["vegan", "", "keto"])
def test_unknown_diet_is_rejected(raw):
    with pytest.raises(ValueError):
        normalise_diet(raw)


@pytest.mark.parametrize(
    ("value", "diet"),
    [
        ("Vegetarian", "veg"),
        ("non vegetarian", "nonveg"),
        ("Non-Vegetarian", "nonveg"),
        ("eggitarian", "eggetarian"),
    ],
)
def test_common_diet_names(value, diet):
    assert normalise_diet(value) == diet


def test_vegan_is_not_treated_as_veg():
    with pytest.raises(ValueError, match="unknown diet"):
        normalise_diet("vegan")


@pytest.mark.parametrize(
    ("typed", "label"),
    [("penuts", "peanut"), ("cashewz", "tree_nut"), ("glutin", "gluten"), ("shelfish", "shellfish"),
     ("diary", "dairy"), ("prwan", "shellfish")],
)  # fmt: skip
def test_a_misspelt_allergen_adds_the_likely_label_and_is_kept(typed, label):
    assert normalise_allergens([typed]) == [label, typed]


OTHER_FOOD = (
    "mustard sesame kiwi celery lupin coconut eggplant mushroom garlic ginger onion tomato potato "
    "lemon orange banana mango apple peach pineapple strawberry chickpea chana lentil brinjal "
    "spinach cinnamon turmeric saffron jaggery honey chocolate coffee sulphite corn rice chilli"
)


@pytest.mark.parametrize("word", OTHER_FOOD.split())
def test_other_food_is_not_taken_for_a_misspelt_allergen(word):
    assert normalise_allergens([word]) == [word]


@pytest.mark.parametrize("text", ["vegan", "VEGAN", "plant based", "plant-based", "vegan food"])
def test_vegan_as_a_restriction_adds_dairy_and_egg(text):
    labels = normalise_allergens([text])
    assert labels == ["dairy", "egg", "vegan"] == normalise_allergens(labels)


@pytest.mark.parametrize(
    ("value", "city"),
    [
        ("Bangalore", "Bengaluru"),
        ("BOMBAY", "Mumbai"),
        (" new  delhi ", "Delhi"),
        ("madras", "Chennai"),
        ("Poona", "Pune"),
    ],
)
def test_common_city_names(value, city):
    assert normalise_city(value) == city


@pytest.mark.parametrize(
    ("text", "rest", "price", "minutes"),
    [
        ("dosa under 300", "dosa", 300, None),
        ("dosa under ₹300 in 30 minutes", "dosa", 300, 30),
        ("biryani within 45 mins below rs. 250", "biryani", 250, 45),
        ("up to 200 rupees thali", "thali", 200, None),
        ("Spice House 7", "Spice House 7", None, None),
        ("masala dosa", "masala dosa", None, None),
    ],
)
def test_split_limits(text, rest, price, minutes):
    found = split_limits(text)
    assert (" ".join(found[0].split()), *found[1:]) == (rest, price, minutes)


DISH_WORDS = {"dosa", "biryani", "paneer", "chicken", "manchurian", "masala", "salad", "vada"}


@pytest.mark.parametrize(
    ("typed", "meant"),
    [("dosaa", "dosa"), ("biriyani", "biryani"), ("panner", "paneer"), ("chiken", "chicken")],
)
def test_typos_are_corrected(typed, meant):
    assert correct_typos({typed}, set(), DISH_WORDS) == {typed: meant}


@pytest.mark.parametrize("word", ["sushi", "pasta", "burger", "pizza", "momos", "vadas", "12345"])
def test_other_food_is_not_turned_into_something_we_sell(word):
    assert correct_typos(set(words(word)), set(), DISH_WORDS) == {}


def test_a_known_restaurant_word_is_not_a_typo():
    assert correct_typos({"masale"}, {"masale"}, DISH_WORDS) == {}
