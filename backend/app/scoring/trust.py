"""Trust scoring for marketplace listings.

The core idea: a rating is only as good as the sample size behind it. A 5.0
average from 2 reviews is noise, not evidence. We use a Wilson score lower
bound (the same technique behind "best rated" sorts on Reddit/Amazon) so a
listing has to *earn* a high trust score with real review volume, not just a
lucky handful of 5-stars.

Price is deliberately kept out of this module. Trust score answers "should I
believe this seller", not "is this cheap" — those get combined one level up
in ranking.py so an unusually cheap listing can be flagged as a signal, not
laundered into a value score.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class SellerSignals:
    rating: float  # 0.0 - 5.0
    review_count: int
    seller_age_days: int | None = None  # None if unknown
    has_return_policy: bool | None = None  # None if unknown
    shipping_days_estimate: int | None = None  # None if unknown


@dataclass(frozen=True)
class TrustResult:
    score: float  # 0.0 - 1.0
    confidence: float  # 0.0 - 1.0, how much evidence backs the score
    reasons: list[str]


def _wilson_lower_bound(positive_fraction: float, n: int, z: float = 1.96) -> float:
    """Wilson score interval lower bound for a Bernoulli proportion.

    z=1.96 is the ~95% confidence bound. With n=0 this returns 0 — no
    evidence, no trust.
    """
    if n <= 0:
        return 0.0
    p = positive_fraction
    denom = 1 + z * z / n
    center = p + z * z / (2 * n)
    spread = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return max(0.0, (center - spread) / denom)


def score_seller(signals: SellerSignals) -> TrustResult:
    reasons: list[str] = []

    rating_fraction = max(0.0, min(1.0, signals.rating / 5.0))
    review_trust = _wilson_lower_bound(rating_fraction, signals.review_count)

    if signals.review_count == 0:
        reasons.append("no reviews — unverifiable")
    elif signals.review_count < 20:
        reasons.append(f"only {signals.review_count} reviews — rating may be unreliable")
    elif signals.review_count >= 500:
        reasons.append(f"{signals.review_count} reviews — well-established track record")

    # Secondary signals are modifiers, not primary drivers — they nudge the
    # review-backed trust score rather than dominate it, since they're often
    # unavailable (None) depending on the marketplace.
    modifier = 0.0
    weight = 0.0

    if signals.seller_age_days is not None:
        age_component = min(1.0, signals.seller_age_days / 365.0)
        modifier += age_component * 0.5
        weight += 0.5
        if signals.seller_age_days < 60:
            reasons.append("storefront created recently")

    if signals.has_return_policy is not None:
        modifier += (1.0 if signals.has_return_policy else 0.0) * 0.3
        weight += 0.3
        if not signals.has_return_policy:
            reasons.append("no clear return policy")

    if signals.shipping_days_estimate is not None:
        # Faster isn't inherently more trustworthy, but implausibly long
        # shipping (common with drop-shipped/unverified sellers) is a signal.
        penalty = 0.0 if signals.shipping_days_estimate <= 21 else 0.2
        modifier += (1.0 - penalty) * 0.2
        weight += 0.2
        if signals.shipping_days_estimate > 21:
            reasons.append(f"{signals.shipping_days_estimate}-day shipping estimate")

    if weight > 0:
        modifier_score = modifier / weight
        # Review evidence still dominates; secondary signals contribute at
        # most 25% of the final score, scaled by how much evidence backs the
        # review trust itself (so a thin review count doesn't get rescued by
        # secondary signals alone).
        confidence = min(1.0, signals.review_count / 50.0)
        final = review_trust * (1 - 0.25) + modifier_score * 0.25
    else:
        confidence = min(1.0, signals.review_count / 50.0)
        final = review_trust

    return TrustResult(score=round(final, 4), confidence=round(confidence, 4), reasons=reasons)
