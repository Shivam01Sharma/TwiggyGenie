"""The last check on Genie's own words: no dish the user cannot eat may be offered.

Tools already refuse to add such a dish. A model can still name one from memory, so every sentence
is read by code before it is shown. A sentence that names an unsafe dish without saying that the
user cannot have it is replaced by the reason, in the same words the server uses.
"""

import re
from collections.abc import Callable, Iterable
from typing import Any

from app.services.normalise import allergen_words

Tokens = tuple[str, ...]

_SIZE = re.compile(r"\s*\((?:Regular|Large|Combo|Special)\)$", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.!?।]+(?=\s)|\n")
# "I can't offer X, but Y is great": the refusal is about X only.
_TURNS = re.compile(
    r"[;–—]|\s-\s|\b(?:but|however|instead(?! of)|lekin|magar|try|how about|what about|maybe|"
    r"perhaps|consider|would you|shall i|should i|do you want|you could|you can(?!not|'t))\b"
)
_REFUSAL = re.compile(
    r"(?:\b(?:cannot|can not|unable to|must not|not)|n't)\s+(?:\w+\s+){0,2}?(?:offer|order|"
    r"suggest|recommend|add|added|serve|give|include|eat|safe|suitable|allowed|an option|"
    r"available|possible|vegan|vegetarian|veg|jain|fit|match|work for)\b"
    r"|(?:\bcannot|\bcan't) have\b"
    r"|(?:n't|\bnot) (?:have|find|see)\b(?! (?:to|(?:a |any\w* )?better))"
    r"|\b(?:because of|due to|given) your\b"
    r"|\b(?:unsafe|unavailable|blocked|off[- ]limits|ruled out|avoid\w*|instead of|against your|"
    r"conflicts?|removed?|(?:left|leave|leaving) (?:\w+ )?out|nahi|nahin|hata\w*|"
    r"mat (?:lo|lena|khao))\b"
)
_WHY_NOT = re.compile(r"\b(?:why (?:not|don't)|kyun? na\w*|don't (?:miss|skip|avoid))\b")
_ABOUT_IT = re.compile(r"\b(?:it|it's|its|this|that|they|them|isse|iska|ise|ye|yeh)\b")


def base_name(name: str) -> str:
    return _SIZE.sub("", name)


def _tokens(text: str) -> list[str]:
    """Words, and punctuation as a token of its own. Markdown marks and hyphens do not count."""
    found = re.findall(r"[^\W_]+|[^\w\s*]", text.casefold().replace("-", " "))
    return [w[:-1] if len(w) > 3 and w.endswith("s") and w[-2] != "s" else w for w in found]


def _parts(name: Tokens) -> list[Tokens]:
    """The name and its endings of two words or more: "chicken biryani" without "Hyderabadi"."""
    return [name[i:] for i in range(max(1, len(name) - 1))]


class DishWords:
    """The dishes one user can and cannot have, by name."""

    def __init__(self, dishes: Iterable[dict[str, Any]], reasons: Callable[[dict], list[str]]):
        self.safe: dict[Tokens, str] = {}
        self.unsafe: dict[Tokens, str] = {}  # name -> why not
        self.names: dict[Tokens, str] = {}
        for dish in dishes:
            name = base_name(dish["name"])
            key = tuple(_tokens(name))
            self.names[key] = name
            if why := reasons({**dish, "name": name}):
                self.unsafe[key] = " ".join(why)
        safe = {key for key in self.names if key not in self.unsafe}
        for key in safe:
            self.safe |= {part: self.names[key] for part in _parts(key)}
        for key, why in list(self.unsafe.items()):
            for part in _parts(key):
                if part not in self.safe:  # "fried rice" is also a dish the user can have
                    self.unsafe.setdefault(part, why)
        self._longest = max(map(len, self.names), default=0)

    def find(self, text: str) -> tuple[list[str], list[str]]:
        """Names of safe dishes in the text, and the reasons against the unsafe ones."""
        tokens, safe, unsafe, i = _tokens(text), [], [], 0
        while i < len(tokens):
            for size in range(min(self._longest, len(tokens) - i), 0, -1):
                key = tuple(tokens[i : i + size])
                if key in self.unsafe:
                    unsafe.append(self.unsafe[key])
                elif key in self.safe:
                    safe.append(self.safe[key])
                else:
                    continue
                i += size - 1
                break
            i += 1
        return safe, unsafe


def _refuses(clause: str) -> bool:
    if _WHY_NOT.search(clause):
        return False
    if _REFUSAL.search(clause):
        return True
    contains = re.search(r"\bcontains?\b(.*)", clause)
    offer = re.search(r"₹|\brs\b|\?", clause)
    return bool(contains and allergen_words(contains[1]) and not offer)


class SafeSpeech:
    """Lets a reply through sentence by sentence, as it is written."""

    def __init__(self, dishes: DishWords, already_ordered: Iterable[str] = ()):
        self.dishes = dishes
        self._held = ""
        self._said: set[str] = set()
        self._replaced = False  # the sentence before was
        # An order that exists may be named, whatever the user avoids by now.
        self._ordered = {tuple(_tokens(base_name(name))) for name in already_ordered}

    def feed(self, piece: str) -> str:
        """What can be shown now. The rest waits for the end of its sentence."""
        if not self.dishes.unsafe:
            return piece
        self._held += piece
        shown, start = "", 0
        for match in _SENTENCE_END.finditer(self._held):
            shown += self._check(self._held[start : match.end()])
            start = match.end()
        self._held = self._held[start:]
        return shown

    def end(self) -> str:
        rest, self._held = self._held, ""
        return self._check(rest)

    def _check(self, sentence: str) -> str:
        text = sentence.replace("’", "'").casefold()
        safe, against = [], []
        for clause in _TURNS.split(text):
            fine, unsafe = self.dishes.find(clause)
            safe += fine
            if unsafe and not _refuses(clause):
                against += unsafe
        if self._ordered and any(
            set(self._windows(text, len(name))) & {name} for name in self._ordered
        ):
            against = []
        about_it = self._replaced and not safe and _ABOUT_IT.search(text)
        if not against and not about_it:
            self._replaced = self._replaced and not sentence.strip()
            return sentence
        self._replaced = True
        new = [why for why in dict.fromkeys(against) if why not in self._said]
        self._said.update(new)
        if safe and against:
            new.append(f"You can have {', '.join(dict.fromkeys(safe))}.")
        start = sentence[: len(sentence) - len(sentence.lstrip())]
        return f"{start}{' '.join(new)}{chr(10) if sentence.endswith(chr(10)) else ''}"

    @staticmethod
    def _windows(text: str, size: int) -> list[Tokens]:
        tokens = _tokens(text)
        return [tuple(tokens[i : i + size]) for i in range(len(tokens) - size + 1)]
