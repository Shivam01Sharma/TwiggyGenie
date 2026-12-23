"""What the user's own words mean, decided by code and never by the model.

Three questions: is this message a clear yes, which allergies does it state, and what spending
limit does it state. When in doubt: not a yes, and yes to the allergy.
"""

import re
import unicodedata

from app.schemas import MAX_BUDGET
from app.services.normalise import normalise_allergens, unverified_allergens


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold().replace("’", "'")


# --- A clear yes ---

# Enough on their own.
_YES = (
    "yes yess yeah yep yup sure confirm confirmed proceed absolutely definitely haan haanji han "
    "bilkul zaroor हाँ हां"
).split()
_YES_PHRASES = (
    "go ahead", "do it", "please do", "place it", "place order", "place the order",
    "place this order", "place my order", "order it", "order now", "order this", "order karo",
    "order kar", "kar do", "kardo", "kar dijiye", "kar dena", "kar de", "krdo", "kr do",
    "mangwa do", "manga do", "कर दो", "कर दीजिए",
)  # fmt: skip
# Allowed next to a yes, but not a yes alone ("ok", "looks good", "theek hai" are ambiguous).
_FILLER = (
    "ok okay ji ha please pls plz the it this that my order now go ahead do place kar karo de "
    "dijiye dena hai sab bhai yaar thanks thx looks good great perfect fine correct right theek "
    "thik all kr done जी ठीक है"
).split()
_ALLOWED = {*_YES, *_FILLER, *" ".join(_YES_PHRASES).split()}
_HARMLESS = re.compile(r"[.,!;:'\"\-–—()\s]|[👍👌🙏😊🙂😋✅❤️]")


def is_clear_yes(text: str) -> bool:
    """True only when every word belongs to a plain confirmation.

    An allow-list on purpose: any unknown word, digit, question mark or symbol ("yes but make it
    two", "yes?") means the user said something more than yes.
    """
    words = _HARMLESS.sub(" ", re.sub(r"\bthank you\b", " ", _fold(text))).split()
    if not words or any(word not in _ALLOWED for word in words):
        return False
    joined = f" {' '.join(words)} "
    return any(w in _YES for w in words) or any(f" {p} " in joined for p in _YES_PHRASES)


# --- Allergies ---

_NOT_ALLERGIC = re.compile(r"\b(?:not|no|never|isn't|aren't|without any|nahi|koi)\s+(?:\w+\s+)?$")
_NEGATED_AFTER = re.compile(r"^\w*\s*(?:nahi|nahin|नहीं)")
_JOIN = re.compile(r"\s*(?:,|&|/|\band\b|\bor\b|\baur\b|\bya\b)\s*")
_FILL_START = re.compile(
    r"^(?:(?:any|all|the|both|to|from|of|i|am|i'm|have|a|an|my|mujhe|mere)\s+)+"
)
_FILL_END = re.compile(r"(?:\s+(?:se|ki|ka|ke|products?|items?|also|too|please))+$")
# Words that name the allergen itself. "no paneer" is a taste, "no dairy" a restriction.
_PLAIN = (
    r"(?:tree[ -]?nuts?|ground[ -]?nuts?|peanuts?|moongphali|mungfali|nuts?|cashews?|kaju|badam|"
    r"almonds?|walnuts?|pistachios?|dairy|milk|lactose|doodh|gluten|wheat|soya?|eggs?|anda|"
    r"shellfish|prawns?|shrimps?|crabs?|lobsters?|fish|seafood)"
)
_LIST = rf"{_PLAIN}(?:\s*(?:,|&|/|and|or|aur|ya)\s*(?:no\s+)?{_PLAIN})*"
_AVOID = [
    re.compile(
        rf"\b(?:no|without|avoid|avoiding|bina|(?:can't|cannot|can not|don't|do not|never)\s+"
        rf"(?:eat|have|take|tolerate))\s+(?:any\s+)?({_LIST})\b"
    ),
    re.compile(rf"\b({_LIST})[ -]free\b"),
    re.compile(rf"\b({_LIST})\s+(?:nahi|nahin|mat)\b"),
]


def _is_known(phrase: str) -> bool:
    labels = normalise_allergens([phrase])
    return bool(labels) and not unverified_allergens(labels)


def _named_after(text: str) -> list[str]:
    """'... to peanuts, kiwi and milk': the first item always counts, later ones if known."""
    match = re.match(r"^\w*\s+(?:to|from|of)\s+(.*)", text)
    if not match:
        return []
    found = []
    for i, part in enumerate(_JOIN.split(match[1])):
        words = _FILL_START.sub("", part.strip()).split()
        # The longest known opening: "peanuts please order dosa" is about peanuts only.
        known = next((n for n in (2, 1) if words[:n] and _is_known(" ".join(words[:n]))), 0)
        if known:
            found.append(" ".join(words[:known]))
        elif i == 0 and words:
            found.append(" ".join(words[:2] if len(words) == 2 else words[:1]))
        if not known or len(words) > known:
            break
    return found


def _named_before(text: str) -> list[str]:
    """'peanut and milk allergy', 'mujhe moongphali se allergy hai'."""
    found = []
    for part in reversed(_JOIN.split(text)):
        words = _FILL_END.sub("", f" {part.strip()}").split()
        known = next((n for n in (2, 1) if words[-n:] and _is_known(" ".join(words[-n:]))), 0)
        if not known:
            break
        found.append(" ".join(words[-known:]))
        if len(words) > known:
            break
    return found


def stated_allergens(text: str) -> list[str]:
    """Normalised allergens stated as a restriction. The model may add more, never fewer."""
    found: list[str] = []
    for sentence in re.findall(r"[^.!?;\n]+[.!?;\n]?", _fold(text)):
        for match in re.finditer(r"allerg|intoleran", sentence):
            before, after = sentence[: match.start()], sentence[match.end() :]
            if _NOT_ALLERGIC.search(before) or _NEGATED_AFTER.search(after):
                continue
            found += _named_after(after) or _named_before(before)
        if not sentence.endswith("?"):  # "why is there no fish?" is not a restriction
            for pattern in _AVOID:
                for match in pattern.finditer(sentence):
                    found += [p.removeprefix("no ") for p in _JOIN.split(match[1])]
    return normalise_allergens(found)


# --- Spending limit ---

_AMOUNT = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*)(?![\d.])\s*(k\b)?"
_NOT_MONEY = r"(?!\s*-?\s*(?:min|hour|hr|km|people|person|star|kcal|cal|%|piece|plate|dish|item))"
_LIMITS = [
    re.compile(
        r"\b(?:under|below|within|up ?to|max(?:imum)?|(?<!not )(?<!no )less than|at most|"
        r"(?:not|no) more than|budget|limit)\s*(?:is|of|to|=|:|ab|now)?\s*" + _AMOUNT + _NOT_MONEY
    ),
    re.compile(
        _AMOUNT + r"\s*(?:₹|rs\.?|rupees?|rupaye|rupay|rupaiya)?\s*"
        r"(?:se kam|ke andar|ke under|ke neeche|tak\b|ka budget|budget|max\b)"
    ),
]
_PER_ITEM = re.compile(r"\b(?:each|per|apiece|har)\b")
_MIN_LIMIT = 50  # smaller numbers are spice levels or quantities


def stated_max_total(text: str) -> int | None:
    """The limit for the whole order, or None. "Under 200 each" is a dish price, not a limit."""
    folded = _fold(text)
    if _PER_ITEM.search(folded):
        return None
    found = []
    for pattern in _LIMITS:
        for match in pattern.finditer(folded):
            amount = int(match[1].replace(",", "")) * (1000 if match[2] else 1)
            if _MIN_LIMIT <= amount <= MAX_BUDGET:
                found.append((match.start(), amount))
    return max(found)[1] if found else None


def mentions_number(text: str, number: int) -> bool:
    """Whole numbers only: 300 is not in "1300"."""
    return str(number) in re.findall(r"\d+", text.replace(",", ""))
