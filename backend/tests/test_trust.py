from app.scoring.trust import SellerSignals, score_seller


def test_perfect_rating_thin_reviews_scores_low():
    result = score_seller(SellerSignals(rating=5.0, review_count=2))
    assert result.score < 0.5
    assert any("reviews" in r for r in result.reasons)


def test_strong_rating_deep_reviews_scores_high():
    result = score_seller(SellerSignals(rating=4.6, review_count=2000))
    assert result.score > 0.7


def test_no_reviews_scores_zero():
    result = score_seller(SellerSignals(rating=0.0, review_count=0))
    assert result.score == 0.0
    assert "no reviews — unverifiable" in result.reasons


def test_thin_reviews_beats_thinner_reviews_at_same_rating():
    thin = score_seller(SellerSignals(rating=4.8, review_count=5))
    thinner = score_seller(SellerSignals(rating=4.8, review_count=1))
    assert thin.score > thinner.score


def test_secondary_signals_cannot_rescue_thin_reviews():
    # Even with a great return policy and old storefront, a rating backed by
    # almost no reviews should not be pushed to a high trust score.
    result = score_seller(
        SellerSignals(
            rating=5.0,
            review_count=1,
            seller_age_days=1000,
            has_return_policy=True,
            shipping_days_estimate=3,
        )
    )
    assert result.score < 0.6


def test_new_storefront_flagged():
    result = score_seller(
        SellerSignals(rating=4.5, review_count=100, seller_age_days=10, has_return_policy=True)
    )
    assert any("recently" in r for r in result.reasons)


def test_long_shipping_flagged():
    result = score_seller(
        SellerSignals(rating=4.5, review_count=100, shipping_days_estimate=35)
    )
    assert any("shipping" in r for r in result.reasons)
