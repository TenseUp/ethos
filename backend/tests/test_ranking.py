from app.scoring.ranking import Listing, rank_listings
from app.scoring.trust import SellerSignals


def _listing(price: float, rating: float, review_count: int, marketplace="amazon") -> Listing:
    return Listing(
        marketplace=marketplace,
        url=f"https://example.com/{marketplace}-{price}",
        title="65W USB-C Fast Charger",
        price=price,
        currency="USD",
        seller=SellerSignals(rating=rating, review_count=review_count),
    )


def test_untrustworthy_cheap_listing_excluded():
    listings = [
        _listing(price=6.0, rating=5.0, review_count=1),  # cheap, no track record
        _listing(price=14.0, rating=4.6, review_count=2000, marketplace="ebay"),
    ]
    result = rank_listings(listings)
    excluded_urls = {l.url for l, _ in result.excluded}
    assert listings[0].url in excluded_urls
    assert result.ranked[0].listing.url == listings[1].url


def test_reliable_but_pricier_listing_ranks_above_suspiciously_cheap_one():
    listings = [
        _listing(price=5.0, rating=4.9, review_count=8),  # thin reviews, very cheap
        _listing(price=15.0, rating=4.7, review_count=1500, marketplace="ebay"),
    ]
    result = rank_listings(listings)
    assert result.ranked[0].listing.price == 15.0


def test_price_anomaly_flag_set_without_excluding():
    listings = [
        _listing(price=3.0, rating=4.2, review_count=60),  # trust ok, price is the outlier
        _listing(price=15.0, rating=4.2, review_count=60, marketplace="ebay"),
        _listing(price=16.0, rating=4.3, review_count=70, marketplace="walmart"),
    ]
    result = rank_listings(listings)
    flagged = [r for r in result.ranked if r.listing.price == 3.0]
    assert flagged and flagged[0].price_flag is not None


def test_empty_input_returns_empty_result():
    result = rank_listings([])
    assert result.ranked == []
    assert result.excluded == []


def test_zero_price_listing_excluded_and_does_not_skew_median():
    # Regression: a listing with an unknown/fabricated price of 0.0 (e.g. a
    # parser that couldn't extract a price) was previously entering the
    # median calculation used for price-anomaly detection, dragging it down
    # and corrupting comparisons for every other listing in the cluster.
    zero_price = _listing(price=0.0, rating=4.9, review_count=500)
    real = _listing(price=20.0, rating=4.5, review_count=300, marketplace="ebay")
    result = rank_listings([zero_price, real])
    ranked_urls = {r.listing.url for r in result.ranked}
    assert zero_price.url not in ranked_urls
    assert result.ranked[0].listing.url == real.url


def test_all_zero_price_input_returns_empty_without_crashing():
    result = rank_listings([_listing(price=0.0, rating=5.0, review_count=100)])
    assert result.ranked == []
