"""Parses Temu search-results HTML into ParsedListing objects.

Temu (like most modern React SPAs) renders results client-side, but ships the
initial data as an embedded JSON blob in a <script> tag for hydration —
that JSON is far more stable and far easier to parse reliably than the
rendered DOM, which is minified/obfuscated and changes across A/B tests.
This parser looks for that blob first and only falls back to best-effort DOM
selectors if it isn't found.

Because the extension fetches the page in the user's real browser (see
scrapers/base.py for why), we generally receive the same HTML a logged-in
user would see — including the hydration payload — rather than a stripped
server-rendered shell.
"""

from __future__ import annotations

import json
import re

from app.scrapers import htmltree
from app.scrapers.base import ParsedListing, ParserError

# Temu's hydration payload key has changed names historically; check a few.
_STATE_SCRIPT_PATTERNS = [
    re.compile(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\});", re.DOTALL),
    re.compile(r"window\.rawData\s*=\s*(\{.*?\});", re.DOTALL),
]


def _find_products_in_json(node: object, results: list[dict], depth: int = 0) -> None:
    """Walk the hydration JSON looking for objects that look like product
    listings (title/price/rating-shaped dicts), without assuming a fixed
    schema path — Temu's payload structure shifts often.
    """
    if depth > 12 or len(results) >= 30:
        return
    if isinstance(node, dict):
        keys = {k.lower() for k in node.keys()}
        title_keys = {"title", "goods_name", "name"}
        price_keys = {"price", "min_price", "saleprice", "sale_price"}
        looks_like_product = bool(keys & title_keys) and bool(keys & price_keys)
        if looks_like_product:
            results.append(node)
        for v in node.values():
            _find_products_in_json(v, results, depth + 1)
    elif isinstance(node, list):
        for item in node:
            _find_products_in_json(item, results, depth + 1)


def _extract_hydration_json(html: str) -> dict | None:
    for pattern in _STATE_SCRIPT_PATTERNS:
        match = pattern.search(html)
        if not match:
            continue
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
    return None


def _price_from_node(node: dict) -> float | None:
    # These fields are consistently integer cents in Temu's hydration payload
    # (e.g. 899 == $8.99). A magnitude-based guess ("divide only if > 1000")
    # is wrong for anything under $10.01 and was silently corrupting cheap
    # listings' prices — always convert, don't guess from size.
    for key in ("price", "min_price", "salePrice", "sale_price"):
        if key in node:
            try:
                return float(node[key]) / 100
            except (TypeError, ValueError):
                continue
    return None


def parse_search_results(html: str, max_results: int = 10) -> list[ParsedListing]:
    data = _extract_hydration_json(html)
    listings: list[ParsedListing] = []

    if data is not None:
        raw_products: list[dict] = []
        _find_products_in_json(data, raw_products)

        for node in raw_products[:max_results]:
            title = node.get("title") or node.get("goods_name")
            if not title:
                continue
            listings.append(
                ParsedListing(
                    marketplace="temu",
                    url=node.get("url") or node.get("link") or "",
                    title=title,
                    price=_price_from_node(node),
                    currency="USD",
                    rating=_safe_float(node.get("rating") or node.get("goods_score")),
                    review_count=_safe_int(node.get("review_count") or node.get("sales_tip")),
                    image_url=node.get("image") or node.get("thumb_url"),
                )
            )

    if not listings:
        # Fallback: best-effort DOM scrape, low confidence by design — Temu's
        # class names are hashed/minified and expected to break often.
        root = htmltree.parse(html)
        cards = root.find_all(
            "div",
            attr_predicate=lambda a: any(
                "goods" in v or "product-item" in v for v in [a.get("class", "")]
            ),
        )
        for card in cards[:max_results]:
            title_el = card.find(
                attr_predicate=lambda a: "title" in a.get("class", "")
            )
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            link_el = card.find("a", attr="href")
            listings.append(
                ParsedListing(
                    marketplace="temu",
                    url=link_el.get("href") if link_el else "",
                    title=title,
                    price=None,
                    currency="USD",
                    rating=None,
                    review_count=None,
                    image_url=None,
                )
            )

    if not listings:
        raise ParserError("no Temu listings extracted from hydration JSON or DOM fallback")

    return listings


def _safe_float(value: object) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _safe_int(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
