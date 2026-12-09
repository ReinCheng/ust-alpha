# L0 batch 38 screen A (Claude): DTSPAY-1, withheld-tax deposits as a payroll nowcast

Binding: `research/signals/L0/batch_2026-12-09_b38_dtspay.md` (its own pass rule) and the common
rules of `research/signals/L0/batch_2026-12-08_b31_clocks.md`. Context only:
`research/ideas/unconventional_2026-12-08/forums_newsletters.md` section M1. Run id
`claude-r0-20261209`, cost `desk-v1` at USD 3k DV01 per order, stress one tick per side. Code
`run_b38a.py`, tests `test_run_b38a.py`. Windows (by payroll release date P): development
2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, all read in one run and reported
apart. Nothing dated 2025-01-01 or later is used.

## Rulings (written before any return or correlation was computed)

The batch file is silent or loose on the points below. Each ruling was fixed before the first run.
The only data read before writing them: file layouts, row counts, date ranges, duplicate checks, the
payroll dates, and the bar timestamps of one session (no price change, no correlation).

0. **Seal disclosure.** One layout check printed summary statistics (count, mean, quantiles) of the
   table II withheld column over all its rows, which run to 2026-12; that is DTS deposit levels, not
   a return or a correlation. In the run itself every DTS row dated 2025-01-01 or later is dropped
   at read, and bar partitions after 2024 are never opened; a test checks both.
1. **Series W.** Table IV, line "Withheld Income and Employment Taxes", `tax_deposit_today_amt`,
   dates before 2023-02-14 (the file ends 2023-02-13); table II, `transaction_type` "Deposits",
   `transaction_catg` "Taxes - Withheld Individual/FICA" (one account type, the TGA),
   `transaction_today_amt`, 2023-02-14..2024-12-31. USD millions. The run fails on a duplicate date
   or an overlap of the two sources. The DTS business-day calendar is the set of dates of W.
2. **Statement clock.** P-k is the k-th DTS date strictly before P (P need not be a DTS date). The
   entry day is P-1. N = sum of W over the 20 DTS dates ending at P-3 (inclusive). Y = sum over the
   20 DTS dates ending at the last DTS date on or before (P-3 minus 364 calendar days). G = N / Y - 1.
   G is missing if fewer than 20 dates exist in either window.
3. **S.** S = G minus the mean G of the 12 payroll releases strictly before P; all 12 must exist.
   Payroll dates are the `empsit` rows of `configs/events/us_bls_0830_2009_2026.csv`, which start
   2009-12-04, so the first S is at the 13th release (2010-12-03). The history of G and S may come
   from before the development window: it uses only DTS data, no price.
4. **H1 rank and the trade count.** S is ranked against the S of the 36 releases strictly before P
   (all 36 must exist). Let a = how many of the 36 are strictly below S and b = how many strictly
   above. Top tercile (a >= 24): short. Bottom tercile (b >= 24): long. Otherwise flat. So the first
   H1 trade is at the 49th release, 2013-12-06, and development has about 61 H1 trades. The batch
   says "H1 trades from 2011, about 65 trades"; that estimate does not match its own rule (12
   releases for the mean of G plus 36 for the rank, from a payroll file that starts 2009-12). The
   rule text wins; the estimate is noted as a slip in the batch file, not a rule.
5. **S3.** Side = -sign(S) at every release with S (from 2010-12), S > 0 short, S < 0 long.
6. **Bars and clock.** 1-second front-contract bars (`data/norm/v1/ohlcv-1s`); `ts_event` is the
   bar start in UTC, converted to New York with `zoneinfo`. px(T) = close of the last front bar of
   the session that starts before T (the batch 31 rule). "08:29:59" is read literally: bars starting
   before 08:29:59. "08:35" and "15:00" are 08:35:00 and 15:00:00. The 15:00 entry on P-1 is read in
   CME session P-1, and the 08:35 exit and 15:00 S1 exit in session P (a session runs 18:00 the day
   before to 17:00; checked on one session's bar times).
7. **Stale prices.** A clock price is valid only if its bar starts within 300 s before the clock.
   So the 08:35 exit always comes from a bar at or after 08:30:00 (after the release). A missing or
   stale price drops the event for that arm and is counted. CME early closes (for example a 13:00
   close on P-1, or a Good Friday release with a 10:15 close for S1) drop by this rule; no other
   calendar exclusion applies (the batch names none: no FOMC, auction or early-close list).
   `configs/data_quality.csv` rows with action `exclude` are dropped (2014-10-03 is a payroll day
   with no bars).
8. **Contract and roll.** The traded contract is `front_id` of session P-1 in
   `data/ref/v1/rolls_volume.parquet`; both prices come from it. If session P has another front, the
   event is dropped and counted (no trade across a roll). The information test uses session P's
   front for both of its prices.
9. **Units.** Gross bp = side x 10^4 x (exit / entry - 1) / D, D = ZN 6.3, ZF 4.5 (REL-1), bp of
   yield per USD 3k DV01. The information-test move is dy = -10^4 x (px(08:35:00) / px(08:29:59) -
   1) / D in yield bp (positive = yields up).
10. **Costs.** Net = gross minus the desk-v1 round trip (two orders) at USD 3k DV01 from
    `data/studies/l0b30/desk_cost.toml` through `ustalpha.eval.desk_cost`; no parameter is printed
    or written. Stress: one tick per side (ZN 1/64, ZF 1/128) plus USD 1.25 per contract per side,
    in yield bp at the entry price (batch 31 rule). desk-v2 is computed only if `UST_DESK_V2_BP` is
    set in the environment, and its value is never written.
11. **Windows.** An event belongs to the window of its release date P (entry on P-1 can be the last
    day of the previous year; it stays with P).
12. **Statistics.** Event t = mean / (sd / sqrt(n)) of per-trade net. Floored daily t =
    mean / max(iid, Newey-West lag 10, lag 21 SE) of the daily net series over every ZN session of
    the window in the rolls file, zero on non-trade sessions, the trade booked on session P. By
    year: trades, mean net, sum net. Top-5 share = sum of the five best trade nets / total net (only
    when the total is positive). Gross / round trip = mean gross / round trip.
13. **Information test.** Over releases with S and a valid dy: Pearson correlation of S and dy, and
    OLS dy = a + b S with an HC1 t on b (HC3 reported too). ZN decides pass item 1; ZF is reported.
14. **Pass rule.** Item 1: ZN development correlation > 0 with HC1 t >= 2.0, and correlation > 0 in
    validation and in recent. Item 2: H1 mean net per trade > 0 at desk-v1 in all three windows.
    Item 3: development H1 mean gross >= 3 x the round trip. All three or reject.
15. **Reported cuts (no effect on the decision).** (a) releases 2020-03-01..2021-12-31, and
    validation without them; (b) 2018 alone, and development without 2018; (c) recent without
    releases whose N and Y windows together hold DTS dates on both sides of 2023-02-14 (so N or Y
    mixes the two tables, or N and Y come from different tables). Each cut is reported for every arm
    and for the information test.
16. **Trials.** One row per arm, window and metric in `trials.jsonl` with the batch's three-part
    candidate ids, plus the information-test rows on `DTSPAY-1/H1/zn-0835` (ZN) and
    `DTSPAY-1/S2/zf-0835` (ZF) and one pass row.

## Results

One run, all windows read together and reported apart. Each event is a trade at USD 3k DV01. Net
is after the desk-v1 round trip. The stress is one tick per side plus fees. The t columns are the
per-trade t and the floored daily t, max(iid, NW10, NW21). desk-v2 is not reported because
`UST_DESK_V2_BP` was not set. The latest date used is 2024-12-31.

**Signal coverage.** There are 102 development releases. S exists for 97 of them, starting
2010-12-03. The H1 rank exists for 61, starting 2013-12-06 (ruling 4). Their H1 sides are 17
short, 27 long and 17 flat. Validation has 48 releases (20 short, 18 long, 10 flat). Recent has 24
releases (9 short, 5 long, 10 flat), and 13 of the 24 straddle the splice.

**Events dropped.** 2014-10-03 has no bars and is excluded by the data-quality file. Two releases have a
different front contract on session P than on P-1, so trading them would cross a roll: 2018-06-01
(an H1, S1 and S3 event) and 2012-06-01 (S3 only). S1 has two stale 15:00 exits on P, both on Good
Friday releases (2015-04-03 and 2021-04-02), when CME closes early.

### Information test: corr(S, yield move from 08:29:59 to 08:35:00)

| root | window | n | corr | HC1 t | HC3 t |
|---|---|---|---|---|---|
| ZN | development | 96 | -0.045 | -0.50 | -0.48 |
| ZN | validation | 48 | -0.431 | -3.41 | -3.11 |
| ZN | recent | 24 | +0.067 | +0.37 | +0.34 |
| ZF | development | 96 | -0.036 | -0.41 | -0.40 |
| ZF | validation | 48 | -0.395 | -3.41 | -3.19 |
| ZF | recent | 24 | +0.061 | +0.34 | +0.32 |

Cuts on ZN (n, corr, HC1 t):
- 2020-03..2021-12: 22, -0.60, -2.54.
- Validation without the pandemic: 26, -0.33, -1.92.
- 2018: 12, -0.08, -0.35.
- Development without 2018: 84, -0.04, -0.42.
- Recent without splice straddles: 11, +0.35, +1.24.

ZF gives the same picture. In development S carries no information about the payroll reaction. In
validation the sign is the opposite of the expected one, and it is significant. The pandemic years
drive most of that, but validation without them is still negative.

### Arms

| arm | window | events | gross bp | net bp | stress net bp | t event | t floored | gross/RT | top-5 share |
|---|---|---|---|---|---|---|---|---|---|
| H1 zn-0835 | development | 42 | +0.04 | -0.01 | -0.39 | -0.02 | -0.02 | 0.8 | n/a (total < 0) |
| H1 zn-0835 | validation | 38 | -0.94 | -0.99 | -1.36 | -1.15 | -1.15 | < 0 | n/a |
| H1 zn-0835 | recent | 14 | +1.48 | +1.42 | +1.00 | +0.54 | +0.55 | 27 | 3.07 |
| S1 zn-1500 | development | 41 | +1.04 | +0.99 | +0.61 | +1.19 | +1.18 | 19 | 1.27 |
| S1 zn-1500 | validation | 37 | -0.61 | -0.66 | -1.03 | -0.61 | -0.62 | < 0 | n/a |
| S1 zn-1500 | recent | 14 | +3.52 | +3.46 | +3.04 | +1.12 | +1.11 | 65 | 1.68 |
| S2 zf-0835 | development | 43 | +0.25 | +0.21 | -0.09 | +0.28 | +0.29 | 6.3 | 4.82 |
| S2 zf-0835 | validation | 38 | -1.00 | -1.04 | -1.33 | -1.22 | -1.21 | < 0 | n/a |
| S2 zf-0835 | recent | 14 | +1.37 | +1.33 | +1.00 | +0.48 | +0.50 | 35 | 3.43 |
| S3 zn-sign | development | 94 | -0.05 | -0.11 | -0.47 | -0.18 | -0.18 | < 0 | n/a |
| S3 zn-sign | validation | 48 | -0.81 | -0.87 | -1.23 | -1.12 | -1.11 | < 0 | n/a |
| S3 zn-sign | recent | 24 | +0.51 | +0.46 | +0.03 | +0.23 | +0.23 | 9.4 | 6.73 |

A top-5 share above 1 means the five best trades earn more than the whole window, so the rest
lose.

**H1 by year** (events, mean net bp):
- Development: 2014 9, +0.38; 2015 5, +0.51; 2016 8, +1.47; 2017 11, -1.44; 2018 9, -0.27.
- Validation: 2019 8, +1.39; 2020 8, -1.56; 2021 11, +0.65; 2022 11, -3.96.
- Recent: 2023 5, +2.65; 2024 9, +0.74.

**H1 sides.** In development, longs (26) net +0.81 and shorts (16) net -1.34. In validation, longs
(18) net -3.04 and shorts (20) net +0.85.

**H1 cuts** (events, net bp, floored t):
- Pandemic: 19, -0.28, -0.30.
- Validation without the pandemic: 19, -1.71, -1.16.
- 2018: 9, -0.27, -0.28.
- Development without 2018: 33, +0.06, +0.07.
- Recent without splice straddles: 8, +3.38, +1.14.

All cuts for every arm are in `results.json`.

### Pass rule (batch 38)

1. **Information test: fails.** The ZN development correlation is -0.045 with HC1 t -0.50. That has
   the wrong sign and is far from 2.0. Validation is -0.43, also the wrong sign. Recent is +0.07,
   the right sign.
2. **H1 net > 0 in all three windows: fails.** Development is -0.01 bp and validation is -0.99 bp.
   Recent is +1.42 bp on 14 events.
3. **H1 gross >= 3x the round trip in development: fails.** The ratio is 0.8.

**Verdict (screen A): DTSPAY-1 rejected at L0, with no L1 study.** The withholding nowcast shows no
link to the payroll-minute move in development. In validation the link is significant but has the
opposite sign. H1's development gross is about zero.

The best-looking arm is S1 (hold to 15:00 on P): development +0.99 bp, t 1.18. It loses in
validation and is not a decision arm.

The positive recent numbers rest on 8-14 events and on the releases that do not straddle the splice.
They are reported only.

Caveat on power: the batch registered H1 as underpowered, and the rule leaves 42 development
trades.
