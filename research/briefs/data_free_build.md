# Brief: free cash, funding and positioning data (owner, 2026-12-06: "开始搭免费数据")

Context: `research/data/DATA_WISHLIST_2026-12-06.md` section 6. The desk's Bloomberg cannot be used,
so we build the cash curve, funding and positioning data from free public sources. Read `AGENTS.md`,
`CONTRIBUTING.md` (2a), `docs/DATA_LAYOUT.md` and one existing builder and data report first
(`scripts/fetch_cftc_cot.py`, `src/ustalpha/data/gsw.py`, `research/data_reports/gsw_curve.md`).

Common rules
- Fetch politely: one request at a time, at least 2 seconds apart for HTML forms (1 second for
  JSON APIs), a descriptive User-Agent without personal details, retries with backoff, and resume
  from what is already on disk. Behave like a normal browser session where a site needs one
  (cookies, the form's own `_csrf` token, a Referer); never defeat a CAPTCHA, rate limit or bot
  block: if a source refuses, stop and report.
- Raw downloads go under `data/raw/<source>/` (never committed); clean tables under
  `data/<area>/<name>/` as Parquet (`year=` partitions for daily panels); every table has a
  documented primary key, units in column names, and the release time of each value (when it was
  first knowable) so studies can stay causal.
- Code: a fetch script `scripts/fetch_<source>.py` (idempotent, `--start/--end`, resumable), a
  reader in `src/ustalpha/data/<module>.py` (typed, no I/O at import), tests in `tests/data/` with
  small synthetic or saved-fixture inputs (no network in tests), a data report in
  `research/data_reports/<name>.md`: source URL, licence or terms as stated by the source, fields,
  units, release timing, history, gaps, checks run and their results.
- Fetch the full history the source offers (to today); holdouts are removed later by each study's
  extract, never by the builder.
- Stay inside your paths; run `make format && make check` before finishing. Do not commit.

## Part D1: cash Treasury prices per CUSIP (Claude agent 1)

Paths: `scripts/fetch_fedinvest.py`, `scripts/fetch_treasury_securities.py`,
`src/ustalpha/data/cash.py`, `tests/data/test_cash*.py`, `research/data_reports/fedinvest.md`,
`data/raw/fedinvest/`, `data/cash/`.

1. **FedInvest daily prices** (TreasuryDirect, `GA-FI/FedInvest/selectSecurityPriceDate`): GET the
   form (session cookie and `_csrf`), POST `priceDate=YYYY-MM-DD`, follow the redirect to
   `securityPriceDetail` with the Referer; the HTML table has CUSIP, SECURITY TYPE, RATE, MATURITY
   DATE, CALL DATE, BUY, SELL, END OF DAY. Every business day from 2010-01-01 (try earlier: find
   the first date that answers) to today. Save each day's raw HTML (gzip) and a clean table
   `data/cash/fedinvest/` (date, cusip, type, coupon_pct, maturity, buy_px, sell_px, eod_px).
2. **What the three prices are.** Find and quote the source's own definition (FedInvest pages,
   FAQ). Then check it with data: compare eod_px and buy/sell yields of the on-the-run 2, 5, 10 and
   30-year with the GSW curve (`ustalpha.data.gsw`) and with the ZN/ZF 1-minute futures bars
   (`data/norm/v1/ohlcv-1m`) to estimate the time of day each price reflects. Report it plainly;
   studies need it to stay causal.
3. **Security master**: issue date, original term, dated date, first coupon, reopenings, auction
   dates and type (bill, note, bond, TIPS, FRN) per CUSIP, from the Treasury Fiscal Data API
   (reuse `ustalpha.data.fiscal_auctions` where it helps). Table `data/cash/securities/`.
4. Reader `ustalpha.data.cash` with: `prices(start, end)`, `securities()`, `on_the_run(date, term)`
   (the most recently auctioned issue of each original term as of that date, using the auction
   date, not the issue date), and clean yields from prices (actual/actual, semiannual).
5. Checks in the data report: rows per day, gaps, duplicates, price outliers (a day's yield more
   than 25 bp from both neighbours), on-the-run yields against GSW par yields (mean and sd of the
   difference by tenor and year).

## Part D2: funding, specialness and positioning (Claude agent 2)

Paths: `scripts/fetch_nyfed.py`, `scripts/fetch_ofr.py`, `scripts/fetch_cftc_tff.py`,
`scripts/fetch_fred_tips.py`, `scripts/fetch_dtcc_gcf.py`, `src/ustalpha/data/funding.py`,
`src/ustalpha/data/positioning.py`, `tests/data/test_funding*.py`, `tests/data/test_positioning*.py`,
`research/data_reports/{nyfed_seclending,repo_rates,primary_dealer,cftc_tff,tips_fred}.md`,
`data/raw/{nyfed,ofr,cftc,fred,dtcc}/`, `data/funding/`, `data/positioning/`, `data/macro/`.

1. **NY Fed SOMA securities lending by CUSIP** (`markets.newyorkfed.org/api/seclending/...`): every
   operation's details (cusip, par submitted and accepted, weighted average rate = lending fee,
   SOMA holdings) from the first available date. Release time 12:15 New York.
2. **NY Fed reference rates** (SOFR, BGCR, TGCR, EFFR, OBFR with percentiles and volumes) and the
   **primary dealer statistics** (positions, transactions, financing; note the series breaks) via
   `markets.newyorkfed.org/api`.
3. **OFR Short-term Funding Monitor** (`data.financialresearch.gov/v1`, gzip): DVP, GCF and tri-party
   repo rates and volumes by collateral, preliminary and final releases kept apart.
4. **DTCC GCF Repo Index** (Treasury, MBS, agency) daily history, if a public download exists;
   otherwise report it.
5. **CFTC Traders in Financial Futures**, futures-only and combined, all Treasury and SOFR/ZQ
   contracts, 2006 to now (`www.cftc.gov/files/dea/history/fin_fut_txt_*.zip` and the yearly files);
   positions as of Tuesday, released Friday 15:30.
6. **FRED**: DFII5, DFII7, DFII10, DFII20, DFII30, T5YIE, T10YIE, T5YIFR (daily), with the H.15
   release timing stated.
7. Readers `ustalpha.data.funding` and `ustalpha.data.positioning`; data reports with the checks.

## Later (not in this brief)

CTD, gross basis and implied repo from D1 plus CME conversion factors and futures settlements; an
SR3/GE and Eris swap-futures approximation of the swap curve; DTCC swap prints. Codex builds these
once D1 is checked.
