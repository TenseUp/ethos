# Architecture

## Why client-side fetching, not server-side scraping

The single biggest reliability failure mode for a tool like this is the
scraper getting IP-banned or blocked by anti-bot systems (Akamai/PerimeterX-
style challenges, CAPTCHAs, rate limits). Ethos avoids that failure mode by
never scraping from a server at all:

- The **content script** reads the product the user is currently viewing
  directly from the page's own DOM — same-origin, always allowed, no network
  request involved.
- The **background service worker** issues the cross-marketplace search
  requests. Because these come from the extension's own privileged context
  (governed by `host_permissions` in `manifest.json`), they run inside the
  user's real, authenticated browser session — indistinguishable from the
  user searching manually. There is no shared IP pool to rate-limit, no
  proxy infrastructure to run, and no adversarial relationship with the
  target site's anti-bot system.
- The **backend** never makes an outbound request to a marketplace. It only
  parses HTML/JSON it's handed and runs the matching + scoring logic. This
  keeps the backend simple, testable without network mocking, and reusable
  regardless of how the HTML was obtained.

The tradeoff: this only works while the extension is installed and the user
is browsing — there's no server-side batch/offline mode. That's an accepted
tradeoff for reliability over completeness.

## Matching pipeline

1. **Signature extraction** (`app/matching/signature.py`): normalized title
   tokens (Jaccard similarity) + extracted spec tuples (value, unit) from
   regex, e.g. `("65", "w")`, `("128", "gb")`.
2. **Spec agreement as a rejection signal**: two listings with the *same*
   title similarity but *conflicting* specs (65W vs 45W) should not match —
   conflicting specs multiply confidence down rather than just failing to
   add to it. This is deliberately asymmetric: agreement is a modest boost,
   disagreement is a strong penalty, because a false match is worse than a
   missed one.
3. **Image hashing** (`app/matching/image_hash.py`): perceptual hash (DCT-based
   pHash) computed from product images, since clone listings frequently reuse
   the exact source manufacturer photography. Implemented from scratch on
   Pillow (image decode only) rather than pulling in a hashing library, to
   keep the dependency surface small.
4. A match is only surfaced to the ranking layer above
   `MIN_MATCH_CONFIDENCE` (0.6). Below that, nothing is shown for that
   candidate — silence over a wrong guess.

## Trust scoring

`app/scoring/trust.py` uses a **Wilson score lower bound** on the rating,
not the raw average. This is the same statistical technique used for
"best rated" sorts (e.g. Reddit's comment ranking) — it treats a rating as a
proportion estimate and asks "how confident can we be in this, given the
sample size", so 5.0★ from 2 reviews scores far lower than 4.6★ from 2,000.
Secondary signals (storefront age, return policy, shipping time) can nudge
the score by at most 25% — review-backed evidence dominates.

## Ranking

`app/scoring/ranking.py` combines trust and price into a single value score,
but:
- Listings below `MIN_TRUST_SCORE` are **excluded**, not just penalized.
- Listings priced suspiciously far below the matched cluster's median price
  are **flagged**, not hidden — this is the direct answer to "cheap listing,
  1 review, 0 ethos" that motivated this project. The flag is shown to the
  user with the reasoning, not silently applied.

## Known limitations (see ROADMAP.md)

- Temu/AliExpress DOM structures are volatile; the JSON-hydration-first
  parsing strategy is the primary defense, but the DOM fallback path is
  best-effort and expected to degrade over time until re-tuned.
- Image hashing is implemented but not yet wired into the live matching path
  end-to-end (no image-fetch step in the extension yet) — currently
  title/spec matching only.
