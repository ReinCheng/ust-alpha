# AUC-1 · Final aggregation (Claude, 2026-11-30)

**Decision: the pre-registered auction trade (AUC-1) is rejected as a stand-alone book; the auction
effect was real in futures through July 2024, so AUC-1 keeps the status `watch`. The improved
long-end design (AUC-1b) was run once on the untouched holdout and is rejected: after July 2024
the auction-day pattern is gone.**

Correction 2026-12-05 (results audit, finding M1): **AUC-1's verdict is `rejected`, not `watch`.**
Kill criterion 2 (validation net ≤ 0 → reject, `README.md` section 6) fires at −0.094 bp (t −0.51),
and the `watch` clause in the same section applies only when kill 1 fails and the existence test
passes; it does not cover a failure of kill 2. The development existence result (gross +0.441 bp,
t 3.02; placebo not triggered) stays as a note: the effect was there before costs in 2010-2018. Use:
none. The annual re-measurement described below is kept as a research note, not a watch status.
AUC-1b's result is unchanged. `decision.json` records the corrected verdict.

## How we got here

1. Evidence: Fleming, Liu and Nguyen, FRBNY Staff Report 1188 (2026): on-the-run cash Treasury
   yields rise in the 180 minutes before the competitive close and fall in the 180 minutes after
   the results, 0.7-1.2 bp of yield over 1991-2024 (0.3-0.9 bp since 2015); absent on control days.
2. Pre-registration (`README.md`, committed 98cc016) before any auction-day return was computed:
   tenor-to-future map, four prices per trade, costs, windows (development 2010-06..2018,
   validation 2019..2024-07, holdout 2024-08..2026-11 removed from the extract), kill criteria.
3. Round 1: four independent studies (Codex `max`, Grok `xhigh`, Gemini Neon `xhigh`, Claude).
4. Review (`review_r1.md`): seven shared conventions; dated amendments 1-6 in `README.md`.
5. Round 2: each study re-ran with the conventions and proposed one improved design, chosen on
   development only, with a gate fixed in advance (development net t ≥ 2.5, validation net > 0).
6. AUC-1b (`AUC-1b.md`, committed 0f43b8c) chosen from the four; the holdout script committed
   (f80e8d1) before its single run; result committed as produced (5dbbf80).

## AUC-1, the pre-registered trade (identical across the four studies)

Short the auctioned tenor's future 10:00-12:59, long it 13:05-16:05, on 5- to 30-year auctions
closing at 13:00 (5y ZF, 7y and 10y ZN, 20y ZB, 30y UB); yield-equivalent bp per auction:

| window | auctions | gross (t) | cost | net (t) | pre-leg | post-leg |
|---|---|---|---|---|---|---|
| development 2010-06..2018 | 386 | +0.441 (3.02) | 0.391 | +0.051 (0.35) | +0.170 | +0.272 |
| validation 2019..2024-07 | 317 | +0.299 (1.62) | 0.393 | -0.094 (-0.51) | +0.276 | +0.023 |

All four studies agree to the third decimal. Kill 1 (development net t < 2) and kill 2
(validation net ≤ 0) fire; the placebo does not (control days -0.33 bp, auction minus control
+0.78, t 4.8); existence passes (development gross t 3.0) → `watch` (corrected 2026-12-05 to
`rejected`: the `watch` clause does not cover kill 2; see the correction above). The development net comes
entirely from 22 FOMC-minutes days; the effect halves after 2014 (as SR 1188 reports for cash); the
7-year shows nothing; 2y/3y on ZT lose 0.6 bp net, as the pre-registration predicted. Secondary
family (224 cells + 4 conditioners): no positive cell survives Holm; deflated Sharpe of the best
about 1e-8.

## AUC-1b, the improved design, and the holdout

| proposer | design | dev net (t) | val net (t) | gate |
|---|---|---|---|---|
| Gemini | 5/10/20/30y auctions on UB; short 10:00-12:59, long 13:05-13:55 | +0.382 (2.79) | +0.347 (2.17) | pass, **chosen** |
| Codex | 10y reopenings on UB; long 13:05-13:30 | +0.336 (2.66) | +0.072 (0.44) | pass (51-auction subgroup) |
| Claude | 10/20/30y on UB; both full legs | +0.419 (1.88) | +0.356 (1.40) | fail |
| Grok | 10/30y on UB; long 13:05-14:05 | +0.209 (2.03) | -0.075 (-0.52) | fail |

171 variants were searched in total. Claude reproduced Gemini's design with its own code
(development +0.346, t 2.53; validation +0.369, t 2.28).

**Holdout, 2024-08-01..2026-11-20, run once (`holdout_auc1b.json`):**

| | auctions | gross (t) | cost | net (t) |
|---|---|---|---|---|
| all | 109 | +0.028 (0.12) | 0.309 | **-0.281 (-1.25)** |
| without minutes days | 91 | +0.050 (0.24) | 0.308 | -0.259 (-1.27) |
| 1.5-tick costs | 109 | | | -0.424 (-1.89) |
| control days (same clocks) | 109 | +0.195 (0.88) | | auction minus control -0.167 |

Kills 1 (net ≤ 0), 3 (ex-minutes net ≤ 0), 4 (auction minus control ≤ 0) and 5 (1.5-tick net ≤ 0)
fire; kill 2 (pre-leg ≤ 0) does not (+0.06, t 0.28). Every holdout year is negative (2024 -0.14,
2025 -0.29, 2026 -0.33); by tenor only the 10-year stays positive (+0.32 net on 28 auctions), which
is a subgroup and is not evidence. Costs are not the problem: replaying 48 auctions since
2025-11-30 against the displayed UB bid and offer gives a quoted spread of 1.01 ticks (maximum
1.25) and the same net (-0.28 bp). **What failed is the gross effect itself.**

## What we learned

- The SR 1188 inverted V is in futures, not only in cash, over 2010-2024, at roughly half the cash
  size, and strongest at the long end and in 2010-2014.
- It was too small to pay for two round trips in any contract, and after the paper's sample it is
  not there at all in the long-end futures. This matches SR 1188's own finding that non-dealers
  now absorb more auction supply.
- `watch` for AUC-1 means: re-measure the auction-day effect once a year on new data (the code is
  in place); do not trade it or condition other books on it without new evidence.

## What each researcher contributed

- **Codex**: best inference (HAC intervals, paired controls with clustered control dates, 36.5
  million corrupted inputs in the causal check); found the FRN gap in Claude's calendar fetch.
- **Gemini**: best insight (minutes days carry the development net, the rebound became fast, the
  closest contract wins); the winning AUC-1b design; found the USD 25 million test auction.
- **Grok**: most disciplined reading (refused to oversell `watch`; MDP2-era split; fill audit).
- **Claude**: pre-registration, extract, review, AUC-1b reproduction, holdout run.

## Data and tooling fixes from this study

Treasury auction calendar (FiscalData, with FRNs, plus TreasuryDirect for auctions FiscalData has
not yet published), FOMC statement and minutes days, a reusable study-extract reader
(`ustalpha.studies._extract`), and the downloader's split mode for windows the vendor times out on.

## Desk view (PROCESS.md step 6, added 2026-11-30)

Re-priced at the desk's realized execution cost (parameters private). Results by order size and the P&L-maximising size were kept private until 2026-12-03, when the owner allowed them in public files; they are in `desk_view_auc1.json` and in Table 2b of the web page. Unlike the monthly and meeting trades, AUC-1 trades often and pays two round trips per auction, so cost bites as size grows: the development Sharpe falls from 0.85 at USD 1k to 0.64 at 10k DV01 per order, and validation from 0.56 to 0.35. On validation the P&L-maximising size by contract is ZF 11k (about USD 87k a year), ZB 10k (USD 11k) and UB 8k (USD 14k); ZN has no positive size.

Correction 2026-12-05 (results audit, finding M8): the commit hashes above were replaced with
the matching commits (same message and time) in the current history, after the 2026-12 history
rewrite: 8060f55 → 98cc016, 610ebfc → 0f43b8c, 91f47d1 → f80e8d1, be12fac → 5dbbf80.
