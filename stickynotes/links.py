"""Clickable-link detection (pure text helpers)."""
from .constants import URL_RE


def trim_url(url):
    """Strip trailing punctuation and unbalanced closing parentheses."""
    while url and url[-1] in ".,;:!?":
        url = url[:-1]
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1]
        while url and url[-1] in ".,;:!?":
            url = url[:-1]
    return url


def find_links(text):
    """[(start, end, url)] for every link in the text, trailing punctuation excluded."""
    out = []
    for m in URL_RE.finditer(text):
        url = trim_url(m.group(0))
        if url and url not in ("http://", "https://", "www."):
            out.append((m.start(), m.start() + len(url), url))
    return out


def link_range_at(link_ranges, offset):
    """The (start, end) range containing the offset, or None."""
    for s, e in link_ranges:
        if s <= offset < e:
            return (s, e)
    return None


def normalize_url(url):
    """Add a scheme to bare 'www.' links."""
    return url if url.startswith(("http://", "https://")) else "https://" + url
