"""Diet and allergen normalisation (SPEC section 3)."""

import re
import unicodedata
from collections.abc import Iterable
from difflib import get_close_matches

DIETS = ("veg", "eggetarian", "jain", "nonveg")
# Vegan is not here on purpose: "veg" allows dairy, so it would be a wrong promise. It is a
# restriction instead: the label VEGAN next to dairy and egg (see check_vegan in guardrails.py).
_DIET_ALIASES = {
    "vegetarian": "veg",
    "nonvegetarian": "nonveg",
    "eggitarian": "eggetarian",
}

# The dataset's seven labels plus "fish", which we infer at seed time.
CANONICAL_ALLERGENS = (
    "gluten", "tree_nut", "peanut", "soy", "dairy", "egg", "shellfish", "fish",
)  # fmt: skip

_SYNONYMS: dict[tuple[str, ...], str] = {
    ("peanut",): "peanut groundnut moongphali mungfali mungphali moongfali singdana shengdana",
    ("peanut", "tree_nut"): "nut",
    ("tree_nut",): "cashew almond walnut pistachio pista hazelnut pecan macadamia kaju badam "
    "akhrot kaaju baadam cashewnut",
    ("dairy",): "dairy milk lactose paneer cheese butter ghee curd yogurt yoghurt cream whey "
    "casein doodh dahi malai makhan chaas lassi khoya mawa buttermilk",
    ("gluten",): "gluten wheat maida atta barley rye suji sooji rava semolina gehu gehun",
    ("soy",): "soy soya soybean tofu",
    ("egg",): "egg anda ande omelette omelet mayonnaise",
    ("shellfish",): "shellfish prawn shrimp crab lobster crayfish clam mussel oyster scallop "
    "squid calamari jhinga jhinge kekda",
    ("fish",): "fish salmon tuna anchovy anchovies machli machhli machhi sardine mackerel",
    ("fish", "shellfish"): "seafood",
}
_LOOKUP = {word: labels for labels, words in _SYNONYMS.items() for word in words.split()}
_LOOKUP["tree nut"] = ("tree_nut",)
_LONG_WORDS = [word for word in _LOOKUP if len(word) >= 5]


VEGAN = "vegan"
VEGAN_WORDS = re.compile(r"\b(?:vegans?|plant[\s_-]*based)\b", re.IGNORECASE)


def split_vegan(diet: object, allergens: Iterable[str]) -> tuple[object, list[str]]:
    """Turn the diet "vegan" into vegetarian plus the vegan restriction. Others stay as they are."""
    if isinstance(diet, str) and VEGAN_WORDS.fullmatch(diet.strip()):
        return "veg", normalise_allergens([*allergens, VEGAN])
    return diet, list(allergens)


def normalise_diet(value: str) -> str:
    key = re.sub(r"[\s_-]+", "", value).casefold()
    key = _DIET_ALIASES.get(key, key)
    if key not in DIETS:
        raise ValueError(f"unknown diet; use one of: {', '.join(DIETS)}")
    return key


def _find(phrase: str) -> tuple[str, ...]:
    # "sea food" and "pea-nuts" are the same words as "seafood" and "peanuts".
    for word in (phrase, phrase.replace(" ", "")):
        for candidate in (word, word.removesuffix("s"), word.removesuffix("es")):
            if candidate in _LOOKUP:
                return _LOOKUP[candidate]
    return ()


def allergen_words(text: str) -> list[tuple[str, int]]:
    """The words of a lower-case text that name a known allergen, each with its position."""
    tokens = [(m[0], m.start()) for m in re.finditer(r"[^\W\d_]+", text)]
    found, i = [], 0
    while i < len(tokens):
        word, at = tokens[i]
        if i + 1 < len(tokens) and _find(pair := f"{word} {tokens[i + 1][0]}"):
            found.append((pair, at))
            i += 1
        elif _find(word):
            found.append((word, at))
        i += 1
    return found


def _normalise_one(phrase: str) -> list[str]:
    if VEGAN_WORDS.search(phrase):
        rest = " ".join(w for w in VEGAN_WORDS.sub(" ", phrase).split() if w not in STOPWORDS)
        return ["dairy", "egg", VEGAN, *(_normalise_one(rest) if rest else [])]
    if labels := _find(phrase):
        return list(labels)
    # Not an exact synonym, e.g. "peanut butter" or "penuts": apply every label we recognise
    # inside it AND keep the phrase itself, so nothing the user said is lost.
    words = phrase.split()
    found: list[str] = []
    i = 0
    while i < len(words):
        pair = _find(" ".join(words[i : i + 2])) if i + 1 < len(words) else ()
        found.extend(pair or _find(words[i]) or _find_misspelt(words[i]))
        i += 2 if pair else 1
    return [*found, phrase]


def _find_misspelt(word: str) -> tuple[str, ...]:
    """The likely meaning of "penuts". Short words are too easily mistaken for each other."""
    if len(word) < 5:
        return ()
    word = word.removesuffix("s")
    swapped = [known for known in _LONG_WORDS if sorted(known) == sorted(word)]  # "diary"
    close = swapped or get_close_matches(word, _LONG_WORDS, n=1, cutoff=0.82)
    return _LOOKUP[close[0]] if close else ()


def normalise_allergens(values: Iterable[str]) -> list[str]:
    """Return de-duplicated labels: canonical where known, the cleaned original where not."""
    result: dict[str, None] = {}
    for value in values:
        text = unicodedata.normalize("NFKC", value).casefold()
        for part in re.split(r"[,;/&|\n]|\band\b", text):
            phrase = " ".join(re.sub(r"[_\-\s]+", " ", part).split()).strip(" .!\"'")
            if phrase:
                result.update(dict.fromkeys(_normalise_one(phrase)))
    return list(result)


def unverified_allergens(labels: Iterable[str]) -> list[str]:
    """Labels the dataset cannot verify. Callers must warn about these."""
    return [label for label in labels if label not in CANONICAL_ALLERGENS]


STOPWORDS = frozenset(
    "a an and any or of for from with the some please food dish dishe meal restaurant order "
    "want me i all free no allergy allergic".split()
)


_TASTE = re.compile(
    r"\b(?P<less>(?:less|not|non|low|kam|no)[\s-]+(?:too\s+|very\s+)?)?"
    r"(?:spicy|spiciest|teekha|teekhi|tikha|tikhi|masaledar)\b"
    r"|\b(?P<mild>mild)\b"
)
SPICY, MILD = 3, 2  # "spicy" is level 3 and up, "mild" is level 2 and below


def split_taste(text: str) -> tuple[str, int | None, int | None]:
    """Take spice words out of a query: (rest, min_spice, max_spice). No dish is named "spicy"."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    match = _TASTE.search(folded)
    if not match:
        return text, None, None
    rest = _TASTE.sub(" ", folded)
    if match["less"] or match["mild"]:
        return rest, None, MILD
    return rest, SPICY, None


_CHEAP = re.compile(
    r"\b(?:the\s+)?(?:cheap(?:est|er)?|lowest[\s-]+price[ds]?|(?:least|less|in)[\s-]*expensive|"
    r"sabse\s+sast[aei]|sast[aei])\b"
)


def split_cheap(text: str) -> tuple[str, bool]:
    """Take "cheapest" out of a query: (rest, sort by price). No dish is named "cheap"."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    if not _CHEAP.search(folded):
        return text, False
    return _CHEAP.sub(" ", folded), True


_MINUTES = re.compile(r"\b(?:(?:with)?in|under)\s+(\d{1,3})\s*(?:minutes?|mins?)\b")
_PRICE = re.compile(
    r"\b(?:under|below|less than|up ?to|within|max(?:imum)?)\s*(?:₹|rs\b\.?|inr\b|rupees\b)?\s*"
    r"(\d{2,6})\b(?:\s*(?:rs\b|rupees?\b|/-))?"
)


def split_limits(text: str) -> tuple[str, int | None, int | None]:
    """Take "under ₹300" and "in 30 minutes" out of a query: (rest, max_price, max_minutes)."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    minutes = _MINUTES.search(folded)
    rest = _MINUTES.sub(" ", folded)
    price = _PRICE.search(rest)
    if not (minutes or price):
        return text, None, None
    rest = _PRICE.sub(" ", rest)
    # A limit of 0 would be no limit at all, so it is left to the filters to refuse.
    return (
        rest,
        int(price[1]) or None if price else None,
        int(minutes[1]) or None if minutes else None,
    )


def words(text: str) -> list[str]:
    """Lower-case words, plural "s" removed and filler words dropped, for matching names."""
    found = re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold().replace("_", " "))
    singular = (w[:-1] if len(w) > 3 and w.endswith("s") and w[-2] != "s" else w for w in found)
    return [w for w in singular if w not in STOPWORDS]


def correct_typos(tokens: set[str], known: set[str], dish_words: set[str]) -> dict[str, str]:
    """Near misses of a dish word, such as "dosaa" or "biriyani": {typed: meant}.

    Short words and numbers are left alone, and so is any word that already means something.
    """
    fixes = {}
    for token in tokens - known - dish_words:
        if len(token) >= 5 and token.isalpha():
            if close := get_close_matches(token, sorted(dish_words), n=1, cutoff=0.8):
                fixes[token] = close[0]
    return fixes
