# L0 batch 43, screen D (Claude, run `claude-r1-20261209`): AUCSECT-1 and XSROOT-WF-1

Binding text: `research/signals/L0/batch_2026-12-09_b43_breadth2.md` (pass rules, common rules),
its common-rules source `research/signals/L0/batch_2026-12-08_b31_clocks.md`, and the "Exact rule"
sections of cards 4 and 7 in `research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`. Independent build:
no other batch-43 folder was read. Code: `run_b43d.py` (sha256 in `results.json` and every
`trials.jsonl` row); tests: `test_run_b43d.py`.

## Data rulings (written before any return was computed)

Common

- **R1 Seal.** Nothing dated 2025-01-01 or later is used. Parquet reads filter the year partition
  (<= 2024) and the session/trade/report date (<= 2024-12-31) inside the query; rows published on or
  after 2025-01-01 (open interest, TFF, basis `available_at`) are dropped in the query too. The CSVs
  (GSW curve, auction calendar, FOMC calendar, buybacks) are parsed whole and cut to dates before
  2025-01-01 immediately after parsing. `check_seal` raises on any later date and `results.json`
  records the latest date of every input (`loaded_through`); a test asserts it.
- **R2 Sessions.** The session calendar is the ZN session list of `data/ref/v1/rolls_volume.parquet`
  2010-06-07..2024-12-31 minus the `configs/data_quality.csv` exclude day 2014-10-03 (vendor gap).
  T-k / T+k count sessions on this calendar.
- **R3 Prices and marks.** One-minute bars of `data/norm/v1/ohlcv-1m` (bar label = start, close
  known at start + 1 minute), outright contracts only (symbol `^<root>[FGHJKMNQUVXZ][0-9]$`), bars
  with volume > 0, New York time from tz-aware UTC. "The mark at T" = close of the last bar with
  volume starting in a lookback window before T: the 15:00 mark uses bars starting 14:00-14:59 (the
  library's 15:00 mark, PROCESS 2b C1); a pre-auction mark at T uses bars starting in [T-30 min, T);
  a post-auction mark at T uses bars starting in [auction close, T) so it is always post-result. A
  missing mark is never filled from another contract.
- **R4 Contracts and rolls.** Each leg holds the `rolls_volume` front contract of its entry session
  (the previous session's volume leader) until its exit, priced on that same contract throughout;
  no return ever spans two contracts. An event or week whose held contract has no entry or exit
  mark is dropped (counted). TN exists from 2016-01-12 (launch; earlier TN rows are another
  contract and are never read).
- **R5 Units.** P&L in bp of yield per USD 3k DV01 unit: a leg with DV01 share s earns
  s x (exit - entry price, points) x 100 / dv01_bp, with dv01_bp from
  `ustalpha.risk.dv01.futures_dv01_bp_series` (RISK-1 synthetic CTD, GSW curve strictly before the
  session) of the root on the entry session, fixed for the hold. Accounting only, never a signal.
- **R6 Costs.** desk-v1 through `ustalpha.eval.desk_cost` (the private table; parameters never
  printed). An order of DV01 share s costs s x c_root(3 s) bp of the unit (c = per-order cost at
  size 3 s USD k, size clipped into the fitted range, clips counted). Round trip = entry + exit of
  every leg. Stress (batch 31): every order instead costs one tick (ZT and ZF 1/128, ZN and TN
  1/64, ZB and UB 1/32 of a point; ZT uses the quarter-32nd throughout, the conservative choice)
  plus USD 1.25 per contract, contracts = s x USD 3k / contract DV01 (USD 10 x dv01_bp per
  USD 100k face, USD 20 for ZT's USD 200k).
- **R7 Buybacks (OPS-1).** Every Treasury buyback operation date 2024-05-01..2024-12-31 in
  `data/ops/tsy_buybacks.csv` (any type or bucket) is a buyback day. AUCSECT-1: an event with a
  buyback day among its hold sessions (entry to exit, inclusive) is dropped. XSROOT-WF-1: buyback
  days are dense in late 2024 (about weekly), so the week is kept and the P&L of each buyback
  session (prior 15:00 mark to that session's 15:00 mark, or the part of it inside the week) is set
  to zero; training targets are untouched (no training week reaches 2024-05).
- **R8 Statistics.** Daily series = P&L booked on the session of each mark interval's end, costs on
  the entry and exit sessions, summed over every calendar session of the window (flat days zero).
  Floored t = mean / max(iid, NW10, NW21) SE (batch 31). Weekly series (XSROOT-WF-1): one value per
  rebalance week; its "NW t" is floored the same way with SE = max(iid, NW4, NW13); Sharpe =
  mean / sd x sqrt(52) (weekly) or sqrt(252) (daily). Two-sided normal p-values; Holm within a card's
  secondaries.

AUCSECT-1

- **A1 Events.** Every nominal coupon auction (inflation_index_security = No, floating_rate = No,
  new issues and reopenings) in `configs/calendars/treasury_auctions_notes_bonds.csv` with auction
  date T in 2010-06-07..2024-12-31. Centre root by original term: 2-year ZT, 3-year skipped, 5-year
  ZF, 7-year ZN, 10-year TN (ZN when the entry session is before 2016-01-12), 20-year ZB, 30-year UB.
  An event belongs to the window of T.
- **A2 Fly.** Listed roots in curve order ZT, ZF, ZN, TN, ZB, UB (TN only from 2016-01-12). The
  centre is short DV01 share 1; its listed neighbours are long with share 1/2 each ("DV01-weighted
  average of its listed neighbours": equal DV01 halves), so the fly is DV01-neutral. ZT and UB have
  one neighbour (ZF; ZB), long share 1. Before TN, ZN's neighbours are ZF and ZB; from 2016 TN's
  are ZN and ZB and ZB's (20-year) are TN and UB.
- **A3 Clocks.** C = the auction's closing time from the calendar (13:00 for most; 11:30, 11:00 or
  10:00 on the listed early days). H1 (pre): enter at the 15:00 mark of T-3, exit at the pre-mark
  C - 5 min on T (12:55 for a 13:00 close). H2 (post, secondary): enter at the post-mark C + 5 min on
  T (13:05), exit at the 15:00 mark of T+2. Intermediate 15:00 marks book the daily P&L.
- **A4 Exclusions.** An event is dropped when any session from its entry session to its exit
  session (inclusive) is one of the last two sessions of a calendar month, inside T-2..T+1 of a
  scheduled FOMC statement (`configs/calendars/fomc_events.csv`, scheduled = 1), a buyback day (R7),
  or when T-3 precedes the first calendar session or T+2 follows the last. Counts are reported by
  reason.
- **A5 Netting.** "Overlapping auctions in one week net before cost": all of one arm's orders at the
  same session, clock and contract are summed (signed DV01 share) before cost; the netted order's
  cost is shared among the contributing events in proportion to their absolute shares. H1 and H2
  are separate arms and never net with each other.
- **A6 Gates (batch 31).** L0 on development: floored daily t >= 2.0, sign in 2 of 3 sub-periods
  (2010-12, 2013-15, 2016-18; mean net per event > 0), gross per event >= 3x the un-netted
  round trip, validation MDE (2 x per-event net sd / sqrt(expected validation events)) <= the
  development mean net, and >= 100 development events (fewer cannot pass on t alone). Book
  admission (batch 16) on development and validation: net > 0 in both, development floored t >= 1.0,
  net without the five best sessions > 0 in each, no calendar year above 40% of development or 60%
  of validation net, |daily correlation with the EOM-1 H1 proxy| < 0.3 (development + validation;
  proxy = long ZN, front at E-3, 15:00 E-3 to 15:00 E); plus net > 0 in recent. H1 alone decides.

XSROOT-WF-1

- **X1 Book and target.** Roots ZT, ZF, ZN, TN (from 2016-01-12), ZB, UB. Rebalance = the last
  session of each calendar week with a ZN 15:00 mark; the hold runs from its 15:00 mark to the next
  rebalance's 15:00 mark on the entry front contract (R4). Target = each root's weekly long return
  (bp per USD 3k DV01 = minus the DV01-normalised yield change) minus the cross-root mean that week.
  The card states the target as the yield change and goes long the highest forecasts; ranking by
  the forecast of the long return is the same book with the sign made consistent (ruling, not a
  choice of direction after data).
- **X2 Features** (all known at the rebalance's 15:00, then ranked across the roots present that
  date to centred ranks in [-0.5, 0.5]; a missing value is set to the neutral 0):
  1. carry and roll-down over one week (`ustalpha.data.gsw.carry_rolldown_bp`, maturity = the
     shortest deliverable term of the root's grade, horizon 12/52 months) from the latest GSW row
     with `available_at` on or before the rebalance date;
  2. value: the root's chained weekly yield index minus its mean over the last 52 rebalances
     (>= 26 present);
  3-5. momentum: summed weekly long returns over the last 4, 13 and 52 weeks (all present);
  6. auction-cycle position: 1 when an auction of the root's tenor (A1 mapping; before TN, ZN maps
     to 7- and 10-year) falls in the coming hold week, else 0 (the schedule is announced in advance);
  7. open-interest change: log change over four rebalances of the root's total outright open
     interest, latest trade date whose `open_interest_at` is at or before the cutoff;
  8. TFF positioning: leveraged-money (long - short) / open interest, futures-only report, the
     latest with `available_at` at or before the cutoff (contract codes 042601 ZT, 044601 ZF, 043602
     ZN, 043607 TN, 020601 ZB, 020604 UB);
  9. implied repo minus SOFR of the front contract's CTD (`data/derived/basis/v1`, eod snapshot,
     latest session known by the cutoff; from 2018 only, neutral before);
  10. CTD switch: 1 if any front eod basis row of the last five known sessions flags a switch
     (from 2018, neutral before).
  Option IV by root is dropped: `data/features/v1/option_chain` covers ZF, ZN and ZB only, so it
  cannot rank the six roots.
- **X3 Model.** Ridge (intercept, alpha grid 1, 10, 100, 1000, 10000) plus a shallow regression
  tree (depth 1, 2, 3 x min leaf 50, 100, 200; `random_state` 0). Hyperparameters fixed once: train
  on weeks whose exit is at least 5 weeks (35 days) before 2015-01-01 (from 2010-06), choose each
  model's setting by the mean weekly Spearman IC of forecast against target on 2015-2016 entries
  (ties to the more regularised). Combined forecast = mean of the two models' forecasts, each
  z-scored across the roots of the date (a constant forecast scores 0).
- **X4 Walk-forward.** For each test year Y in 2013..2024, refit both models on every week whose
  exit is at least 35 days before Y's first rebalance (5-week embargo), predict the weeks entered in
  Y. The 2013-2016 test years overlap the hyperparameter years: information only. Development (for
  logging) = test years 2013-2018, validation = 2019-2024 (the decision years).
- **X5 Trade and cost.** Long the two highest, short the two lowest forecasts (at least four roots
  present), each leg DV01 share 1/2, DV01-neutral; weekly P&L in bp per USD 3k DV01 a side. Cost as
  written ("desk-v1 per leg"): every leg is entered and exited every week (4 legs x 2 orders at
  share 1/2). Reported beside it, never deciding: the netted cost (orders only for weight changes and
  rolls) and the tick stress.
- **X6 Decision (2019-2024, net).** Sharpe >= 0.7, floored NW t >= 2, at least 4 of 6 calendar
  years with positive net sum, and Sharpe above the 95th percentile of a 100-run placebo: in each
  run the feature vectors are permuted across the roots inside every date (all dates, train and
  test), the walk-forward is rerun with the fixed hyperparameters, and the 2019-2024 net Sharpe is
  recorded (`numpy.random.default_rng(20261209)`).

## Results (after the rulings above)

Desk-v1 at USD 3k DV01; bp of yield per USD 3k DV01 unit. Cost parameters are never shown.

### AUCSECT-1 (H1 decides; H2 is the one secondary)

Events kept / scheduled: H1 638 / 932 (dropped: 3-year 173, FOMC 173, month-end 72, buyback 27,
missing mark 22, outside calendar 3); H2 457 / 934 (month-end 324, FOMC 112, buyback 14, missing
mark 27). Netting at identical clocks saves 0-4% of cost. No size clips.

| arm | window | events | gross / event | net / event | floored daily t | Sharpe (daily) | gross / round trip | tick stress net |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 350 | +0.110 | +0.030 | 0.34 | 0.12 | 1.37 | -0.76 |
| H1 | validation | 205 | +0.320 | +0.245 | 1.28 | 0.92 | 4.13 | -0.47 |
| H1 | recent | 83 | +0.295 | +0.221 | 1.26 | 0.88 | 3.85 | -0.74 |
| H2 | development | 246 | +0.157 | +0.078 | 0.70 | 0.24 | 1.98 | -0.69 |
| H2 | validation | 150 | +0.064 | -0.010 | -0.07 | -0.03 | 0.85 | -0.68 |
| H2 | recent | 61 | -0.337 | -0.412 | -1.17 | -1.10 | negative | -1.32 |

H1 development sub-periods (net / event): 2010-12 +0.04 (97), 2013-15 +0.18 (121), 2016-18 -0.12
(132). By year, development net sums are negative in 2010, 2014, 2017 (about zero) and 2018 (-19 bp,
larger than the development total of +10.5 bp); 2019-2024 are positive in every year (+3.4, +25.5,
+9.6, +11.6, +8.9, +9.4 bp). By centre (development net / event): ZT +0.76, ZF -0.28, ZN -0.25, TN
+0.12, UB +0.12. Correlation with the EOM-1 proxy (dev + val daily): -0.003.

- **L0 (development): fail.** floored t 0.34 < 2; gross 1.37x the round trip < 3x; validation MDE
  0.29 bp > development net 0.03 bp; sub-periods 2 of 3 positive (pass); 350 events (pass).
- **Book admission: fail.** development t 0.34 < 1.0, development net without the five best sessions
  < 0, one development year above 40% of the (small) development net; validation net > 0, validation
  ex-best-5 > 0, validation year share 0.51 <= 0.60, |corr EOM-1| < 0.3 and recent net > 0 pass.
- H2: development t 0.70 (Holm p 0.48 with one secondary), negative in validation and recent; fails
  every gate that matters.
- Every arm loses in every window under the one-tick stress.

**AUCSECT-1: reject at L0.** The pre-auction fly concession is positive gross in every window, but in
development it is about one round trip (1.4x) and its t is 0.34. The steady positive H1 in 2019-2024
(net about +0.22-0.25 bp, t about 1.3, six of six years positive) is a results-informed observation
only: those windows cannot rescue a failed development gate under the batch rules.

### XSROOT-WF-1 (decision on test years 2019-2024)

761 weekly rebalances, 4,263 root-weeks; five weeks lost a root to a missing mark; 220 root-sessions
zeroed as buyback days (late 2024). Hyperparameters (2010-06..2014 train, 2015-2016 inner validation,
mean weekly Spearman IC): ridge alpha 1000 (IC 0.042), tree depth 1 x min leaf 200 (IC -0.007; every
tree setting was negative).

| test years | weeks | gross / week | net / week | net Sharpe | floored NW t | years positive | mean IC | netted-cost Sharpe | tick-stress Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2013-2018 (information) | 313 | -0.01 | -0.08 | -0.15 | -0.36 | 2 of 6 | -0.014 | -0.07 | -1.70 |
| 2019-2024 (decision) | 313 | -0.23 | -0.30 | -0.35 | -0.86 | 2 of 6 | -0.045 | -0.31 | -1.32 |

By year 2019-2024 (net sum, bp): -43.1, -6.9, +41.7, -64.6, -36.0, +14.0. Placebo (100 runs, features
permuted across roots within each date): median Sharpe -0.04, 95th percentile 0.61; 74% of placebo
runs score at or above the real book. Single-feature 2019-2024 IC (information): mom52 +0.080,
mom13 +0.046, auction_next +0.045, oi_chg4 -0.059, value -0.035, the rest within +-0.02.

- **Decision: fail on all four rules** (Sharpe -0.35 < 0.7; t -0.86 < 2; 2 of 6 years positive < 4;
  below the placebo 95th percentile 0.61). Cost is not the reason: gross is negative.

**XSROOT-WF-1: reject.** The walk-forward combination of the listed curve predictors has no
out-of-sample cross-root skill at a one-week horizon, as the card's prior (0.04) expected.

## Process notes

- Independent build from the card texts and the batch file; no other batch-43 folder was read.
- Rulings that another build may read differently: A2 (equal DV01 halves on the wings), A3 (exit and
  entry clocks follow the auction's actual close on 11:30 days), A4 (an event is dropped when any
  session from entry to exit is excluded, not truncated), R7/X5 (buyback days zeroed inside weeks;
  every leg pays a full weekly round trip), X2 (option IV dropped; partial-history features neutral
  before their data starts), X3 (ensemble of date-z-scored ridge and tree forecasts).
- `ruff format`, `ruff check` and `pytest` (18 tests) pass on this folder.
