# Roadmap

## Done
- Trust scoring (Wilson lower bound + secondary signals), tested.
- Cross-listing matching (title Jaccard + spec agreement/rejection), tested.
- Trust-gated, price-anomaly-aware ranking, tested.
- Amazon search-result parsing (stdlib-only, no bs4 dependency), tested
  against fixture HTML.
- Temu search-result parsing via hydration JSON + DOM fallback (stdlib-only),
  tested against fixture HTML — including two real bugs caught and fixed by
  that testing (a magnitude-based cents/dollars heuristic that corrupted
  sub-$10 prices, and an overly strict product-detection check that dropped
  listings using alternate field names).
- FastAPI backend wiring the above into a single `/api/compare` endpoint —
  verified with the full pytest suite (27/27), an in-process HTTP TestClient
  run (happy path + malformed-request 422 rejection), and a live `uvicorn`
  process hit with real `curl` requests, including confirming CORS actually
  rejects non-extension origins (400) and allows `chrome-extension://` (200).
  Caught and fixed a real bug in the process: Python-3.8-incompatible type
  hints (`list[X]`, `X | None`) in `main.py`/`routers/search.py` that crashed
  on import despite passing static syntax checks — fixed by using
  `typing.List`/`Optional` for pydantic model fields.
- Chrome MV3 extension: content script (product extraction), background
  service worker (cross-marketplace fetch + backend call, with retry/backoff),
  popup (backend URL settings), overlay UI.
- Perceptual image hashing (DCT pHash) implemented and verified against real
  generated + JPEG-recompressed images (confirms tolerance to re-encoding,
  which clone listings' re-uploaded photos will have), not yet wired into the
  live extraction path (see below).
- Ranking formula bug caught by the full test suite and fixed: price could
  fully compensate for thin review evidence (a $5 item with only 8 reviews
  could outrank a $15 item with 1,500 reviews) because `TrustResult.confidence`
  was computed but never used in ranking. Now gates the price bonus.

## Not done yet / explicitly out of scope for v0
- **Image hash not yet used in the live matching flow.** The extension
  doesn't currently extract/fetch product images to hash — title+spec
  matching only. Wiring this in would meaningfully raise match precision for
  Temu/AliExpress clone listings specifically.
- **eBay/AliExpress adapters.** Only Amazon and Temu have parsers; the
  matching/ranking/scoring pipeline is marketplace-agnostic, so adding one is
  "write a parser," not a redesign.
- **Chrome Web Store listing.** Not published; currently load-unpacked only.
  Needs a privacy policy page (the extension only talks to marketplaces the
  user is already browsing and a backend URL the user configures — but the
  Store review process requires this stated explicitly) and a hosted default
  backend (currently defaults to `127.0.0.1:8000`, i.e. local-only).
- **Backend hosting.** No deployed instance; requires a public host if this
  is to work for anyone besides someone running the backend locally.
- **Rate limiting / abuse protection on the backend** if it's ever
  publicly hosted rather than run locally per-user.
- **DOM-selector maintenance.** Amazon/Temu will change their markup over
  time; there's no automated selector-drift detection yet (e.g. a scheduled
  job that runs the parsers against a known page and alerts on zero
  extraction) — currently would fail silently in production until someone
  notices.

## Environment note (this build session)
The sandbox's system `pip` was broken (an incompatible `cryptography`/
`pyOpenSSL` pairing left over from an earlier, unrelated task) in a way that
fixing directly required touching files outside this project's scope, so
instead of installing dependencies normally, they were downloaded as wheels
directly from PyPI and extracted into a local `backend/.vendor/` directory
(gitignored, not part of the shipped project — a real environment should
`pip install -r requirements-dev.txt` instead). That unblocked full
verification without touching anything outside this repo: all 27 tests pass
under real `pytest`, the FastAPI app was exercised over real HTTP via both
`TestClient` and a live `uvicorn` process, and two additional real bugs
(the Python-3.8 type-hint crash and the ranking confidence-gating gap, both
above) were caught specifically *because* real execution — not just static
checks — was possible. As a side effect, the Amazon/Temu parsers were also
rewritten off BeautifulSoup onto a small stdlib-only HTML tree
(`app/scrapers/htmltree.py`), which removes a runtime dependency entirely —
a net reliability win independent of why it happened.
