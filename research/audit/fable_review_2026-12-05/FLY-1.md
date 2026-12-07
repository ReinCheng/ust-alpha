# FLY-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I would close the signal for good, including the two replications
still owed by Grok and Antigravity. I re-ran both studies on the extract and reproduced every number
(Claude: 1,542 result fields and the 448-row weekly table; Codex: 1,679 fields and its trial file;
no difference), and recomputed three weeks from the raw bars (exact to 0.001 bp). The rule lost
money before costs in validation, its small development gain is entirely the wings' level and slope
exposure (hedged, it earns −0.002 bp a week), and hedged it loses significantly in validation
(t −2.35), so no cost, lag or hedging choice killed a real premium. The test itself was much weaker
than registered: the published Sharpe of 1.16 is a long-short portfolio of thirteen countries'
flies, not one country's fly timed against its own history, and H1 took six position spells in 8.6
scored years, not the 40-60 the candidate card assumed. To see whether single-country timing exists
at all I ran the registered rule on the Fed curve for 1972-2010, before every window of this
project, with the reading rule written first: gross Sharpe 0.39 (0.18 with the signal one week old),
below the 0.6 I required. So the best evidence says the US-only effect is a Sharpe of 0.2-0.4 before
costs on an idealised instrument. That is worth USD 80-105 a day per unit (USD 12k gross DV01), and
the unspent window (3.9 years) would give it an expected t of 0.6-0.8. No version I can build from
data we hold has both a sound prior and a sample that could confirm it.

## 1. What was tested and the result (short)

- **Rule (H1).** At 15:00 New York on each week's last session: fly yield F = 2·y(4.2) − y(1.9) −
  y(7.0) from the Fed GSW curve (usable ten weekdays after its date); value V = F minus its
  260-week mean; carry C = the fly's one-month carry and roll-down with EFFR funding; each divided
  by its expanding standard deviation; S = (z_V + z_C)/2; hold clip(S, −1, 1) units, trading only
  when the target moves by 0.25. One unit is long ZF at USD 6k DV01 (two USD 3k orders) and short
  ZT and ZN at USD 3k each. Cost `desk-v1` at USD 3k DV01 per order. Level L2 on the fast track.
  Windows: development 2010-06-07 to 2018-12-31 (scored from 2014-05-30 because of two 104-week
  warm-ups), validation 2019 to 2022, holdout 2023-01-01 to 2026-11-20 (declared, never run).
- **Result (Claude / Codex).** Development, 240 / 239 weeks: gross +0.096 / +0.140 bp a week per
  unit, net +0.086 (NW t 0.53) / +0.130 (t 0.81). Validation, 208 weeks: gross −0.130 / −0.129, net
  −0.140 (t −0.61) / −0.139 (t −0.61), about −USD 420 a week. Kill 1 (development t < 1.5) and
  kill 2 (validation mean net ≤ 0) both fire. Holdout not run.
- **Benchmark.** The static long-belly fly: +0.082 / +0.112 in development, +0.037 / +0.038 in
  validation. H1 minus static: +0.004 (t 0.03) / +0.017 (t 0.13) in development, −0.178 (t −0.39)
  in validation.
- **Secondary family (six tests, development only).** Best: S6, value from the futures fly's own
  return index, +0.113 (t 1.01) / +0.126 (t 1.17), Holm p 0.94 / 0.73. Carry only: zero. The
  PCA-weighted fly (S4): −0.309 (t −1.88) / −0.095 (t −1.00).
- **Status.** `decision.json`: rejected, use none, stage *in review* (Grok and Antigravity pending).
  No FINAL or page yet.

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked and found sound:

- **Reproduction.** Scratch copies of both `study.py` files, run on the extract
  (`FLY-1_work/rerun_claude/`, `rerun_codex/`, `compare_rerun.py`). Claude: 1,542 fields, the only
  difference is the code hash (my copy changes one path line); `weeks.csv` identical in all 448
  rows; trial rows identical. Codex: 1,679 fields and `trials.jsonl`, no difference.
- **Hand check from raw bars** (`spot_check.py`, using neither study's code): the best and worst
  development weeks and the best validation week (decisions 2015-03-13, 2015-01-30, 2022-03-18).
  Marks, single-contract leg returns, the fly return and H1's gross match the weekly table to
  0.001 bp in 3 of 3; the curve row used is 14 days old in each.
- **Independent agreement.** Validation agrees to 0.001 bp. The development gap (+0.086 against
  +0.130) is one week: Claude's first scored week (2014-05-30, −7.12 bp) is a week Codex does not
  score, because Codex's trailing mean excludes the current week. Without it Claude's development
  mean is +0.116 (t 0.73).
- **Pre-registration.** Marks, returns, rolls, maturity proxies, F, V, C, the z-scores (not
  demeaned, as written), the band, windows by decision date, statistics and kill rules are as
  registered. The registration commit precedes the first results commit by five hours, and its own
  forecasts were wrong (335 scored weeks, a start in mid-2012), which supports that it was written
  first.
- **Causality.** Curve rows are joined on `available_at` at or before 15:00 New York; EFFR is usable
  from the next Fed business day; scales use strictly earlier decisions; no return spans two
  contracts. Both corruption tests pass, and Claude's three positive controls show its test can
  fail. A same-day curve (not usable live) gives the same sign of V in 93% of weeks (correlation
  0.97), so the publication lag did not matter.
- **Costs.** `desk-v1` at USD 3k per order, four orders per unit traded, rolls charged on every leg.
  The whole cost is about 0.010 bp a week (turnover 1.4-2.2 units a year). Gross is already
  negative in validation: cost is not what decides.
- **Kill rules.** Applied as written; the verdict follows.

Errors and gaps:

| # | Where | What | Effect on verdict |
|---|---|---|---|
| E1 | `README.md:12-16` and `:84-88`; `QUEUE_proposal_2026-12-04.md:107-113` | The power benchmark is the wrong object. Brooks and Moskowitz's 0.77 / 1.15 / 1.16 (Table IX Panel C) are long-short portfolios across thirteen countries' flies, 1995-2016, gross of costs. Their only single-country evidence is a pooled panel regression (Table IV Panel C). On US data before 2010 the registered rule's gross Sharpe is 0.39 (section 3.3), so the expected development t was about 0.84 against a gate of 1.5. The card's "40-60 independent position spells" is also wrong: H1 changed sign five times in 8.6 scored years (six spells, one of a single week; two spells in development). | None on the verdict. It means the windows reject the rule as a sleeve and say little about the premium (section 3.1). |
| E2 | `README.md:1` and `:111`; `QUEUE_proposal_2026-12-04.md:115` | The fly is called level- and slope-neutral. It is DV01-neutral only on fixed duration proxies: the two wings explain 63% of its weekly variance in development (all weeks from 2010) and 42% in validation, and its weekly return correlates only 0.89 and 0.70 with the change of the GSW fly it is signalled on (`diag_anatomy.json`, `diag_instrument.json`). | None. Both studies found the exposure (correlation −0.60 with 2-year yield changes). |
| E3 | `review_r1.md:28`; `research/trials.csv:73`; `research/signals/in_study.toml:193` | "The PCA-neutral version loses (t −1.88)" quotes Claude only. Codex's S4 is −0.095 (t −1.00), three times smaller, and the gap was never reconciled: Claude refreshes the weights only when the fly trades (its ZT multiplier ranges from −0.65 to −4.37), Codex every week. The conclusion is right but S4 is poor evidence for it. Direct attribution is cleaner (`diag_attribution.json`): of H1's +0.096 gross in development, +0.098 is the part spanned by the wings; the wing-hedged remainder is −0.002 (t −0.03) with in-sample betas and −0.076 (t −0.79) with causal 104-week betas. | None; it strengthens the review's reading. |
| E4 | `claude/study.py:1160-1170`; `claude/weeks.csv` columns `S1_value_net_bp` to `S6_futvalue_net_bp` | The registration makes the secondary family development-only (`README.md:90`), but the delivered weekly table carries each secondary's validation rows, and they are not in the trial ledger. They show: S1 (GSW value) −0.342 a week in validation (t −1.96); S6 +0.118 (t 0.68); S4 −0.167; carry 0.0. | None on the verdict. Validation is now exposed for every secondary; any follow-up must treat 2019-2022 as seen. Record it. |
| E5 | `claude/REPORT.md:192-194` | Duarte, Longstaff and Yu are described as warning of negative skew. Their Table 2 reports positive skewness for all eight yield-curve strategies and zero medians. Neither report notes that the paper's two-factor model parameters are fitted on the whole sample (its Appendix B), so its 0.52-0.76 is partly in-sample. | None. |
| E6 | `README.md:86` and the section 2 note | 335 expected scored weeks against 240 and 239. Already recorded as a dated note (results audit m14). | None. |
| E7 | `claude/study.py:221`; `codex/study.py:238-246` | The roll happens on the session before the realised-volume front switch, which is known only a session later. Timing of a roll, not of a signal. | None. |

A design weakness that is not an error: the carry z-score is not demeaned and its scale was set in
the zero-bound years, so it reached −5.0 in 2022 against a value z-score that never passed ±1.8 in
validation. The two components were negatively correlated there (−0.60), and the average of the two
was mostly a carry rule by variance.

What I read beyond the reported numbers, for the record: the validation rows of the secondary
variants in `claude/weeks.csv`, and wing-hedged attribution of H1 on both windows. I did not touch
the holdout and printed no cost parameter.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

### 3.1 The futures windows could not have confirmed the premium

From the extract (development and validation only; `diag_anatomy.py`):

| | development | validation |
|---|---|---|
| scored weeks; sign spells of the held weight | 240; 2 | 208; 5 |
| weekly standard deviation of H1 net, bp | 3.01 | 3.18 |
| mean needed for t = 1.5; as an annual Sharpe | 0.29 bp; 0.70 | 0.33 bp; 0.75 |
| H1's P&L if every bp of registered carry were earned and the curve never moved | 0.14 bp (Sharpe 0.34) | 0.17 bp (Sharpe 0.39) |
| observed mean net (NW t) | +0.086 (0.53) | −0.140 (−0.61) |

Both windows together: −0.019 bp a week, Sharpe −0.04 with a standard error of about 0.34. That
excludes the cross-country Sharpe of 1.16 and is two standard errors below 0.7, but it cannot tell
0.3 from zero. F is slow (weekly autocorrelation 0.977, half-life about 30 weeks, standard deviation
17 bp), so a rule built on its five-year mean makes about one independent bet a year. A US analogue
of the paper's panel regression on 2010-2022 (50 non-overlapping 13-week returns) gives a
coefficient on F of 0.05 (t 0.33) and on carry of 1.6 (t 1.0; 3 would mean carry fully earned).

### 3.2 It was not killed by cost, lag, instrument or missing neutrality

- **Cost and lag.** About 0.010 bp a week; a same-day curve gives the same signal sign in 93% of
  weeks.
- **Neutrality.** Hedging the wings does not uncover a curvature premium, it removes the gain. H1 on
  the wing-hedged fly: −0.002 (in-sample betas) and −0.076 (causal betas) in development; −0.234
  (t −1.53) and −0.395 (t −2.35, Sharpe −1.2) in validation. In validation the hedged long-belly
  fly itself earned +0.30 a week (t 1.34) while the signal was short the belly in 76% of weeks.
  The purer the curvature exposure, the worse the registered signal did.
- **Instrument.** The fixed-proxy futures fly is a leaky copy of the GSW fly (correlation 0.70 in
  validation), and a CTD-based fly would track better. Section 3.3 bounds what that could buy: on a
  perfect instrument, the curve itself, the rule's gross Sharpe before 2010 is about 0.4.
- **Two measures of value disagree.** S1 (GSW value) and S6 (futures-index value) correlate only
  0.12 in weekly P&L, and in validation one lost 0.34 a week while the other made 0.12. S6's
  cumulative index also accumulates the fly's level and slope P&L, so it is partly a five-year
  reversal of the wings (its P&L correlates −0.51 with the static fly and +0.30 with 2-year yield
  changes). Pooled over both windows S6 is +0.116 a week (t 1.16, Sharpe 0.34): the best of eight
  cells seen on both windows, with a development Holm p of 0.73-0.94. It is not a lead.

### 3.3 Pre-sample check on the Fed curve, 1972-2010 (my own, reading rule written first)

The question the futures windows cannot answer is whether timing one country's 2s5s10s fly on value
and carry pays at all. The extract's GSW history lets me ask it on 2,003 weeks (38.5 years) from
1972-01 to 2010-05, before every window of this project: synthetic zero-coupon legs at the
registered maturities, the registered signal, clip and band unchanged, same-day curve, gross of
costs (`l0_presample.py`). Written in the script before the first run: PASS stands unless the
composite has a Sharpe of at least 0.6, is positive in both halves, and beats the static fly with
t ≥ 2.

| 1972-01 to 2010-05, funding = the curve's one-month yield | bp a week | NW t | Sharpe |
|---|---|---|---|
| H1 composite (value + carry) | +0.172 | 2.46 | 0.39 |
| first half (to 1990) / second half (1991-2010) | +0.242 / +0.104 | 1.86 / 1.85 | 0.42 / 0.43 |
| H1 with the signal one week old | +0.081 | 1.37 | 0.18 (halves 0.12 / 0.38) |
| H1 minus the static long-belly fly | +0.284 | 1.94 | |
| value only (halves) | +0.084 | 0.94 | 0.14 (0.02 / 0.42) |
| carry only (halves) | +0.090 | 1.33 | 0.19 (0.24 / 0.11) |
| static long-belly fly | −0.111 | −1.01 | −0.15 |
| 13-week return on V and C (154 quarters): V 0.13 (t 1.33), C 0.5 (t 0.62; 3 if fully earned), R² 2.7% | | | |

With the three-month yield as funding the composite's Sharpe is 0.36 and its t over the static fly
1.61. With EFFR (the registered funding; 412 weeks from 2002-07) it is 0.52 (t 1.44), but below the
static fly (−0.08 a week, t −0.59). In Duarte, Longstaff and Yu's years (1988-12 to 2004-12) value
only has a Sharpe of 0.50 (t 1.91), in line with their 0.52-0.76 before their in-sample fit and
costs are allowed for. The composite changed sign 50 times in 38.5 years.

The reading rule is not met (Sharpe 0.39, not 0.6; t over static 1.94, not 2). The honest reading
is that a small effect is probably there: positive in both halves, about 0.4 before costs when the
signal and the price are the same fitted curve, about 0.2 once the signal is a week old (the part
that goes is what a fitted curve's own pricing error would produce). US carry is not earned in the
time series (coefficient 0.5 where 3 means fully earned), and the US R² of 2.7% a quarter is a
quarter of the pooled seven-country figure. This check is exploratory (three signals, three funding
choices, one lag, fitted-curve returns, no costs) and I use it only to size the idea, never as
support for a new rule.

### 3.4 What the literature says (each citation checked)

- Brooks and Moskowitz, "Yield Curve Premia" (July 2017 draft, full text read,
  https://conference.nber.org/conf_papers/f96333/f96333.pdf). The fly is the registered one (long
  the 5-year against an equal-duration average of 2- and 10-year). Table IX Panel C: value 0.77,
  carry 1.15, multi-style 1.16, momentum 0.04, for portfolios long some countries' flies and short
  others (JPM GBI, thirteen countries, March 1995 to April 2016), gross of costs; the authors note
  that flies need the most leverage per unit of volatility and so the most trading cost. The
  time-series evidence is Table IV Panel C: seven countries pooled with country fixed effects,
  quarterly 1972-2015, carry alone 0.312 (t 3.80, R² 5.7%), value alone 1.882 (t 3.64, R² 4.3%),
  together R² 9.9% (as I read the column order). Fixed effects use full-sample means, and no
  US-only figure is given. Momentum is absent, which both studies reproduce.
- Duarte, Longstaff and Yu, "Risk and Return in Fixed-Income Arbitrage: Nickels in Front of a
  Steamroller?" (RFS 20(3), 2007; author manuscript read, https://escholarship.org/uc/item/6zx6m7fp).
  Swap curve, December 1988 to December 2004; a two-factor model fitted to the 1- and 10-year
  points; trade the 2-, 3-, 5- or 7-year point when it is 5 or 10 bp off the model, hedged to both
  factors, held to convergence or 12 months. Sharpe 0.52-0.76 after a 1 bp swap spread, skewness
  positive, median monthly return zero (often no trade is on). The six model parameters are chosen
  to minimise the same pricing errors over the whole sample, so the deviations revert by
  construction to some degree.
- Chua, Koh and Ramaswamy, "Profiting from Mean-Reverting Yield Curve Trading Strategies" (Journal
  of Fixed Income 15(4), 2006; abstract of the 2004 working-paper version only,
  https://ideas.repec.org/p/ecm/ausm04/142.html): mean-reversion trades on level, slope and
  curvature of the US curve with one-month holds; some are profitable, and the opportunity has
  shrunk since the late 1980s. The studies missed it; it agrees with value working in 1988-2004 and
  not after 2014.
- Fabozzi, Martellini and Priaulet, "Exploiting Predictability in the Time-Varying Shape of the
  Term Structure of Interest Rates" (Journal of Fixed Income, June 2005; publisher's listing only,
  https://risk.edhec.edu/publications/exploiting-predictability-time-varying-shape): macro and
  market variables predict slope changes and, to a lesser degree, curvature changes; butterflies
  are the trading vehicle. A different signal (macro predictors), weaker for curvature by its own
  account; not read in full, so not relied on.

### 3.5 Versions I considered and why none is worth a study

| Version | Why not |
|---|---|
| The paper's real design: long-short across countries' flies | The only form with a strong published Sharpe. It needs Bund, gilt, JGB and other curve futures with costs: outside the desk's instruments and data. |
| Wing-hedged or CTD-weighted US fly, same signal | Hedged attribution is zero in development and −0.395 a week (t −2.35) in validation; the ceiling on a perfect instrument before 2010 is 0.4. |
| Value only, futures-index value (S6) | Best of eight cells seen on both windows; pooled t 1.16; uncorrelated with the other value measure; partly a reversal of the wings. Choosing it now is data mining. |
| Model residual with entry thresholds (Duarte, Longstaff and Yu) | With three futures the residual of the 5-year against a fit of 2 and 10 is the hedged fly again. The published result is in-sample and ends in 2004; my value-only check gives 0.50 in those years and 0.02 in 1972-1990; S1 is −0.23 pooled in 2014-2022. |
| A within-US cross-section of flies (2-3-5, 5-7-10, 5-10-30, 10-20-30) | Flies on one curve share one curvature factor; what is left is a few bp against three or four legs of cost. CRV-1 tested these structures intraday and my colleague's review of it checked a 5-day version: weak. |
| Faster (days) or event-conditioned curvature (5-year auctions, month end) | Other families: CRV-1 (rejected), AUC-2, OPS-1, INV-1, EOM-1. H1's losses lean toward 5-year auction weeks only weakly (t −1.17). |
| Carry gated by the policy cycle, volatility-adjusted value, reversed signal | Each comes from where H1 lost. The convexity value of a 2s5s10s barbell is about a quarter of a bp a year at 100 bp volatility: too small to matter. |

## 4. Recommendation in detail (PASS reason)

1. **The registered rule is rejected on its own gates by two exact implementations.** Development
   t 0.53 and 0.81 against 1.5; validation −0.14 bp a week before and after costs, agreeing to
   0.001 bp. I reproduced both and hand-checked three weeks.
2. **There is no hidden premium behind the level exposure.** The development gain is the wings
   (+0.098 of +0.096). Hedged, the signal earns nothing in development and loses in validation.
3. **The published effect is not the tested effect.** The strong numbers are cross-country. For one
   country the best evidence, 38.5 pre-sample years on the curve itself, is a gross Sharpe of
   0.2-0.4, with carry (the paper's stronger style) not earned in the US time series.
4. **No sample we hold can confirm an effect of that size.** The unspent window has 203 weeks:
   standard error 0.22 bp a week, so `validated` (t ≥ 1.0) needs a Sharpe of 0.51. At a true Sharpe
   of 0.3-0.4 the expected t is 0.6-0.8 and the chance of `validated` is about 35-40%, against 16%
   if the truth is zero. A pass would say almost nothing. All 16.5 years of futures give an
   expected t of about 1.2-1.6.
5. **It would not matter if confirmed.** One unit (USD 12k gross DV01) has an annual standard
   deviation of about USD 67k. Sharpe 0.3-0.4 is USD 80-105 a day; even the swap-era 0.7 is USD 185.
   Five units would add about 0.04 to a book Sharpe of 1.0, and H1 as built is not uncorrelated
   with duration sleeves.
6. **Neighbours agree.** CARRY-1 (slope carry), CRV-1 (intraday fly reversion), HLW-1 and MMOM-1
   are rejected on the same instruments and windows.

Housekeeping (not a study):

- Close FLY-1 now: `decision.json` to stage closed, verdict rejected, use none; FINAL and page.
  Drop the Grok and Antigravity studies from `pending_studies.toml` with a dated note. A third and
  fourth implementation of a rule that two reproduce to 0.001 bp cannot change kill 2, and
  `PROCESS.md` 2a asks for them only as a formality here.
- Leave the `[fly1]` holdout (2023-01-01 to 2026-11-20) unrun. Windows read for this family:
  development and validation by H1 and, through `weeks.csv`, validation by every secondary (E4).
- Put E1-E5 in the FINAL: the cross-country benchmark and the spell count, the non-neutral fly,
  the S4 disagreement with the attribution that replaces it, the exposed validation rows, the
  skewness and in-sample notes on Duarte, Longstaff and Yu.
- For the textbook page, four lessons: check whether a published Sharpe is cross-sectional or
  time-series before setting power; count position spells, not weeks; regress a spread on its legs
  before calling it neutral; run the pre-sample check before an L2 registration, not after.

## 5. Confidence and what would change my mind

Confidence that H1's rejection is correct: very high (two exact re-runs, a hand check, two
independent implementations). Confidence that no US-only version is worth a study: high, about
85-90%. The remaining doubt is that a small effect probably exists (pre-sample Sharpe 0.2-0.4); my
claim is that it cannot be confirmed or sized into anything useful with our data, not that it is
zero.

What would change my mind:

- The desk gaining non-US curve futures (Eurex, ICE, JGB) with measured costs. Then the paper's
  cross-country design is testable; it would be a new family with its own data and windows.
- Twenty or more further years of real, CTD-weighted and wing-hedged US fly returns (futures or
  financed cash from about 1990) on which a value rule fixed today earns a net Sharpe of 0.6 or
  more. My fitted-curve check says 0.14-0.42 for those years.
- A peer-reviewed, post-2015, after-cost result for single-country curvature timing in futures.
- Not a reason: S6's positive mean in both windows, the composite's pre-sample t of 2.46 taken on
  its own, or any further cell from the existing trial ledger.

Scripts and outputs: `research/audit/fable_review_2026-12-05/FLY-1_work/` (`rerun_claude/`,
`rerun_codex/`, `compare_rerun.py`, `spot_check.py`, `diag_anatomy.py`, `diag_attribution.py`,
`diag_instrument.py`, `l0_presample.py`, each with its JSON output).
