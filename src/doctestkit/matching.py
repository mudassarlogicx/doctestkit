"""Conservative normalization: no fuzzy matching or inferred equivalence."""
from __future__ import annotations
import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()

def date_value(value):
    if not isinstance(value, str):
        return None
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date().isoformat()
        except ValueError:
            pass
    return None

DECIMAL_PATTERN = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"

def decimal_value(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        token = str(value)
    elif isinstance(value, str):
        token = value.strip()
    else:
        return None
    if not re.fullmatch(DECIMAL_PATTERN, token, re.ASCII):
        return None
    try:
        return Decimal(token.replace(",", ""))
    except InvalidOperation:
        return None

def matches(expected, actual, matcher: str) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if matcher == "exact":
        return type(expected) is type(actual) and expected == actual
    if matcher == "text":
        return isinstance(expected, str) and isinstance(actual, str) and norm(expected) == norm(actual)
    if matcher == "date":
        a, b = date_value(expected), date_value(actual)
        return a is not None and a == b
    if matcher == "decimal":
        a, b = decimal_value(expected), decimal_value(actual)
        return a is not None and a == b
    raise ValueError("unknown matcher")

def evidence_contains(value, quote: str, matcher: str) -> bool:
    if value is None:
        return False
    if matcher == "date":
        tokens = re.findall(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]+ \d{4}|[A-Za-z]+ \d{1,2}, \d{4})\b", " ".join(quote.split()))
        return any(matches(value, t, matcher) for t in tokens)
    if matcher == "decimal":
        tokens = re.findall(r"(?<![\w.,+-])" + DECIMAL_PATTERN + r"(?![\w.,])", quote, re.ASCII)
        return any(matches(value, t, matcher) for t in tokens)
    # Whole-word boundaries avoid accepting ID-10 in ID-100 and 'Ann' in 'Anna'.
    needle = norm(str(value))
    return bool(needle and re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", norm(quote)))

def quote_exists(quote: str, page: str) -> bool:
    # Ignore PDF whitespace and Unicode compatibility forms, preserve case.
    q = " ".join(unicodedata.normalize("NFKC", quote).split())
    p = " ".join(unicodedata.normalize("NFKC", page).split())
    if not q:
        return False
    left = r"(?<!\w)" if q[0].isalnum() else ""
    right = r"(?!\w)" if q[-1].isalnum() else ""
    return re.search(left + re.escape(q) + right, p) is not None
