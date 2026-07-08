"""Combine trust scores across matched listings into a ranked recommendation.

Design goal (per product spec): never let "cheap" pass as "good deal" on its
own. A listing that's far below the cluster's median price is a signal to
scrutinize, not a reason to rank it first — counterfeits and bait-and-switch
listings are disproportionately the cheapest ones in a matched cluster.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from app.scoring.trust import SellerSignals, TrustResult, score_seller

MIN_TRUST_SCORE = 0.35  # below this, a listing is excluded from recommendations
PRICE_ANOMALY_RATIO = 0.5  # price below 50% of cluster median triggers a flag


@dataclass(frozen=True)
class Listing:
    marketplace: str
    url: str
    title: str
    price: float
    currency: str
    seller: SellerSignals


@dataclass(frozen=True)
class RankedListing:
    listing: Listing
    trust: TrustResult
    price_flag: str | None
    value_rank_score: float


@dataclass(frozen=True)
class RankingResult:
    ranked: list[RankedListing] = field(default_factory=list)
    excluded: list[tuple[Listing, TrustResult]] = field(default_factory=list)


def rank_listings(listings: list[Listing]) -> RankingResult:
    # Defense in depth: a listing with no real price (0 or negative — e.g. a
    # parser bug, or an upstream caller that fabricated a placeholder) must
    # never enter the median/ranking math, since a bogus 0 silently drags the
    # cluster median down and corrupts the price-anomaly check for every
    # other listing. Callers should already filter these out (see
    # routers/search.py), but this module shouldn't rely on that alone.
    listings = [l for l in listings if l.price > 0]
    if not listings:
        return RankingResult()

    prices = [l.price for l in listings]
    price_median = median(prices)

    ranked: list[RankedListing] = []
    excluded: list[tuple[Listing, TrustResult]] = []

    for listing in listings:
        trust = score_seller(listing.seller)

        if trust.score < MIN_TRUST_SCORE:
            excluded.append((listing, trust))
            continue

        price_flag = None
        if price_median > 0 and listing.price < price_median * PRICE_ANOMALY_RATIO:
            price_flag = (
                f"priced well below similar listings (median {price_median:.2f} "
                f"{listing.currency}) — verify authenticity before buying"
            )

        # Value score rewards trust heavily and price secondarily, and applies
        # a penalty (not exclusion) for anomalously cheap listings so they can
        # still surface but never outrank a comparably-priced trusted one.
        #
        # trust.confidence (how much review volume backs the trust score —
        # see scoring/trust.py) must also gate the price bonus: without it, a
        # listing that clears MIN_TRUST_SCORE on thin evidence (e.g. 4.9★
        # from 8 reviews) but happens to be cheap could out-rank a listing
        # with 1,500 reviews purely on price. A capped 2x price multiplier
        # is enough to flip that ordering unless confidence discounts it —
        # discovered by test_reliable_but_pricier_listing_ranks_above_
        # suspiciously_cheap_one, which failed against the un-gated formula.
        price_component = price_median / listing.price if listing.price > 0 else 0.0
        anomaly_penalty = 0.6 if price_flag else 1.0
        confidence_gate = 0.5 + 0.5 * trust.confidence
        value_rank_score = (
            (trust.score ** 2) * min(price_component, 2.0) * anomaly_penalty * confidence_gate
        )

        ranked.append(
            RankedListing(
                listing=listing,
                trust=trust,
                price_flag=price_flag,
                value_rank_score=round(value_rank_score, 4),
            )
        )

    ranked.sort(key=lambda r: r.value_rank_score, reverse=True)
    return RankingResult(ranked=ranked, excluded=excluded)
