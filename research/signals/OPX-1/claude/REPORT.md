# OPX-1 round 1 · Claude · ZN pinning to the largest open-interest strike on option expiry days

Run `claude-r1-20261205`, 2026-12-05. Code `study.py` (sha256 in `results.json` and every line of
`trials.jsonl`); outputs `results.json`, `trials.jsonl`, `days.csv` (one row per expiry day of both
windows: status, reasons, distances rounded to 1/64 point, positions, derived returns). Reproduce:

```
USTALPHA_DATA_DIR=<opx1 extract> .venv/bin/python research/signals/OPX-1/claude/study.py
```

The run is deterministic (two runs give byte-identical outputs). The holdout was not touched; the
script refuses to run if any bar, open-interest row or expiry on or after 2023-01-01 is present.

**Verdict (round 1): `reject`.** Kill criteria 1, 2 and 3 all fail. H1 loses a little after the
desk cost in both windows (development −0.042 bp a trade, NW t −0.14, n 77; validation −0.037 bp,
t −0.11, n 80), the identifying test is negative in development (H1 − (b) −0.049 bp a day, t −0.23),
and none of the six secondary tests comes near significance (all Holm p = 1). There is no evidence
of a push *away* from the strike either (the diagnostic-3 threshold, t ≤ −1.5, is not met).

## (a) What I did, and every deviation

I implemented the pre-registration (`README.md`) item by item, using only `ustalpha.studies.opx1`.

- **Expiry days.** Every ZN series in `expiries()`, keyed by (series, expiry date) because CME reuses
  series codes a decade apart (`OZNJ1` is April 2011 and April 2021). Groups: standard (quarterly
  and serial OZN), Friday (ZN1, ZN2, ZN4), Monday-Thursday (WY1-WY4 in these windows). Counts
  reproduce the pre-registration exactly: development 383 sessions (96 / 212 / 75) and 202
  H1-eligible after exclusions a-c (92 / 59 / 51); validation 347 (48 / 107 / 192) and 207
  (48 / 29 / 130). To get 383 I had to (i) drop a definition version of `OZNU1` dated 2011-09-21
  with one listed strike and no open interest (a definition artefact; the series expired
  2011-08-26), and (ii) not count the two non-sessions (2014-10-03, 2018-12-05) as sessions; both
  stay in the exclusion table with reason (c). `WY1Z8` has two definition versions: the original
  2018-12-05 and a relisting on 2018-12-03 that expires 2018-12-04 (the exchange moved the expiry
  ahead of the 12-05 closure). Its open interest for 12-03 sits under the 12-04 version, so I treat
  2018-12-04 as the expiry day (traded, +1.99 bp net) and list 12-05 as not a session.
- **Exclusions with reasons, per day** (`exclusion_table` in `results.json`, `days.csv`). First
  reason of each day: development 171 BLS, 8 FOMC, 3 early close, 1 non-session, 7 missing exit
  bar (e), 118 outside the band, 77 traded (385 dates = 383 sessions + 2 non-session dates);
  validation 120 BLS, 17 FOMC, 3 early close, 1 missing decision bar, 4 missing exit bar, 1 no
  candidate strike, 121 outside the band, 80 traded (347). The script asserts that expiry days =
  traded + flat + excluded and that every non-traded day has a reason. Every reason that applies
  is listed, not only the first (2014-10-03 carries both "a: BLS" and "c: not a CME session").
- **Open interest known at 10:00.** First-received `open_interest` of trade date p with
  `available_at` ≤ 10:00:00 New York of d; later rows are unknown. No ZN row of p is late on any
  expiry day in either window (0 rows), as the pre-registration counted. OI(K) = call + put of the
  sides that have a row; 512 strike-days on eligible days have one side only (that side is used).
- **Underlying U** = the underlying on more rows of p (never a tie here); all prices from U's own
  1-minute bars. Where U is front or second, `underlying_1m` matches `bars_1m` exactly (1,203,520
  matched rows, zero open or close differences).
- **K*, band, trade, returns, costs** exactly as items 6-9: candidates within 1.0 point of P₀ (close
  of the 09:59 bar, fallback last bar 09:45-09:59) and 1.5 points of S_p; largest OI, ties nearer
  P₀ then lower strike; trade if 1/32 ≤ |P₀ − K*| ≤ 3/8; entry at the open of the first bar
  10:00-10:14, exit at the close of the 14:59 bar (fallback last bar 14:00-14:59). r in yield bp
  with D = 6.3. Desk cost from the extract's table via `ustalpha.eval.desk_cost` at USD 3k DV01:
  one order on entry, two on exit. Stress `tick-v1`: one tick (looked up by instrument id, symbol
  and date: 1/64 point for every ZN contract used) + USD 2.50 a contract per round trip + one more
  exit tick, in yield bp per unit as 10⁴·tick/(P·D) per tick and 25/(P·D) for the commission
  (USD per bp per contract = 0.1·P·D).
- **Benchmarks** (b) and (c) as registered (deviations 4-5). **Statistics**: NW lag
  max(floor(4(T/100)^(2/9)), 2) on traded days in date order and on the daily series of eligible
  days; windows never pooled; annualised Sharpe uses the window's trades per year.
- **Causality self-check** (all pass; `causality` in `results.json`): (1) multiplying every price
  at or after 10:00 on all 737 expiry sessions by a random factor leaves K*, the band decision and
  the side unchanged for H1 and (b); (2) corrupting every OI row received after 10:00 of its
  expiry day leaves H1 and (b) identical. For ZN no such row exists (0), so I ran the same check on
  ZF (secondary 5), where 273 such rows exist: unchanged; (3) corrupting the 98,949 rows older than
  p (and the 0 rows on or after expiry) leaves H1 and (b) identical. Returns never cross a contract
  change (U is fixed for the day).

Deviations and interpretive choices (none chosen after seeing results; all reported):

1. **p (previous session)** follows the literal text: the last panel trade date before d with
   `futures_session` true (plus 2020-06-30). The panel has no OI at all for 2014-06-11/12,
   2014-09-23..25 and 2020-02-27, so on 2014-06-13, 2014-09-26 and 2020-02-28 p is 1-3 sessions
   staler than the calendar's previous session. Consequence for H1: none (the three days are
   excluded by BLS, flat, and excluded by a missing bar). Listed in `data_notes`.
2. **S_p missing** on 2020-06-30 (no futures settlement in the archive) for the 2020-07-01 expiry:
   the 1.5-point S_p condition is dropped that day (the extract kept every strike that day, so the
   candidate set is not truncated). The day traded (+0.63 bp).
3. **Exclusion (e) is checked before the band**, so a missing exit bar excludes the day whether or
   not it would have been in the band (deterministic, and the same for (b)). The ten affected days
   are early closes the item-3c list does not name (the day after Thanksgiving every year,
   2020-12-24) and one archive gap (2020-02-28, no bars before 15:00).
4. **"Bottom third" in (b)**: candidates with OI ≤ the 1/3 quantile (linear interpolation) of the
   candidates' OI, K* removed; nearest P₀, ties lower OI then lower strike; no (b) trade when the
   pool is empty.
5. **(c)** uses the trading-day calendar (sessions whose last bar is at or after 13:00 New York,
   plus every panel futures session); a session where U has no 09:59 decision price is skipped and
   the search continues (within 16 days). Reported per placebo trade and as the mean of each H1
   trade's placebo trades.
6. **2011-03-25** has two expiring series (OZNJ1 and ZN4H1; the pre-registration said zero such
   days). ZN4H1 has no OI rows, so nothing is pooled; the group is standard (standard beats Friday
   beats Monday-Thursday).
7. **Secondary 1** keeps the 10:00 OI cut. **Secondary 2**: V20 = mean all-hours ZN front volume
   over the 20 trading days ending at p; x and the expanding median use eligible days (a-d) from
   2010-06 on; a day with fewer than 20 earlier values is flat (13 development days, listed).
   **Secondary 6**: p−5 is the fifth panel session before p. **Holm** on one-sided p = 1 − Φ(NW t).
8. **Diagnostic 6**: "series OI" is the series' OI inside the extract's 1.5-point band (the extract
   keeps nothing else), so the K* share (median 22.8% on development trades) is larger than the
   pre-registration's whole-series shares; dominance neighbours are the four strikes with rows on
   each side inside the band. Terciles need ≥ 20 earlier days (5 development trades unassigned).
9. **Diagnostic 7**: EOM-1's position is approximated as long U from 10:00 to 14:59 on E−2..E (EOM-1
   enters at 15:00 on E−3, after H1's exit). OFI-1b needs tick-rule flow of five roots including UB,
   which the extract does not carry: not computed.
10. **Month-end window** (E−3..E) uses the same trading-day calendar as (c); its eligible counts
    (a-c) inside the window are 53 and 43 against the pre-registration's 52 and 41 (one or two
    days each, likely a holiday-session convention; not chased).

## (b) Results and the kill criteria

Yield bp per trade per USD 3k DV01 at the desk cost unless marked; t is Newey-West.

| | development 2011-2018 | validation 2019-2022 |
|---|---|---|
| eligible days (a-e) / trades / share long | 195 / 77 / 44% | 202 / 80 / 50% |
| **H1 net per trade (t)** | **−0.042 (−0.14)** | **−0.037 (−0.11)** |
| H1 gross (t) | +0.039 (0.13) | +0.045 (0.13) |
| H1 stress (t) | −0.390 (−1.30) | −0.368 (−1.08) |
| hit rate / annual Sharpe | 52% / −0.05 | 45% / −0.05 |
| USD per trade / per year | −127 / −1,218 | −111 / −2,217 |
| H1 daily, eligible days (t) | −0.016 (−0.14) | −0.014 (−0.10) |
| **(b) small-OI strike: net (t), trades** | +0.052 (0.23), 122 | −0.113 (−0.40), 132 |
| **H1 − (b), daily (t)** | **−0.049 (−0.23)** | +0.059 (0.24) |
| days both trade: H1 / (b) net, n, same side | +0.135 / −0.393, 40, 13% | +0.207 / −0.189, 42, 36% |
| (c) non-expiry days: net (t), trades / sessions | −0.053 (−0.20), 90 / 154 | +0.054 (0.24), 76 / 160 |
| H1 − (c) on matched H1 trades | +0.51 (60 trades) | +0.20 (50 trades) |
| long net (n) / short net (n) | −0.524 (34) / +0.338 (43) | −0.326 (40) / +0.253 (40) |

Concentration: development best +9.30, worst −5.64, mean without the best −0.165 and without the
worst +0.031, leave-one-year-out t −0.64 to +0.37; validation best +14.34, worst −10.26, without
them −0.219 and +0.092, leave-one-year-out t −0.21 to +0.04. By year (trades, net): 2011 9 +0.38,
2012 4 −2.75, 2013 6 −0.07, 2014 8 +0.01, 2015 5 −0.20, 2016 5 +1.87, 2017 18 −0.06, 2018 22 −0.12;
2019 21 −0.01, 2020 24 +0.11, 2021 20 −0.09, 2022 15 −0.23. No year carries a signal.

By group (contrary-instruction split, diagnostic 1): H1 net (t), n; H1 − (b) daily (t).

| group | development | validation |
|---|---|---|
| standard | +0.172 (0.45), 28; −0.264 (−0.90) | −1.504 (−2.40), 14; +0.354 (1.22) |
| Friday | −0.757 (−1.71), 24; −0.303 (−0.75) | −0.129 (−0.32), 10; −0.273 (−0.46) |
| Monday-Thursday | +0.404 (0.80), 25; +0.601 (1.33) | +0.346 (0.88), 56; +0.026 (0.07) |

If pin-risk management drove a pin, the groups with contrary instructions (standard, Friday) should
show it more; they do not (standard flips from +0.17 to −1.50; Friday is negative in both).
Monday-Thursday is mildly positive in both windows, far from significant, and in validation no
better than its own small-OI benchmark.

**Month-end split (diagnostic 2).** Development: inside E−3..E 16 trades +0.268 (t 0.35; long 7
−0.36, short 9 +0.76), outside 61 trades −0.124 (t −0.40; long 27 −0.57, short 34 +0.23); (b)
inside −0.42, outside +0.21. Validation: inside 17 trades +0.931 (t 1.19; long 10 +1.59, short 7
−0.02), outside 63 −0.298 (t −0.92; long 30 −0.97, short 33 +0.31). In validation the only
positive cell is month-end longs, which a month-end duration bid (EOM-1) would produce, not a pin.
Outside month-end, H1 longs lose and shorts earn a little in both windows: a direction effect of
the 10:00-15:00 window, not attraction to K*. Daily H1 P&L correlates −0.11 (development) and +0.36
(validation) with EOM-1's long held over the same hours.

**Sign test (diagnostic 3).** Share of trades with |P_exit − K| < |P₀ − K|: development H1 44.2%
(34/77, binomial p 0.36) against (b) 38.5% (47/122, p 0.014), difference +5.6 points (z 0.79);
validation H1 33.8% (27/80, p 0.005) against (b) 36.4% (48/132, p 0.002), difference −2.6 points
(z −0.39). Mean change of |P − K| over the hold: +0.048 and +0.045 points (development), +0.067 and
+0.059 (validation). Both rules end farther from their strike more often than not because a price
that starts within 3/8 point of any fixed level drifts away from it over five hours; the binomial
test against one half is therefore biased against "closer", and the informative comparison is H1
against (b): no difference in either window. Not evidence of anti-pinning (development t −0.14,
not ≤ −1.5).

**Other diagnostics (reported, not counted).** FOMC-minutes days: development 5 trades +1.45,
validation 11 trades +1.60 (t 1.91). 13:00 auction days: development 9 trades −0.39, validation 29
trades +0.93 (t 1.53) against −0.59 on other days. No standard trade fell in a quarterly-roll week.
`open_interest_last` known by 10:00 changes K* on one day per window. Candidate sets possibly cut
by the extract band (|P₀ − S_p| > 0.5): 13 and 22 eligible days, 3 and 9 trades, nothing
systematic. DR#18's dominance subset (OI(K*) ≥ 50,000 and ≥ 2.5× the neighbours' median): 3
development trades (+3.31) and 7 validation trades (−0.91, t −1.41). OI-share terciles (expanding):
development low +0.04 (32), middle +0.52 (21), high −0.64 (19); validation low −0.73 (30), middle
+1.35 (27, t 1.75), high −0.76 (23, t −2.04). The most dominant strikes do worst in both windows,
the opposite of a pin. These are small, many, unadjusted cuts: none is a finding.

**Secondary family (development; one-sided p, Holm over 6).**

| test | trades | net (t) | p one-sided | Holm p |
|---|---:|---|---:|---:|
| S1 entry 12:00 | 80 | −0.302 (−1.88) | 0.97 | 1.00 |
| S2 size by near-money OI | 72 | +0.129 (0.35) | 0.36 | 1.00 |
| S3 event days included | 137 | +0.160 (0.80) | 0.21 | 1.00 |
| S4 standard only | 28 | +0.172 (0.45) | 0.33 | 1.00 |
| S5 ZF on ZF expiries | 88 | +0.061 (0.31) | 0.38 | 1.00 |
| S6 largest 5-session OI increase | 67 | −0.326 (−1.08) | 0.86 | 1.00 |

S1 is the closest thing to a result and it has the wrong sign: holding toward K* only over the last
three hours loses (t −1.88; two-sided p about 0.06, unadjusted). ZF lists 16 development expiry
days under (d) (15 with no previous-session row by 10:00, 1 with none), as the pre-registration
estimated.

**Kill criteria (section 7).**

1. Development mean net > 0 and t ≥ 1.5: −0.042, t −0.14 → **fails: reject**.
2. Development H1 − (b) > 0 on the daily series: −0.049, t −0.23 → **fails: reject**.
3. Validation mean net > 0: −0.037 → **fails: reject**.
4. Confounder (applies only if 1-3 pass): would also fail (outside E−3..E −0.124; longs −0.524).
5. L1 → L2: does not apply.

**Round-1 verdict: `reject`.**

Uncertainty. The trade-level standard deviation is about 2.7 bp (development) and 3.4 bp
(validation), so the development mean has a standard error of about 0.30 bp: a 95% interval of
roughly −0.63 to +0.55 bp net. The test cannot exclude the 0.2-0.45 bp gross the equity literature
implies; it only shows that nothing of that size is visible. Trades are rarer than planned: 39-40%
of eligible days fall inside the distance band, not the card's 60% (mean |P₀ − K*| on traded days
0.18-0.20 point), so power is below the pre-registration's estimate.

## (c) Comparison with the literature

- **Ni, Pearson and Poteshman (JFE 78(1), 2005)** find that optionable stocks close near strikes
  more often on expiry Fridays, and tie the clustering to delta hedging by market makers who are
  net long options. The Treasury analogue shows no attraction: the share of ZN trades ending closer
  to K* is no higher than for a small-OI strike in either window. Listed Treasury OI is an unsigned,
  small slice of dealer books hedged across swaptions, MBS and cash (DR#18), and we cannot tell
  whether dealers are long or short gamma at K*.
- **Golez and Jackwerth (JFE 106(3), 2012)** find S&P 500 futures pulled toward at-the-money
  strikes on serial expiries (1992-2009) through market makers' hedging and early exercise. The
  closest Treasury counterpart is the standard group (quarterly and serial OZN): +0.17 bp in
  development, −1.50 bp in validation, and H1 − (b) negative in development. No transfer.
- **Gemini Deep Research #18** (`research/lit/gemini_app/options_flows_2026-12-05.md`) found no
  Treasury study of pinning, expected 0.25-0.50 bp gross on a filtered dominance-strike subset,
  warned the sign may be negative, and named month-end as the main confounder. The data agree on
  the null and on the confounder: the only positive pockets are month-end longs in validation and
  a handful of dominance days (3 and 7 trades, opposite signs), too few to test. The sign question
  stays open: the push-away criterion is not met either.

I did not re-read the two papers for this study; their descriptions follow the pre-registration's
lineage and DR#18's summary.

## (d) Data problems

1. **Open-interest archive gaps**: no OI rows at all on 2014-06-11, 2014-06-12, 2014-09-23..25 and
   2020-02-27; previous-session OI for three expiry days is older (deviation 1; no effect on H1).
2. **Definition artefacts**: an `OZNU1` version dated 2011-09-21 (one strike, no OI) and a `WY2M7`
   version with underlying ZNM7 (one strike) are dropped; `WY1Z8` (and `WF1Z8`) were relisted to
   expire 2018-12-04 after the 12-05 closure.
3. **Coinciding expiries**: 2011-03-25 (OZNJ1, ZN4H1), against the pre-registration's "zero
   cases"; ZN4H1 has no OI.
4. **Unlisted early closes**: every day after Thanksgiving and 2020-12-24 close before 14:00, so the
   14:59 exit and the C1 fallback (14:00-14:59) do not exist; listed under (e).
5. **Bar gaps**: 2020-02-28 has no ZN bars before 15:00; 2020-06-30's bars end at 10:10 and it has
   no futures settlement (S_p).
6. **One-sided strikes**: 512 strike-days on eligible days have only a call or only a put row.
7. **Extract band**: strikes only within 1.5 points of S_p, so whole-series OI and shares cannot be
   computed (diagnostic 6 uses the band).
8. `instruments()` loads the whole reference table (later contract definitions included); the study
   filters it at once to the traded underlyings and their dates and reads only their tick.

## (e) What I would change in round 2

- Nothing that could rescue H1: both windows are near zero with gross under 0.05 bp, the
  identifying test fails, and the group, month-end and dominance cuts do not line up with a pin.
- For the record: name the day after Thanksgiving and 2020-12-24 in exclusion (c); define p from the
  CME session calendar and send archive-gap days to (d); use EOM-1's amended month-end calendar;
  state the bottom-third rule of (b) exactly; replace the sign test's one-half null by the (b)
  comparison or a matched random-strike null.
- The only open question is the sign (dealers short gamma). A real test needs signed dealer
  positioning, which we do not have; S1 (−0.30, t −1.88 unadjusted) is not enough to register an
  "away" rule.

## (f) In plain language

The idea was that on days when Treasury options expire, the 10-year futures price is drawn toward
the strike where most options sit, because the banks on the other side trade the future to stay
hedged. I tested it on every 10-year option expiry day from 2011 to 2022 without a major data
release: on about four days in ten the price was close enough to that strike to trade, and the
trade bet on the price moving toward it between 10:00 and 15:00. It made about nothing before costs
and lost a little after them, in both 2011-2018 and 2019-2022, and it did no better than the same
bet aimed at a strike where few options sit. Nothing in the details (type of option, month-end
days, the most crowded strikes, five-year futures) points to a real pull. The idea is rejected.
