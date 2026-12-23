"""Diet and allergen normalisation (SPEC section 3)."""

import re
import unicodedata
from collections.abc import Iterable

DIETS = ("veg", "eggetarian", "jain", "nonveg")

# The dataset's seven labels plus "fish", which we infer at seed time.
CANONICAL_ALLERGENS = (
    "gluten", "tree_nut", "peanut", "soy", "dairy", "egg", "shellfish", "fish",
)  # fmt: skip

_SYNONYMS: dict[tuple[str, ...], str] = {
    ("peanut",): "peanut groundnut moongphali mungfali",
    ("peanut", "tree_nut"): "nut",
    ("tree_nut",): "cashew almond walnut pistachio pista hazelnut pecan macadamia kaju badam "
    "akhrot",
    ("dairy",): "dairy milk lactose paneer cheese butter ghee curd yogurt yoghurt cream whey "
    "casein doodh",
    ("gluten",): "gluten wheat maida atta barley rye",
    ("soy",): "soy soya soybean tofu",
    ("egg",): "egg anda",
    ("shellfish",): "shellfish prawn shrimp crab lobster crayfish clam mussel oyster scallop",
    ("fish",): "fish salmon tuna anchovy",
    ("fish", "shellfish"): "seafood",
}
_LOOKUP = {word: labels for labels, words in _SYNONYMS.items() for word in words.split()}
_LOOKUP["tree nut"] = ("tree_nut",)
_LOOKUP["ground nut"] = ("peanut",)


def normalise_diet(value: str) -> str:
    key = re.sub(r"[\s_-]+", "", value).casefold()
    if key not in DIETS:
        raise ValueError(f"unknown diet; use one of: {', '.join(DIETS)}")
    return key


def _find(phrase: str) -> tuple[str, ...]:
    for candidate in (phrase, phrase.removesuffix("s"), phrase.removesuffix("es")):
        if candidate in _LOOKUP:
            return _LOOKUP[candidate]
    return ()


def _normalise_one(phrase: str) -> list[str]:
    if labels := _find(phrase):
        return list(labels)
    # Not an exact synonym, e.g. "peanut butter": apply every label we recognise inside it
    # AND keep the phrase itself, so nothing the user said is lost.
    words = phrase.split()
    found: list[str] = []
    i = 0
    while i < len(words):
        pair = _find(" ".join(words[i : i + 2])) if i + 1 < len(words) else ()
        found.extend(pair or _find(words[i]))
        i += 2 if pair else 1
    return [*found, phrase]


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
