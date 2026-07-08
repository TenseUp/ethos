# Ethos

**Find the same product for less — from a seller who'll actually stand behind it.**

Ethos is a Chrome extension that looks at the product you're viewing (on Amazon,
Temu, AliExpress, ...), finds equivalent or identical listings elsewhere, and
ranks them by **trust-weighted value**, not just lowest price. A $6 no-name
listing with 3 reviews and a burner storefront is not a "better deal" than a
$14 listing with 2,000 reviews and a real return policy — Ethos won't tell you
it is.

This matters most on marketplaces like Temu/AliExpress, where the same factory
item is often relisted by dozens of storefronts at wildly different prices and
trust levels, and on Amazon, where near-identical white-label products compete
under different brand wrappers.

## Why this is different from Honey / Capital One Shopping / PriceBlink

Those tools chase coupon codes and lowest price on the *exact same listing*.
Ethos does two things they don't:

1. **Cross-marketplace product matching** — finds the *same or equivalent*
   product on a different site, not just a coupon for the page you're on.
2. **Trust-weighted ranking** — every candidate is scored on seller
   reliability (rating, review count *and* review authenticity signals,
   storefront age, return policy, shipping transparency) before price ever
   enters the ranking. Cheaper-but-untrustworthy is demoted, not hidden —
   you always see why something was ranked below a pricier option.

## Architecture

```
extension/        Chrome MV3 extension — reads the product page, calls the
                   backend, renders the overlay panel
backend/          FastAPI service — scraping, product matching, trust scoring
  app/scrapers/    Per-marketplace search + listing extraction
  app/matching/    Product signature extraction + cross-listing matching
  app/scoring/     Trust score model (the actual product differentiator)
  app/routers/     API surface the extension talks to
```

See `docs/ARCHITECTURE.md` for the matching/scoring design and `docs/ROADMAP.md`
for what's implemented vs. planned.

## Status

Early / pre-alpha, but the full pipeline is real and tested end-to-end: trust
scoring, cross-listing matching, ranking, the Amazon/Temu parsers, and the
FastAPI backend have all been exercised with `pytest` (27/27 passing) plus a
live `uvicorn` process hit with real HTTP requests (including verifying CORS
actually blocks non-extension origins). See `docs/ROADMAP.md` for exactly
what's covered vs. what's still open — the honest summary is: the core
comparison pipeline works and is tested; it is not yet published to the
Chrome Web Store, has no hosted backend, and Temu/AliExpress DOM selectors
will need ongoing maintenance as those sites change.

## Running locally

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then load `extension/` as an unpacked extension in `chrome://extensions`
(Developer Mode → Load unpacked).

## License

MIT — see `LICENSE`.
