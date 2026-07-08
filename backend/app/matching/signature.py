"""Product signature extraction and cross-listing match confidence.

Reliability is the whole product here — a wrong match (recommending a
different product as "the same item, cheaper") is worse than no match at all.
So this module is deliberately conservative: it returns a confidence score,
and callers must apply a minimum threshold (see MIN_MATCH_CONFIDENCE) before
ever surfacing a cross-listing as equivalent.

Signature has three components, weighted by how reliable each one is:
  1. Image hash match (perceptual hash / pHash) — many Temu/AliExpress clone
     listings reuse the *exact same product photography*, making this the
     single strongest signal when available.
  2. Normalized title token overlap — cheap to compute, catches obvious
     matches, but noisy on its own (titles are keyword-stuffed for SEO).
  3. Extracted spec attributes (numbers + units: "65W", "6ft", "128GB") —
     high precision when both listings mention the same spec, useful as a
     tie-breaker and a way to *reject* false positives (different wattage /
     capacity despite similar titles).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MIN_MATCH_CONFIDENCE = 0.6

_STOPWORDS = {
    "the", "a", "an", "for", "with", "and", "or", "of", "to", "in", "on",
    "new", "premium", "portable", "professional", "high", "quality",
}

_SPEC_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(w|watt|watts|gb|tb|mb|ft|feet|in|inch|inches|cm|mm|mah|ml|oz|lb|lbs|kg|v|volt|volts)\b",
    re.IGNORECASE,
)


def normalize_title(title: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", title.lower())
    return {t for t in tokens if t not in _STOPWORDS and len(t) > 1}


def extract_specs(title: str) -> set[tuple[str, str]]:
    """Return normalized (value, unit) pairs, e.g. {("65", "w"), ("128", "gb")}."""
    specs = set()
    for value, unit in _SPEC_PATTERN.findall(title):
        unit_norm = unit.lower().rstrip("s")
        unit_norm = {"watt": "w", "feet": "ft", "inch": "in", "inches": "in", "volt": "v"}.get(
            unit_norm, unit_norm
        )
        specs.add((value, unit_norm))
    return specs


def title_similarity(title_a: str, title_b: str) -> float:
    tokens_a, tokens_b = normalize_title(title_a), normalize_title(title_b)
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    union = tokens_a | tokens_b
    return len(intersection) / len(union)  # Jaccard similarity


def spec_agreement(title_a: str, title_b: str) -> float | None:
    """Returns None if neither listing has extractable specs (signal unavailable),
    otherwise the fraction of specs from the smaller set that also appear in
    the other listing. A spec present in one and contradicted in the other
    (same unit, different value) drives this toward 0 even with title overlap.
    """
    specs_a, specs_b = extract_specs(title_a), extract_specs(title_b)
    if not specs_a or not specs_b:
        return None

    units_a = {unit: value for value, unit in specs_a}
    units_b = {unit: value for value, unit in specs_b}
    shared_units = set(units_a) & set(units_b)
    if not shared_units:
        return None

    agreements = sum(1 for u in shared_units if units_a[u] == units_b[u])
    return agreements / len(shared_units)


@dataclass(frozen=True)
class MatchResult:
    confidence: float
    title_similarity: float
    spec_agreement: float | None
    image_hash_match: bool | None
    is_match: bool
    reasons: list[str]


def match_confidence(
    title_a: str,
    title_b: str,
    image_hash_match: bool | None = None,
) -> MatchResult:
    reasons: list[str] = []
    sim = title_similarity(title_a, title_b)
    specs = spec_agreement(title_a, title_b)

    # Base confidence from title overlap, the weakest but always-available signal.
    confidence = sim * 0.5

    if specs is not None:
        if specs < 0.5:
            # Contradicting specs (e.g. "65W" vs "45W") are a strong reason to
            # reject a match even with high title similarity.
            confidence *= 0.2
            reasons.append("conflicting product specs — likely different item")
        else:
            confidence += specs * 0.3
            reasons.append("specs agree")

    if image_hash_match is True:
        confidence += 0.35
        reasons.append("identical product imagery")
    elif image_hash_match is False:
        confidence *= 0.7
        reasons.append("product imagery differs")

    confidence = min(1.0, confidence)
    is_match = confidence >= MIN_MATCH_CONFIDENCE

    if not reasons:
        reasons.append(f"title overlap {sim:.0%}")

    return MatchResult(
        confidence=round(confidence, 4),
        title_similarity=round(sim, 4),
        spec_agreement=specs,
        image_hash_match=image_hash_match,
        is_match=is_match,
        reasons=reasons,
    )
