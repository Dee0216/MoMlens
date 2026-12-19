import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

_STOPWORDS = {
    "the", "and", "for", "was", "were", "that", "with", "what", "when", "which",
    "from", "this", "are", "have", "has", "had", "not", "but", "how", "why", "who",
}


def term_pattern(query):
    terms = {t for t in re.findall(r"\w{3,}", query.casefold()) if t not in _STOPWORDS}
    if not terms:
        return None
    alternatives = "|".join(sorted(map(re.escape, terms), key=len, reverse=True))
    return re.compile(rf"\b(?:{alternatives})\w*", re.IGNORECASE)


def _mark(text, pattern):
    if pattern is None:
        return escape(text)
    parts, position = [], 0
    for match in pattern.finditer(text):
        parts.append(escape(text[position : match.start()]))
        parts.append(f"<mark>{escape(match.group())}</mark>")
        position = match.end()
    parts.append(escape(text[position:]))
    return "".join(parts)


@register.simple_tag
def excerpt(text, query, width=320):
    """A window of `text` around the first matching word, with matches marked."""
    pattern = term_pattern(query)
    start = 0
    first = pattern.search(text) if pattern else None
    if first:
        start = max(0, first.start() - width // 3)
        start = text.rfind(" ", 0, start) + 1
    end = min(len(text), start + width)
    if end < len(text):
        cut = text.rfind(" ", start, end)
        end = cut if cut > start else end
    body = _mark(text[start:end].strip(), pattern)
    lead = "…" if start else ""
    trail = "…" if end < len(text) else ""
    return mark_safe(f"{lead}{body}{trail}")
