# L0 batch 41 screen A2 (Claude): SEMI-1 and ZQZT-1

Binding: `research/signals/L0/batch_2026-12-09_b41_closure.md`, its common rules (batch 31,
`batch_2026-12-08_b31_clocks.md`), and the card text of Rank 11 (SEMI-1) and Rank 12 (ZQZT-1) in
`research/ideas/gap_scan_2026-12-07/GAP_SCAN.md`. Run id `claude-r0-20261209`; code
`run_b41a2.py`, tests `test_run_b41a2.py`. Windows: development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024, all computed in one run and reported apart. Nothing dated 2025-01-01 or
later is read. Cost `desk-v1` at USD 3k DV01 per order (`ustalpha.eval.desk_cost`; parameters
never printed); ZQ leg at `tick-v1`.

## Rulings (written before any return was computed)

The card text is silent on the points below; each was fixed before the first run. Data read before
writing them: file schemas, tick sizes in `instruments.parquet`, and ZQ symbol lists on one day (no
price change was read).

### Common

1. **Clock.** `ts_event` / `ts` is the bar start in UTC, converted to New York with `zoneinfo`.
   "px(T)" is the close of the last front-contract bar that starts before T (the batch-31 rule: the
   last trade at or before T). Only bars whose New York calendar date equals `session_date` are used.
2. **Fill.** A decision at T uses bars starting before T. Entry at E >= T: px(E) if the bar behind it
   starts at or after T (a trade after the decision); otherwise the first trade at or after E (the
   open of the first bar starting at or after E) within 60 s; otherwise no trade. Exit at X: px(X);
   if the exit bar is not later than the entry bar, gross is zero.
3. **Front contract.** `front_id` of `data/ref/v1/rolls_volume.parquet` for the session; every price
   of a trade comes from that one contract in one session, so no trade crosses a roll.
4. **Units.** Gross bp of yield per USD 3k DV01 = side x 10^4 x (exit/entry - 1) / D, with the
   library's fixed durations (`ustalpha.book.mtm_sources.DURATION`): ZT 1.9, ZN 6.3, UB 18.5.
5. **Costs.** Net = gross - desk-v1 round trip at 3k DV01 (two orders), read with
   `ustalpha.eval.desk_cost.parse` from the batch-11 desk-v1 extract (`data/studies/l0b11`, which
   holds ZT, ZN and UB; the run checks the shared roots equal the batch-30 extract). One-tick stress:
   one tick per side plus USD 1.25 per contract per side, in bp of yield at the entry price; the tick
   is the traded instrument's `min_price_increment` (`instruments.parquet`; ZT 1/128 for contracts
   expiring to 2018 and 1/256 after; ZN 1/64; UB 1/32). ZQ leg: `tick-v1` = one tick (the
   contract's own increment, in rate bp) plus USD 2.50 per contract per round trip at USD 41.67 per
   bp; its stress is 1.5 ticks (`tick-1.5`).
6. **Exclusions** (`configs/data_quality.csv`): 2014-10-03 (exclude) and the vendor-gap rows
   2020-02-27, 2020-02-28 and 2020-06-30 are dropped whole.
7. **Statistics.** Per-window daily series: net summed per session, zero on the root's other
   sessions of the window. Decision t = mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) of the daily
   series ("floored daily t"). Sub-periods (development): 2010-06-07..2012, 2013-15, 2016-18.
8. **L0 gates** (development, PROCESS section 1): floored t >= 2; net > 0 in 2 of 3 sub-periods;
   mean gross >= 3x the round trip; validation MDE = 2 x sd(net per trade) / sqrt(4 x development
   trades per year) <= development net. Under 100 development trades: underpowered (cannot pass).
9. **Book admission** (batch 16) on development and validation: net > 0 in both; development floored
   t >= 1; mean daily net without the five best days > 0 in both; largest calendar year <= 40% of
   development net and <= 60% of validation net; daily correlation with the EOM-1 proxy < 0.3 on
   pooled development and validation sessions. Recent net > 0 (batch 31) is reported beside it; a
   book candidate needs both. EOM-1 proxy: long ZN from px(15:00) of E-3 to px(15:00) of E (E = last
   ZN session of the month), booked as 15:00-to-15:00 returns of the same contract on E-2, E-1, E;
   zero elsewhere; no cost.
10. **Holm** within each card over H1 and S1, per window, on two-sided normal p of the floored t.
11. **Seal.** Only partitions `year <= 2024` are opened; rows are filtered on `session_date <
    2025-01-01` at read time; every loader records the latest session date it returned and the run
    fails if any is on or after 2025-01-01 (a test checks it). Calendars are cut at 2024-12-31.

### SEMI-1 (H1 ZN, S1 UB; 1-second bars)

12. **Drift-burst t (stated simple estimator).** For a clock minute t, let P(s) be the close of the
    last front bar starting at or before second s (carried forward; bars from 08:40 New York), and
    r_s = ln P(s) - ln P(s-1) for the 900 seconds s = t-900, ..., t-1 (so only bars starting
    before t enter; a second without a trade gives r_s = 0). Then

        mu_t      = sum_{s in W_t} r_s                                   (the 15-minute log return)
        gamma_l   = sum_{s, s-l in W_t} r_s r_{s-l},   l = 0..L
        sigma2_t  = gamma_0 + 2 sum_{l=1..L} (1 - l/(L+1)) gamma_l,      L = 30 seconds
        T_db(t)   = mu_t / sqrt(sigma2_t)

    This is the Christensen, Oomen and Reno (2022) drift-burst statistic
    T = sqrt(h/K2) mu_hat / sigma_hat with a one-sided flat kernel of bandwidth h = 15 minutes
    (so K2 = 1 and the kernel weights cancel) and a Bartlett (Newey-West) long-run variance with a
    30-second lag window in place of their pre-averaged Parzen estimator; no pre-averaging. Under no
    drift it is approximately standard normal. No value when sigma2_t <= 0.
12b. **Amendment after a feature check (written before any SEMI-1 return was computed).** The
    first run found no SEMI-1 trigger in any window. A check of the features alone (no return
    after a clock was read) on 120 sessions each of 2012, 2017 and 2021: with ruling 12, the median
    |T_db| on ZN is 0.34-0.47 (a standard normal gives 0.67), the 99th percentile 1.6-1.8 and the
    maximum 2.6-2.8, so |T_db| > 4 never occurs; |RS_asym| > 0.5 occurs on 0-0.1% of clocks. One-
    second trade prices of these large-tick contracts bounce between bid and ask for minutes, which
    inflates both the 1-second variance and the up and down semivariances. H1 and S1 stay as ruled
    (0 trades, fail). One report-only arm per root (`SEMI-1/R/sub300`, not in Holm, not admissible)
    uses a noise-robust version: the same 15-minute mu_t, with
    sigma2_t = (900 / n_k) x (1/k) x sum of the n_k overlapping k-second log returns squared that
    end inside the window (the subsample-averaged realized variance, k = 300 s; n_k = 900 - k + 1),
    and RS+ and RS- from those same k-second returns. k = 300 was picked as the smallest of 30, 60,
    120 and 300 s whose null bulk is calibrated (median |T| 0.68-0.73 on ZN, 0.77-0.80 on UB);
    |T| > 4 then occurs on about 3-8 in 100,000 ZN clocks and 8-23 in 100,000 UB clocks, so the
    variant is expected to be underpowered before any other filter.
13. **Semivariance asymmetry.** RS+ = sum r_s^2 1{r_s > 0}, RS- = sum r_s^2 1{r_s < 0} over the same
    900 seconds; RS_asym = (RS+ - RS-) / (RS+ + RS-); no value when both are zero.
14. **Volume.** V_t = summed volume of front bars starting in [t-900 s, t). The threshold is 2.5 x
    the median of V at the same clock t over the previous 20 history sessions (strictly before the
    session; history = the root's sessions not excluded whole). Fewer than 20: no trade.
15. **Clocks and sessions.** Decision clocks t = 09:00, 09:01, ..., 14:30 New York. A root's
    sessions are those with front bars both before 09:00 and at or after 14:45 on the session date
    (CME early-close and holiday sessions drop out).
16. **Events.** FOMC days (every date in `configs/calendars/fomc_events.csv`, scheduled or not) are
    excluded whole. Each other event at E blocks [E - 5 min, E + 20 min): 08:30 and 10:00 on every
    session (blanket: most sessions carry a release then and we hold no full calendar of non-BLS
    releases), every note and bond auction close in `treasury_auctions_notes_bonds.csv`
    (`closing_time_comp`), and 14:00 on FOMC minutes days (`fomc_dates.csv`, kind `minutes`). A
    clock t is eligible only if neither its look-back [t - 15 min, t) nor its hold [t, t + 15 min]
    touches a blocked interval. The 08:30 block makes 09:05 the first eligible clock.
17. **Trigger and side.** Trade when |T_db| > 4, |RS_asym| > 0.5 and V_t > 2.5 x median, at an
    eligible clock, with no position open. Side (price) = -sign(mu_t): fade the burst. The number of
    triggers whose RS_asym sign disagrees with T_db is reported (they still trade).
18. **Fills.** Decision t; entry px(t + 1 s) under ruling 2 (the trade in second t, else the first
    trade within 60 s); exit px(t + 15 min). One position at a time per root: after a trade the next
    decision clock is the first one at or after its exit. Trades run 09:05..14:45.

### ZQZT-1 (H1 ZT; S1 ZQ-hedged)

19. **Events.** CPI and Employment Situation dates in `configs/events/us_bls_0830_2009_2026.csv`
    (08:30), one event per date, 2010..2024. Trades from 2010-06-07; earlier events only feed the
    trailing estimates.
20. **ZT move.** ZT from `data/panels/rates_1m/v1` (front, 1-minute bars; the run checks the panel's
    instrument against `rolls_volume.parquet`). dZT = yield-bp change px(08:29) -> px(08:32) =
    -10^4 (px32/px29 - 1) / 1.9 (positive = yields up). Each px needs a bar starting within 5 minutes
    before its clock, else the event has no value.
21. **Next-meeting ZQ.** The next meeting is the first scheduled FOMC decision date (`fomc_events.csv`,
    `scheduled == 1`) on or after the event date. With decision day m in a month of N days, the new
    rate applies to N - m days of that month (effective the next day). If N - m >= 7, the contract
    is the meeting month with weight w = N / (N - m); otherwise the next month's contract with
    w = 1. ZQ rate change = -100 x (price change); dZQ = w x the rate change from px(08:29) to
    px(08:32) of that contract, bp. For ZQ px(T) is the close of the contract's last 1-minute bar
    starting before T, searched back up to 5 calendar days (ZQ trades thinly; a quiet contract keeps
    its last price); dZQ = 0 when the contract did not trade in [08:29, 08:32). No earlier trade:
    no value.
22. **Beta and residual.** beta = sum(x y) / sum(x^2) over the previous 24 valued events (x = dZQ,
    y = dZT; no intercept, matching e = dZT - beta x dZQ); beta = 0 when sum(x^2) = 0 (no ZQ
    information, so e = dZT). e of every event uses its own trailing beta, so e exists from the
    25th valued event on. Trade when the 24 previous valued events all carry an e (48 valued events
    of history), |e| > the median of |e| over those 24, and dZQ != 0.
23. **Side.** "Hold ZT in sign(e)" is read as a position in the direction of the yield residual,
    as the card's mechanism says (slower accounts continue the repricing): yields up (e > 0) is short
    ZT. Price side = -sign(e).
24. **Fills.** Decision at 08:32:00 (the 08:31 bar is complete); entry px(08:33) under ruling 2 (the
    08:32 bar's close, else the open of the first bar starting 08:33..08:34); exit px(09:00).
25. **S1 hedge.** Add the next-meeting ZQ leg against beta: P&L (yield bp per 3k DV01 of ZT) =
    sign(e) x (dy_ZT - beta x dZQ_w) over the hold, with ZQ entry and exit by ruling 2 on its own bars
    (a contract that does not trade keeps its last price, so its P&L is zero). The ZQ leg carries
    |beta| x w x USD 3k of the contract's own-rate DV01; its tick-v1 cost (ruling 5) scales by
    |beta| x w. With beta = 0 there is no leg.

## Data checks

- Seal: the latest session loaded is 2024-12-31; no partition after 2024 was opened (test
  `test_results_max_date_loaded_before_seal`, and a live sealed read of the ZT panel).
- SEMI-1: 3,640 ZN and 3,640 UB sessions with a full day (ruling 15); 122 excluded whole (FOMC and
  data quality). 872,827 eligible decision clocks per root from 2010-06-07 after the event blocks.
- ZQZT-1: 359 CPI and payroll dates 2010-2024; 346 carry a fresh ZT price at 08:29 and 08:32 (13
  do not, mostly before the ZT panel starts in June 2010). The ZT panel's instrument equals the
  rolls-file front on every session. dZQ = 0 on 74% of the development events and 62% of all
  events (zero lower bound and thin ZQ trading). The next month's contract is used on 24% of
  events. With the 48-event history and the dZQ != 0 condition, the first development trade is in
  2014. At the trades the median |beta| is 1.93 and the median weight w is 1.72, so the ZQ hedge leg
  carries about 3.3x the ZT DV01 and its tick-v1 cost dominates S1.

## Results

Each cell: trades, net bp per trade (desk-v1, USD 3k DV01), floored daily t. Gross / round trip on
development. Stress = one tick per side plus fees (ZQ leg 1.5 ticks).

| arm | development | validation | recent | dev gross/RT | L0 |
|---|---|---|---|---|---|
| SEMI-1 H1 (ZN) | 0 | 0 | 0 | - | fail (no trades) |
| SEMI-1 S1 (UB) | 0 | 0 | 0 | - | fail (no trades) |
| SEMI-1 R sub300 ZN (report only) | 1, +0.14 | 0 | 0 | 3.6 | fail (1 trade) |
| SEMI-1 R sub300 UB (report only) | 1, +0.55 | 0 | 0 | 12.7 | fail (1 trade) |
| ZQZT-1 H1 (ZT) | 22, +0.03 (0.15) | 29, +1.26 (2.34) | 16, +0.30 (0.37) | 1.9 | fail |
| ZQZT-1 S1 (ZQ-hedged) | 22, -1.38 (-2.96) | 29, -0.25 (-0.64) | 16, -3.03 (-1.89) | -0.3 | fail |

**SEMI-1.** Under the ruled estimator (ruling 12) |T_db| never exceeds 4 on either root: the
largest value over all eligible clocks 2010-2024 is 3.1 (ZN) and 3.6 (UB). One-second trade prices
of these large-tick contracts bounce for minutes, so the variance is overstated and the 1-second
semivariances are nearly symmetric. The noise-robust variant (ruling 12b, 5-minute subsampled
variance) has |T| > 4 on 6 ZN and 35 UB clocks in 15 years and, with the volume and asymmetry
filters and the event blocks, one trade per root, both in development. The card cannot be screened
as written: drift bursts of this size are about one event a decade on these contracts, and under
any estimator the rule is far below the 100-trade power floor.

**ZQZT-1 H1.** Development: 22 trades (2014-2018 only), net +0.03 bp, t 0.15, gross 1.9x the round
trip; sub-periods: 2010-12 no trade, 2013-15 +0.09, 2016-18 -0.01; validation MDE 0.66 bp against a
development mean of 0.03. Under the stress development net is -0.75 bp. Validation is +1.26 bp (t
2.34) but 18 of its 29 trades and 97% of its net are 2022 (the hiking year: +1.97 bp a trade); 2019
to 2021 are near zero or negative. Recent +0.30 bp (t 0.37; 2023 -0.33, 2024 +0.68). Book admission
fails on development t (0.15 < 1), the five-best-days check and year concentration in both windows.
**ZQZT-1 S1** loses in every window: the ZQ leg's tick-v1 cost (about 1.0-1.3 bp a trade at the
hedge ratio) is larger than any gross, as the card predicted; gross before cost is also negative in
development.

**Holm within card** (H1, S1; two-sided p of floored t): development H1 0.88, S1 0.006 (negative);
validation H1 0.039, S1 0.52; recent H1 0.71, S1 0.12. SEMI-1 has no testable arm.

**Book admission (batch 16)**: no arm admitted; recent net > 0 holds only for ZQZT-1 H1. EOM-1
proxy correlation is about 0 for every arm with trades.

## Verdict

Both cards rejected at L0. SEMI-1: no trade in any window (the ruled drift-burst t never reaches 4);
a noise-robust variant gives one trade per root in 15 years. ZQZT-1: H1 has no development edge
(net +0.03 bp, t 0.15, gross 1.9x the round trip, 22 trades) and its validation gain is one year,
2022; the ZQ-hedged secondary loses to the ZQ cost. Every number is in `results.json` and
`trials.jsonl` (run id `claude-r0-20261209`).
