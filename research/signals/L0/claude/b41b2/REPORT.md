# L0 batch 41, screen B2 (Claude, `claude-r1-20261209`): SEMI-1 and ZQZT-1

Binding text: `research/signals/L0/batch_2026-12-09_b41_closure.md`, its common rules (batch 31,
`batch_2026-12-08_b31_clocks.md`), and the cards in `research/ideas/gap_scan_2026-12-07/GAP_SCAN.md`
(Rank 11 SEMI-1, Rank 12 ZQZT-1, "Exact L0 rule"). Independent build from the card text; no other
b41 folder was read. Code: `run_b41b2.py`; tests: `test_run_b41b2.py`.

## Rulings (written before any return was computed)

Common

1. **Seal.** Every market-data read filters on partition `year <= 2024` and `session_date <
   2025-01-01` before loading; partitions of 2025 or later raise. Calendar rows dated 2025+ are
   dropped on read. The run records the latest session loaded per source and a test asserts it is
   before 2025-01-01.
2. **Windows.** Development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, one run,
   reported apart. Sub-periods 2010-12, 2013-15, 2016-18.
3. **Clock.** New York wall clock from tz-aware UTC. Bars are labelled by their start; P(T) = close of
   the last bar with volume of the contract that starts before T in the same session.
4. **Front contract** by `data/ref/v1/rolls_volume.parquet` (starts 2010-06-08); one contract per
   trade, so no trade crosses a roll. Data-quality sessions of `configs/data_quality.csv`
   (2014-10-03, 2020-02-27, 2020-02-28, 2020-06-30) are never trade sessions.
5. **P&L.** bp of yield per USD 3k DV01 (REL-1 convention): long-futures return
   `(P_exit / P_entry - 1) x 1e4 / D` with fixed D = 6.3 (ZN), 22.0 (UB), 1.9 (ZT).
6. **Costs.** desk-v1 per order at USD 3k DV01 via `ustalpha.eval.desk_cost` (private table, never
   printed); round trip = two orders. One-tick stress: one tick per side plus USD 1.25 per contract
   per side, in place of desk-v1. ZT tick 1/128 before session 2019-01-14 and 1/256 from it (CME
   definition records), ZN 1/64, UB 1/32.
7. **Statistics.** Daily series = net P&L summed per session over every session of the window (zero
   when flat). Floored daily t = mean / max(iid SE, NW(10) SE, NW(21) SE). Gross/round-trip = mean
   gross / mean round-trip cost.
8. **Gates.** L0 on development: >= 100 trades, floored t >= 2, positive net in >= 2 of 3
   sub-periods, gross >= 3x round trip, validation MDE (2 sd / sqrt(expected validation trades)) <=
   development net. Book admission (batch 16): net > 0 in development and validation, development
   floored t >= 1, net without the five best sessions > 0 in each, no calendar year above 40% of
   development (60% of validation) net, |daily correlation with an EOM-1 proxy| < 0.3 over
   development and validation; plus recent net > 0 (batch 31). EOM-1 proxy: long ZN one unit from
   P(15:00) of E-3 to P(15:00) of E (E = last session of the month), booked daily inside one
   contract, from the same ZN 1-second tape.
9. **Holm** within each card over its two arms {H1, S1}, from the two-sided normal p of the
   development floored t.

SEMI-1

10. **Decision clock.** Every whole minute t from 09:00 to 14:30 New York. Inputs are the 1-second
    bars that start in [t - 15 min, t) (complete at t). Entry at P(t + 1 s) (the price at the end of
    the second that starts at t: crossing immediately), exit at P(t + 15 min).
11. **Drift-burst t (after Christensen, Oomen and Reno 2022, "The drift burst hypothesis", J.
    Econometrics).** On a 1-second calendar grid of log prices y_s (last trade, carried forward),
    pre-averaged returns rb_s = (y_s - y_{s-5}) / 5 (flat pre-averaging window k = 5 s, against
    bid-ask bounce). Over the 900 seconds of the look-back, with left-sided exponential kernels
    w_s = exp(-(t - s_end)/h), h = 300 s (mean) and w'_s with h' = 5h = 1500 s (variance, as the
    paper's h' = 5h):
    `mu = sum w_s rb_s`, `sigma2 = [sum w'_s rb_s^2 + 2 sum_{L=1..10} parzen(L/10) sum w'_s rb_s rb_{s-L}] / sum w'_s`
    (Parzen HAC for the pre-averaging and noise dependence, pairs inside the window only), and
    `T_db = mu / sqrt(sigma2 x sum w_s^2)`. Under no drift and constant volatility this is
    approximately N(0, 1); it is the paper's `sqrt(h/K2) mu_hat / sigma_hat` with the kernel sums
    taken exactly over the truncated 15-minute window instead of their continuous limits.
12. **RS asymmetry.** Raw 1-second returns r_s over the look-back; RS+ = sum r^2 (r > 0), RS- = sum
    r^2 (r < 0); RS_asym = (RS+ - RS-)/(RS+ + RS-); undefined with no price change.
13. **Volume.** Front-contract volume of the look-back over the median of the same clock's look-back
    volume in the previous 20 sessions of the tape (all sessions, today excluded; 20 required).
14. **Trigger.** |T_db| > 4, |RS_asym| > 0.5 and volume ratio > 2.5. Position = -sign(T_db) (fade
    the burst; the RS sign is not required to agree; disagreements are counted). One position at a
    time: triggers while a trade is open are ignored; the next decision may be the exit minute.
15. **Event windows.** Spans [E - 5 min, E + 15 min) around: 08:30 and 10:00 every session (many
    releases at both clocks are missing from local calendars; the 08:30 span ends 08:45, so it
    never blocks 09:00), every note/bond/TIPS/FRN auction close in
    `configs/calendars/treasury_auctions_notes_bonds.csv`, and FOMC minutes (14:00). Whole sessions
    excluded: scheduled FOMC statement days, unscheduled FOMC action days, SIFMA early closes,
    sessions whose ZN tape ends before 15:00 New York on the session date (unlisted early closes),
    and US federal holidays on which futures trade (cash closed). A decision is dropped when
    [t - 15 min, t + 15 min) touches any span.
16. **S1** is the same rule on UB.

ZQZT-1

17. **Events.** Dates of `Consumer Price Index` and `Employment Situation (NFP)` rows of
    `configs/events/us_bls_0830_2009_2026.csv` (08:30), one event per date.
18. **dZT** = ZT yield change 08:29 to 08:32 = -(P(08:32)/P(08:29) - 1) x 1e4 / 1.9 from the ZT
    front 1-minute panel (`data/panels/rates_1m/v1`, its front checked equal to the roll file).
19. **Next-meeting ZQ, meeting-day weighting.** The next scheduled FOMC statement on or after the
    event date (`fomc_events.csv`, scheduled = 1). With statement day d in a month of N days, the new
    rate applies to the N - d remaining days: use that month's ZQ contract with weight w = N/(N - d)
    (Kuttner 2001). If N - d < 7, use the next month's contract with w = 1 (Gurkaynak, Sack and
    Swanson 2005). dZQ = w x the ZQ rate change 08:29 to 08:32 in bp, rate = 100 - price, from that
    contract's 1-minute bars (outright symbol only). A ZQ price with no trade earlier in the session
    is missing and the event is skipped.
20. **Beta and residual.** beta = OLS through the origin of dZT on dZQ over the previous 24 events
    with both values (today excluded); undefined (no trade) if all 24 dZQ are zero or fewer than 24
    events exist (the panel starts 2010-06-08, so trades start about mid-2011). e = dZT - beta dZQ.
    The threshold is the median |e| of the previous 24 events with a defined e.
21. **Trade.** If |e| > threshold and dZQ != 0: hold ZT in the yield direction sign(e) (continuation:
    short futures when e > 0) from P(08:33) to P(09:00). Gross = sign(e) x the ZT yield change.
22. **S1, ZQ-hedged.** Same trigger; P&L = sign(e) x (dy_ZT - beta w dr_ZQ) over 08:33-09:00, with dr
    the ZQ contract's rate change; the ZQ leg is beta w x USD 3k of rate DV01 (contract DV01 USD
    41.67 per bp). Cost: ZT desk-v1 round trip plus ZQ tick-v1 = |beta w| x (one tick + USD 2.50)
    per contract per round trip, tick 0.0025 in the contract's own (spot) month and 0.005 otherwise.
    Stress: ZT one tick per side and ZQ 1.5 ticks (tick-1.5, the tick-v1 stress) plus fees.
23. desk-v1 is a floor at 08:30 (PROCESS section 3); results are read with that in mind.

## Results (one run; desk-v1 at USD 3k DV01; bp of yield per trade)

Seal: latest session loaded 2024-12-31 (ZN, UB 1-second; ZT panel), ZQ 2024-12-11 (last event
read); `test_results_max_date_loaded_before_seal` asserts it.

| card / arm | window | trades | gross | net | floored daily t | gross / RT | one-tick stress net |
|---|---|---|---|---|---|---|---|
| SEMI-1 H1 (ZN) | dev / val / recent | 0 / 0 / 0 | - | - | - | - | - |
| SEMI-1 S1 (UB) | development | 8 | +1.29 | +1.24 | 1.72 | 27x | +1.10 |
| SEMI-1 S1 (UB) | validation | 2 | +2.20 | +2.15 | 1.04 | 46x | +2.05 |
| SEMI-1 S1 (UB) | recent | 0 | - | - | - | - | - |
| ZQZT-1 H1 (ZT) | development | 21 | +0.13 | +0.09 | 0.41 | 3.5x | -0.69 |
| ZQZT-1 H1 (ZT) | validation | 29 | +1.30 | +1.26 | 2.34 | 36x | +0.83 |
| ZQZT-1 H1 (ZT) | recent | 16 | +0.33 | +0.30 | 0.37 | 9.3x | -0.13 |
| ZQZT-1 S1 (ZQ-hedged) | development | 21 | -0.24 | -1.90 | -2.99 | <0 | -3.39 |
| ZQZT-1 S1 (ZQ-hedged) | validation | 29 | +0.86 | -0.73 | -1.70 | 0.5x | -1.84 |
| ZQZT-1 S1 (ZQ-hedged) | recent | 16 | -1.69 | -3.81 | -2.14 | <0 | -5.15 |

Sub-periods (development net; 2010-12 / 2013-15 / 2016-18): SEMI-1 S1 +3.51 (2) / +0.45 (1) /
+0.49 (5); ZQZT-1 H1 none / +0.25 (8) / -0.01 (13); ZQZT-1 S1 none / -2.80 / -1.35.

Gates:

| arm | L0 (dev) | book admission (dev+val) | recent net > 0 | Holm p (within card) | EOM-1 corr |
|---|---|---|---|---|---|
| SEMI-1 H1 | fail (0 trades) | fail | no trades | 1.00 | n/a |
| SEMI-1 S1 | fail (8 trades, t 1.72) | fail (best-5 and year concentration) | no trades | 0.17 | -0.00 |
| ZQZT-1 H1 | fail (21 trades, t 0.41, 1 of 3 sub-periods) | fail (dev t < 1, concentration) | yes (+0.30) | 0.68 | -0.00 |
| ZQZT-1 S1 | fail (net < 0) | fail | no | 0.006 (negative t) | +0.00 |

**Verdict: both cards rejected at L0; no book candidate.**

- **SEMI-1.** The trigger almost never fires on 1-second bars. Over 888,523 eligible ZN decisions
  (2010-06..2024), |T_db| > 4 occurred 24 times, never together with |RS_asym| > 0.5: one-second
  returns alternate with bid-ask bounce, so a 15-minute window is essentially never 75% one-sided
  in squared returns. UB: 133, 38 and 10 decisions passing the cumulative filters, 10 trades in 15
  years (8 dev, 2 val, 0 recent). Gross per trade is large on UB but the sample is too small to
  mean anything (power: validation MDE 1.8 bp on about 4 expected trades). The card as written does
  not produce a tradable sample; it is closed, not refuted.
- **ZQZT-1.** The zero lower bound leaves dZQ = 0 on most development events (53 of the
  development events with both prices have dZQ != 0; first trade 2014-02-20), so development holds
  21 trades. H1 is flat in development (+0.09 net, t 0.41) and recent (+0.30, t 0.37); the
  validation gain (+1.26, t 2.34) is 2022 alone (18 of 29 trades, +1.97 each). The ZQ hedge loses:
  the median hedge is about 3 units of USD 3k rate DV01 (median beta about 2.0), the ZQ tick-v1 leg
  costs more than the ZT edge, and the next-meeting contract printed no trade over 08:33-09:00 in
  about 39% of trades. One-tick stress turns H1 negative in development and recent.
- Holm: the only arm with p < 0.05 within its card is ZQZT-1 S1, and its t is negative.

## Data rulings and notes

- ZN and UB 1-second partitions start 2010-06-07; the roll file starts 2010-06-08; the volume
  baseline needs 20 sessions, so SEMI-1 decisions start in July 2010.
- ZT tick: 1/128 before session 2019-01-14 and 1/256 from it (CME definition records); used in the
  ZT stress only.
- ZQ: outright symbols only (spreads and butterflies in the same partition are ignored); tick from
  the CME rule (0.0025 in the spot month, 0.005 otherwise), consistent with the definition records.
  25% of events use the next month's contract (meeting in the last seven days).
- The ZT 1-minute panel's front contract equals the roll file on every session (checked in the run).
- SEMI-1 excluded 332 of 3,754 sessions (122 FOMC, 93 early close, 114 federal holidays, 3 data
  quality).
- No price level, ledger or desk-cost parameter is written; trials in `trials.jsonl`
  (`claude-r1-20261209`, candidate ids `SEMI-1/H1/b41b2` etc.; ZQZT-1 S1 under `desk-v1+tick-v1`).
