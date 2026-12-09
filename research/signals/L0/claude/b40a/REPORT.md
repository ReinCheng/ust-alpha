# L0 batch 40: QEPOST-1R and STRIPNET-1 S1 on the 2011-2017 pre-sample (screener A)

Screener A (Claude background agent), run id `claude-r0-20261209`, cost `desk-v1` at USD 3k DV01 per
order. Binding rules: `research/signals/L0/batch_2026-12-09_b40_presample.md`, then batch 35
(`batch_2026-12-08_b35_qe.md`, `CARDS_round3.md` Rank 2, Rank 3 and section 2). Code: `run_b40a.py`,
screen A's batch-35 script with the two changes batch 40 allows (a `presample` sample and a
`reverse` switch for QEPOST-1). Tests: `test_run_b40a.py`. Every number is in `results.json`. Only
aggregates appear here, no prices. Written without reading screener B's folder (`b40b`).

## Part 1. Written before any 2011-2017 return was read

This part was written after the `check` stage (which reads development returns, already read in
batch 35, and only dates, counts and clocks for 2011-2017) and before the `run` stage. The full text
of every ruling is `results.json["rulings_batch40"]` (B1-B4, G1-G11); the batch-35 rulings R1-R17
(`results.json["rulings_batch35"]`) still bind where they concern QEPOST-1 H1 and STRIPNET-1 S1.

### (a) Reversal check on development (2018-2020, read in batch 35)

QEPOST-1 H1 was run on development in the card's direction and with `reverse` (side -1: short the
heavily bought CUSIP h at USD 3k DV01, long its paired zero-accepted z, DV01-matched).

| check | result |
|---|---|
| filled trades (original / reversed) | 1597 / 1597, same pairs, dates and order |
| max over trades of abs(gross original + gross reversed) | 0.0 bp |
| max over trades of abs(cost original - cost reversed) | 0.0 bp |
| gross per operation (original / reversed) | -0.044 / +0.044 bp (280 operations each) |
| net per operation with the SOMA fee (original / reversed) | -0.111 / -0.023 bp |
| SOMA fee per operation (original / reversed) | 0.000002 / 0.000012 bp |

The reversed gross is exactly minus the original gross; the original numbers reproduce batch 35
screen A (gross -0.04, net -0.11). The SOMA fee is charged on whichever leg is short (library
`pnl._cash_path`), so it moves to h; it is negligible in both directions. The unit test
`test_reverse_switch_negates_gross_and_moves_the_fee` shows the same on synthetic prices.

### (b) Data gaps for 2011-07-01..2017-12-29 and the rule used instead

| input | gap found (counts only) | rule used |
|---|---|---|
| FedInvest prices (G1) | 1,626 price dates, 301-394 CUSIPs a day. One weekday is neither a price date nor a bond holiday: 2012-10-30 (Hurricane Sandy, market closed). Prices exist on three days the bond-holiday calendar marks closed: 2012-04-06 and 2015-04-03 (Good Fridays with a payroll report), 2017-11-10 (Veterans Day observed). Release clocks are set by rule (13:00), so they say nothing about early closes. | Price dates are sessions, as in batch 35; the three days are treated as early closes (next row). |
| Early closes (G2) | The library list (`windows.EARLY_CLOSES`) starts in 2018. | 44 early closes for 2011-2017 written from the SIFMA 14:00 convention the library list follows (Thursday before Good Friday, Friday before Memorial Day, business day before Independence Day, day after Thanksgiving, business days before Christmas and New Year's Day), plus 2012-10-29 (Sandy) and the three days above. Not checked against SIFMA's archive. An early close only moves an entry or exit to the next full session; it never adds a trade. |
| Front and next CTDs (G3) | The stored basis survey (v1) starts 2018-01-02. | The 11:30 basis survey for the window is rebuilt in memory with the library's own `basis.build_panel` (the code that built v1), then the same `known_survey` (published by 13:00) and `ctd_sets`. 86 roll-table rows with non-quarterly TN symbols (2011-2012, years before the TN contract existed) are dropped because the library's schedule check rejects them. A CTD is named on 1,623 of 1,626 sessions (ZT, ZF, ZN, ZB, UB all years; TN from 2016). Next-contract CTDs exist only where an 11:29 minute bar exists, as in v1. Nothing is written to `data/`. |
| Financing (G4) | SOFR starts 2018-04-02. | EFFR every night (1,631 days in the window), as the engine already does before SOFR. |
| SOMA lending fees (G5) | Present every year (1,624 operation dates), published about 12:00-13:00. | Unchanged: 13:00 cutoff, 5 bp floor, a missing fee is no charge. |
| Outstanding for the accepted share (G6) | The auction file holds all 376 CUSIPs the Fed listed as included in 2011-2017 (auctions from 1979). Auction-based / MSPD outstanding for bought rows: median 1.000; about 7% above 1.05 (old bonds partly retired by the 2000-2002 buybacks or exchanges), so their share is understated. | Unchanged (auction sum, batch 35 R9); the MSPD cross-check is reported. |
| MSPD STRIPS (G7) | Months 2011-04..2017-11 present, 264-354 CUSIPs a month. | Unchanged. NS months 2011-06..2017-10 can trade (entry and exit on the 6th price date of m+1 and m+2, both in the window). |
| Fed operations (G8) | Every coupon purchase and sale has CUSIP results with I/E; no E row has accepted par. Purchases >= USD 100 million: 53 (2011 H2), 166, 204, 138 (to 2014-10), 2 (2016), 2 (2017). Close times 11:00 for nearly all; 14:00-14:15 for 17 (entry at d); 15:00 for one (entry d+1). The 2016-2017 operations are the Desk's small-value exercises above USD 100 million. | R4's USD 100 million proxy as written (they count). In the event build none of the four 2016-2017 operations yields a heavy-zero pair, so every QEPOST-1R event is in 2011-2014. |
| Twist sales mirror (G9) | 75 sales >= USD 100 million, 2011-10..2012-12. Most sold CUSIPs are short-dated; the 13:00 survey universe (1.5-30 years) and the one-year pairing leave few pairs. | Built as R9 with sold par in place of accepted par, sign flipped against QEPOST-1R (long the heavily sold CUSIP, short its zero-sold neighbour, SOMA fee on that short). Only 6 operations yield a pair; reported, decides nothing. |
| EOM-1 cash proxy (G10) | Failed on this window in the OTRPRE-1 replication. | Not computed; decides nothing here. |
| Futures 11:30 marks (G11) | Present for 2011-2017 (stale-quote flag only). | Unchanged. |

No input read has a date after 2017-12-29 except the operation schedule (to 2018-01-08, for the
d+1 rule, as batch 35 R1); no date on or after 2025-01-01 is read
(`results.json["last_date_read"]`).

### Events (no returns)

| variant | events (operations or months) | trades (pairs) | by year |
|---|---|---|---|
| QEPOST-1R/H1 (decides) | 394 operations, 388 dates | 1,075 | 2011: 43, 2012: 92, 2013: 130, 2014: 129 |
| STRIPNET-1/S1 (decides) | 66 months | 148 | 2011: 6, 2012: 12, 2013: 11, 2014: 11, 2015: 10, 2016: 8, 2017: 8 |
| QEPOST-1/H1 original direction (beside) | 394 | 1,075 | as QEPOST-1R |
| QEPOST-1R/TW Twist sales mirror (beside) | 6 | 27 | 2011: 3, 2012: 3 |

QEPOST-1: 171 of 565 operations have no heavy-zero pair; 675 heavy CUSIPs had no zero-accepted
included CUSIP within a year. STRIPNET-1: the monthly autocorrelation of NS is 0.15 (a flow
statistic, no price), as in 2018-2024.

## Part 2. The pre-sample run (once, 2026-12-09)

`run_b40a.py run`, one run, no retries, no parameter changed. Between the two stages one line of
the script changed, with no effect on any event or number: the run stage's guard that the events
equal the check stage's now compares them after a JSON round trip (year keys are strings in the
saved file). Code sha256: check stage `0d0282f1...`, run stage `36e70b34...` (full values in
`results.json`). The reversal identity also holds on the pre-sample: over 1,073 trades the largest
abs(gross original + gross reversed) is 0.0 bp.

**Verdict: both cards fail the batch-40 pass rule. QEPOST-1R and STRIPNET-1 S1 are closed.**

### Pass rule (decision version: desk-v1, SOMA fee charged; bp per event)

| item | QEPOST-1R H1 | STRIPNET-1 S1 |
|---|---|---|
| events (trades) | 393 operations, 387 dates (1,073 pairs) | 66 months (148 twin trades) |
| gross per event | -0.083 | -0.021 |
| (1) net per event > 0 | **-0.147** (date-clustered t -6.74): fail | **-0.079** (month-clustered t -0.55): fail |
| (2) floored daily t >= 2.0 | **-4.42**: fail | **-0.26**: fail |
| (3) years with net > 0 | **0 of 4** (2011 -0.13, 2012 -0.21, 2013 -0.11, 2014 -0.15): fail | **3 of 7** (2011 -1.26, 2012 +0.65, 2013 +0.22, 2014 -0.28, 2015 -0.47, 2016 +0.15, 2017 -0.16): fail |
| (4a) net at 2x cost | **-0.210**: fail | **-0.137**: fail |
| (4b) net with a one-session delay | **-0.160**: fail | **+0.002**: pass |
| passes items 1-4 | no (0 of 5 checks) | no (1 of 5 checks) |

Item 5 (both screens agree in sign) is judged across screens A and B. Mean round trip 0.06 bp per
trade for both; GC and fee-charged nets differ by under 0.001 bp (the fee touches 1.4% and 0.7% of
trades). QEPOST-1R loses its gross and its costs: gross / round trip is -1.04.

### Reported beside (decides nothing)

- **QEPOST-1 in the card's original direction** (long bought, short rejected): gross +0.083
  (exactly minus QEPOST-1R), net +0.019 (date-clustered t 0.88, floored daily t 0.58), negative at
  2x cost (-0.045). Years: 2011 +0.01, 2012 +0.08, 2013 -0.02, 2014 +0.02. In 2011-2014 the sign
  is the card's, not the one batch 35 found in 2018-2022, but the edge is smaller than the round
  trip.
- **Path d+1..d+20** (pure yield-spread change, original direction; QEPOST-1R is its negative):
  +0.02 (d+1), +0.05 (d+2), +0.06 (d+3), +0.08 (d+5, t 3.9), +0.15 (d+10), +0.22 (d+15), +0.32 bp
  (d+20, t 7.4). After a 2011-2014 purchase the bought CUSIPs kept richening against the rejected
  ones for at least four weeks, the opposite of the 2018-2020 give-back. This is the card's stock
  effect (its S2, exit d+20), which batch 40 did not register; it is a description of the
  pre-sample, not a test.
- **CRES-1 control** (830 pairs with both residuals): QEPOST-1R intercept -0.094 bp (t -1.82),
  slope -0.007 per bp (t -0.17); original direction intercept -0.034 (t -0.66), slope +0.011 (t
  0.26). Unlike 2018-2022, the fitted-curve residual at entry explains nothing; the mean residual
  spread is +1.05 bp (the Fed bought cheap issues).
- **Operation Twist sales mirror** (sign flipped against QEPOST-1R: long the heavily sold CUSIP):
  6 operations, 27 pairs (most sold CUSIPs are short-dated and outside the 1.5-30 year survey
  universe); net +0.105 (t 0.21), 2011 +0.88 (3), 2012 -0.67 (3). Too few to say anything.
- **Events by year**: QEPOST-1R 42 / 92 / 130 / 129 operations in 2011-2014, none in 2016-2017 (the
  four small-value exercises gave no heavy-zero pair, so QEPOST-1R on 2011-2014 only equals the
  full result); STRIPNET-1 S1 6 / 12 / 11 / 11 / 10 / 8 / 8 months in 2011-2017.
- Outstanding cross-check (G6): for traded h legs, auction-based / MSPD outstanding has median
  1.000 (1,072 pairs).

### Reading

- **QEPOST-1R**: the reversal was results-informed from 2018-2022 (bought CUSIPs cheapened after an
  operation). In 2011-2014, with about 400 operations, the opposite holds: bought CUSIPs richened
  for weeks after the operation. The sign of the post-operation drift is not stable across QE
  regimes, so neither direction is a sleeve at d+5. The stock-effect path in 2011-2014 is a lead for
  a new, separately registered card at most; it is not tradable from this screen.
- **STRIPNET-1 S1**: the twin hedge that was positive in all three windows of 2018-2024 (floored t
  0.05-0.87) is negative over 2011-2017 (66 months, floored t -0.26, 3 of 7 years positive). The
  2018-2024 sign does not replicate.

## Process notes

- Seal: the latest date read for every table is in `results.json["last_date_read"]`; nothing on
  or after 2025-01-01, and for 2011-2017 nothing after 2017-12-29 except the operation schedule
  (to 2018-01-08, R1).
- `trials.jsonl`: 93 rows in the batch-35 schema, run id `claude-r0-20261209`, sample `presample`;
  candidate ids `QEPOST-1R/H1/b40a` and `STRIPNET-1/S1/b40a` (with their pass items as
  `gate_*` rows), and the beside variants `QEPOST-1/H1/b40a-original` and
  `QEPOST-1R/TW/b40a-twist-sales-mirror`. `code` is the run-stage sha256.
- No desk-v1 parameter is printed or written; only mean round trips per trade appear.
- `ruff format` and `ruff check` pass on both files; `pytest` on `test_run_b40a.py` passes (20
  tests, including the reverse switch on synthetic prices, the QEPOST-1 and STRIPNET-1 event clocks,
  CTDs published by 13:00, and the `localdata` reader seal check).
