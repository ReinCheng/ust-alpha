# L0 batch 15 screen (Claude): L3 ECON-1 and L4 TFF-1

Cards L3 and L4 of `research/signals/L0/batch_2026-12-07_b15_slow.md`, screened as written. The script is `screen_b15.py` with 17 known-answer tests in `test_screen_b15.py`. Numbers are in `results.json`. `trials.jsonl` has 166 rows over 8 candidate ids, run `claude-r0-20261207`, sample `development`, cost `desk-v1`; every row passes `ustalpha.decisions.validate_trial`. There are two aggregate figures: `fig1_cumulative_net.png` and `fig2_net_by_year.png`. `ruff format`, `ruff check` and `pytest` (17 passed) are clean. The harness could not write report files, so the orchestrator saves this text as REPORT.md.

**Verdict: both cards fail every L0 gate and stop at L0.**
- **ECON-1 H1:** gross +0.089 bp and net +0.077 bp per trade, net t +0.12. 2010-12 and 2013-15 both lose.
- **TFF-1 H1:** gross +0.052 bp and net −0.038 bp per trade, net t −0.06.
- **Secondaries:** none comes near significance. Every Holm p is 1.00, and raw p is at least 0.43.
- **Overlap with EOM-1:** neither card's daily P&L is correlated with EOM-1 (|r| ≤ 0.05).

Units are yield bp per USD 3k DV01; for a curve trade the two legs are summed. The decision t is Newey-West lag 10 on the daily mark-to-market net over all 2,142 development sessions, with flat days as zero. Only development data was read: decisions 2010-06-07..2018-12-31. The last date read from every source is 2018-12-31: rates_1m ZN/ZF/ZT, GSW, tips_fred, HG/CL/ES, the GE strip and CFTC TFF. The run asserts this.

## Round trips (computed before any mean was read)
- ECON-1 (ZN, two orders at USD 3k DV01, desk-v1): **0.054 bp**. ZF, for secondary (a): 0.040 bp.
- TFF-1 (ZN and ZT legs, four orders): **0.090 bp**.

## L3 ECON-1: macro trend composite on ZN

The first decision with all four pillars defined is 2011-09-07. That gives 183 rebalances and 180 trades: 2 were not placed because a roll fell right after entry, and 1 was dropped because its exit would fall in 2019. Every entry came one session after its decision.

The mean |position| is 0.54 of USD 3k DV01, and 20% of positions sit at the cap. Turnover is about 10.9 units of USD 3k DV01 per year, 24.6 trades a year, and a position is open on 92% of sessions. The four pillars are correlated 0.21–0.57 with each other.

| variant | n | gross | net | net t | gross/RT | net sum 10-12 / 13-15 / 16-18 | val MDE | Holm p |
|---|---|---|---|---|---|---|---|---|
| **H1 ZN** | 180 | +0.089 | +0.077 | **+0.12** | 1.6× | −19.9 / −55.4 / +89.3 | 1.73 | – |
| (a) ZF | 179 | +0.242 | +0.234 | +0.38 | 6.1× | −10.3 / −41.7 / +93.8 | 1.64 | 1.00 |
| (b) pillars 1+4 | 180 | +0.556 | +0.544 | +0.79 | 10.2× | −11.7 / −29.5 / +139.2 | 1.82 | 1.00 |
| (c) monthly | 86 | −0.517 | −0.536 | −0.38 | −9.5× | −50.6 / −42.7 / +47.3 | 3.81 | 1.00 |

**H1 against each gate:**

| gate | result | verdict |
|---|---|---|
| net t ≥ 2.0 | +0.12 | fail |
| sign in 2 of 3 sub-periods, 2016-18 positive | only 2016-18 is positive | fail |
| gross ≥ 3× round trip | 1.6× | fail |
| validation MDE ≤ development mean | 1.73 vs 0.077 | fail |

**Long and short apart:**
- Long-duration periods: 79, net +1.09 bp per trade, +86 bp in total.
- Short-duration periods: 101, net −0.72 bp per trade, −72 bp in total.
- So the rule made money when it was long duration in 2016-18, and lost when it was short duration in 2012-14.

**Concentration:**
- The total net is only +13.9 bp. The best five trades make +115 bp, which is 8.3× the total.
- Without the best 1% of trades the mean is −0.21 bp per trade.
- By year (net sum): 2013 −64.7, 2014 −18.7, 2016 +54.8, 2018 +42.7.

Correlation of daily net with EOM-1 H1: +0.002 (mark-to-market), −0.009 (booked at exit).

## L4 TFF-1: leveraged-fund curve crowding, 2s10s

- **Report type:** futures-only for the whole screen.
- **Sample:** 441 releases fall in the window (2010-06-11 to 2018-12-21). The volatility condition holds at 45% of them.
- **Measure:** L has mean 0.13 and standard deviation 0.058. Its correlation with the asset-manager L is −0.77.
- **H1 signals:** 86 fired (33 top decile, i.e. flattener; 53 bottom decile, i.e. steepener), giving 85 trades after one roll was skipped.
- **Turnover:** 10.4 trades a year; a trade is open on 20% of sessions.

| variant | n | gross | net | net t | gross/RT | net sum 10-12 / 13-15 / 16-18 | val MDE | Holm p |
|---|---|---|---|---|---|---|---|---|
| **H1** | 85 | +0.052 | −0.038 | **−0.06** | 0.6× | −19.1 / +22.6 / −6.7 | 2.04 | – |
| (a) no vol condition | 172 | +0.136 | +0.046 | +0.09 | 1.5× | −28.3 / +24.2 / +12.1 | 1.49 | 1.00 |
| (b) asset managers, sign reversed | 56 | −0.429 | −0.519 | −0.50 | −4.8× | +23.2 / −34.3 / −18.0 | 3.45 | 1.00 |
| (c) 10-session hold | 85 | −1.030 | −1.121 | −0.96 | −11.4× | −82.7 / +21.4 / −34.0 | 2.35 | 1.00 |

**H1 against each gate:**

| gate | result | verdict |
|---|---|---|
| net t ≥ 2.0 | −0.06 | fail |
| sign in 2 of 3 sub-periods, 2016-18 positive | only 2013-15 is positive | fail |
| gross ≥ 3× round trip | 0.6× | fail |
| validation MDE ≤ development mean | 2.04 vs −0.04 | fail |

**Flattener and steepener apart:**
- Flatteners: 32, net +0.91 bp per trade.
- Steepeners: 53, net −0.61 bp per trade.

**Concentration:** the total net is −3.2 bp, so the top-5 share is undefined. Without the best 1% of trades the mean is −0.27 bp per trade.

**Exposure to the level of yields:** the daily gross has a beta of −0.12 to ZN's daily yield change (correlation −0.19). The DV01-neutral trade carries a small directional load; the asset-manager variant carries more (beta −0.31, correlation −0.46).

Correlation of daily net with EOM-1 H1: +0.020 (mark-to-market), −0.021 (booked at exit).

## Rulings (written into the script's docstring before any return was computed)

1. **Session calendar and mark.**
   - A session is a date with a 15:00 mark for ZN, ZF and ZT all at once.
   - The mark is the close of the last bar starting 14:00–14:59 New York on the session date, following PROCESS 2b C1.
   - 61 ZN panel sessions have no such bar (early closes and gaps); they are skipped, so the next change spans them.
2. **Entry clock.** Entry is the first 15:00 mark strictly after the latest input actually used became available. For ECON-1 this was always the next session.
3. **Rolls.**
   - A position stays in the contract that was front at entry.
   - If the panel's front changes before the planned exit, the trade exits at the last mark before the roll; a two-leg trade exits at the earlier leg's roll.
   - A trade whose forced exit equals its entry is not placed, and is counted.
   - In ECON-1, after a roll exit the position is flat until the next rebalance, which enters the full new position.
4. **2018/2019 boundary.** A trade whose planned exit falls in 2019, with no earlier roll, is dropped and counted (ECON-1 1, TFF-1 0).
5. **DV01.**
   - DV01 comes from the library: `risk.dv01.futures_dv01_bp_series`.
   - It is computed only from GSW curve rows whose `available_at` (ten weekdays after the curve date) is before the session or release date.
   - This is used both for sizing legs and for the TFF weights.
6. **Costs.**
   - desk-v1 per order at `DECISION_K` = 3 (USD 3k DV01).
   - A fractional order in ECON-1 pays that fraction of the 3k order cost.
   - The last ECON-1 position is closed at the end with an exit order charged.
   - The 3× gate compares mean gross per trade with the full-size round trip.
7. **ECON-1 pillars.**
   - Every 63-session change is taken on the session calendar from rule 1.
   - "Trailing 252-session sd" includes the current change, and the change is not demeaned: z = change / sd.
   - Pillar 2 is the mean of the HG and CL 63-session log changes, standardised as one series.
   - Futures pillars never cross a roll (CONTRIBUTING section 3). HG, CL and ES are chained from daily log changes of the contract that is front on the later day.
   - The red pack (forward positions 5–8 of the GE quarterlies) is chained with its four contracts fixed as of the previous trade date. This is a reading: the card's "red-pack rate change" could also be read as the change in the rolling level.
   - The breakeven needs no chaining.
   - The secondary (c) "monthly" rebalance is the first session of each calendar month.
8. **TFF-1 measure.**
   - L = net DV01 of leveraged funds in (ZT + ZF − ZB − UB) divided by the open-interest DV01 of those four roots. Spread positions carry no net, so they are left out.
   - A root that is not listed counts as zero: UB before 2010-03, and TWE, which is not in the CFTC Treasury codes for 2006-18.
   - Decile: L ≥ the 0.9 quantile (≤ the 0.1 quantile) of the last 156 kept reports, the current one included.
   - Volatility: the sample sd of ZN's last 10 daily 15:00 changes, in yield bp, with changes that span a roll dropped. The condition is that this vol is strictly above its 60-value median, as of the last mark before the release.
   - Overlapping trades in (c) are each booked with their own orders.
9. **Statistics.**
   - Sub-period sign uses the sum of daily net in each sub-period. Per-trade numbers count a trade in its entry year.
   - Validation MDE = 2.0 × sd(net per trade) / √(4 × development trades per year).
   - Holm covers the three secondaries only.
10. **EOM-1 series.** The ledger sleeve `EOM-1`, development rows of `data/book/v1/admission_streams.parquet`, filtered with `ledger.DEVELOPMENT`.

## Data problems
- **ES, CL and HG are not in `rates_1m` v2**, which holds Treasury roots only. Their 15:00 marks were built the panel's own way, from `norm/v1/ohlcv-1m` and the volume front in `ref/v1/rolls_volume.parquet`. That front table picks the contract using the same session's volume; this only decides which contract's price is chained.
- **Chained returns set to zero** where the new front had no earlier mark: HG 25, CL 7, ES 28 sessions. Large daily moves on those indices were checked against known market events.
- **Shutdown reports dropped.** Rows the library marks `release_estimated` (the dates are an upper bound, not the true release) were dropped and are in no trailing window:
  - 2013 shutdown: as-of 2013-10-01, 10-08, 10-15, 10-22, 10-29.
  - 2018-19 shutdown: as-of 2018-12-24 and 2018-12-31, which fall after the window anyway.
- **GE strip availability.** The strip's `available_at` is the next day around 13:00 New York, so at 15:00 a session sees the previous day's red-pack settlement.
- **Breakeven availability.** `t5yifr` is available the next business day at about 17:15 New York, so at 15:00 a session sees the value dated two business days earlier.
- **GSW file.** It is one CSV; rows dated 2019 or later are discarded as soon as it is loaded.
- **TFF history.** Reports from 2006-06 onward fill the 156-report window, so the first trade can come in June 2010.

## Records for the orchestrator
- I did not edit `research/trials.csv`; the brief limited my writes to this folder.
- Rows to add, one per H1:
  - `ECON-1/H1/l0b15`: net t +0.118, n 180, desk-v1, fail.
  - `TFF-1/H1/l0b15`: net t −0.058, n 85, desk-v1, fail.
- `top5_share_of_net` is logged with status `failed` (undefined) where total net ≤ 0: ECON-1 (c) and TFF-1 H1, (b) and (c).
- `mypy --strict` was not run as a gate: it only covers `src/`. It reports pandas-stub union errors in this script; ruff is clean.

## Files
All in `research/signals/L0/claude/b15/`:
- `screen_b15.py`
- `test_screen_b15.py`
- `results.json`
- `trials.jsonl`
- `fig1_cumulative_net.png`
- `fig2_net_by_year.png`

Nothing is committed.
