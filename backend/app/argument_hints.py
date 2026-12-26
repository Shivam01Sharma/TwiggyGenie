"""Help for an MCP client that sent an argument we do not have: which one was meant, or why not."""

import re
from collections.abc import Collection
from difflib import get_close_matches

_NOTES = re.compile(
    r"instruction|note|comment|remark|message|request|customi[sz]|preference|cooking"
)
_ADDRESS = re.compile(r"address|deliver|location|latitude|longitude|^lat$|^lng$|^lon$|pincode")
# Other names for our arguments. The first one that the tool has is meant.
_MEANINGS = (
    (r"^(?:qty|count|amount|number|num|units?|portions?|servings?|how_many)$", ("quantity",)),
    (r"allerg|avoid|exclude|intoleran", ("avoid_allergens", "exclude_allergens")),
    (r"budget|limit|max_(?:price|total|amount|cost)|spend", ("max_total", "max_price")),
    (r"confirm|preview|token", ("confirmation_id",)),
    (r"order", ("order_id",)),
    (r"restaurant|outlet|store|vendor", ("restaurant_id", "query")),
    (r"dish|item|product|food|menu|sku", ("dish_id", "query")),
    (r"^id$", ("dish_id", "order_id", "confirmation_id", "restaurant_id")),
    (r"search|text|keyword|^q$|name", ("query",)),
    (r"price|cost", ("max_price", "max_total")),
    (r"rating|stars", ("min_rating",)),
    (r"eta|time|minutes", ("max_eta_minutes",)),
    (r"spic|heat", ("min_spice",)),
    (r"^veg|diet", ("veg_only",)),
)


def explain_unknown(name: str, allowed: Collection[str]) -> str:
    """One sentence for the error. It never repeats the value, which can be private."""
    if not allowed:
        return "This tool takes no arguments."
    key = re.sub(r"(?<=[a-z])(?=[A-Z])|[\s-]+", "_", name.strip()).lower()
    if close := get_close_matches(key, allowed, n=1, cutoff=0.8):
        return f'Unknown argument. Use "{close[0]}".'
    if _NOTES.search(key):
        return "Notes to the kitchen are not supported. Tell the user, and leave this out."
    if _ADDRESS.search(key):
        return "The delivery address comes only from the user's profile. Leave this out."
    for pattern, names in _MEANINGS:
        if re.search(pattern, key) and (meant := next((n for n in names if n in allowed), None)):
            return f'Unknown argument. Use "{meant}".'
    return f"Unknown argument. This tool takes: {', '.join(allowed)}."
