"""What the user's own words mean, decided by code and never by the model.

Four questions: is this message a clear yes, and which allergies, spending limit and quantity does
it state. When in doubt: not a yes, yes to the allergy, and no quantity.
"""

import re
import unicodedata

from app.agent.reactions import foods_with_a_reaction
from app.schemas import MAX_BUDGET
from app.services.normalise import (
    VEGAN,
    VEGAN_WORDS,
    normalise_allergens,
    unverified_allergens,
)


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
    "order kar do", "order kar", "kar do", "kardo", "kar dijiye", "kar dena", "kar de",
    "krdo", "kr do", "mangwa do", "manga do", "de do", "कर दो", "कर दीजिए",
)  # fmt: skip
# Allowed next to a yes, but not a yes alone ("ok", "looks good", "theek hai" are ambiguous).
_FILLER = (
    "ok okay ji ha please pls plz the it this that my order now go ahead place kar karo de "
    "dijiye dena hai sab bhai yaar thanks thx looks good great perfect fine correct right theek "
    "thik all kr done जी ठीक है"
).split()
_ALLOWED = {*_YES, *_FILLER}
# Longest first, so "place the order" is not read as "place" plus something else.
_PHRASE = re.compile(
    rf"(?<!\S)(?:{'|'.join(sorted(map(re.escape, _YES_PHRASES), key=len, reverse=True))})(?!\S)"
)
_HARMLESS = re.compile(r"[.,!;:'\"\-–—()\s]|[👍👌🙏😊🙂😋✅❤️]")


def is_clear_yes(text: str) -> bool:
    """True only when every word belongs to a plain confirmation.

    An allow-list on purpose: any unknown word, digit, question mark or symbol ("yes but make it
    two", "yes?") means the user said something more than yes. Phrases are removed first and the
    rest is judged word by word: "do" is part of "kar do", but alone it is Hindi for "two".
    """
    plain = " ".join(_HARMLESS.sub(" ", re.sub(r"\bthank you\b", " ", _fold(text))).split())
    rest, phrases = _PHRASE.subn(" ", plain)
    words = rest.split()
    if any(word not in _ALLOWED for word in words):
        return False
    return phrases > 0 or any(word in _YES for word in words)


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
    r"jhinga|jhinge|kekda|machh?li|ande|"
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


_NOT_VEGAN = re.compile(
    r"\b(?:not|no|never|isn't|aren't|non|nahi)[\s-]+(?:\w+\s+)?$"
    r"|\b(?:is|are) (?:this|that|it|the\b.*)\s*$"
)


def _wants_vegan(sentence: str) -> bool:
    return any(
        not _NOT_VEGAN.search(sentence[: m.start()])
        and not _NEGATED_AFTER.search(sentence[m.end() :])
        for m in VEGAN_WORDS.finditer(sentence)
    )


def stated_allergens(text: str) -> list[str]:
    """Normalised allergens stated as a restriction. The model may add more, never fewer."""
    found = foods_with_a_reaction(_fold(text))
    for sentence in re.findall(r"[^.!?;\n]+[.!?;\n]?", _fold(text)):
        if _wants_vegan(sentence):
            found.append(VEGAN)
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


# --- Language ---

# Everyday Hindi words in Latin letters that are not also English words.
_HINDI = frozenset(
    "hai hain haan nahi nahin mujhe mera meri mere kuch kya kaise kitna kitne kahan bhai yaar "
    "chahiye mangwa mangwao manga kar karo kardo karna krdo dena dijiye wala wali acha accha theek "
    "thik bhi aur ka ki ke ko se mein aaj abhi jaldi khana khane teekha tikha kam zyada bina sasta "
    "ek teen chaar batao dikhao wapas ruko".split()
)


def reply_language(text: str) -> str:
    if re.search(r"[\u0900-\u097f]", text):
        return "Hindi in Devanagari script"
    if _HINDI & set(re.findall(r"[a-z]+", _fold(text))):
        return "Hinglish (Hindi in Latin letters)"
    return "English, unless the message itself is in another language"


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


# --- Quantity ---

_COUNTS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}  # fmt: skip
# "do" and "char" are also English words, so Hindi numbers count only in clearly Hindi phrases.
_HINDI_COUNTS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5, "chhe": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10,
}  # fmt: skip
# At the start of a message "do" is a number only if English could not go on like this.
_HINDI_N = (
    r"(do(?! (?:you|we|they|i|it|not|the|this|that|a|an|your|as|whatever|something|anything|"
    r"please|let|me|order|have|kar|na|de|give)\b)|"
    rf"{'|'.join(c for c in _HINDI_COUNTS if c != 'do')})\b"
)
# Written as digits first, so that every pattern below knows them.
_HALF_DOZEN = re.compile(r"\b(?:half (?:a )?|aadha )(?:dozen|darjan|darzan)\b")
_DOZENS = re.compile(
    rf"\b(?:(an?|\d|{'|'.join([*_COUNTS, *_HINDI_COUNTS])}) )?(?:dozen|darjan|darzan)\b"
)
_COUPLE = re.compile(r"\b(?:a )?(?:couple|pair) of\b|\ba couple\b")
_N = rf"(\d{{1,2}}|{'|'.join(_COUNTS)})\b"
_ANY_N = rf"(\d{{1,2}}|{'|'.join([*_COUNTS, *_HINDI_COUNTS])})\b"
_NOT_FOOD = (
    r"option|question|thing|moment|sec|minute|time\b|idea|suggestion|place|restaurant|friend|guest|"
    r"kid|us\b|log\b|dost|baar|baat|kaam|cheez|din\b|jagah|chance|try\b"
)
# Numbers that measure something else: time, money, people, ratings; and "one more option".
_NOT_A_COUNT = (
    r"(?!\s*(?:[.,:/%₹-]\s*\d|%|₹|-?\s*(?:min|hour|hr|day|week|km|rs\b|inr|rupee|rupay|k\b|hundred|"
    r"thousand|people|person|star|am\b|pm\b|more\b|aur\b|other\b|that\b|which\b|with\b|under\b|"
    rf"of (?:the|your|my)\b|{_NOT_FOOD})))"
)
_UNIT = r"(?:x\b|plates?|portions?|pieces?|pcs|servings?|of (?:them|it|those|these|each)\b)"
_VERB = r"(?:order|get|want|need|send|add|buy|bring|take|have|give)"
_HINDI_VERB = r"(?:kar|kr|kardo|krdo|karo|mangwa\w*|manga\w*|bhej\w*|de|dena|chahiye)\b"
_QUANTITIES = [
    re.compile(rf"\bmake (?:it|that|this|them) {_N}{_NOT_A_COUNT}"),
    re.compile(rf"\b{_VERB}(?: me| us)?(?: just| only)? {_N}{_NOT_A_COUNT}"),
    re.compile(rf"\b(?:just|only) {_N}{_NOT_A_COUNT}"),
    re.compile(rf"^(?:i'll have |i want )?{_N}{_NOT_A_COUNT}(?=\s+[a-z])"),
    re.compile(rf"(?<![\d.₹])\b{_ANY_N}\s*{_UNIT}"),
    re.compile(rf"(?<![\d.₹])\b{_ANY_N}{_NOT_A_COUNT} (?:[a-z]+ ){{0,4}}?{_HINDI_VERB}"),
    # "teen biryani", "mujhe do dosa": at the start, unless "do" is the English word.
    re.compile(
        rf"^(?:(?:mujhe|mujhko|hume|hamein|humko|bhai|yaar|haan|ji|acha|accha|aaj) )*{_HINDI_N}"
        rf"{_NOT_A_COUNT}(?= [a-z])"
    ),
    re.compile(rf"\b(?:ke|mere|hamare|humare|apne|sabke) liye {_ANY_N}{_NOT_A_COUNT}"),
    # A second dish with its own number: "two dosas and one vada".
    re.compile(rf"(?:,|\band|\bplus|\+) ?{_N}{_NOT_A_COUNT}(?= [a-z])"),
    re.compile(rf"\baur {_HINDI_N}{_NOT_A_COUNT}(?= [a-z])"),
]
_MORE = re.compile(
    rf"(?<![\d.₹])\b{_ANY_N} (?:more|aur|extra)\b"
    rf"(?! (?:{_NOT_FOOD}|than\b|min|hour|people|person))"
)


def _count(word: str) -> int:
    return int(word) if word.isdigit() else (_COUNTS | _HINDI_COUNTS)[word]


def _with_digits(text: str) -> str:
    """ "half a dozen samosas" as "6 samosas"."""
    folded = _COUPLE.sub("2", _HALF_DOZEN.sub("6", " ".join(_fold(text).split())))
    return _DOZENS.sub(
        lambda m: str(12 * (1 if m[1] in (None, "a", "an") else _count(m[1]))), folded
    )


def stated_more(text: str) -> int | None:
    """How many on top of what is there: "one more", "do aur"."""
    found = {_count(m[1]) for m in _MORE.finditer(_with_digits(text))}
    return found.pop() if len(found) == 1 else None


def stated_quantity(text: str) -> int | None:
    """How many the user wants, or None. Two different numbers belong to two dishes: also None."""
    folded = _with_digits(text)
    found = {_count(m[1]) for pattern in [*_QUANTITIES, _MORE] for m in pattern.finditer(folded)}
    count = found.pop() if len(found) == 1 else 0
    return count if 1 <= count <= 50 else None


def mentions_number(text: str, number: int) -> bool:
    """Whole numbers only: 300 is not in "1300"."""
    return str(number) in re.findall(r"\d+", text.replace(",", ""))
