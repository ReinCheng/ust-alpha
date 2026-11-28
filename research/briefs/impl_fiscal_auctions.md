ROLE: Python data engineer on a quant research repo (US Treasury intraday alpha).

TASK: Implement a point-in-time loader for US Treasury auction announcements and results from the free
Treasury Fiscal Data API, and its tests.

API (keyless, verified 2026-11-28):
  GET https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query
  params: filter=auction_date:gte:YYYY-MM-DD,security_type:in:(Note,Bond)  sort=auction_date
          page[size]=10000 page[number]=N   (response: {"data": [...], "meta": {"total-pages": ...}})
  ~11k rows since 1979, 114 string fields; missing values are the literal string "null".
  Rows for auctions not yet held exist with results = "null".

FILES you may create/change (nothing else):
  src/ustalpha/data/fiscal_auctions.py
  tests/data/test_fiscal_auctions.py
  tests/data/fixtures/fiscal_auctions_sample.json   (small hand-made sample, <= 8 rows, realistic values)

REQUIREMENTS
1. `fetch_auctions(start: date, end: date | None = None, *, security_types=("Note","Bond","TIPS","FRN","Bill"), session=None) -> pd.DataFrame`
   paginates, uses `requests` with a timeout and retries on 429/5xx (max 4, backoff), raises on other errors.
   The network call must be injectable (pass a session or a fetch function) so tests never touch the network.
2. `tidy_auctions(raw: list[dict]) -> pd.DataFrame` (pure; tested offline) returning one row per auction with:
   cusip, security_type, security_term, reopening (bool), auction_date, issue_date, maturity_date,
   offering_amt_usd, total_tendered_usd, total_accepted_usd, bid_to_cover, high_yield_pct, int_rate_pct,
   primary_dealer_accepted_usd, direct_bidder_accepted_usd, indirect_bidder_accepted_usd, soma_accepted_usd,
   derived shares: dealer_share, direct_share, indirect_share (of total_accepted minus soma; document the denominator),
   and two point-in-time timestamps (UTC, tz-aware):
     announced_at_utc = announcemt_date 11:00 America/New_York  (assumption; name it in a constant + docstring)
     results_at_utc   = auction_date + closing_time_comp (America/New_York) + RESULTS_LAG (constant, 2 minutes;
                        Treasury publishes results ~2 minutes after the close; document as an assumption)
   "null" -> NaN/NaT; amounts are USD floats; DST handled via zoneinfo, never fixed offsets.
   Rows whose results are not yet published keep results columns NaN (do not drop them).
3. Units in names per CONTRIBUTING (`_usd`, `_pct`). Module docstring states source URL, the timing assumptions
   and that results must only be used at or after results_at_utc (no lookahead).
4. Tests (offline, fixture-based): parsing, null handling, a DST case (one auction in EST, one in EDT -> 18:00/17:00 UTC
   for a 1:00 PM close + 2 min), shares sum check, not-yet-held row kept, pagination with a fake fetcher (2 pages),
   retry on 429 with a fake fetcher (no real sleep: make the sleep injectable).
5. Add `requests` (and `types-requests` as dev) via uv only if not already present; if you cannot change
   pyproject/uv.lock within the allowed files, use `urllib.request` from the stdlib instead.

DONE WHEN: `make format && make check` passes; no network access during tests; nothing outside the files above changed.
