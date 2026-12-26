"""Which foods a message ties to a bad reaction: "peanuts put me in hospital", "badam se khujli".

A message is cut into short thoughts. A thought with a reaction in it gives the foods named in it,
or in the thought next to it. When in doubt the food counts: one dish less is better than harm.
"""

import re

from app.services.normalise import allergen_words

# A new thought starts here, so a wish next to it is not read as an allergy.
_CAUSE = r"because|cause|coz|cuz|since|kyunki|kyuki|kyonki"
_THOUGHT = re.compile(
    rf"([.!?;\n]+|,|:|\(|\)|\s[-–—]+\s|\b(?:{_CAUSE}|but|however|although|though|lekin|magar|isliye|"
    r"please|pls|plz|chahiye|mangwa\w*|dikhao|khilao|order|i want|i'd like|i would like|instead|"
    r"(?:get|give|bring|show|find) me(?!\s+(?:\w+\s+){0,4}(?:hives|rash|itch|sick|ill|react|allerg|"
    r"stomach|pain|cramp|swell|trouble|problem|migraine|nausea|diarr|headache|blister))|"
    r"so (?=i\b|we\b|no\b|get|give|can\b|could|let|keep|avoid|don't|skip|find|suggest|show|"
    r"make sure))\b)"
)

_BODY = r"(?:stomach|tummy|belly|gut|pet|tongue|lips?|face|throat|gala|eyes?|skin|mouth|head)"
_EAT = r"(?:eat|have|take|touch|consume|digest|tolerate|handle|process|stomach|swallow|be near)"
_NOT_HEAT = r"(?!.{0,12}(?:enough|spic|mirch|te+kh|tikh))"
# Bad in themselves, although some contain a "not".
_REFUSED = re.compile(
    rf"\b(?:can't|cannot|can not|couldn't|unable to)\s+(?:(?:even|really|safely|ever)\s+)?"
    rf"(?:{_EAT}|breathe)\b{_NOT_HEAT}"
    rf"|\b(?:must not|mustn't|shouldn't|should not|not allowed(?: to)?|not supposed to|"
    rf"forbidden to)\s+{_EAT}\b{_NOT_HEAT}"
    r"|\btold (?:me |us )?(?:not to|to avoid|to stay away)\b"
    r"|\b(?:doesn't|don't|does not|do not|didn't|never)\s+(?:agree with|suit|sit (?:well|right))\b"
    r"|\b(?:suit|hazam|pach\w*|digest|bardas?ht)\s+(?:nahi|nahin|nhi)\b"
    r"|\b(?:nahi|nahin|nhi)\s+(?:pach\w*|hazam|suit|kha (?:sak|pa)\w*)|\bkha (?:nahi|nahin) sak\w*"
    r"|\bmana (?:hai|kiya|kar)\b|\bparhez\b|\bsaans (?:nahi|ruk|phool|band)\w*"
    r"|\bnot good for (?:me|my)\b"
    r"|\b(?:doesn't|don't|does not|do not|never) (?:get (?:along|on)|mix|go down well)\b"
    r"|\b(?:stay|staying|keep|steer) (?:well )?(?:away|clear) (?:from|of)\b"
)
_REACTION = re.compile(
    r"\b(?:allerg\w*|intoleran\w*|anaphyla\w*|epi[ -]?pens?|hives|rash(?:es)?|itch\w*|swell\w*|"
    r"swoll\w*|puff\w* up|blister\w*|wheez\w*|breathless|chok(?:es?|ed|ing)|nause\w*|vomit\w*|"
    r"(?:throw\w*|threw) up|puk(?:es?|ed|ing)|diarr\w*|react(?:s|ed|ions?|ing)?|sensitiv\w*|"
    r"faint(?:s|ed)?|pass(?:ed|es)? out|migraines?|eczema|trigger\w*|flar\w+ up|"
    r"(?:break|breaks|broke|breaking|come|comes|came|brings? me|brought me) out in|"
    r"poison\w*|toxic|fatal|deadly|lethal|death sentence|inhalers?|asthma\w*|blotch\w*|"
    r"bloat\w*|cramp(?:s|ing)?|headaches?|heartburn|acidity|indigestion|spasms?|seizures?|dizz\w*|"
    r"airways?|(?:short|out) of breath|go(?:es)? (?:straight |right )?through me|"
    r"life[- ]threatening|near[- ]death|death (?:for|to) me|hospitali[sz]\w*|"
    r"(?:bad|dangerous|harmful|unsafe) (?:for|to) (?:me|my)\b|(?:trouble|difficulty) breathing|"
    r"kill\w* (?:me|us|him|her|them|my)\b|die[ds]?\b(?! (?:for|to)\b)|"
    rf"{_BODY}\s+(?:\w+\s+){{0,3}}?(?:clos\w*|tight\w*|shut\w*|burn\w*|hurt\w*|ach(?:es?|ing)|"
    r"cramp\w*|upset|tingl\w*|numb|block\w*|constrict\w*|pain\w*|red|kharab|dard|band|jal\w*|phool\w*)|"
    rf"(?:clos|tight|shut|upset|hurt|ruin|wreck|mess|numb)\w*\s+(?:up\s+)?my\s+{_BODY}|"
    rf"{_BODY}\s*(?:aches?|cramps?|pains?)|"
    # Being ill counts only when something causes it: "I am sick, get me soup" is not an allergy.
    r"(?:mak(?:es?|ing)|made|gets?|got|getting|feels?|felt|falls?|fell)\s+(?:[\w']+\s+){0,4}?"
    r"(?:sick|ill|unwell|terrible|awful|queasy)|(?:sick|ill|unwell) "
    r"(?:if|when\w*|after|from|every)|"
    r"(?:sick|ill)\s+(?:\w+\s+){1,3}make|"
    r"(?:puts?|land\w*|sen[dt]s?|took|takes?|end(?:s|ed)?|rush\w*|went|goes|go|gets?|got|was|were|"
    r"i'm|he's|she's|i'll be|"
    r"been|admit\w*|means?|trip|visits?|need(?:s|ed)?|call(?:s|ed)?)\s+(?:[\w']+\s+){0,5}?"
    r"(?:hospital|the er|emergency|icu|ambulance)|hospital (?:pahunch|bhej|le ja|ja|mein|admit)\w*|"
    r"khujli|khaaj|sujan|soo?j(?:an|ta|ti|te)\b|soo?j (?:ja|ga)\w*|ulti(?:yan|yaan)?|"
    r"chakk?ar|daa?ne (?:ho|nikal|aa)\w*|nuksaa?n|zeha?r|jaan (?:ja|nikal)\w*|mar ja\w*|"
    r"dum ghut\w*|(?:bimar|beemar|bimaar) (?:ho|pad|par|kar)\w*|tabi?yat\s+(?:\w+\s+)?"
    r"(?:kharab|bigad)\w*)"
)
_PROBLEM = re.compile(r"\b(?:problems?|issues?|trouble|dikkat|diqqat|takleef|taklif|pareshani)\b")
_COMPLAINT = re.compile(
    r"\b(?:order|deliver\w*|app|pay\w*|refund|quality|taste|cold|late|website|address|bill|price|"
    r"love|like)\b"
)

_FILL = (
    "a an any really ever have had has having get got getting make makes made give gives gave "
    "given cause causes caused me my us our known such been be longer actually in to the put sent "
    "is are am was severe bad food kind of type at all from with single serious"
).split()
_DENIED = re.compile(
    r"(?:\b(?:not|no|never|without|nor|zero|nobody|no one|none|nahi|nahin|koi|cannot)|n't)\s+"
    rf"(?:(?:{'|'.join(_FILL)})\s+)*$"
)
_DENIED_AFTER = re.compile(
    r"^\w*\s*(?:(?:bhi|hoti|hota|hote|ho|hui|hua)\s+)?(?:nahi|nahin|nhi|नहीं)\b(?!\s+(?:chahiye|dena))"
)

# Conditions that name a food without saying it.
_COELIAC = re.compile(r"\bco?eliacs?\b")

# Not a food, or a taste, when the grammar asks for a food that we do not know.
_NOT_FOOD = frozenset(
    "it its this that these those they them he she you we i me my your something anything "
    "everything nothing what which who food foods dish dishes meal khana khane spicy spice spices "
    "oily hot heat cold stress travel sun dust pollen smoke covid fever work hunger alcohol "
    "medicine the a an any some severe mild bad serious allergy allergic allergies koi kuch isse "
    "usse iss us is so very too much out up and or of to in on at days hours time mujhe mera mere "
    "meri hai have has".split()
)
_WORD = r"[a-z]+"
_LINK = (
    r"(?:mak(?:es?|ing)|made|gives?|gave|puts?|sen[dt]s?|kill\w*|causes?|caused|trigger\w*|"
    r"brings?|brought|leaves?|left|sets?)"
)
_UNKNOWN = [
    re.compile(rf"^\W*(?:(?:and|eating|any|even|all)\s+)*({_WORD}(?: {_WORD})?)\s+{_LINK}\b"),
    re.compile(
        rf"\b(?:from|to|with|by|eat|ate|eating|had|have|touch)\s+({_WORD}(?: {_WORD})?)\W*$"
    ),
    re.compile(rf"\b({_WORD})\s+(?:khane\s+)?(?:se|khake|khakar)\s"),
    re.compile(rf"\b(?:a|an|have|got)\s+({_WORD})\s+(?:allerg|intoleran)"),
]


def _foods(thought: str) -> list[str]:
    excluded = re.compile(r"\bnot (?:to )?$")
    return [word for word, at in allergen_words(thought) if not excluded.search(thought[:at])]


def _only_foods(thought: str) -> bool:
    """A further part of a list, as in "peanuts, cashews and milk make me sick"."""
    rest = thought
    for word, _ in allergen_words(thought):
        rest = rest.replace(word, " ", 1)
    return rest != thought and not re.sub(r"\b(?:and|or|aur|ya|also|even|i|like)\b|\W", "", rest)


def _reacts(thought: str, ended_by: str, question: bool) -> bool:
    if question and not re.search(r"\b(?:i|i'm|me|my|we|us|mujhe|mere|meri|hame|hume)\b", thought):
        return False  # "do prawns cause hives?"
    if _REFUSED.search(thought):
        return True
    found = list(_REACTION.finditer(thought))
    if not _COMPLAINT.search(thought + ended_by):  # "a problem with my egg biryani order"
        found += _PROBLEM.finditer(thought)
    return any(
        not _DENIED.search(thought[: m.start()]) and not _DENIED_AFTER.search(thought[m.end() :])
        for m in found
    )


def _unknown(thought: str) -> list[str]:
    for pattern in _UNKNOWN:
        if match := pattern.search(thought):
            names = [w for w in match[1].split() if w not in _NOT_FOOD]
            if names and len(names) == len(match[1].split()):
                return [match[1]]
            if names and match[1].endswith(names[-1]):
                return [names[-1]]
    return []


def foods_with_a_reaction(text: str) -> list[str]:
    """Foods, as written, that the message links to a bad reaction. `text` is already folded."""
    parts = _THOUGHT.split(text)
    thoughts, marks = parts[::2], [*parts[1::2], ""]
    found: list[str] = []
    for i, thought in enumerate(thoughts):
        for match in _COELIAC.finditer(thought):
            if not _DENIED.search(thought[: match.start()]):
                found.append("gluten")
        sentence_end = next((m for m in marks[i:] if re.search(r"[.!?;]", m)), "")
        if not _reacts(thought, marks[i], "?" in sentence_end):
            continue
        near = _foods(thought)
        if near:
            for step in (-1, 1):
                j = i + step
                while (
                    0 <= j < len(thoughts)
                    and marks[min(j, j - step)] == ","
                    and _only_foods(thoughts[j])
                ):
                    near += _foods(thoughts[j])
                    j += step
        else:
            near = _unknown(f"{thought.strip()} ")
        if not near:
            # "I swell up, if I eat egg", then "I love peanuts, but they give me hives".
            following = thoughts[i + 1] if i + 1 < len(thoughts) else ""
            if re.search(_CAUSE, marks[i]) or re.match(
                r"\s*(?:if|when\w*|after|agar|jab)\b", following
            ):
                near = _foods(following)
            if not near:
                before = next((t for t in reversed(thoughts[:i]) if t.strip()), "")
                near = _foods(before)
        found += near
    return found
