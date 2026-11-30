# EOM-1 study: Claude

## Round 2 (after `../review_r1.md`)

Changes: the calendar and contract fixes I had applied as deviations are now amendments 1-3 for
all four studies (no change to my numbers); diagnostics that look past E (E+1..E+3, the next-month
hold) no longer cross a window boundary; H-E1 uses the known-at rule (offerings of at least USD 1
billion auctioned on or before E+1) with a 2009 warm-up on a business-day calendar; Holm over 74
tests, deflated Sharpe with N = 74.

| window | months | net pbps (t) | net yield bp | verdict |
|---|---|---|---|---|
| development | 103 | +17.35 (4.17) | +2.75 | kill 1 does not fire |
| validation | 41 | +15.85 (1.90) | +2.52 | kill 2 does not fire |

Placebo (other days, gross): +0.97 (t 0.32) development, -6.14 validation: kill 3 does not fire.
H-E1 with the new rule: +17.0 versus +17.4 (no effect). **Verdict unchanged: eligible for the
holdout.**

**Part B, my refinement.** 9 variants declared before the run (ZN, ZF or the ZF/ZN/ZB/UB DV01
basket; holds of 3, 4 or 5 days; 15:00), development only, highest net t. Selected: **long ZF from
15:00 on E-5 to 15:00 on E**: development +3.77 bp of yield per month (t 5.02), validation (seen)
+2.84 (t 2.29). Why a desk would trade it: ZF has the most consistent month-end bid in yield
terms, the 5-day hold adds E-4 (+4.7 pbps on ZN, t 1.9) for one round trip, and the cost is 0.9
price bps. The basket is close behind (3 days +2.60 bp, t 4.46; validation +2.45, t 2.25) and is
the more diversified choice.

---

## Round 1

Script `study.py` (reads only the study extract and `configs/` calendars), results `results.json`,
per-month table `events_zn.csv` (derived columns only), figures `profile_eom1.png`,
`cum_net_eom1.png` (`figures.py`).

## (a) What I did

The pre-registered pipeline (`../README.md` section 1): month ends E from the CME session
calendar; buy ZN at the last 1-minute bar starting before 15:00 New York on E-3, sell at the same
clock on E, in the same contract; cost one tick of that contract on that date + USD 2.50 at the
entry price. The causal self-check (corrupt every bar from the entry minute on; the entry price
does not change) passed.

**Two deviations, both gaps in the pre-registration that would otherwise break the trade:**

1. *Holiday sessions.* "Regular session (more than 300 bars)" lets in Globex half sessions on US
   holidays (Memorial Day 2021-05-31, which my first run took as May's month end; Good Friday).
   Those days have no bond market and no settlement. I count a session as a trading day only if it
   trades to at least 13:00 New York on its own date (holiday half sessions end at 12:59, Good
   Friday at 11:14; real early closes such as Christmas Eve end at 13:14 and stay in).
2. *First-notice months.* In February, May, August and November the month end is the first notice
   day of the expiring contract; the extract (front and second contract only) no longer has it on
   E, and a long held there faces delivery. If the entry-day front contract expires in the month
   after E, I trade the next contract (the entry day's second contract): a causal rule, known at
   entry. Without these two fixes 19 months were missing; with them 1 is (2020-02, a Databento
   degraded day with no ZN trade between 11:00 and 15:00).

The secondary family has 70 cells; with the 4 conditioners the Holm family is 74.

## (b) Primary result (ZN, last 3 trading days, 15:00 to 15:00)

| window | months | gross pbps (t) | cost | net pbps (t) | net yield bp | hit | Sharpe |
|---|---|---|---|---|---|---|---|
| development 2010-06..2018-12 | 103 | +18.79 (4.52) | 1.44 | **+17.35 (4.17)** | +2.75 | 66% | 1.27 |
| validation 2019-01..2022-06 | 41 | +17.24 (2.06) | 1.39 | +15.85 (1.90) | +2.52 | 56% | 0.99 |

Kill criteria: (1) does not fire (net +17.4, t 4.17); (2) does not fire (validation net +15.9 > 0);
(3) does not fire (the same 3-day hold ending on other days of the month: +0.97 pbps, t 0.32 in
development; -6.1 in validation). **Verdict: EOM-1 passes all pre-holdout kill criteria;
eligible for the one holdout run.**

## (c) Versus Hartley and Schwarz

Their table 8 (1990-2018): 10-year futures +0.17% over the last 3 days. Ours, 2010-2018, ZN:
+0.188% gross, +0.174% net: the same number in a later, non-overlapping-by-method sample. 5-year
(ZF) +0.12% in the paper; ours +0.13% gross at 3 days. 30-year: paper +0.27% (ZB); ours ZB
+0.30% gross (2.24 bp of yield). After the paper's sample (validation) the effect is the same size
but noisier (t 1.9 on 41 months).

## (d) Placebo, daily profile, robustness, conditioners, multiple testing

- **Daily profile** (ZN, 15:00 to 15:00): E-2 +9.1 pbps (t 2.6), E-1 +4.9 (t 1.6), E +4.8 (t 2.1);
  every other day from E-9 to E+3 insignificant; no reversal in the first days of the next month
  (E+1..E+3 together -0.3). Validation has the same shape: E-2 +10.0 (t 2.6), E +9.1 (t 2.9).
- **Secondary family** (7 contracts x 5 holds x 2 clocks): every contract is positive at 3-5 day
  holds (yield bp: ZT 1.6, ZF 3.0, ZN 2.8, TN 2.7, ZB 2.2, UB 2.4, basket 2.6 at 3 days); 31 of 70
  cells survive Holm, all positive; the best is ZF over 5 days (+3.8 bp, t 5.0); deflated Sharpe of
  the best 0.97.
- **Robustness**: 1.5-tick costs +16.7 (t 4.0); 16:00 clock +17.0 (t 4.1), validation +17.9 (t 2.1);
  dropping months with an FOMC statement or payrolls inside the window +19.2 (t 4.4); 2010-2014
  +21.7 (t 3.7), 2015-2018 +12.3 (t 2.3); first-notice months +14.1 vs others +18.9 (no significant
  difference); the DV01 basket (ZF ZN ZB UB) +2.6 bp (t 4.5) and +2.5 bp in validation (t 2.2).
  By year: positive in 12 of 13 calendar years (2021: -4.0).
- **Conditioners** (none helps): H-E1 month-end coupon issuance above its trailing median: +15.5 vs
  +17.8 (wrong sign, t -0.2); H-E2 quarter ends: identical (+17.3 vs +17.4); H-E3 high realised
  volatility: +12.1 vs +19.0 (t -0.7); H-E4 the 15:00-16:00 window on E: -0.6 pbps (no extra bid in
  the close window at 15:00-16:00; the bid comes earlier, mostly on E-2).

## (e) Data problems

- The two calendar and contract gaps above (fixed; should become shared conventions).
- 2020-02-28 is a Databento degraded day with no ZN trades from 11:00 to 15:00 in the extract.
- The 1-minute panel's phantom Sunday 2018-08-05 is not a regular session (excluded by the bar count).

## (f) What I would change

Nothing in the trade: it is a calendar rule and the result is not sensitive to the clock, the
contract or the hold length between 3 and 5 days. The obvious refinement (hold 5 days, or trade the
DV01 basket) is a post-hoc choice: the holdout must test the pre-registered rule as written, with
the two calendar fixes stated as amendments.

## (g) Plain-language explanation

At the end of every month the big bond indices that pension funds, insurers and bond funds track
are rebalanced: new, longer bonds join and the index's duration jumps. Investors who must match the
index buy longer Treasuries in the last days of the month. The signal buys the 10-year Treasury
future three trading days before the month ends and sells it at the month-end close. From 2010 to
2018 that earned about 17 basis points of price (about 2.8 basis points of yield) per month after
costs, with nothing similar on other days of the month; from 2019 to mid-2022 it earned about the
same, with more noise.
