# GK-112 · Post-release first-minute reversal (Grok)

## Round 2

The pre-registered reversal is still rejected. With event-level costs, the primary ZN trade (continuous `s = -z1`, hold 30 minutes, delay 1 second) has development mean net **−5.43** price bps per eligible event (Newey-West t **−3.86**, n = 465, of which 420 are non-zero positions). Validation mean net is **−3.09** (t **−1.03**, n = 207). Gross P&L is unchanged from round 1 (−3.22 development, −0.68 validation), so the price legs are the same and the net moved only because the cost is now marked at each event's own price.

### Changes from round 1

1. Removed the scratch scripts `_inspect.py`, `_probe2.py`, `_spot.py`, `_spot2.py`, `_spot3.py` and `_summary.py`. The matplotlib cache is created under this folder and deleted when the script exits. Nothing is written to `/tmp`.
2. **Costs.** The quoted book is one tick wide on every root (median of ask minus bid, divided by that quote's `min_price_increment`, on 08:31–09:01 ET release mornings from 2025-11-28; 93,219 ZN quotes, zero locked or crossed). That one tick, plus USD 2.50, is converted at the event's entry price with the front contract's tick on that session (`rolls.parquet` joined to `instruments.parquet`). ZT is 1/128 through 2018-11-30 and 1/256 from 2018-12-03 (ZTH9). ZN, TN, ZF, ZB and UB front ticks do not change. The G4 stress is 1.5 times the spread plus the same fee, at the same price. Round 1 used one 2025–26 reference price for every year (ZN unit cost 1.649). Development mean unit cost is now 1.433 (10th–90th percentile 1.37–1.51). Seen, where prices match the quote sample, is 1.668.
3. **Volatility terciles.** Cut points are the development 1/3 and 2/3 quantiles of trailing 20-session 1-minute volatility (`q_low = 1.035e-4`, `q_high = 1.172e-4`, n = 465) and are applied unchanged to validation and seen.
4. **Scale.** A trailing median of exactly zero is replaced by half a tick in price bps at `P-` (24 ZT mornings, all in development). Windows that would reach across the missing holdout stay undefined, so the seen sample still restarts (n = 39, all in 2026 after 24 burn-in events).
5. **Means.** The headline is the mean over eligible events, including flats (position 0, P&L 0). Per-trade means sit beside it. Development per-trade mean net is −6.02, which is the 420-morning figure; the per-event figure −5.43 keeps the 45 flat mornings.
6. **Kill 4** is **not applicable**: the 1-second development mean is negative, so "the 60-second delay keeps half the edge" has no edge to keep. The 60-second mean is −4.34, 80% of the 1-second loss.
7. **Quality file.** `quality.csv` now excludes 2014-10-03 (vendor gap; Databento has no Treasury futures records that UTC day) and marks TN before 2016-01-12 as a separate contract (284 mornings, not spliced). ZN development n stays 465, so 2014-10-03 was already absent from the traded set. Exit rule is unchanged: last 1-second bar that starts strictly before the deadline, and the entry for a horizon must fall inside that horizon.

`n_variants_evaluated` for the pre-registered family remains 216. The continuation search below is a separate family.

### Continuation proposal (GK-112C)

**Verdict on this proposal: do not take it to the holdout.** Development already fails the kill list written below. The specification is still complete, because that is the cell the pre-declared rule selected.

**Mechanism.** The average ZN path jumps in the first minute and then drifts a little further for a few minutes. GK-112 faded the jump for 30 minutes. This book uses the same `z1` with the opposite sign and holds only through a short window.

**How the cell was chosen.** Before any continuation P&L was read, the search was fixed at 12 cells on ZN: signal in {continuous `s = +z1`, threshold `s = sign(z1)` when `|z1| ≥ 1`}, delay in {1s, 5s}, hold in {1, 2, 3} minutes. The winner is the maximum development annualised Sharpe of per-event net P&L. Ties break toward a higher Newey-West t, a shorter hold, a smaller delay, then the continuous form. Validation was stored and was not an input. All 12 development means are negative. The least negative Sharpe is the threshold with `k = 1`, delay 1 second, hold 3 minutes.

**Specification of that cell.**

| Piece | Rule |
|---|---|
| Signal | `z1 = clip(r1 / σ, −5, 5)`, `σ` = median `|r1|` of the previous 24 events in E, restarted after the holdout, half-tick floor when that median is 0. `r1 = 1e4 (P1 − P−) / P−`. `P−` is the last trade in [08:25, 08:30). `P1` is the last trade in [08:30, 08:31). Position `s = sign(z1)` if `|z1| ≥ 1`, else 0. |
| Entry | Open of the first 1-second bar with start at or after 08:31:01 ET and strictly before the exit. |
| Exit | Close of the last 1-second bar that starts strictly before 08:34:01 ET. |
| Sizing | `s` is −1, 0 or +1 front ZN contract. Price-bps P&L is `s × 1e4 (Pout − Pin) / Pin`. Dollar P&L multiplies that by the $1,000 point value and by `Pin / 1e4`. |
| Cost | One tick of that session's `min_price_increment`, plus USD 2.50, converted at `Pin`, times `|s|`. A flat pays nothing and stays in the per-event mean. G4 uses 1.5 ticks plus the same fee. |
| Filters | Same event set as GK-112: quality excludes (including 2014-10-03), degraded sessions, roll sessions, a trade in [08:29, 08:30), one instrument, finite `r1`, 24-event burn-in. No volatility filter. |

**Development (selection sample).** n = 465 eligible events, 234 trades. Mean net −0.100 price bps, median 0, NW t −0.37, hit rate 0.21, Sharpe −0.12. Mean gross +0.621 (gross NW t +2.29). Spearman IC of `+z1` with the 3-minute forward return +0.079 (t 1.51). Slope of the forward return on `r1` +0.032. Mean unit cost 1.433. Per-trade mean net −0.198. G4 mean net −0.41 (t −1.52).

**Validation (already seen by all four researchers in round 1; not clean evidence).** n = 207, 109 trades. Mean net −0.990, NW t −1.95, mean gross −0.220, per-trade mean net −1.881.

**Seen (not evidence).** n = 39, mean net −1.39, t −1.79.

**Variants evaluated: 21.** Twelve are the selection grid. Nine were pre-declared checks and could not win the selection: the chosen spec on ZT, ZF, TN, ZB and UB (5); a ZN entry delayed until 08:34:00 with the same 3-minute hold (1); ZN holds of 15 and 30 minutes with the same threshold and the same 1-second delay (2); the chosen spec on non-release weekdays at 08:30 (1). Holm on the 12 development net-mean p-values rejects none at 5%. The deflated Sharpe of the selected cell inside that family of 12 is 0.023 (per-event Sharpe −0.017, selection threshold SR0 0.077).

The twelve cells, development net / t / gross and validation net:

| Form | Delay | Hold | Dev net | Dev t | Dev gross | Dev Sharpe | Val net |
|---|---:|---:|---:|---:|---:|---:|---:|
| continuous | 1s | 1m | −1.41 | −2.36 | +0.81 | −0.79 | −1.86 |
| continuous | 1s | 2m | −1.48 | −1.79 | +0.73 | −0.60 | −1.40 |
| continuous | 1s | 3m | −0.50 | −0.55 | +1.71 | −0.18 | −1.65 |
| continuous | 5s | 1m | −1.73 | −2.86 | +0.48 | −0.94 | −2.06 |
| continuous | 5s | 2m | −1.51 | −1.80 | +0.70 | −0.60 | −1.39 |
| continuous | 5s | 3m | −0.69 | −0.72 | +1.52 | −0.24 | −1.61 |
| threshold k=1 | 1s | 1m | −0.31 | −1.43 | +0.41 | −0.48 | −0.94 |
| threshold k=1 | 1s | 2m | −0.35 | −1.44 | +0.37 | −0.48 | −0.91 |
| threshold k=1 | 1s | 3m | −0.10 | −0.37 | +0.62 | −0.12 | −0.99 |
| threshold k=1 | 5s | 1m | −0.43 | −2.24 | +0.29 | −0.74 | −0.93 |
| threshold k=1 | 5s | 2m | −0.36 | −1.57 | +0.36 | −0.52 | −0.84 |
| threshold k=1 | 5s | 3m | −0.16 | −0.60 | +0.56 | −0.20 | −0.89 |

**Kill list for this specification.**

1. **Fired.** Development mean net ≤ 0 and the NW t is below 2.5 (−0.10, t −0.37).
2. **Fired.** Validation mean net ≤ 0 (−0.99). This window was already seen in round 1.
3. **Does not fire.** Non-release gross is −0.055 (t −1.07, n = 1,891), while the release gross is positive. The same-sign gross test does not trip.
4. **Not applicable.** The prompt development mean is not positive, so a late entry cannot "keep half the edge." The late entry itself loses −0.91 (t −4.85).
5. **Does not fire.** Extending the hold from 3 minutes to 30 minutes, same entry, no extra cost, adds +0.18 price bps of gross (t 0.46, n = 465). That is too small to claim the move is still going. It is also too small to claim the move has stopped; the test only rejects a large further gain.
6. **Fired.** Development mean net is negative on all six roots (ZN −0.10, ZT −0.33, ZF −0.27, TN −0.67, ZB −0.27, UB −0.30). The rule needs four positive roots.
7. **Fired.** G4 development mean net is −0.41.
8. **Not run.** The holdout 2024-01-01..2025-07-31, plus releases after 2026-11-20, is for Claude, once, on a specification that has not already failed.

The 30-minute hold of the same threshold, which was a check and not a candidate, prints development mean net +0.077 (t 0.18) and validation −1.27 (t −1.39). The rule was not changed to pick it. The sign-flip of the original 30-minute continuous book, a pipeline check rather than a searched cell, has development net +1.01 (t 0.74) and gross +3.22 (t 2.32), and validation net −1.74 with gross +0.68 (t 0.23). Development gross continuation over half an hour is visible. It does not survive the tick plus the fee, and it does not repeat in validation.

## (a) What was done

The script reads the study extract only through `ustalpha.studies.gk112`. One row is one release morning. The release clock is the extract's `time_utc`, 08:30:00 America/New_York on every row.

For each root the event set E drops:

- `quality.csv` action `exclude`, which now includes 2014-10-03 and the 2025-11-28 Globex incident (the incident is not a release morning; ZN drops 1 morning);
- sessions Databento marks as not `available` (5 mornings);
- sessions whose front contract rolls that day;
- TN sessions in the `separate` window 2010-06-07..2016-01-11 (284 mornings);
- mornings with no trade in [08:29, 08:30), no trade in [08:30, 08:31), a non-positive price, or more than one instrument in the pulled window.

`P−`, `P1`, `r1` and the 24-event scale are as in the pre-registration, plus the half-tick floor and the holdout restart. The primary position is `s = −z1`, taken one second after 08:31:00. Entry is the open of the first 1-second bar in [decision, exit). Exit is the last close of a bar that starts strictly before the decision plus 30 minutes. Gross P&L is `s × 1e4 (Pout − Pin) / Pin`. Net P&L subtracts `|s|` times the event's own unit cost.

The secondary family is the pre-registered grid: 6 roots × horizons {5, 15, 30} minutes × {continuous, and sign thresholds 0.5, 1, 2} × delays {1, 5, 60} seconds = 216 variants, including the primary cell. The continuation family is separate and is counted in the Round 2 section (21).

The causal check corrupts every bar at or after 08:31:01 ET on 2017-11-15 and recomputes the signal with `reduce_prices`. The signal stays at +0.402. Truncation does the same. Multiplying the first-minute closes by 1.02 moves the signal to −5. A synthetic bar fixture locks the entry and exit boundaries, the event-level cost (1.8125 price bps at price 100 with a 1/64 tick), the half-tick floor, the inclusion of a flat in the per-event mean, and the holdout scale restart.

### Deviations from the pre-registration

1. **TN before 2016-01-12 is out of E.** `quality.csv` action `separate` says the old TN code is a different contract. The pre-registration lists action `exclude` only. The separate-contract drop is the round-2 data rule.
2. **2014-10-03 is excluded** by the rebuilt quality file. It is a payrolls morning with no vendor records.
3. **A morning with no trade in [08:30, 08:31) is out of E.** `r1` is undefined. ZN has none. ZT has 7.
4. **A 24-event scale that reaches across the missing holdout is left undefined.** The first 24 seen events in E are not traded. Later seen events use only seen-window releases.
5. **A zero trailing median is replaced by half a tick** at `P−`. This trades 24 ZT mornings that round 1 left undefined.
6. **Round-trip cost is one quoted spread in ticks plus USD 2.50, at the event's entry price and that date's tick.** The tick width is measured on 2025-11-28 onward and applied to earlier years. Wider historical books, in ticks, would make every net number worse. The gross numbers do not use the spread.
7. **Exit uses the last 1-second bar that starts strictly before the deadline.** A fill that arrives at or after the exit is an unfilled order for that horizon.
8. **Volatility terciles use development-fixed cuts.** Cutting inside validation would use that window's own future distribution.
9. **Headline means include flats.** Per-trade means are additional keys on each metric block.
10. **Sharpe** is `mean / sd × sqrt(n / span_years)` on the per-event net, flats included.
11. **The Newey-West t** is the HAC t (Bartlett, lag 1) of the intercept from OLS on a constant. The IC t is the HAC t of the slope of the midrank of the forward return on the midrank of `−z1` (reversal) or `+z1` (continuation). Threshold `k` changes the position and the P&L. It does not change that IC.
12. **No second release falls inside a holding window.** Every calendar row is 08:30 ET and session dates are unique.
13. **`research/trials.csv` was not appended.** Writes are confined to this folder. The 216 variants, including the failures, are the `secondary` array. The 21 continuation variants are under `continuation`.
14. **Placebos use their own trailing 24-event scale** on that clock's own days.
15. **Kill 4 is reported as not applicable** when the 1-second mean is not positive, per the round-2 convention.

## (b) Primary result and kill criteria

Primary spec: ZN, continuous `s = −z1`, hold 30 minutes, decision delay 1 second. Units are price bps per eligible event. The position is already inside the P&L. Mean unit cost is about 1.43 price bps on development and 1.46 on validation.

| Window | n (trades) | Mean net | Per-trade net | Median | NW t | Hit | Sharpe | IC | IC t | Slope | Mean gross |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development 2010-06-07 .. 2019-12-31 | 465 (420) | −5.43 | −6.02 | −0.36 | −3.86 | 0.35 | −1.26 | −0.098 | −1.94 | +0.072 | −3.22 |
| Validation 2020-01-01 .. 2023-12-31 | 207 (190) | −3.09 | −3.37 | −0.67 | −1.03 | 0.37 | −0.50 | −0.034 | −0.46 | +0.011 | −0.68 |
| Seen 2025-08-01 .. 2026-11-20 | 39 (36) | +6.95 | +7.53 | 0.00 | +0.75 | 0.44 | +0.81 | +0.21 | +1.43 | −0.16 | +10.18 |

Seen is reported and is not evidence. Its median is 0. The pooled development-plus-validation sample (n = 672, 610 trades) has mean net −4.71 (t −3.50), mean gross −2.44, Spearman IC −0.074 (t −1.77).

At each event's own price and the fixed duration 6.3, the development mean net is about −0.86 yield bp and about −$69 per contract. Validation is about −$36 per contract. Those dollar figures use the entry price of that morning.

The development gross mean is −3.22 (HAC t −2.32): fading the first minute loses before costs. The validation gross mean is −0.68 (HAC t −0.23). Mean `|s|` on development is 1.55, and the mean cost actually paid is 2.21 price bps, which is the gap between gross and net.

Worst development decile of net P&L: −70.9 price bps. The single worst event is 2014-10-15 (PPI): `r1` +24.4, net −262. Recomputed from the raw 1-second bars, `P−`, `P1`, `Pin` and `Pout` match, on ZNZ4. The next two losses are employment releases (2012-09-07, net −201, ZNZ2; 2011-07-08, net −172, ZNU1). All three spot checks match the stored row. Development skew of net P&L is −2.56 and Pearson kurtosis is 20.9. The average path, which weights mornings equally, also fails to revert.

### Kill criteria

1. **Fired.** Development mean net is −5.43 and the Newey-West t is −3.86.
2. **Fired.** Validation mean net is −3.09.
3. **Does not fire.** The pre-registered line is a same-sign placebo effect with t ≥ 2. The primary mean is negative, so a same-sign placebo would itself be negative and its t-stat would be negative. The non-release development net is −1.88 (t −4.63) and the gross is +0.16 (t +0.40, n = 1,891). The gross effect that the placebo section says should vanish is about zero. The negative net t is the cost of trading a flat gross at this sample size.
4. **Not applicable.** The 1-second development mean is negative. For the record, the 5-second delay keeps 98% of that loss and the 60-second delay keeps 80%.
5. **Not run.** The holdout is absent from the extract.

Gates G0–G4, with the event-study adaptations in the pre-registration: G0 passes for the release windows that are traded (no duplicate timestamps, no intraday contract change, roll sessions removed, 2014-10-03 excluded, front tick joined with zero mismatches). The open limit is the missing pre-2025 spread history. G1 fails: pooled IC t is −1.77, and the sign is the continuation side. G2 has no positive edge to retain. G3 fails for a positive fade: development mean net is negative on all six roots and in both MDP eras. G4 fails: the 1.5-spread stress moves the development mean to −6.39 (t −4.50) and the validation mean to −4.14 (t −1.36).

## (c) Robustness, placebos, delay, multiple testing

**Path.** `figures/price_path_by_sign.png` is the average ZN price versus `P−`, from five minutes before the release to 40 minutes after, split by the sign of `r1`. In development and in validation the path jumps in the first minute and then sits there. `figures/path_first_five_minutes_dev.png` is the same development path in 10-second bins through five minutes. The vertical line at +1 minute is the decision. `figures/cumulative_net_pnl.png` sums primary net P&L inside each window. Development drifts down through 2019. Validation drifts down through 2023. The seen line is dashed and is not evidence. `figures/continuation_cumulative_net_pnl.png` is the selected short continuation; it does not trend up.

**Roots, primary spec, development mean net.** ZT −1.85 (t −5.84, n = 458, including the 24 floored mornings), ZF −3.73 (t −3.97, n = 466), ZN −5.43 (t −3.86), TN −4.87 (t −1.98, n = 177, Ultra 10-year only), ZB −8.81 (t −3.49, n = 464), UB −9.77 (t −2.94, n = 461). Validation is negative on every root, from ZT −1.31 (t −1.34) to UB −17.85 (t −1.94).

**Eras.** Development MDP2 (before 2015-11-20): mean net −6.81 (t −3.12, n = 257), gross −4.46. Development MDP3: mean net −3.74 (t −2.31, n = 208), gross −1.69. The loss is in both eras.

**Release type, development.** Employment −10.64 (t −2.10, n = 106), PPI −6.80 (t −2.53, n = 106), ECI −3.64 (t −1.40, n = 36), CPI −3.27 (t −1.63, n = 109), import prices −1.77 (t −2.26, n = 108). Validation kind cells are small. CPI is −17.2 (t −1.51, n = 47). The other four kinds are between −0.02 and +2.1 with |t| < 0.6.

**Year.** Every development year with trades has a negative mean net. 2010 has 5 trades after burn-in. 2014 has 49, with 2014-10-03 excluded and the 2014-10-15 tail still inside the year. The worst validation year is 2022 (−11.5, t −1.23). 2021 is the only positive validation year (+3.4, t +0.89).

**Vol terciles.** Cuts are frozen on development, so each development bin has 155 events and all three are negative (about −4.4 to −6.2). Validation does not rebalance: 81 low, 19 mid, 107 high, because 2020–2023 realised vol sits above the 2010–2019 cuts. All three validation bins are negative. The thin mid bin (n = 19) is not a separate result. Seen has no low bin (13 mid, 26 high) and is not evidence.

**Delay.** Development net means: 1s −5.43, 5s −5.30 (ratio 0.98), 60s −4.34 (ratio 0.80). Validation ratios at 5s and 60s are 1.03 and 0.88.

**Placebos, primary spec.**

| Placebo | Window | n | Mean gross | Gross t | Mean net | Net t | IC |
|---|---|---:|---:|---:|---:|---:|---:|
| Non-release, same clock | Development | 1891 | +0.16 | +0.40 | −1.88 | −4.63 | +0.01 |
| Non-release, same clock | Validation | 806 | −0.12 | −0.15 | −2.16 | −2.67 | +0.03 |
| Random minute in 09:30–11:29 ET, release days | Development | 463 | −0.70 | −1.23 | −2.13 | −3.67 | −0.06 |
| Random minute | Validation | 207 | −0.67 | −0.46 | −2.33 | −1.55 | −0.04 |

The random minute is a deterministic hash of the session date (`SHA-256` of `GK-112|<date>`, 120 slots starting at 09:30). Its development gross (−0.70) is much smaller than the release gross (−3.22). The non-release clock is the clean null, and its gross is about zero.

Sign-flip gross equals the negative of primary gross with error 0 on every window. One shuffle of the position inside each window (seed 112) is a single draw; its development gross is −1.26. The identity that is exact is the sign flip. That sign flip, which is a 30-minute continuation of the continuous signal, has development net +1.01 (t +0.74) and validation net −1.74 (t −0.59).

**Multiple testing.** Holm is applied to the 216 development Newey-West p-values at α = 0.05. 67 variants are rejected. Those rejections are losses: 215 of the 216 development means are negative. The one positive cell is TN, 5-minute hold, 60-second delay, threshold `k = 1` (n = 177, 90 trades, mean net +0.077, t +0.20, Sharpe +0.10, Holm p = 1). Its validation mean is −0.71 (t −0.99) and its validation gross is +0.01. The deflated Sharpe of that cell, with N = 216, is 0.0046 (per-event Sharpe +0.014, skew 0.18, Pearson kurtosis 8.11, selection threshold SR0 0.21). One cell in 216 clearing zero by 0.08 price bps, with a t-stat of 0.2 and a negative validation, is the multiple-testing residue of a grid of losses.

## (d) Data problems

- **Holdout gap.** Dates from 2024-01-01 through 2025-07-31 are not in the extract. They were not imputed. The scale restart follows from that hole. Seen n = 39.
- **2014-10-03.** The quality file excludes it. Databento marks the day `available` and has no Treasury or STIR futures records. It is a payrolls morning. ZN records one quality exclusion. It does not change the traded count relative to a sample that already had no bars that day.
- **Quoted spreads in the 1-minute panel start on 2025-12-01** (`mean_spread_px`, 7,560 morning minutes). The bbo sample used for the tick width is one tick on every root, with no non-positive spreads in 08:31–09:01. Applying that one tick to 2010–2019 is an assumption. A wider historical book would make the net reversal result worse and would also make the continuation result worse. The gross result does not use it.
- **ZT tick.** Front-contract `min_price_increment` is 1/128 (0.0078125) on 2,184 sessions through 2018-11-30 and 1/256 from 2018-12-03. The cost and the half-tick floor use that tick. Twenty-four ZT mornings have a zero trailing median; they are now in the sample with the floor, and the ZT development mean is −1.85.
- **TN history.** Symbols exist for 2010–2012, then not again until the Ultra 10-year. The quality file's `separate` action drops 284 mornings through 2016-01-11. Development TN n = 177.
- **MDP2.** Before 2015-11-20, spread-leg prints can enter OHLCV bars. The development loss is larger in that era and is still there in MDP3. The 2014-10-15 tail is inside MDP2, on a single symbol, and matched the raw bars.
- **Contract identity.** Zero mornings have a pre-release instrument that disagrees with the roll front. Zero duplicate `(event, second)` timestamps. ZN entry lag on the primary trades has median 0 seconds.
- **2010 is a stub** after burn-in (5 ZN trades).

## (e) What I would change

I would close both the registered fade and this short continuation. The fade loses before costs on development (gross t −2.32) and loses again on validation. The short continuation was the mechanism the paths suggest, and the search was allowed to pick the best of 12 cells on development. Every one of those cells has a negative development net, the winner fails its own t-stat, the other five roots agree, and validation, which had already been seen, is negative too. The development gross on the winner is positive (t 2.29) and is smaller than the one-tick cost. I would not spend the holdout on a rule that has already failed the development bar written in the Round 2 section.

A later design would need a forecast whose gross clears one tick on development with a t-stat the kill list can stand, on more than one root. This round does not add another search on top of the 21.

## (f) Plain-language account

On mornings when the Bureau of Labor Statistics publishes the employment report, CPI, PPI, ECI, or import prices at 8:30 New York time, this rule looks at the front 10-year Treasury future. It measures how far the last trade of the first minute has moved from the last trade before 8:30, and it compares that move with the typical first-minute move on the previous 24 such mornings. One second after the minute ends it takes the other side, larger when the minute was more unusual, and it holds for 30 minutes. The bet is that the opening jump went too far because the book was thin, and that part of the jump comes back as depth returns. Round-trip cost is one tick of that day's contract, plus $2.50 in fees, scaled by the size of the position and converted at that morning's price. In this study the jump does not come back. A follow-up that instead rides the jump for three minutes, and only when the minute was at least a typical size, also fails to clear that tick.

## Uncertainty

The validation gross of the fade is estimated with a t-stat of −0.23, so the out-of-sample continuation over 30 minutes is not a measured effect; the out-of-sample fade is a loss after costs. Historical bid-ask widths before December 2025 are not in the extract; the study applies the later one-tick width, which is generous to any rule that loses after costs and still not enough to save one. The holdout was not available and was not used. The seen window is short, its median outcome is flat, and 24 of its mornings have no scale because the holdout releases are missing. Tail events dominate the development mean of the fade; the path plot is the check that an equal-weighted morning also fails to revert. The continuation's development gross t of 2.29 is one cell inside a 12-cell search, its net is negative, and its validation gross is negative. Validation had already been looked at in round 1, so it is reported as a description and not as confirmation.
