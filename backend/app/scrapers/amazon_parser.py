"""Parses Amazon search-results HTML (fetched client-side by the extension)
into ParsedListing objects.

Amazon's search result DOM changes periodically and varies by locale/experiment
bucket, so every field extraction tries multiple selector strategies in order
and simply omits the field (rather than raising) if none match. A listing
missing price/rating is still returned — the ranking layer treats missing
trust signals conservatively (see scoring/trust.py) rather than the parser
having to guess.
"""

from __future__ import annotations

import re

from app.scrapers import htmltree
from app.scrapers.base import ParsedListing, ParserError

_PRICE_RE = re.compile(r"[\d,]+\.?\d*")


def _parse_price(text: str) -> float | None:
    match = _PRICE_RE.search(text.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group())
    except ValueError:
        return None


def _parse_rating(text: str) -> float | None:
    # e.g. "4.5 out of 5 stars"
    match = re.search(r"(\d+\.?\d*)\s*out of", text)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def _parse_review_count(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def _find_h2_span(card: htmltree.Element) -> htmltree.Element | None:
    h2 = card.find("h2")
    if h2 is None:
        return None
    span = h2.find("span")
    return span


def _find_h2_link(card: htmltree.Element) -> htmltree.Element | None:
    h2 = card.find("h2")
    if h2 is not None:
        link = h2.find("a")
        if link is not None:
            return link
    return card.find("a", class_contains="a-link-normal")


def parse_search_results(html: str, max_results: int = 10) -> list[ParsedListing]:
    root = htmltree.parse(html)

    # Amazon marks each search result card with data-component-type="s-search-result".
    cards = root.find_all("div", attr_predicate=lambda a: a.get("data-component-type") == "s-search-result")
    if not cards:
        # Fallback for layout variants that drop the data attribute.
        cards = root.find_all(
            "div",
            attr_predicate=lambda a: "data-asin" in a,
            class_contains="s-result-item",
        )

    if not cards:
        raise ParserError("no recognizable Amazon search result cards found")

    listings: list[ParsedListing] = []
    for card in cards[:max_results]:
        title_el = _find_h2_span(card)
        title = title_el.get_text(strip=True) if title_el else None

        link_el = _find_h2_link(card)
        href = link_el.get("href") if link_el else None
        url = f"https://www.amazon.com{href}" if href and href.startswith("/") else href

        if not title or not url:
            continue  # not enough to act on this card — skip, don't fabricate

        price_el = card.find("span", class_contains="a-price")
        price = None
        if price_el is not None:
            offscreen = price_el.find("span", class_contains="a-offscreen")
            if offscreen is not None:
                price = _parse_price(offscreen.get_text(strip=True))

        rating_el = card.find("span", class_contains="a-icon-alt")
        rating = _parse_rating(rating_el.get_text(strip=True)) if rating_el else None

        review_el = card.find("span", class_contains="s-underline-text")
        if review_el is None:
            review_el = card.find(
                "span",
                attr_predicate=lambda a: (a.get("aria-label") or "").endswith(("ratings", "rating")),
            )
        review_count = _parse_review_count(review_el.get_text(strip=True)) if review_el else None

        image_el = card.find("img", class_contains="s-image")
        image_url = image_el.get("src") if image_el else None

        listings.append(
            ParsedListing(
                marketplace="amazon",
                url=url,
                title=title,
                price=price,
                currency="USD",
                rating=rating,
                review_count=review_count,
                image_url=image_url,
            )
        )

    if not listings:
        raise ParserError("search result cards found but none had extractable title/url")

    return listings
