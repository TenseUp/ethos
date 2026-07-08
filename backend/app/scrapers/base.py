"""Shared types for marketplace HTML parsers.

Important architectural note: these parsers never make network requests
themselves. The extension fetches marketplace search pages from the user's
own browser (see extension/content.js) and posts the raw HTML here to be
parsed. This is deliberate for reliability:

  - No server-side IP pool to get rate-limited or banned.
  - No need to fight anti-bot/anti-scraping systems — the request looks
    exactly like a real user because it is one.
  - No proxy infrastructure to maintain.

The tradeoff is that parsers must be resilient to marketplaces changing their
DOM/class names — see PARSER_VERSION and the fallback selector lists in each
parser. When a parser's selectors stop matching, it should degrade to
"no listings found" rather than raise, so one broken marketplace doesn't take
down comparisons against the others.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedListing:
    marketplace: str
    url: str
    title: str
    price: float | None
    currency: str
    rating: float | None
    review_count: int | None
    image_url: str | None


class ParserError(Exception):
    """Raised when a parser cannot extract any listings — caller should treat
    the marketplace as unavailable for this query, not fail the whole request.
    """
