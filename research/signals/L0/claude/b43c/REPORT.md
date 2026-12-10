# L0 batch 43, screen C (Claude): AUCSECT-1 and XSROOT-WF-1

Binding: `research/signals/L0/batch_2026-12-09_b43_breadth2.md` (pass rules, common rules), the batch
31 common rules (`batch_2026-12-08_b31_clocks.md`) and the card texts in
`research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`, sections 4 (AUCSECT-1) and 7 (XSROOT-WF-1).
Run id `claude-r0-20261209`, cost `desk-v1` at USD 3k DV01 per unit through
`ustalpha.eval.desk_cost` (parameters never printed), stress one tick per order side. Code
`run_b43c.py`, tests `test_run_b43c.py`, numbers `results.json` and `trials.jsonl`. Units: bp of yield
per USD 3k DV01 unit. Nothing dated 2025-01-01 or later is read: every reader filters on the date in
the query, and `results.json` `sealed_max` records the latest date read per input.

## Rulings (written before any return was computed)

The files are silent on the points below. Each ruling was fixed before the first run. The only data
read before writing them were coverage counts (auctions per year and closing time, open-interest rows,
TFF report dates, mark counts per root) and the desk-cost size range (booleans only).

### Common

- **C1 Calendar.** Sessions = the ZN sessions with a 15:00 New York mark from
  `ustalpha.screen.marks.treasury_marks` (close of the last front one-minute bar starting
  14:00-14:59; front = `rolls_volume` front; at a `roll_out` mark the position is carried into the
  next contract at that contract's own mark, so no return spans two contracts). CME holiday and
  early-close sessions have no mark and are not sessions; a return into the next session spans them
  inside one contract. Sessions run 2010-06-08..2024-12-31.
- **C2 Yield units.** A leg's daily P&L is `long_ret_bp` of that helper: price change of the held
  contract times 100 / `dv01_bp` (RISK-1 GSW DV01 dated strictly before the session) at the start of
  the interval, i.e. a constant USD 3k DV01 position rebalanced daily at no cost. A roll gap (NaN) or
  a missing mark of a needed leg drops an AUCSECT-1 event; in XSROOT-WF-1 it counts as zero.
- **C3 Cost.** desk-v1 per order through `desk_cost.load()`. An order of q units (q x USD 3k DV01)
  costs q x max(c(3q), c(3)) bp of one unit, the size capped at the fitted maximum (the b42c
  convention: never cheaper per bp than a 3k order). Stress replaces desk-v1 by one tick per order
  side (ZT and ZF 1/128, ZN and TN 1/64, ZB and UB 1/32 of a point) at the session's 100 / `dv01_bp`
  plus USD 1.25 per contract (contracts per unit from `dv01_bp` and face USD 200k ZT, 100k others).
- **C4 Seal and OPS-1.** Every reader stops at 2024-12-31 in its query. Treasury buyback operation
  dates from 2024-05-01 (`data/ops/tsy_buybacks.csv`, any type: OPS-1's unrun holdout footprint) are
  never part of a statistic: AUCSECT-1 drops an event that books P&L on one; XSROOT-WF-1 drops that
  session's return from the week's P&L.

### AUCSECT-1

- **A1 Events.** `configs/calendars/treasury_auctions_notes_bonds.csv`, auctions 2010-06-07..2024-12-31,
  `inflation_index_security` = No and `floating_rate` = No (nominal coupons; FRNs carry
  `original_security_term` 2-Year and are excluded). Tenor = `original_security_term`, so reopenings
  count. 3-Year auctions are skipped (card).
- **A2 Centre and neighbours.** Centre: 2y ZT, 5y ZF, 7y ZN, 10y TN when T-3 is on or after TN's
  first mark (2016-01-12), else ZN, 20y ZB, 30y UB. Root order ZT, ZF, ZN, TN, ZB, UB, with TN in the
  order only in its era (same date test). Listed neighbours = the adjacent roots in that order: ZT and
  UB have one; before TN, ZN (7y and 10y) sits between ZF and ZB; in the TN era ZN is between ZF and
  TN, TN between ZN and ZB, ZB between TN and UB.
- **A3 Weights.** H1: centre -1 unit, each neighbour +1/k unit (k neighbours): DV01-neutral, P&L per
  USD 3k DV01 of the centre. H2 is the same fly reversed (long centre).
- **A4 Clocks.** C = `closing_time_comp` (13:00 for most; 55 events close at 11:30, one at 11:00,
  one at 10:00). The card's 12:55 and 13:05 are read as five minutes either side of the close: H1 from
  the 15:00 mark of T-3 to C - 5 min on T; H2 from C + 5 min on T to the 15:00 mark of T+2. T must be
  a session (C1); T-k and T+k count sessions.
- **A5 Intraday prices.** px(X) = close of the last `rates_1m` panel front bar of session T that
  starts in [X - 15 min, X), in the contract held into T (the instrument of T's mark); bars are
  labelled by start, so the bar starting at 12:54 closes at 12:55. H2 entry must come from a bar
  starting at or after C (no pre-result price); if there is none, the fill is the close of the first
  bar starting in [X, X + 5 min). A missing price drops the event.
- **A6 Leg P&L.** H1 = `long_ret_bp` on T-2 and T-1 plus the stub (px(C - 5) - previous mark of the
  same contract) x 100 / `dv01_bp`(T-1). H2 = the stub (mark(T) - px(C + 5)) x 100 / `dv01_bp`(T) plus
  `long_ret_bp` on T+1 and T+2. Each piece is booked on its session; costs on the order's session.
- **A7 Exclusions.** An event is dropped if a session on which it books P&L (H1: T-2, T-1, T; H2: T,
  T+1, T+2) is (a) one of the last two sessions of a calendar month (C1 calendar), (b) within F-2..F+1
  of a scheduled FOMC statement F (`configs/calendars/fomc_events.csv`, `scheduled` = 1; FOMC-1 is the
  scheduled clock), or (c) a C4 buyback date. Information arm `H1all`: H1 without (a) and (b).
- **A8 Netting.** Within one arm, orders at the same time in the same root and contract net before
  cost (entries at a shared 15:00 mark, two auctions on one day). The netted cost is allocated back to
  the events in proportion to their order size. A held position that passes a `roll_out` mark (H1: T-2,
  T-1; H2: T, T+1) costs one order in each contract, netted the same way. The 3x-gross gate uses each
  event's standalone entry plus exit cost (no netting, no roll orders): the fly's desk round trip.
- **A9 Statistics.** Trades = events, assigned to windows by T. Daily series = net booked per session
  over every C1 session of the window, zero when nothing is booked. Floored t = mean / max(SE iid, NW
  lag 10, NW lag 21) of the daily series. Holm over H1 and H2 within each window (two-sided normal p of
  the floored t); H1 alone decides. Top-5 share = the five best days' net over the window's net.
- **A10 Gates (batch 31).** L0 on development: floored t >= 2.0; net > 0 in 2 of 3 sub-periods
  (2010-06-07..2012, 2013-2015, 2016-2018); mean gross >= 3x the mean desk round trip (A8); validation
  MDE = 2 x sd(net per trade) / sqrt(4 x development trades per year) <= development mean net; under
  100 development trades is underpowered. Book admission: net > 0 in development and validation;
  development floored t >= 1.0; daily mean without the five best days > 0 in both; largest calendar
  year <= 40% of development net and <= 60% of validation net; daily correlation with the EOM-1 proxy
  < 0.3 on pooled development and validation sessions; recent net > 0.
- **A11 EOM-1 proxy.** Long ZN from the 15:00 mark of E-3 to that of E (E = last C1 session of the
  month), booked as `long_ret_bp` on E-2, E-1, E; no cost.

### XSROOT-WF-1

- **X1 Grid.** Roots ZT, ZF, ZN, TN (from its first mark, 2016-01-12), ZB, UB. Rebalance date F = the
  last C1 session of each ISO week (Friday, or earlier in a holiday week). A week runs from F's 15:00
  mark to the next F's mark; the last test week ends at 2024-12-31.
- **X2 Target and sign.** Week return of a root = sum of `long_ret_bp` over the sessions after F up to
  and including the next F (= minus the DV01-normalised yield change), minus the cross-root mean that
  week. The card states the target as a yield change; I use its negative so that "long the two highest
  forecasts" buys the roots expected to outperform (the only reading under which the trade rule makes
  sense).
- **X3 Features** (all known at F's mark):
  carry = (front mark - second contract's last price in the 14:00 hour) x 100 / `dv01_bp`, second =
  `rolls_volume` `second_id`, carried forward up to 5 sessions;
  value = cumulative `long_ret_bp` minus its mean over the last 260 sessions;
  momentum at three horizons = sum of `long_ret_bp` over the last 20, 65 and 260 sessions;
  auction cycle (two features) = sessions from F to the next auction of the root's A2 tenors announced
  by F (`data/cash/securities/auctions.parquet` `announcement_date`; capped at 10, 10 if none), and
  sessions since the last one (capped at 30);
  open-interest change = log of the root's total outright open interest (`ref/v1/daily_stats`) at the
  latest trade date published before F's mark over the value 20 published dates earlier (TN from
  2016-01-11 only);
  TFF positioning (two features) = the 4-report change in asset-manager and in leveraged-fund net
  (long - short) as a share of open interest (futures-only, by the root's CFTC code), latest report
  with `available_at` before F's mark.
  **Dropped for want of data** (a departure, recorded): CTD switches and implied repo minus SOFR (our
  basis data start in 2018, SOFR in 2018-04) and option IV by root (option chains for ZF, ZN, ZB only).
- **X4 Ranking.** Each feature is ranked across the roots with a target at F and scaled to [-1, 1];
  a missing value gets 0. Training starts at the first F at which 52-week momentum exists for five
  roots (2011).
- **X5 Models.** Ridge and a decision tree (scikit-learn; tree `random_state` 0). Forecast = mean of the
  two models' predictions, each ranked across roots at F and scaled to [-1, 1]; ties go to the ridge
  prediction, then root order. Hyperparameters, chosen once: ridge alpha in {0.1, 1, 10, 100, 1000};
  tree depth in {1, 2, 3} x minimum leaf in {20, 50, 100}; each picked by the mean weekly Spearman IC
  on inner-validation weeks F in 2015-2016 after training on F <= 2014 (5-week embargo); ties go to the
  simpler (larger alpha; smaller depth, larger leaf). They stay fixed for every refit and placebo.
- **X6 Walk-forward.** Test years 2013..2024, refit each January on all rows whose week ended at least
  35 days before the year's first F (5-week embargo). Test years 2013-2016 overlap the tuning window
  and are information only (as all of 2013-2018 is).
- **X7 Trade and cost.** Long the top two forecasts, short the bottom two, one unit each (DV01-neutral).
  Positions carry from week to week: at each F a root trades |new - old| units (|old| + |new| when F is
  its `roll_out` mark); a `roll_out` inside the week costs 2 x |units|; C3 costs. Weeks belong to the
  year of F.
- **X8 Decision (2019-2024 weeks).** Annualised Sharpe of weekly net = mean / sd x sqrt(52) >= 0.7;
  NW t of weekly net (`desk_cost.nw_t`, Bartlett, automatic lag) >= 2; calendar-year net > 0 in at
  least 4 of 6 years; and Sharpe above the 95th percentile (numpy linear) of 100 placebo runs. Placebo
  run k (`default_rng(k)`): at every F (training and test) the feature vectors are permuted across the
  roots present, then the whole walk-forward is rerun with the fixed hyperparameters. 2013-2018 is
  reported for information (trials sample `development`); 2019-2024 is `validation`.

## Data checks (after the rulings, before reading results)

- Seal: the latest date read per input is in `results.json` `sealed_max`; every one is 2024-12-31 or
  earlier (marks and open interest 2024-12-31, auctions 2024-12-26, TFF report 2024-12-24 published
  before 2025). A test asserts it on the real readers.
- AUCSECT-1 events 2010-06-07..2024-12-31: 929 nominal coupon auctions of the six tenors (2y 165, 5y
  172, 7y 183, 10y 177, 20y 57, 30y 175); 174 3-year auctions skipped; 5 dropped because T is not a
  session (Christmas Eve and similar early closes, including the one 10:00 close). Closing times of the
  929: 13:00 891, 11:30 37, 11:00 1 (the counts in A4 were for all auctions since 2010-01, 3-year
  included; the ruling is unchanged).
- Excluded sessions: 350 month-end (last two of each month), 464 FOMC (F-2..F+1), 37 buyback dates
  (2024-05-01 on). H1 lost 238 events to the exclusions and 2 to the grid edge; H2 lost 469. No event
  was lost to a missing intraday price or a roll gap.
- XSROOT-WF-1: 760 weeks, 4,268 (week, root) rows; training starts 2011-06-24 (52-week momentum for
  five roots). Feature coverage (share of rows with a raw value; the rest get rank 0): carry 58% (the
  second contract often has no trade in the 14:00 hour: ZT 56%, ZF 55%, ZN 80%, TN 30%, ZB 81%, UB
  36%), value and 52-week momentum 92%, others 98-100%. Tuning (X5) chose ridge alpha 10 (inner IC
  0.099) and a depth-3 tree with minimum leaf 50 (inner IC 0.042).

## Results

Units: bp of yield per USD 3k DV01 unit (AUCSECT-1: per event, unit = the centre leg; XSROOT-WF-1: per
week, four legs of one unit). Net = after desk-v1. "x RT" = mean gross over the mean standalone desk
round trip of the fly (about 0.08 bp).

### AUCSECT-1

Cells: events, gross, net per event, floored daily t.

| arm | development | validation | recent | dev x RT |
|---|---|---|---|---|
| **H1** (pre, T-3 15:00 to C-5) | 381, +0.075, -0.008, t -0.09 | 214, +0.385, +0.306, t +1.68 | 94, +0.213, +0.135, t +0.80 | 0.90x |
| H2 (post, C+5 to T+2 15:00) | 251, +0.188, +0.106, t +1.00 | 147, +0.083, +0.004, t +0.03 | 62, -0.309, -0.387, t -1.10 | 2.29x |
| H1all (H1 without month-end/FOMC exclusions; information) | 511, +0.032, -0.052, t -0.62 | 273, +0.346, +0.266, t +1.76 | 111, +0.231, +0.152, t +1.01 | 0.38x |

- Holm (H1, H2) p: development 0.93 / 0.63, validation 0.19 / 0.98, recent 0.54 / 0.54.
- H1 development sub-periods (net sums): 2010-12 -17.9 bp, 2013-15 +23.6, 2016-18 -8.8: one of
  three positive. Validation MDE 0.32 bp against a development mean of -0.01. By year, development
  net per event ranges -0.77 (2010) to +0.40 (2015); 2018 -0.38.
- H1 by centre tenor (net per event, dev / val / recent): 2y +0.53 / +1.07 / +0.88; 5y -0.20 / +0.16
  / -0.68; 7y +0.03 / -0.13 / +0.18; 10y -0.35 / +0.29 / +0.17; 20y - / -0.46 / -0.30; 30y +0.08 /
  +0.59 / +0.51. Only the 2-year fly (short ZT, long ZF) is positive in all three windows
  (69 / 34 / 18 events): a results-informed lead, not a finding.
- Impulse path (mean gross per segment, H1, dev / val / recent): T-2 -0.11 / +0.08 / +0.08; T-1
  +0.06 / +0.12 / +0.12; T to C-5 +0.12 / +0.18 / +0.01. H2: T after C+5 +0.02 / +0.07 / +0.02; T+1
  +0.11 / +0.13 / -0.17; T+2 +0.06 / -0.11 / -0.16. The pre-auction cheapening of the auctioned
  sector is absent in 2010-2018 and about 0.3-0.4 bp an event in 2019-2022; no reliable post-auction
  give-back.
- Stress (one tick per side): H1 net -0.80 / -0.38 / -0.79 bp per event; every arm negative in every
  window.
- Correlations (daily, pooled development + validation): H1 with the EOM-1 proxy -0.01, H2 -0.13; H1
  with H2 +0.06.

| gate (H1) | value | pass |
|---|---|---|
| development floored daily t >= 2 | -0.09 | no |
| net > 0 in 2 of 3 sub-periods | 1 of 3 | no |
| gross >= 3x round trip | 0.90x | no |
| validation MDE <= development mean | 0.32 vs -0.01 | no |
| book: net > 0 development / validation | -0.001 / +0.066 per session | no / yes |
| book: development t >= 1; ex-best-5 > 0 dev / val; year cap dev / val | -0.09; no / yes; no / yes | no |
| book: EOM-1 correlation < 0.3; recent net > 0 | -0.01; +0.135 | yes; yes |

H2 also fails L0 (t 1.00, 2.3x round trip, MDE 0.31 > 0.11) and admission (validation ex-best-5,
both year caps, recent net -0.39).

### XSROOT-WF-1

| test weeks | weeks | gross / week | net / week | Sharpe net | NW t | years > 0 | placebo p95 | IC |
|---|---|---|---|---|---|---|---|---|
| 2013-2018 (information) | 313 | -0.18 | -0.25 | -0.24 | -0.57 | 2 of 6 | 0.51 | +0.021 |
| **2019-2024 (decision)** | 313 | +0.31 | +0.23 | **+0.15** | **+0.32** | **3 of 6** | **0.44** | -0.003 |

- Net by year (bp, sum of weeks): 2013 -70, 2014 +68, 2015 -54, 2016 +21, 2017 -29, 2018 -14; 2019 -39,
  2020 -53, 2021 +31, 2022 +48, 2023 -28, 2024 +112. Weekly net sd 7.6 (2013-18) and 11.2 bp (2019-24)
  against a desk cost of 0.06-0.08 bp a week: cost is not binding, signal is (as the card said).
- 20% of placebo runs beat the real 2019-2024 Sharpe (66% in 2013-2018). Stress (one tick per side):
  Sharpe -0.72 / -0.34.
- The book leans one way: ZN long in 427 of 626 test weeks (short 14), ZT short in 388, UB long in 329.
  Much of the forecast is a persistent belly-long, front-short curve position rather than a weekly
  ranking.

| gate (2019-2024) | value | pass |
|---|---|---|
| Sharpe >= 0.7 | 0.15 | no |
| NW t >= 2 | 0.32 | no |
| at least 4 of 6 years positive | 3 | no |
| above placebo 95th percentile | 0.15 vs 0.44 | no |

## Verdicts (screen C; the batch needs build D to agree)

- **AUCSECT-1: fail.** H1 fails every L0 gate in development (t -0.09, gross 0.9x the fly's round trip)
  and the book admission (development net <= 0). Pooling every tenor does not rescue a pre-auction
  sector concession in 2010-2018; it appears in 2019-2022 (+0.31 bp net, t 1.68) and weakly in
  2023-2024 (+0.14, t 0.80), but validation can only veto. H2 fails both. Only the 2-year fly is
  positive in every window (lead, labelled results-informed).
- **XSROOT-WF-1: fail** on all four decision gates (Sharpe 0.15, NW t 0.32, 3 of 6 years, below the
  placebo 95th percentile 0.44). The walk-forward ranking has no out-of-sample IC (+0.02 and -0.00).

## Departures and uncertainty

- XSROOT-WF-1 uses 8 of the card's 11 inputs (10 features): CTD switches, implied repo minus SOFR and
  option IV by root were dropped for want of 2010-2017 or per-root data (X3). The card's control
  ("permuted-root target") is implemented as the pre-registered feature-to-root placebo.
- Carry coverage is 58%; a missing carry gets the middle rank, which weakens that one feature.
- AUCSECT-1 reads "12:55 / 13:05" as five minutes either side of the close (A4); 38 events close
  before 13:00.
- Daily series are booked by session while events are assigned to windows by auction date; at the
  window edges a few sessions of P&L fall into the next window's daily series.
