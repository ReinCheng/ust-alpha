# Response to the Antigravity audit of the BOOK v1 ledger

**Lead:** Claude. **Date:** 2026-12-07. **Audit:** `REVIEW.md` (this folder). **Result:** ledger
v1.1, `research/book/ledger.md` and `.json`, built by `scripts/build_book_ledger.py` with
`src/ustalpha/book/{ledger,build}.py`; design note `research/BOOK_2026-12-07.md` section 7b. Every
finding was accepted. All numbers are daily net yield bp per USD 3k DV01 unit at the decision cost,
on the development and validation windows; no desk cost value is written here.

**Headline.** Ledger v1 admitted EOM-1 ZF and OPS-1 H1: book Sharpe 1.77 (NW t 5.40) in
development and 1.30 (t 2.61) in validation. Ledger v1.1 admits one sleeve, **EOM-1** (ZN, the
pre-registered H1): 1.25 (t 3.79) and 0.99 (t 1.90), the same on all sessions and on sessions every
sleeve covers. Built 53 sleeves (51 before, plus FPUT-1 H1 and OPS-1 H1 ex-R1); skipped 16 (15).

**F1, OPS-1 H1 holds the failed R1 trades — accepted.** The family rule now covers sub-sleeves: a
`Candidate` lists the sleeves whose trades it contains, and `admit` fails a sleeve that contains a
failed-holdout sleeve ("holds the trades of a failed-holdout sleeve"). OPS-1 H1 is out; it may
enter only as the complement OPS-1 H1 ex-R1 (H1 without the UB pairs), built as its own sleeve and
judged on every check. The complement fails: development +0.0127 bp (t 1.08, without the five best
days +0.0006), validation +0.0030 (t 0.13, without the five best −0.0171), one year is 94% of
development net and 950% of validation net. Before/after for OPS-1: admitted → not admitted. The old
pair rebuilt under v1.1 rules gives 1.76 / 1.14 (development / validation); with the complement in
place of H1, 1.23 / 0.73 (the audit found 1.28 / 0.92 before F2). For information, a re-read of the
spent buyback holdout on the complement's 97 pairs gives +0.200 bp a pair (t 1.49 on days with a
pair); it decides nothing. One judgement: the complement is marked pre-registered because its
exclusion is fixed by the rule, not chosen on data; it fails on its statistics either way.

**F2, March-April 2020 schedules — accepted.** OPS-1 pairs whose operation date is in
2020-03-12..2020-04-30 are left out of every OPS-1 stream: 55 of H1's 984 pairs (all validation),
13 of R1's, 42 of the complement's. The published reconciliation still runs on every pair (exact).
OPS-1 H1 validation: mean +0.0505 → +0.0308 bp, Sharpe 0.81 → 0.59, NW t 1.60 → 1.16, without the
five best days +0.0150 → +0.0107, largest year share of validation net 86% → 141% (2021).

**F3, round-2 picks marked pre-registered — accepted.** `preregistered=True` is now only a study's
pre-registered primary, H1 or H2 rule. Changed to False: EOM-1 ZF, OPS-1 R1, OFI-1b, AUC-1b,
SEAS-1b, FOMC-1 H1-ZT (EMR-1 H1, GK-112C, SEAS-2c and SEAS-1c were already False). The other rules
were checked against their READMEs: ATT-1 H2, SPK-1 H2, STIR-1 H2/H3, RREV-1 H2 (ROLL-2's registered
H2), FOMC-1 H2 and LIQ-1 H1 are registered hypotheses decided separately and stay True. They stay
in the table for information. Effect: EOM-1 ZF (dev t 4.20) is out, and EOM-1 (ZN, dev t 3.79),
blocked before only by its 0.97 correlation with ZF, is admitted. Under v1 rules the audit put
EOM-1 + OPS-1 H1 at 1.68 / 1.21; under v1.1 rules that pair would be 1.67 / 1.04, but F1 removes
OPS-1 H1.

**F4, correlation shrinkage — accepted.** `shrunk_correlation` now uses
`schafer_strimmer_correlation`: with standardised columns (divisor T − 1), w_kij = x_ki x_kj,
r_ij = T/(T − 1) mean_k w_kij, Var(r_ij) = T/(T − 1)^3 sum_k (w_kij − wbar_ij)^2, and
lambda = sum_{i≠j} Var(r_ij) / sum_{i≠j} r_ij^2 clipped to [0, 1]; the shrunk matrix keeps a unit
diagonal and has (1 − lambda) r_ij off it. Only off-diagonal terms enter. Known-answer test: for
x = 1,2,3,4 and y = 1,3,2,4, lambda = 25/48 and the shrunk r = 23/60, derived by hand
(`tests/book/test_book_build.py`), plus a loop implementation and the audit's sparse case (lambda
< 0.35 where Ledoit-Wolf gives 1.0). On the old pair's development sessions lambda is 0.833 (it was
1.000; raw r +0.009, so nothing changes). On four sleeves with real correlation (EOM-1, SUP-1 H1,
EOM-1 ZF, FOMC-1 H1) Ledoit-Wolf gave 0.093 and Schafer-Strimmer 0.035 (EOM-1 vs SUP-1: raw 0.349,
0.316 → 0.337). The v1.1 book has one sleeve, so no book number depends on it; `ledoit_wolf` stays
in the library for raw covariances.

**F5, the DV01 column — accepted.** The column is now "allocation DV01 (USD)". Beside it the ledger
reports each sleeve's DV01 per order (weight x allocation DV01), legs per trade, the most trades
open, the peak daily gross DV01 (largest session sum of weight x allocation DV01 x legs x trades
open), and whether the order size is inside the size range the desk cost table was fitted on (flag
only; the range and the cost are not written). Before: allocation USD 65.6k / 69.0k for the old
pair, with per-order DV01 of about USD 20.7k (EOM-1 ZF) and 48.3k (OPS-1 H1) and a peak gross near
USD 483k (audit). After: EOM-1 alone needs 12.2 / 13.6 units, so allocation = per order = peak
gross = USD 36.7k / 40.9k (development / validation), flagged **outside** the fitted range.

**F6, no unspent historical holdout; stale RUN_HOLDOUTS — accepted.** `RUN_HOLDOUTS` now holds
every key in `research/signals/HOLDOUTS.md` rows 1-10: auc1, eom1, fomc1, seas1, ofi1, seas2, oni1,
ops1, emr1, intra2. The ops1 and emr1 holdouts are now spent rather than forbidden spans; no sleeve
source commits per-trade holdout rows for them, so the spent-holdout table keeps its ten rows.
BOOK section 2 and 7b now state that the book has no unspent historical holdout and is judged on
its forward ledger only. For the one admitted sleeve the spent holdout is visible in the ledger:
EOM-1 earned +0.0532 bp a session there (Sharpe 0.49, t 1.03) against +0.1222 in validation, a
56% decay. The audit's implied decay for the old pair (43-69%) is not restated as a ledger number.

**F7, exit-day windowing — accepted.** New `study_window_daily` (admission view): each trade stays
in the window its study assigned (decision date) and is booked on its exit session; a development
hold that exits in January adds that one session to development (the session also stays in
validation, flat there). Admission statistics, pooled and per-window year shares use this view; the
book and the correlations still book every trade on its exit session (`sleeve_daily`). 17 sleeves
move (CARRY-1, COI-1, CYCLE-1, EMR-1, EQS-1, FLY-1, HLW-1, INTL-1, INV-1, PFD-1, POL-1, SEP-1, SUP-1,
TAIL-1, TSM-1, VOL-1, XMOM-1; the audit's VVR-1 and SEAS-1 H1 differences were flat-row and rounding
effects and do not appear here). No admission changes: EQS-1 H1 validation mean +0.0373 → +0.0313,
without the five best days −0.0008 → −0.0037 (still fails); SEP-1 development net 32.7 → 8.9 bp in
total.

**F8, pooled sd in validation weights — accepted.** The book's headline rows use weights from
development-only sd and development-only correlation; the ledger also shows the book with weights
from development plus validation sd (the weights a forward book would start with). Old pair under
v1.1 streams: weights 0.300 / 0.700 → 0.270 / 0.730, validation Sharpe 1.15 (pooled) vs 1.14
(development only); the audit measured 1.30 → 1.28 on the v1 streams. With one admitted sleeve
both versions are identical (weight 1). Sizing intermittent sleeves by active-regime volatility is
left to the version-2 optimizer (BOOK section 3).

**F9, pooled year share — accepted.** Two checks added: no year above 40% of development net and
none above 60% of validation net, beside the pooled 40%. OPS-1 H1's validation year share is 141%
(2021) after F2 and fails (it is out by F1 anyway). SUP-1 H1 now also fails development (67% in
2011); FOMC-1 H1 fails both (98% and 91%) beside its earlier failure. EOM-1 passes (23% and 36%).

**F10, coverage and the union book — accepted.** Coverage starts at each sleeve's window start, not
at its first trade (an explicit data start, SEAS-1's 2010-06-09, is kept). EOM-1 ZF development
sessions 2,199 → 2,213, OPS-1 H1 2,163 → 2,173, FLY-1 H1 1,184 → 2,214, ONI-1 H1 1,953 → 2,213 (its
development mean +0.0325 → +0.0287). The book is reported on the union of covered sessions and on
sessions every sleeve covers. Old pair under v1.1: 1.76 / 1.14 (union) vs 1.72 / 1.22 (all
covered); the audit measured 1.77 / 1.30 vs 1.73 / 1.40 on v1. For the v1.1 book (one sleeve) the
two are the same: 1.25 / 0.99.

**F11, reporting — accepted.** (1) EOM-1 ZF's tick-v1 replay is reconciled against
`EOM-1/grok/results.json` (Grok proposed ZF 3-day): replay = published to 0.0000 (3.0283 / 2.9552
bp a month, 103 / 41 months); before it was compared with Codex's ZB proposal (2.2395 / 2.1482). (2)
The ledger renders, for every pair of admitted sleeves and of the AUC-1 sensitivity book, the
correlation on all shared sessions, on sessions both are active and on the top 5% of volatility
days (ranked by the absolute daily change of the Fed staff 10-year par yield; the audit used a
cross-sleeve proxy). EOM-1 vs AUC-1: −0.004, undefined on the 196 both-active sessions (EOM-1 books
nothing on them), −0.027 on 144 volatile days. For the old pair: +0.009, +0.053 (250 sessions),
−0.012 (143). (3) `admit` records a correlation failure whether or not a standalone check failed;
SUP-1 H1 now shows its 0.35 correlation with EOM-1 beside its year-share failure. (4) FPUT-1 H1 is
built (development NW t 0.84, reconciled to its decision metric within 0.004 bp; fails); INTRA-1
(forecast, holdout A not run) and INTRA-2 (rejected by holdout A) are listed as skipped. (5) No
change: the Globex calendar and zero-padding are conservative, and the VVR-1 rounding display is
correct (t 0.996).

**Tests.** `tests/book/test_book_ledger.py` and `test_book_build.py` gained known-answer tests for
F1 (superset refused, complement admitted, unknown contained sleeve refused), F4 (hand-derived
lambda), F6 (holdout keys), F7 (straddling hold stays in development), F9 (per-window shares), F10
(union and all-covered sessions, correlation fitted on a span) and F11.3; `open_trades` is tested
for overlapping holds. The audit's own `test_book_audit.py` demonstrates the v1 behaviour and is not
part of `make check`; three of its tests now fail by design, because they assert the v1 behaviour
that was fixed (F4 Ledoit-Wolf clipping inside `shrunk_correlation`, F11.3 suppressed correlation
failure, and F1 superset admission, which the new per-window year checks also refuse).

## Response to the v1.1 re-review (`REVIEW_v1_1.md`, 2026-12-07)

The re-review reproduced ledger v1.1 exactly (53 sleeves, correlation matrix and EOM-1 book to
machine precision) and confirmed F1-F11. Its new findings change no number of the v1.1 book
(EOM-1 alone: development Sharpe 1.25, NW t 3.79; validation 0.99, t 1.90); they matter once a
second sleeve is admitted, so all were fixed before the BOOK-1 forward pre-registration.

- **N1 (fixed).** Open trades for sizing now exclude spent-holdout trades (trade sleeves) and
  sessions outside development and validation (panel sleeves), and `usd_target` counts only the
  sessions each book view uses (`union`: the book's sessions; `all_covered`: sessions where every
  sleeve is covered).
- **N2 (fixed).** Explicit legs: AUC-1 1, AUC-2 H1 2, ROLL-2 H1 and RREV-1 H2 1 (one listed spread
  order per roll row), EQS-1 H1 and SEP-1 H1 1. Roots corrected: CYCLE-1 H1 trades ZF only, SPK-1
  H2 trades ZN. The ledger JSON changes only in those two roots lists.
- **N3 (fixed).** The development sd for weights is taken on the book's development span (to
  2018-12-31), the same cutoff as the correlation.
- **N4 (noted).** Library edge cases (exit outside labels in `study_window_daily`, one-day 2019
  bucket for straddling development exits, one-hop `contains`, pooled admission correlation): none
  changes a v1.1 decision; they are recorded for the v2 ledger.
- **N5 (fixed).** `RUN_HOLDOUTS` includes INTRA-1 (HOLDOUTS rows 11 and 11b), INTRA-1's skip reason
  reads closed and rejected, and BOOK section 7b's status line is current. The F8 pooled weights
  on the v1.1 streams are 0.282 / 0.718 (0.300 / 0.700 was v1).
- **R1-R5 (accepted as limits).** Exit-day booking hides mark-to-market overlap (daily
  mark-to-market streams are a BOOK v2 item); sizing at 12-14 units is outside the fitted cost
  range; the ledger now shows EOM-1's spent-holdout stream beside its verdict (mean +0.0532 bp,
  ex-best-5 -0.0187 bp, 53% of net in 2025), so at the holdout mean USD 5k a day would need about
  31 units; panel sleeves keep their own coverage (a 0.002 Sharpe effect on EOM-1); two-year
  dominance and drought-diluted sd are v2 optimizer items.
