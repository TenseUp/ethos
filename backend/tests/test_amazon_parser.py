from pathlib import Path

import pytest

from app.scrapers import amazon_parser
from app.scrapers.base import ParserError

FIXTURE = (Path(__file__).parent / "fixtures" / "amazon_search.html").read_text()


def test_parses_all_result_cards():
    listings = amazon_parser.parse_search_results(FIXTURE)
    assert len(listings) == 2


def test_extracts_price_rating_and_reviews():
    listings = amazon_parser.parse_search_results(FIXTURE)
    charger = next(l for l in listings if "Charger" in l.title)
    assert charger.price == 14.99
    assert charger.rating == 4.6
    assert charger.review_count == 2314
    assert charger.url == "https://www.amazon.com/dp/B000TEST01"


def test_raises_parser_error_on_unrecognized_html():
    with pytest.raises(ParserError):
        amazon_parser.parse_search_results("<html><body>no results here</body></html>")
