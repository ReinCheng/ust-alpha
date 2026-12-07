# CARRY-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I would close the signal for good, including the two replications
still owed by Grok and Antigravity. I re-ran the Claude study on its extract and reproduced every
number (393 result fields and the 655-row weekly table, no difference); Codex's independent code
gives the same positions and the same net P&L to 0.002 bp a week. The rule lost money before costs
in both windows (development −0.02 bp a week, validation −0.69), so no cost or convention choice
killed it. The idea was also not starved by a bad instrument or clock: the carry implied by the
futures' own calendar spreads has the same sign as the registered signal in 85% of weeks, and a
curve with no publication lag in 93-94%. What decides the PASS is size, not the test. The carry
difference between the two legs is about 0.4 bp a week against a weekly standard deviation of 7 bp,
so even if every basis point of carry were earned the rule would be a Sharpe-0.4 sleeve worth about
USD 220-285 a day at USD 3k DV01 per leg, and the registered gate (t at least 1.5) sat above its
own expected t (1.1). A pre-sample check I ran on the public Fed curve for 1971-2010, with the
reading rule written first, shows the single-slope rule earning a Sharpe of 0.14 (t 0.9), negative
since 1991, and a carry coefficient of 0.15 (standard error 0.36) that rejects "carry is earned".
Fifty years of data give no sign that timing one US slope on its carry pays, the literature's US
edge is a static tilt that depends on the funding rate, and no version I can build from data we
hold has both a sound prior and the power to be confirmed.

## 1. What was tested and the result (short)

- **Rule (H1).** Every week's last session at 15:00 New York: slope carry C = carry(7.0y) −
  carry(1.9y) per unit DV01 over one month, from the Fed GSW zero curve (usable ten weekdays after
  its date) and the latest usable EFFR as funding. C > 0: hold the flattener (long ZN, short ZT,
  USD 3k DV01 per leg); otherwise the steepener. Trade only on a sign change; roll on the session
  before the front switches. Cost `desk-v1` at USD 3k DV01 per order. Level L2 by registration,
  with a power note saying the test is weak. Windows: development 2010-06-07 to 2018-12-31,
  validation 2019 to 2022, holdout 2023-01-01 to 2026-11-20 (declared, never run).
- **Result (Claude / Codex).** Development, 447 weeks: gross −0.022 / −0.024 bp a week, net −0.033
  (t −0.10) / −0.035 (t −0.11). Validation, 208 weeks: gross −0.688 / −0.686, net −0.701 (t −1.53)
  / −0.699 (t −1.53), about −USD 2,100 a week. 18 and 13 sign changes; in the flattener 44% and 64%
  of weeks. Kill 1 (development mean net ≤ 0 or t < 1.5) and kill 2 (validation mean net ≤ 0) both
  fire. Holdout not run.
- **Benchmark.** The static steepener lost 0.48 bp a week in development (t −1.51) and 0.43 in
  validation; H1 minus static is +0.45 (t 0.84) and −0.27 (t −0.43).
- **Secondary family (six tests, development).** Monthly clock, sign against the expanding mean,
  12-month average carry, 5s30s, curve funding, scaled position: best is curve funding, +0.20 bp a
  week (t 0.63); every Holm p is 1.0.
- **Status.** Fast track: rejected by Claude and Codex, no round 2, Grok and Antigravity pending.
  No review, decision file, FINAL or page yet.

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked and found sound:

- **Reproduction.** A scratch copy of `research/signals/CARRY-1/claude/study.py`, run on the
  extract, matches the delivered `results.json` in all 393 fields and `weeks.csv` in all 655 rows.
  My own recomputation of the weekly flattener return and of H1's gross mean from the leg returns
  agrees (−0.022 and −0.688).
- **Independent agreement.** Codex built its own calendar, marks, Fed business-day rule and cost
  ledger; positions, sign changes and time in the flattener are identical and net P&L differs by
  0.002 bp a week.
- **Pre-registration.** The carry formula, maturities (1.9 and 7.0 years), durations (1.9 and 6.3),
  funding, windows by decision date, roll rule and the listed last week (2022-12-30) are as
  registered. The registration's wrong forecast (H1 "will be a steepener most of the time",
  `README.md:97-101`; it held the flattener 44% and 64% of weeks) is some evidence that the text
  was written before the result, which git alone cannot show (results audit M7: 13 minutes between
  the README commit and the first results commit).
- **Causality.** The curve is joined on `available_at` ≤ 15:00 New York of the decision day; EFFR
  is usable from the next Fed business day; expanding statistics use strictly earlier decisions;
  each interval uses one dated contract. Both studies' corruption tests pass. Two residual points,
  neither able to move the result: the roll date comes from the realised volume front
  (`claude/study.py:138`; Codex names 2022-11-28), and the GSW file is the current vintage.
- **Costs.** `desk-v1` at USD 3k per order, two orders per leg on a sign change and on a roll. The
  whole cost is about 0.011-0.013 bp a week because the rule changes sign 31 times in 12.6 years
  and otherwise only rolls. Gross is already negative, so cost is not what decides.
- **Kill rules.** Applied as written; the verdict follows.

Errors and gaps:

| # | Where | What | Effect on verdict |
|---|---|---|---|
| E1 | `claude/study.py:106-113` (tick looked up by instrument id alone), used at `:149-152` and `:344`; `claude/REPORT.md:60`; every `mean_net_stress_bp` in `claude/results.json` (H1: lines 17 and 96) | The vendor reuses instrument ids: 170 of the 207 ids used map to more than one symbol, so 1,277 of 3,236 ZT sessions and 959 ZN sessions get a tick that is not the outright tick (some 0.5 point, some zero). Claude's stress result is wrong: −0.41 bp a week (t −1.12) and −1.40 (t −2.35) as delivered; −0.100 (t −0.31) and −0.756 (t −1.65) with the outright ticks, which matches Codex (−0.102, −0.755). | None: the stress is a reported line, the decision cost is `desk-v1`. The Claude stress figures need an erratum. |
| E2 | Commit note of the Codex intake and `research/signals/in_study.toml:263` ("agreeing to 0.002 bp") | True for gross and desk net only; the stress lines differed by 0.3-0.6 bp a week and were never reconciled because no `review_r1.md` was written. | None. |
| E3 | `README.md:13-14` and `:80-83`; `research/lit/carry1_koijen_et_al_2018.md:52-54` and `:117` | The "US timing Sharpe 0.31" used as the power benchmark is Koijen et al. Table 6, "US Treasuries (maturity)": each maturity bucket long or short against the expanding mean of carry, which the paper says "typically takes either aggregate long or short positions". It is a duration-timing number, not a DV01-neutral slope number. The paper gives no single-US-slope result; the nearest is the ten-country slope timing, 0.44-0.46. The same note assumes a weekly standard deviation of 4-5 bp; the sample's is 7.0, so t 1.5 needed 0.49 bp a week, not 0.3. | None on the verdict; it makes the test weaker than the registration said (section 3.1). |
| E4 | `claude/REPORT.md:119` ("the sign of C mostly tells us whether the Fed is at zero") | C > 0 coincides with EFFR below 0.5% in 67% of development weeks and 51% of validation weeks. The sign is negative whenever hikes are priced into the 2-year, which includes 2014-2015 at a zero policy rate. | None (description). |
| E5 | `research/signals/CARRY-1/` | No `review_r1.md` and no `decision.json`, which PROCESS section 2a asks of a fast-track double rejection (the study predates that rule by a day; every later sibling has both). | None. |
| E6 | `claude/REPORT.md` secondary table against `codex/REPORT.md` | Secondary tests 1, 2, 3 and 6 differ between the studies (for example 12-month carry +0.020, t 0.06, against +0.165, t 0.56) because the registration does not say where expanding histories start: Claude warms up on 2000-2010, Codex stays flat for up to 51 weeks. | None: every \|t\| is below 0.7. |

Limits both studies state and I confirm: fixed duration proxies leave some level exposure (the
static flattener's validation P&L exceeds the curve's flattening plus carry by about 40 bp); 23
decision marks are before 14:00 New York (early closes and one vendor gap); no CTD or
repo data.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

### 3.1 The test could not have passed except by luck

From the extract (development and validation only; scripts in `CARRY-1_work/`):

| | development | validation |
|---|---|---|
| mean \|C\|, bp a week (the rule's P&L if the curve never moved) | 0.37 | 0.47 |
| standard deviation of the weekly DV01-neutral slope return, bp | 6.97 | 6.97 |
| Sharpe if all carry is earned | 0.38 | 0.48 |
| expected t if all carry is earned | 1.12 | 0.97 |
| expected t at the paper's US coefficient (0.45-0.60 of carry earned) | 0.50-0.67 | 0.44-0.58 |
| regression of the weekly slope return on C: coefficient (s.e.) | −0.04 (0.87) | −0.61 (0.94) |

The development gate (t ≥ 1.5) was above the expected t of the hypothesis at full strength. With a
standard error near 0.9 on the carry coefficient, the two windows cannot tell "no carry earned"
from "all carry earned" (t against 1: −1.2 and −1.7). So the futures windows reject the *rule as a
sleeve* (it did not pay) but say little about the *premium*. The holdout would not help: about 203
weeks give a standard error of 0.49 bp a week, an expected t of 0.8-1.0 at full strength, against a
`validated` threshold of 1.0. All 16.5 years together give an expected t of 1.7 at full strength
and below 1 at the paper's coefficient.

### 3.2 It was not mis-instrumented or mistimed

I compared signals only (no P&L of any new rule was computed on development or validation):

- **Futures-implied carry**, the round-2 idea of both studies and the definition closest to the
  paper: (front / second − 1) per unit DV01 per quarter, each root measured at the last minute both
  contracts printed, ZN minus ZT. It agrees in sign with the registered C in 85% of development
  weeks and 84% of validation weeks, correlation +0.79 (90% and +0.86 after a 13-week average).
  Its size is a little larger (mean absolute value 0.45 and 0.66 bp a week), which still leaves
  the expected development t at 1.4 if every basis point were earned.
- **Publication lag.** A curve dated on the decision day (not usable live) gives the same sign in
  94% and 93% of weeks; weekly C has autocorrelation 0.976.
- **Maturity proxies.** ZN at 6.5 or 7.5 years and ZT at 1.75 or 2.0 years: same sign in 95-99% of
  weeks.
- **Clock and cost.** 31 sign changes in 12.6 years; neither matters.

A CTD-and-repo version (Codex's proposal) needs data we do not hold and would measure the same
slow regime variable more exactly. Better measurement does not buy power.

### 3.3 What the literature says (each citation checked; full text or abstract as marked)

- Koijen, Moskowitz, Pedersen and Vrugt (JFE 127(2), 2018, https://doi.org/10.1016/j.jfineco.2017.11.002;
  read in the accepted manuscript,
  https://research-api.cbs.dk/ws/files/57294842/lasse_heje_pedersen_et_al_carry_acceptedmanuscript.pdf):
  US Treasuries by maturity,
  carry Sharpe 0.68 (0.78 with 12-month carry), but the fixed-effect correlation is 99.3% for
  maturities and 9.1% through time (Table 5): the US edge is a static ranking of maturities, not
  timing. The panel coefficient on carry is 0.45 (t 2.65) with both fixed effects and 0.64 without
  (Table 4). The US 10y-2y duration-scaled slope has mean excess return −0.1% a year, standard
  deviation 0.7%, mean carry −0.1% and carry standard deviation 0.1% (Table 1 Panel B): a carry
  signal one seventh the size of the noise. The Sharpe of 1.03 is for ten countries' slopes ranked
  against each other (98.5% static across countries), which a US-only desk cannot trade.
- Beekhuizen, Duyvesteyn, Martens and Zomerdijk, "Carry Investing on the Yield Curve" (EFMA 2017
  text read in full,
  https://www.efmaefm.org/0EFMAMEETINGS/EFMA%20ANNUAL%20MEETINGS/2017-Athens/papers/EFMA2017_0407_fullpaper.pdf;
  FAJ 75(4), 2019, abstract only, https://econpapers.repec.org/RePEc:taf:ufajxx:v:75:y:2019:i:4:p:51-63):
  US curve carry has a Sharpe of 0.11 with a money-market funding rate (3-month Eurocurrency) and
  0.52 with the one-month bill rate; the global factor reaches 1.0 only across 13 countries.
  Futures are financed at repo, close to the money-market case.
- Durham, "Betting against Beta with Bonds: Worry or Love the Steepener?" (FAJ 72(6), 2016,
  abstract only, https://econpapers.repec.org/RePEc:taf:ufajxx:v:72:y:2016:i:6:p:57-85): betting
  against beta in government bonds, the static front-end tilt, earns alpha mainly in the US and
  with substantial systematic risk.
- The Gemini lead "carry works in low-volatility states (Borup et al. 2023)": the paper (Borup,
  Eriksen, Kjær and Thyrsgaard, Management Science 70(2), 2024, abstract only,
  https://pubsonline.informs.org/doi/10.1287/mnsc.2023.4713) is about state-dependent
  predictability of bond excess returns (duration), not curve carry, and Koijen et al. Table 11
  finds that US maturity carry *hedges* volatility shocks (loading +0.10, t 2.37). A volatility
  gate on a curve rule would be chosen after seeing that H1 lost in 2013, 2020 and 2022, and it
  would cut the sample further.

### 3.4 Pre-sample check on the Fed curve, 1971-2010 (my own, reading rule written first)

The one thing the futures windows cannot show is whether single-slope carry timing exists at all.
The extract's GSW history lets me ask that on 465 month ends from 1971-08 to 2010-04, before any
window of this project, with synthetic zero-coupon positions per unit duration as in the paper
(gross; `CARRY-1_work/l0_presample.py`). Rule fixed in the script before the first run: PASS stands
unless the sign rule has a Sharpe of at least 0.6, is positive in both halves and beats the static
steepener with t ≥ 2.

| 1971-08 to 2010-04, funding = the curve's one-month yield (registered secondary 5) | bp a month | NW t | Sharpe |
|---|---|---|---|
| sign of C (the H1 rule) | +0.91 | 0.88 | 0.14 |
| first half (to 1990) / second half (1991-2010) | +2.62 / −0.81 | 1.50 / −0.82 | 0.32 / −0.18 |
| static steepener | +2.48 | 2.49 | 0.38 |
| H1 rule minus static steepener | −1.57 | −1.24 | −0.16 |
| sign against the expanding mean of C | +1.86 | 1.67 | 0.28 |
| slope return regressed on C: coefficient 0.15 (s.e. 0.36), t against 1: −2.4 | | | |

With the three-month yield as funding the rule's Sharpe is 0.09 and the coefficient −0.03. With
EFFR (118 months from 2000-07, the registered H1 definition) the rule loses 3.0 bp a month (t −2.0,
Sharpe −0.58) and the coefficient is −0.72 (s.e. 0.48). The reading rule is not met on any count.
Three things follow. The paper's finding that the US edge is static is reproduced: the steepener
earns it, the sign rule does not add to it. With 38 years the carry coefficient is measured well
enough to reject one-for-one. And the rule has lost in every stretch since 1991: 1991-2010
synthetic, 2010-2018 and 2019-2022 in futures. This check is exploratory (two funding choices,
three rule forms, no costs, fitted-curve returns), and I use it only to confirm a PASS, never as
support for a new rule.

### 3.5 Versions I considered and why none is worth a study

| Version | Why not |
|---|---|
| Futures-implied or CTD-based carry on the same 2s10s | Same sign 85% of the time; ceiling Sharpe about 0.5; expected t below the gate even at full strength. |
| Carry rank across all futures (ZT to UB), DV01-neutral | The paper's own US design, 99.3% static: with five or six points on one curve it collapses to a slope position with a little curvature. FLY-1 (curvature value and carry) and MMOM-1 (cross-tenor basket) are already rejected on the same windows. |
| Static steepener as a premium | Not a signal and not this study's question. It earned +2.5 bp a month in 1971-2010 and lost about 300 bp per unit DV01 in 2010-2022 (t −1.5 and −1.0); its published Sharpe falls from 0.52 to 0.11 at a realistic funding rate. One path, no test. |
| Duration (level) carry: long ZN when its carry is positive | A different family (term-premium timing) with one regime switch in 2010-2022; CYCLE-1, TSM-1 and INTL-1 already cover duration timing. |
| Carry gated by volatility, by the policy cycle, or reversed (follow the cycle) | Each is suggested by where H1 lost; the reversed rule has a zero development mean anyway. Data mining. |
| Cross-country slope carry | The only form with a strong published Sharpe; outside the desk's instruments and data. |

### 3.6 A side finding for the neighbouring studies

The static 2s10s flattener's profit in this sample (+0.47 and +0.43 bp a week; HLW-1, SUP-1 and
POL-1 report the same position at t 1.7-2.0 and SUP-1's review calls it "the curve premium") is not
a premium. Its registered carry sums to −11 bp in development and −31 bp in validation, while the
position made +211 and +89 bp; the GSW 7.0y-1.9y spread fell by 205 and 78 bp over the same weeks.
It is the realised flattening of 2010-2022, one path, and before 2010 the opposite position was the
one that paid. No study should treat "long ZN, short ZT" as a benchmark with positive expected
return.

## 4. Recommendation in detail (PASS reason)

Close CARRY-1 as rejected, use none. No version is worth a study because the three things a study
needs are each missing:

1. **Effect size.** If the hypothesis were fully true the sleeve would earn about 0.4 bp a week,
   USD 220-285 a day at USD 3k DV01 per leg, at a Sharpe near 0.4, with fat tails (the paper's
   timing kurtosis is 22). At the paper's US coefficient it is USD 100-170 a day; at the pre-sample
   coefficient, under USD 50. Cost (about 0.012 bp a week) is irrelevant either way.
2. **Evidence.** No window supports it: gross is negative in development and validation, and the
   pre-sample rule is at t 0.9 over 38 years and negative since 1991. The published US edge is a
   static, funding-dependent tilt, which this rule does not capture and futures do not finance
   cheaply.
3. **Power.** Confirming a Sharpe of 0.4 at t 2 takes about 24 years of weekly data; we hold 12.6
   used and 3.9 unused. Any pass on our windows would be a lucky draw, and a holdout
   "validation" at t ≥ 1.0 would be no evidence.

Housekeeping I recommend to the orchestrator (I changed nothing outside this folder):

- Remove CARRY-1 from `research/signals/pending_studies.toml`. The rule is deterministic and two
  independent implementations agree on every position; a third and fourth can only reproduce it,
  and a "pass" from one of them could only be a deviation. Record the roster cut as a dated
  amendment in the README.
- Write `decision.json` (closed, rejected, none; gate: kills 1 and 2 at `desk-v1`, USD 3k DV01) and
  a short FINAL; add an erratum for Claude's stress line (E1) and the corrected reading of the
  paper's 0.31 (E3).
- The `[carry1]` holdout stays unspent. Windows read by this family: development 2010-06-07 to
  2018-12-31 and validation 2019 to 2022 (seven rules, two studies; the same ZT and ZN weekly marks
  were also read by HLW-1, SUP-1, POL-1, FLY-1, MMOM-1 and TSM-1). Nothing after 2022-12-31 was
  read by the studies or by this review.
- For the textbook page: the useful lessons are the power arithmetic in section 3.1 (write the
  ceiling Sharpe and the expected t beside the gate before registering an always-in rule), the
  static-versus-timing split, the funding-rate dependence, and section 3.6.

## 5. Confidence and what would change my mind

Confidence that the registered rule's rejection is right: very high (exact reproduction, two
independent studies, gross negative in both windows). Confidence that no version deserves a study
with the data and instruments we hold: high, about 90%. The remaining doubt is that a small carry
premium (coefficient 0.2-0.5) may exist and cannot be excluded by any sample we will ever have;
that is a reason not to test it, not a reason to test it.

What would change my mind:

- **Breadth.** Tradable bond futures curves in several countries (Bund, gilt, JGB and others) with
  history: the cross-country slope carry is the form with real published support, and it has the
  breadth to be tested.
- **Dated CTD, repo and delivery data showing the true futures carry differs from the proxies** in
  sign for long stretches. My futures-implied comparison (85% agreement) makes this unlikely.
- **A mandate change**: if the desk wanted a small permanent risk-premium position and accepted a
  Sharpe of 0.3 on long-history evidence without confirmation on our windows, the candidate would
  be the static tilt, not this rule, and it would be a risk decision rather than a signal study.

Work files: `CARRY-1_work/rerun/` (scratch copy and outputs of the re-run), `compare.py`,
`check_stress.py`, `check_stress_fixed.py`, `diag.py`, `diag_futcarry.py`, `diag_signal_sens.py`,
`diag_decomp.py`, `l0_presample.py`, `probe_second.py`. They print derived statistics only: no
price, no yield level and no cost parameter.
