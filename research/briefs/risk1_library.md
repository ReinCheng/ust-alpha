ROLE: quantitative developer. Workstream RISK-1 of `research/signals/PROCESS.md` section 10 (read it,
and section 2c item 3). Context: the 2026-12-06 research review
(`research/audit/alpha_research_review_2026-12-06_response.md`, defect 4) found that every study
since 2026-11 converts futures returns to yield bp with FIXED durations (ZT 1.9, ZF 4.1, ZN 6.3,
TN 8.4, ZB 13.5, UB 18.5) and that "DV01-neutral" pairs and flies carried level risk (FLY-1 P&L
correlated -0.60 with the 2-year; POL-1's P&L came from ZT alone). Build the library that fixes this
for future studies, then measure the problem in four past studies. No verdict changes.

WORKSPACE: your own git worktree. Write ONLY under `src/ustalpha/risk/`, `tests/risk/`,
`research/risk/RISK-1/` and add one line per new script to `docs/SCRIPTS.md`. Data is read through
`ustalpha.data.store` with `USTALPHA_DATA_DIR` set by the launcher; the GSW curve is
`data/curves/feds200628.csv` (Federal Reserve, Gurkaynak-Sack-Wright, daily, published with a lag:
treat date d as known only from session d+1). Use the skill `portfolio-hedging` (its
`scripts/futures_ctd.py`, `bond_risk.py`, `pca_hedge.py`) and `quant-alpha-research`; follow
`CONTRIBUTING.md` section 2a and AGENTS.md hard rules (UTC tz-aware, units in names, `assert_causal`
test for every function that maps time to a value).

DELIVERABLES
1. `ustalpha.risk.dv01` : `futures_dv01_bp(root, session_date) -> float` (price bp per yield bp, i.e.
   a dynamic duration replacing the fixed table) and a vectorised version. Method: CTD proxy from
   the contract's deliverable-maturity range (CME rules: ZT 1y9m-2y, ZF 4y2m-5y3m, ZN 6y6m-8y, TN
   9y5m-10y, ZB 15y-25y, UB 25y-30y remaining term at the first day of the delivery month), the GSW
   par yield at that maturity from the last curve date strictly before the session, the 6% notional
   coupon rule (below 6% the shortest-duration deliverable is cheapest, above 6% the longest), and
   CTD duration / conversion factor. Document every approximation. Validate: (a) compare with the
   fixed table on average (report the ratio by root and year 2010-2026), (b) the 2020 and 2022-23
   swings, (c) a known-answer test against `portfolio-hedging` reference values.
2. `ustalpha.risk.pca` : causal rolling PCA (window 250 sessions, refit monthly, sign convention:
   PC1 loads positive on all roots, PC2 positive on the long end) of daily 15:00-to-15:00 yield
   changes built with the dynamic DV01; functions for factor returns, loadings and hedge weights that
   neutralise PC1 (and PC1+PC2) for any pair or fly. `assert_causal` tests (future corruption leaves
   past outputs unchanged).
3. `research/risk/RISK-1/REPORT.md` + `results.json` + one figure per study: a diagnostic re-score of
   the pair, curve and fly sleeves in FLY-1, OPS-1, POL-1 and MMOM-1 using the per-trade or per-period
   P&L already in their committed `results.json` / CSV files (do not recompute their rules): beta of
   each sleeve's P&L to the PC1 and PC2 factor return over the same holding window, the share of
   variance explained, and the sleeve's mean and NW t after removing the PC1 (and PC1+PC2) component
   (betas estimated causally: rolling, prior data only). Plain statement per study: "neutral as
   claimed" or "carried level risk of X".
4. Tests in `tests/risk/` (known-answer, causality, units). `make format && make check` must pass.

RULES: no price levels in any committed output (yields, durations, betas, bp returns and statistics
are fine); no network; do not commit; final message lists files, `make check` result, the DV01
ratio table, the four studies' plain statements, and open doubts.
