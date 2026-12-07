# EMR-1 round 1 (Claude): code identity check

Run `claude-r1-20261206`, 2026-12-06. Code: `study.py` (sha256 in `results.json`), tests:
`test_study.py`. Data: the EMR-1 study extract only (sessions 2010-06-07..2023-03-17). Every
number below is from the development and validation windows, which were searched by Fable
(README section 2a): **seen, not evidence**. No verdict. Returns are yield bp per trade (price
return / 4.1 for ZF, / 6.3 for ZN); USD at USD 3k DV01 per order.

## (a) What I did, and every reading of the registration I had to make

`emr1_trades(rates, es, *, root, clock, es_mark, start, end)` is a pure function of the bars
(extract format) that returns one row per calendar month. For each month m:

1. Clock c(m): 15:00 for months to 2020-12 and 16:00 from 2021-01 (`"registered"`), or 15:00
   throughout (`"15:00"`); the clock of E's month governs both ends (definition 1).
2. ZF mark of contract k on session s: the open of k's bar whose New York start is c on
   `session_date` s; no fallback (definition 2). ES mark on New York date d: the close of the bar
   starting at c - 6 min (14:54 or 15:54) for `"clock-5"`, or the 14:54 bar for `"14:55"`; no
   fallback (definition 3).
3. E = the last session of m (by `session_date`) where the ZF front has a mark at c and ES has a
   mark; E+1 = the first later session where the ZF front has a mark at c (definition 4).
4. x = ES return from the mark on E_{m-1}(c(m)) to the mark on E_m, chained over the ES days in
   between; at a change of the day's ES contract the move from the old contract's last close of
   the earlier day (its 15:59 bar) to the new contract's first open of the later day (its 07:00
   bar) is dropped (definition 5). Segments are compounded; x in percent.
5. Side = -sign(x); x = 0 is listed (definition 6). Contract = front of E+1; entry = its mark at
   E (it may be the second contract on E); a missing entry mark excludes the month (definition 7).
6. Gross = side x 10^4 x (P_exit / P_entry - 1) / duration (definition 8). Desk cost: two orders
   at USD 3k DV01 (`desk-v1`, the extract's `desk_cost.toml`). Stress (`tick-v1`): one tick
   (looked up in `instruments` by id, symbol and E together; ZF 1/128 and ZN 1/64 throughout) plus
   USD 2.50 per contract, in price bps of the entry price, divided by the duration (definition 9).
7. Windows by the date of E: development 2010-07..2018-12, validation 2019-01..2023-02.

Readings I had to make (none touches a month of Fable's 91-month development line):

- "ES has a mark at c" in definition 4 means the ES mark the configuration uses (the 14:54 bar
  for R0/S1, the c - 6 min bar for H1/S2).
- The function covers the months from `start`'s month to `end`'s month; a month whose E falls
  outside [start, end] is listed with that reason. It needs the bars of the previous month end
  (for x) and of E+1 in its inputs; a month without them is listed, never filled.
- S2 (ZN) finds E and E+1 by ZN front marks (definition 4 with ZN in place of ZF).
- Statistics: NW t with Bartlett weights and lag max(floor(4 (T/100)^(2/9)), 2); s.d. with
  ddof 1; annualised Sharpe = mean / s.d. x sqrt(12); USD a year = 12 x USD a trade;
  leave-one-year-out by calendar year of E; benchmark (b) = the constant short on the same traded
  months and contracts, its net paying the same two orders; H1 - (b) on gross (equal on net).
- S3: OLS of the unsigned long ZF return over E -> E+1 (bp) on x (percent) with an intercept, on
  H1's traded months; slope per 10% ES move with a Newey-West t (same lag rule).
- 10:00 split: gross from the mark on E to the open of the contract's 10:00 bar on E+1, and from
  there to the mark on E+1 (simple returns each; they do not add exactly to the gross).
- Stock-bond correlation: Pearson correlation of the last 63 daily mark-to-mark returns ending at
  E (ZF in each day's front, never across a roll; ES chained as in definition 5), between
  consecutive sessions with both marks at the month's clock. Causal: it ends at E's marks.
- Quarter-end months: March, June, September and December, by the month of E.

## (b) The identity check, line by line (R0: 15:00, ES 14:55 marks, ZF, gross)

| line | target (registration) | mine | count | mean within 0.01 | t within 0.02 |
|---|---|---|---|---|---|
| development 2010-07..2018-12 | 102, +1.683, t 4.26 | 102, +1.738, t 4.42 | yes | **no** | **no** |
| validation 2019-01..2023-02 | 50, +1.268, t 1.16, s.d. 8.53 | 50, +0.764, t 0.79, s.d. 7.71 | yes | **no** | **no** |
| development 2011-06..2018-12 | 91, +1.722, t 4.09, s.d. 4.43 | 91, +1.722, t 4.09, s.d. 4.43 | yes | yes | yes |
| pooled 2011-06..2023-02 | 141, +1.561, t 3.29, s.d. 6.18 | 141, +1.382, t 3.11, s.d. 5.80 | yes | **no** | **no** |
| validation 2021-01..2023-02 (diag7) | 26, -0.08 | 26, -0.078 | yes | yes | n/a |

Also matched: development-91 hit rate 63% and mean without the best trade +1.61 (mine +1.612);
validation hit rate 56% (mine 56%). **Every month count matches, and the 91 development months
2011-06..2018-12 and the 26 validation months 2021-01..2023-02 match exactly.** The gaps sit in
two blocks: 2010-07..2011-05 (11 months; Fable's sum is 5.6 bp lower than mine) and
2019-01..2020-12 (24 months; Fable's sum is 25.2 bp higher).

Why, as far as I can tell without Fable's per-month file (which I may not read):

- **February 2020 (validation): found.** Fable's "validation without best +0.76" implies a best
  validation trade of +26.2 +/- 0.3 bp. My largest validation trade is +17.6 (2022-02), so this is
  not a sign difference: Fable has a different entry or exit in some month. 2020-02-27 and
  2020-02-28 are Databento "degraded" days: on 02-27 ZF has no bars 13:22-16:29 (no 15:00 mark);
  on 02-28 ZF has bars only 07:00-08:59 and 15:00-16:59, so the 15:00 bar exists. Definitions 2
  and 4 (marks without fallback, E by mark availability) make **E = 2020-02-28** (my trade: long,
  +5.12 bp to 03-02). If 02-28 is skipped, E = 02-26 and the trade is **+25.99 bp**, Fable's
  implied best trade. A diagnostic run with 02-28 removed (`results.json`,
  `a_r0_identity.feb2020_diagnostic`; a code diagnostic, not a candidate, not in trials) gives
  validation +1.182, t 1.09, s.d. 8.48, without best +0.675. So Fable almost certainly skipped
  02-28 (by a bar-count, 14:59-bar or dataset-condition test that the registration does not
  contain). **My code follows the registration and keeps 02-28.**
- **A residual of about +4.3 bp in one more 2019-2020 month: not identified.** After the February
  change, matching Fable's sum, s.d., t and "without best" with one more changed month fits best
  at 2019-11 (mine +3.84, implied Fable about +8.2; t 1.162, without best 0.763), then 2019-10 or
  2019-06 (t 1.18). 2019-11 is the only other irregular validation month (E = 11-27 because 11-29
  closed at 13:14; the ZF front switched on the 11-28 session, so the trade is entered in ZFH0 on
  11-27 as definition 7 requires), but 2013-11 and 2014-11 have the same structure and match
  Fable, so this is not certain. The other irregular validation month, 2020-06 (06-30 degraded,
  ZF stops at 10:10; my trade runs 06-29 -> 07-01), is not the explanation: also skipping the
  degraded 07-01 moves validation away from the target (+1.133).
- **2010-07..2011-05 (the 102-trade development line): not identified.** One changed month of
  -5.6 bp reproduces t 4.26 at 2011-02 (t 4.260), 2010-12 (4.256) or 2011-03 (4.247). 2010-12 is
  the irregular one: ZF closed at 13:14 on 2010-12-31 while ES traded all day, so E = 12-30 under
  definition 4. Fable's 102-trade line comes from a second code path (diag5) that I cannot see.

I did not change my code toward the targets. A diff of `trades.csv` (`r0_gross_bp`, one row per
month) against Fable's diag5/diag7 month files would settle the three blocks in minutes.

## (c) H1 as registered, S1-S3 and descriptions: seen, not evidence

H1: ZF, registered clocks, ES marks five minutes before the clock; desk cost two orders at USD 3k
DV01; stress `tick-v1`.

| | development (102) | validation (50) |
|---|---|---|
| trades long / short | 29 / 73 | 17 / 33 |
| gross mean (NW t) | +1.738 (4.42) | +1.665 (1.68) |
| net mean (NW t) | +1.699 (4.31) | +1.625 (1.64) |
| net median, s.d., hit rate | +1.78, 4.69, 61% | +1.20, 7.07, 58% |
| net annualised Sharpe | 1.25 | 0.80 |
| best / worst; mean without best / worst | +16.2 / -8.6; +1.56 / +1.80 | +18.7 / -17.2; +1.28 / +2.01 |
| leave-one-year-out net t range | 3.71 .. 4.54 | 0.91 .. 2.45 |
| `tick-v1` stress net (NW t) | +1.528 (3.89) | +1.453 (1.47) |
| net USD a trade / a year | 5,096 / 61,149 | 4,875 / 58,503 |
| long trades (ES fell) net (NW t) | +1.44 (1.68) | +3.09 (2.42) |
| short trades (ES rose) net (NW t) | +1.80 (4.04) | +0.87 (0.68) |
| benchmark (b) constant short: gross / net | +0.898 / +0.858 | -0.461 / -0.500 |
| H1 - (b), gross (NW t) | +0.840 (1.46) | +2.125 (2.35) |

By year: `results.json`, `b_h1.windows.<window>.by_year`. H1 equals R0 in every month before
2021 (checked). Validation by clock (descriptions): the 24 months at 15:00 (2019-2020) gross
+1.677 (t 1.75), net +1.637; **the 26 months at 16:00 (2021-01..2023-02) gross +1.654 (t 1.10),
net +1.614 (t 1.07), s.d. 8.50** (the same 26 months at 15:00 give -0.078). Months from 2021-01
where the 14:55 and 15:55 ES marks give different signs: **1** (2022-05).

Secondaries (no Holm, no deflated Sharpe: these windows were searched):

| | development | validation |
|---|---|---|
| S1, 15:00 throughout (= R0): gross / net (net NW t) / stress net | +1.738 / +1.699 (4.31) / +1.528 | +0.764 / +0.725 (0.75) / +0.552 |
| S2, ZN at the registered clocks: gross / net (net NW t) / stress net | +1.857 / +1.803 (4.41) / +1.630 | +1.421 / +1.366 (1.59) / +1.195 |
| S3, slope of the long ZF return on x, bp per 10% (NW t) | -2.61 (-1.80) | -4.14 (-3.29) |

Descriptions (H1 trades, gross bp):

| | development | validation |
|---|---|---|
| mark on E -> 10:00 on E+1 (NW t) | +1.281 (2.87) | +1.809 (3.08) |
| 10:00 on E+1 -> mark on E+1 (NW t) | +0.456 (1.18) | -0.145 (-0.24) |
| 63-session stock-bond correlation < 0: n, gross (t) | 91, +1.53 (3.80) | 35, +2.58 (2.68) |
| correlation > 0: n, gross (t) | 11, +3.47 (3.80) | 15, -0.47 (-0.28) |
| quarter-end months: n, gross (t) | 34, +0.73 (1.35) | 16, +4.40 (1.77) |
| other months: n, gross (t) | 68, +2.24 (4.41) | 34, +0.38 (0.31) |

## (d) Checks and data problems

- **Causality: passed for H1, R0/S1 and S2 (152 trades each).** For each trade, every rates
  price after the entry mark (the rest of the entry bar and every later bar) and every ES price
  after the ES mark bar were scaled at random, then the trade function was re-run on the full data.
  Positions, x, E, E+1, contract and the set of traded months stayed the same for every month up
  to that trade. Then every price after the exit mark was corrupted, and every gross, long return
  and 10:00 split stayed the same. A negative control (corrupting from one minute before the
  entry) changes the gross, so the check can fail. `test_study.py` (9 tests, all pass) checks the
  same property on synthetic data, plus purity, the 16:00 switch, rolls, the ES gap and exclusions.
- **Exclusions.** All 102 development and 50 validation months are traded in H1, R0/S1 and S2: no
  month lacks a mark, x is never 0, and every entry mark exists in the exit session's front.
- **E is not the month's last CME session** (H1, the same in R0): 2010-12 (12-31 ZF closed at
  13:14), 2013-11, 2014-11 and 2019-11 (Thanksgiving Friday closed at 13:14), 2014-12 (no ES bars
  on 12-31, so E = 12-30 and E+1 = 12-31, inside December), 2020-06 (06-30 degraded, ZF stops at
  10:10; the trade spans two sessions, 06-29 -> 07-01), 2021-05 (05-31 Memorial Day half session).
- **Degraded days used as E or E+1:** 2020-02-28 (E of 2020-02; ZF gap 09:00-14:59) and
  2020-07-01 (E+1 of 2020-06). Both kept: they have the marks, and quality never excludes
  (definition 10).
- **`quality.csv` rows touching E or E+1** (roots *, ZF, ZN, ES): only the MDP 2 flag
  (2010-06-07..2015-11-19: spread-leg prints can enter OHLCV bars), for every month 2010-07 to
  2015-10; listed in `results.json`, not used. The TN and Z3N rows do not concern ZF, ZN or ES.
- **Rolls.** Every return is inside one contract (entry and exit in E+1's front). 26 months were
  entered in the new front on E because the front switched on E+1 (the Feb/May/Aug/Nov months to
  2017-05, plus 2019-11); listed in `results.json`, `d_checks.rolls`.

## (e) What I think is wrong or ambiguous in the registration (not computed)

1. **The targets are not exactly reproducible from definitions 1-10.** The 91- and 26-month
   lines match to the third decimal, so the method is the same; the gaps come from at least one
   data convention Fable used and the registration does not state (most likely skipping
   2020-02-28, a degraded day with a 15:00 bar but no bars 09:00-14:59). The registration should
   say whether a session with a mark on a degraded or partial day counts (definition 4 says only
   "mark availability"). The holdout run will meet the same question: `dataset_condition` lists
   degraded days in the holdout years (for example 2024-09-18, 2025-09-17, 2025-09-24,
   2025-11-28, 2026-04-10). I followed the text.
2. Definition 4 lets E+1 fall inside the same month when the last session has a ZF mark but no ES
   mark (2014-12), and lets a trade span two sessions when E+1's mark is missing (2020-06). Both
   follow the text; the registration may want to say so explicitly.
3. "ES has a mark at c" (definition 4) is ambiguous for the 14:55 mark at the 16:00 clock; I used
   the mark the configuration uses.
4. "First open of the later day" (definition 5) is the first bar of the extract (07:00 New York);
   if the holdout extract's ES hours differ, x moves on contract-change months. The holdout
   extract must also hold the previous month end's ES and ZF bars (2023-02-28) for March 2023.
5. `trades.csv` carries a per-trade desk cost column, as the brief asks; it is two orders at USD
   3k DV01 and so reveals the 3k cost per order. Claude should decide whether that column may be
   published.
6. Variants I would ask about, without computing them: requiring a full (non-degraded) session for
   E and E+1; the ES mark at the clock instead of five minutes before it.

## (f) In plain words

I rebuilt the month-end rule from the written definitions and checked it against the numbers Fable
found. For most of the history (June 2011 to December 2018, and January 2021 to February 2023) my
trades match Fable's to the last decimal. The rest differs because of a few days with broken data:
on 28 February 2020 the vendor's ZF feed is missing most of the day but has the 15:00 price, so the
written rule uses that day, while Fable evidently skipped it; that turns one trade from +5 bp into
+26 bp and explains most of the validation gap. One or two other months also differ and I could not
pin them down without Fable's month-by-month file. As registered, the rule earned about +1.7 bp a
trade after costs in development and +1.6 in validation, including +1.6 in the 26 months at the
new 16:00 clock, but these windows were searched, so none of this is evidence; the holdout decides.
