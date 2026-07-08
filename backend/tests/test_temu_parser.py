from pathlib import Path

import pytest

from app.scrapers import temu_parser
from app.scrapers.base import ParserError

FIXTURE = (Path(__file__).parent / "fixtures" / "temu_search.html").read_text()


def test_parses_both_hydration_listings():
    listings = temu_parser.parse_search_results(FIXTURE)
    assert len(listings) == 2


def test_price_converted_from_cents_under_ten_dollars():
    # Regression: a magnitude-based ("divide only if > 1000") heuristic here
    # previously left sub-$10 prices uncorrected (899 -> $899 instead of $8.99).
    listings = temu_parser.parse_search_results(FIXTURE)
    charger = next(l for l in listings if "Charger" in l.title)
    assert charger.price == 8.99
    assert charger.rating == 4.4
    assert charger.review_count == 310


def test_alternate_key_schema_still_detected():
    # Regression: a node using goods_name/salePrice (rather than title/price)
    # was previously not recognized as a product at all and silently dropped.
    listings = temu_parser.parse_search_results(FIXTURE)
    bottle = next(l for l in listings if "Bottle" in l.title)
    assert bottle.price == 12.99
    assert bottle.rating == 4.1
    assert bottle.review_count == 88


def test_raises_parser_error_when_nothing_extractable():
    with pytest.raises(ParserError):
        temu_parser.parse_search_results("<html><body>empty page</body></html>")
