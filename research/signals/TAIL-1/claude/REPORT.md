# TAIL-1 · Claude round 1: ES option-implied left tail and next-month ZN

Run `claude-r1-20261205`. Script `study.py` (sha256 in `results.json`). It reads only
`ustalpha.studies.tail1`. Outputs are `results.json` (every statistic plus the monthly table)
and `trials.jsonl`. All figures are per month, in yield bp per unit. One unit is USD 3k DV01,
and USD = bp × 3,000. Net is after `desk-v1` at USD 3k DV01 per order. The stress uses
`tick-v1`.

**Verdict: reject.** Kill criterion 1 fails. H1 loses in development (−1.16 bp a month,
NW t −0.84, 90 months) and in validation (−4.74 bp, t −1.76, 47 months). No secondary test
comes close: every Holm p is 1.00. The LJV rule also does no better than the same rule on
ATM implied volatility.

## (a) What I did, and every deviation

Implementation, following the pre-registration with Amendment 1:

1. **Marks and returns** follow `PROCESS.md` 2b (C1). The mark is the close of the last
   14:00–14:59 New York bar of the session's front contract. The grid is the set of sessions
   whose front has a mark. A return is `1e4 (P_d / P_prev − 1) / D` in d's front contract,
   with D = 6.3 for ZN and 4.1 for ZF. The position held over (a, next a] is in the front of
   the next grid session, so it rolls at 15:00 on the session before the switch. No return
   spans two contracts: zero returns are missing inside the grid. Ticks are looked up by
   instrument id, symbol and date.
2. **Decisions** are the first grid session of each month at 15:00 New York. At each decision
   the study reads only ES tail rows with `available_at` at or before that time. It asserts
   that the newest such row is the previous month end. The position is held to the 15:00
   mark of the next decision.
3. **Signal.** z = (LJV_m − mean of earlier valid month ends) / their sd (ddof 1). It needs at
   least 12 earlier valid month ends. Validity means a non-missing value in the panel, as in
   the data report. A missing month end gives no new signal. The previous new target is then
   kept for one month; after that the position is flat. H1 is w = clip(z, −1, 1) units of ZN.
4. **Costs.** A trade pays |Δw| orders. A roll mark pays |w_old| + |w_new|, which is 2|w| when
   the target is unchanged. The last decision (2022-12-01) has no next mark, so it is not
   traded. The orders that close the last validation month are charged to that month.
5. **Benchmarks, secondary tests, diagnostics, deflated Sharpe and kill criteria** are as
   registered. The Amendment 1 cuts use the chosen tenor of the month end behind each target:
   the input tenor nearest 30 days, shorter on a tie, as in the data report's bins. A carried
   target keeps its source's tenor.
6. **Causality self-check.** At each of the 151 decisions, the check replaces with noise every
   ZF/ZN bar close from 15:00 New York onward. It also corrupts every ES tail row not yet
   available: the three measures and their tenors are replaced, and 30% are set missing.
   Across 80,332 values, every earlier z, sign, tenor, decision weight and grid position path
   is unchanged. A positive control scales the LJV usable at a decision; it changes z at 10 of
   10 control decisions.
7. **Month identity (asserted).** The 151 calendar months from 2010-06 to 2022-12 split into
   13 burn-in decisions with fewer than 12 earlier valid month ends (2010-06 to 2011-06),
   90 development months, 47 validation months and 1 listed month. The listed month is the
   2022-12 decision, which has no 15:00 exit mark in the extract.

Deviations and limits:

- **S5 (safe-haven regime) was not run.** The extract contains no ES futures returns, so the
  trailing 63-session ES–ZN correlation cannot be computed. Nothing was fetched. S5 is
  recorded as `failed` in `trials.jsonl`. The primary Holm keeps the registered family of
  five with S5 at p = 1. Holm over the four tests that ran is shown beside it; it changes
  nothing.
- **Three registered diagnostics were not computed.** Two need ES returns: the correlation
  with XMOM-1's 12-month ES sign, and the trailing ES–ZN correlation by year. The third, the
  correlation with CYCLE-1's z, needs core CPI, which is not in this extract. In their place,
  `results.json` reports descriptive links that are not tests: the IC of z with next-month ZN,
  the LJV–ATM and LJV–skew correlations, and the correlation of z with the chosen tenor.
- Burn-in months are excluded from statistics and listed. Months that are flat after two
  missing month ends are scored as zero-position months (development 1, validation 3), as the
  rule specifies.
- `share_long` and `share_short` count months with w > 0 and w < 0. The rest are flat.

## (b) Results and verdict on each kill criterion

| | development | validation |
|---|---:|---:|
| months scored | 90 | 47 |
| mean \|w\| | 0.61 | 0.54 |
| share long / short / flat | 14% / 84% / 1% | 57% / 36% / 6% |
| mean gross, bp | −1.14 (t −0.82) | −4.73 (t −1.75) |
| **mean net, bp (desk-v1)** | **−1.16 (NW t −0.84)** | **−4.74 (NW t −1.76)** |
| USD a month at one unit | −3,494 | −14,225 |
| annual Sharpe, net | −0.28 | −1.00 |
| hit rate | 42% | 49% |
| stress net (tick-v1), bp | −1.23 (t −0.89) | −4.79 (t −1.77) |
| best / worst month, bp | +55.5 / −44.4 | +12.9 / −81.4 |
| mean without best / worst | −1.80 / −0.68 | −5.13 / −3.07 |
| leave-one-year-out t range | −1.31 .. −0.40 | −1.83 .. −1.27 |

The NW lag is 3 in both windows. Mean net by year, with the mean w in brackets:

- Development: 2011 +3.2 (+0.56), 2012 −4.2 (−0.69), 2013 +3.3 (−0.75), 2014 −4.8 (−0.60),
  2015 −1.6 (−0.25), 2016 −3.0 (−0.43), 2017 +0.6 (−0.66), 2018 −0.6 (−0.19).
- Validation: 2019 −1.7 (−0.33), 2020 −0.6 (+0.65), 2021 −6.6 (+0.54), 2022 −10.5 (+0.33).

**Kill criteria:**

1. **Development: reject.** Mean net is −1.16 ≤ 0 and NW t is −0.84 < 1.5.
2. **Validation: reject.** Mean net is −4.74 ≤ 0.
3. **L1 → L2: not reached.**

**Benchmarks (reported, not tests):**

| | development | validation |
|---|---:|---:|
| (a) always long ZN | +2.87 (t 1.34) | −1.28 (t −0.28) |
| (b) same rule on ATM IV | −0.88 (t −0.56) | −4.53 (t −1.61) |
| **H1 − (b) ATM IV** | **−0.29 (t −0.40)** | **−0.21 (t −0.10)** |
| H1 − (a) always long | −4.03 (t −1.33) | −3.46 (t −0.93) |

The LJV and ATM-IV positions correlate at 0.87 in development and 0.55 in validation.
"Tail, not volatility" adds nothing: the tail measure is slightly worse in both windows.

**Amendment 1 cuts (H1, net bp, NW t):**

| | development | validation |
|---|---:|---:|
| chosen tenor 8–45 days | −1.36 (t −0.83), 76 months | −6.75 (t −1.62), 21 months |
| chosen tenor 46–100 days | −0.14 (t −0.08), 13 months | −3.53 (t −1.26), 23 months |
| tercile 1 (dev 15–17 days; val 15–21) | +0.37 (t 0.16), 29 | −7.54 (t −1.24), 14 |
| tercile 2 (dev 17–21; val 21–49) | −0.23 (t −0.06), 30 | −3.15 (t −0.89), 15 |
| tercile 3 (dev 21–78; val 49–80) | −3.61 (t −1.56), 30 | −4.67 (t −1.30), 15 |
| bracketed source / single expiry | −1.26 (59) / −1.01 (30) | none / −5.06 (44) |

No tenor group is positive with any strength. The short-tenor months, where the 30-day
estimate is closest to a measurement, are no better than the rest.

**Secondary family** (development only, one-sided NW p of mean net > 0, Holm with m = 5):

| test | net bp | NW t | p | Holm p |
|---|---:|---:|---:|---:|
| S1 ZF instead of ZN | −0.99 | −0.86 | 0.80 | 1.00 |
| S2 hold to the fourth-last session | −0.91 | −0.80 | 0.79 | 1.00 |
| S3 25-delta put skew | −1.54 | −0.99 | 0.84 | 1.00 |
| S4 sign vs the earlier median | −1.39 | −0.63 | 0.74 | 1.00 |
| S5 safe-haven regime | not run (no ES returns in the extract) | | 1 | 1.00 |

The best secondary is S2, at −0.91 bp with Holm p 1.00. None passes.

**Deflated Sharpe:** across the 7 evaluated candidates, H1's development monthly Sharpe is
−0.080 against a hurdle of 0.113, so DSR = 0.03.

**Diagnostics (descriptive):**

- Correlation of z with next-month ZN return: development +0.05, validation −0.06.
- Correlation of LJV z with ATM-IV z: 0.89 and 0.81.
- Mean z on new-signal months: −0.39 in development and +1.14 in validation. The sd of z is
  0.78 and 2.44.
- Correlation of z with the chosen tenor: −0.01 in development and **+0.38 in validation**.

Data checks:

- The bar mark is 14:59 at every decision.
- 84 returns span an unmarked session within one contract.
- There are 50 rolls per root.
- The always-long monthly sum of daily returns differs from the compounded no-roll return by
  a mean of −0.009 bp (largest 1.5 bp).

### Why it fails

H1 is not the bet the paper describes. The expanding mean starts in 2010–11, when the euro
crisis and the US downgrade lifted equity tail prices. After that, development LJV sits below
its anchor almost every month. The rule is therefore short ZN 84% of the time, through a
2011–2018 sample in which simply holding ZN earned +2.87 bp a month. Its relative ranking of
months has no edge either: the IC is 0.05.

In validation, tail risk was high in 2020–22. The rule went long just as the stock–bond
correlation turned positive and Treasuries sold off: 2021 −6.6 bp and 2022 −10.5 bp a month.
Section 6 of the pre-registration anticipated this. The loss is spread across years, not
driven by one month: the leave-one-year-out t stays between −1.83 and −1.27.

## (c) Comparison with Rubin and Ruzzi (2020) and Bollerslev, Todorov and Xu (2015)

Bollerslev, Todorov and Xu (JFE 118(1), 2015) built the left jump tail variation measure from
deep out-of-the-money S&P 500 puts and showed that it forecasts equity returns. Rubin and Ruzzi
(arXiv 2007.05933; Bank of Italy Temi 1311) reported that the same measure forecasts higher
Treasury excess returns at every maturity, monthly over 1996–2018, out of sample from 2007.
Their regressions include 2008. The pre-registration notes that they do not report the effect
after 2010.

This study reproduces neither the sign nor the size after 2011 with ES futures options and
ZN futures:

- In development (2011-07 to 2018-12, inside their sample) the IC is 0.05. Their sample implies
  about 0.2, per the pre-registration's power section.
- The traded rule loses money.

Four differences may matter, and none can be separated from the others here:

1. **Sample.** Their evidence leans on 1996–2010, with the 2008 crisis and a strongly negative
   stock–bond correlation. This study starts after the 12-month burn-in, in mid-2011.
2. **Signal.** They regress returns on the LJV level, so the in-sample mean and slope are
   fitted for them. The registered trading rule standardises against an expanding history and
   clips, which turns a level effect into a mostly-short position here.
3. **Measure.** The panel fits each ES settlement expiry separately, with American-style
   settlements and a single-expiry extrapolation (Amendment 1). They use SPX bid–ask mids pooled
   across maturities.
4. **Target.** This study trades ZN futures returns over one month at 15:00 marks. Their target
   is zero-coupon excess returns.

Point 3 is a known weakness: in validation every LJV comes from a single quarterly expiry, and
z correlates 0.38 with that expiry's tenor. Even so, the 8–45-day cut, where this matters least,
is the worst group in validation, so the estimator does not explain the failure.

## (d) Data problems

- **No ES returns in the extract.** S5 and two diagnostics could not run, and CYCLE-1's z
  (which needs CPI) could not be reproduced. This is the main gap. S5 was registered to tell
  whether the effect depends on the stock–bond regime, and validation suggests that it does.
- **LJV coverage.** Of the scored source month ends, 84 of 90 are valid in development but
  only 35 of 47 in validation. The validation shortfall makes 9 carried and 3 flat months
  there. ATM IV and skew are valid in 88 of 90 and 46 of 47.
- **No bracketing after the serial expiries ended.** From 2016 no bracket around 30 days exists
  in the window. Every validation LJV is a single quarterly expiry, extrapolated per calendar
  day. The validation z depends on tenor (correlation 0.38), so the validation signal is
  partly an artifact of the expiry calendar.
- Five decisions fall on the second calendar session of their month, because the first session
  had no 14:00–14:59 mark (2010-06-08 and four Tuesdays after Labor Day). The C1 rule skips
  those sessions.

## (e) What I would change in round 2

Each of these is a follow-up with its own registration, not a rescue of H1:

1. Put ES daily returns into the extract, so that S5 and the regime diagnostics can run.
   Validation's pattern (long and losing in 2021–22) is exactly what S5 is meant to catch.
2. Standardise on a rolling window (for example 36 months) or on log LJV, so that the
   2010–11 crisis anchor does not make the rule structurally short. This would be a new
   candidate, chosen with knowledge of this result, so it must be counted as such.
3. Use the LJV residual after regressing on ATM IV, the "tail beyond volatility" part. The two
   z-scores correlate 0.8–0.9, so H1 is mostly a volatility signal.
4. Correct the single-expiry tenor dependence: fit LJV per day by tenor, or require tenors of
   45 days or less with a quarterly-only calendar. Alternatively, add the European `EW3`
   serials, if the archive can supply them, so that a 30-day bracket returns after 2016.

## (f) In plain language

The idea was that when option traders pay up for protection against a stock-market crash,
Treasury bonds tend to do well over the next month. So we bought 10-year Treasury futures when
crash insurance on the S&P 500 looked expensive compared with its own history, and sold them
when it looked cheap.

From mid-2011 to 2018 this lost about USD 3,500 a month per USD 3k of interest-rate risk. Crash
insurance was cheaper than in the 2010–11 crisis months most of the time, so the rule was
mostly betting against bonds while bonds rose. From 2019 to 2022 it lost about USD 14,000 a
month. Crash insurance was expensive after 2020, so the rule bought bonds just before the
2021–22 bond selloff, when stocks and bonds fell together.

Using plain option volatility instead of the crash-specific measure gives almost the same
(bad) result, and none of the four variants that could be tested helps. The signal is
rejected.
