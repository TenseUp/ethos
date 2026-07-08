from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from app.matching.signature import match_confidence
from app.scoring.ranking import Listing, rank_listings
from app.scoring.trust import SellerSignals
from app.scrapers import amazon_parser, temu_parser
from app.scrapers.base import ParserError

router = APIRouter()

_PARSERS = {
    "amazon": amazon_parser.parse_search_results,
    "temu": temu_parser.parse_search_results,
}


class SourceProduct(BaseModel):
    title: str
    marketplace: str
    price: float


class CandidatePage(BaseModel):
    marketplace: str
    html: str


class CompareRequest(BaseModel):
    source: SourceProduct
    # Pydantic v2 resolves annotations at class-creation time even with
    # `from __future__ import annotations` — on Python 3.8 that means the
    # bare builtin generics (list[X], X | None) fail with "'type' object is
    # not subscriptable" because PEP 585/604 syntax isn't runtime-supported
    # until 3.9/3.10. Using typing.List/Optional here keeps model fields
    # working on 3.8, matching requirements.txt's stated support range.
    candidate_pages: List[CandidatePage]


class RankedListingOut(BaseModel):
    marketplace: str
    url: str
    title: str
    price: Optional[float]
    currency: str
    trust_score: float
    trust_reasons: List[str]
    match_confidence: float
    price_flag: Optional[str]


class CompareResponse(BaseModel):
    results: List[RankedListingOut]
    warnings: List[str]


@router.post("/compare", response_model=CompareResponse)
def compare(request: CompareRequest) -> CompareResponse:
    warnings: list[str] = []
    candidate_listings: list[Listing] = []
    match_confidences: dict[str, float] = {}

    for page in request.candidate_pages:
        parser = _PARSERS.get(page.marketplace)
        if parser is None:
            warnings.append(f"no parser available for marketplace '{page.marketplace}'")
            continue

        try:
            parsed = parser(page.html)
        except ParserError as exc:
            warnings.append(f"{page.marketplace}: {exc}")
            continue

        for item in parsed:
            match = match_confidence(request.source.title, item.title)
            if not match.is_match:
                continue

            if item.price is None:
                # No real price to rank or compare against — a fabricated
                # 0.0 would corrupt the cross-listing median used for the
                # price-anomaly check (see ranking.py), so skip entirely
                # rather than making up a number.
                warnings.append(
                    f"{item.marketplace}: skipped '{item.title[:40]}' — no price extracted"
                )
                continue

            if item.rating is None or item.review_count is None:
                # Missing trust-critical fields — score_seller handles this
                # conservatively, but we still surface it as a warning so the
                # extension can show "limited data" in the UI.
                warnings.append(f"{item.marketplace}: incomplete data for '{item.title[:40]}'")

            candidate_listings.append(
                Listing(
                    marketplace=item.marketplace,
                    url=item.url,
                    title=item.title,
                    price=item.price,
                    currency=item.currency,
                    seller=SellerSignals(
                        rating=item.rating or 0.0,
                        review_count=item.review_count or 0,
                    ),
                )
            )
            match_confidences[item.url] = match.confidence

    ranking = rank_listings(candidate_listings)

    results = [
        RankedListingOut(
            marketplace=r.listing.marketplace,
            url=r.listing.url,
            title=r.listing.title,
            price=r.listing.price,
            currency=r.listing.currency,
            trust_score=r.trust.score,
            trust_reasons=r.trust.reasons,
            match_confidence=match_confidences.get(r.listing.url, 0.0),
            price_flag=r.price_flag,
        )
        for r in ranking.ranked
    ]

    return CompareResponse(results=results, warnings=warnings)
