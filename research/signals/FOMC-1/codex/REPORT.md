# FOMC-1 · Treasury futures around scheduled FOMC meetings

## Round 2

**H1 passes the four observed gates and advances to Claude’s holdout run. H2 is rejected at
validation.** The holdout begins in 2023, beyond the extract.

- **Calendar and C1.** Used the amended counts of 69 development and 31 validation H1 meetings,
  and 32 and 31 H2 press conferences. Verified that each non-trading-day statement anchors to
  the next qualified session. The blackout covers that date and two sessions on either side,
  and a placebo hold is excluded if any date from entry through exit touches it.
- **C2.** Replaced the lagged, compounded H-F3 trend with the sum of 20 one-session ZT returns
  ending at 15:00 ET on T−2. Each link uses its entry-selected contract at both clocks. The
  contrast requires all 20 links and logs incomplete histories by meeting and affected date.
- **C3.** Put traded press conferences in the H2 headline, gate evidence, secondary tests and
  stress summaries. Eligible-meeting results include the six warm-up flats. The registered
  regime uses P+60 moves for every exit, including P+30 and P+90.
- **C4.** Applied one-sided strategy p-values and two-sided contrast p-values in the registered
  39- and 47-test Holm families. Recorded 39 deflated Sharpe trials for H1 with dispersion from
  the 35 strategy Sharpes.
- **C5.** Added concentration statistics for each H1 primary and refinement window. The
  winsorized means clip at the window’s linear 5th and 95th percentiles. Each single-event
  omission recomputes the Newey–West bandwidth.
- **C6.** Verified overlap on earned days T−1 through T+1 and E−2 through E. The development
  split is 25 overlaps and 44 non-overlaps.
- **Refinement and checks.** Declared four development candidates and logged all four. Added
  the selected rule to the cumulative P&L figure. Extended the synthetic checks to the
  blackout, month-end endpoints and inclusive trend sum, and probed the selected trade's
  trend and entry against raw future-bar corruption and truncation.

### Amended primaries and kill verdicts

H1 buys ZN at 15:00 ET on T−2 and exits at 15:00 ET on T+1. Means are per eligible meeting.
Price basis points (pbps) use the entry futures price as the denominator. Yield-equivalent
bp divide price bps by the fixed ZN duration of 6.3, with positive values denoting gains on
a long position. Hit rates count strictly positive net P&L.

| H1 window | Events | Gross pbps | Gross NW t | Cost pbps | Net pbps | Net yield bp | Net NW t | Hit rate | 95% HAC CI, net pbps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 69 | +11.33 | 1.180 | 1.44 | **+9.89** | +1.57 | **1.031** | 60.9% | [−9.26, +29.04] |
| Validation | 31 | +12.54 | 1.132 | 1.42 | **+11.12** | +1.77 | **1.004** | 51.6% | [−11.50, +33.74] |

| H1 concentration | Median net pbps | Winsorized net pbps (NW t) | Largest gain | Mean net pbps without it (NW t) | Leave-one-out NW t range |
|---|---:|---:|---|---:|---:|
| Development | +10.18 | +10.21 (1.259) | 2011-08-09, +237.20 pbps | +6.55 (0.800) | [0.800, 1.368] |
| Validation | +16.53 | +12.64 (1.204) | 2020-06-10, +124.99 pbps | +7.33 (0.706) | [0.637, 1.419] |

Validation’s largest move by absolute P&L was the 2022-09-21 loss of 143.66 pbps.
Omitting it raises the validation mean to +16.28 pbps and the NW t to 1.419.

H2 follows or fades the ZN statement move at the start of the press conference and exits
60 minutes later. Development had 22 follow and four fade trades with six warm-up flats.
Validation had 23 follow and eight fade trades.

| H2 window | Basis | n | Gross pbps | Cost pbps | Net pbps | Net NW t | Hit rate | 95% HAC CI, net pbps |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Development | Traded | 26 | +5.87 | 1.44 | **+4.43** | 1.160 | 61.5% | [−3.44, +12.30] |
| Development | Eligible | 32 | +4.77 | 1.17 | +3.60 | 1.513 | 50.0% | [−1.25, +8.45] |
| Validation | Traded and eligible | 31 | −1.00 | 1.42 | **−2.42** | −0.744 | 48.4% | [−9.06, +4.22] |

| Gate | Verdict | Evidence |
|---|---|---|
| H1.1 Development | Pass | +9.89 net pbps and NW t = 1.031 against the 1.0 threshold. |
| H1.2 Validation | Pass | +11.12 net pbps. |
| H1.3 Other-day placebo | Pass | Development control +1.74 gross pbps versus half the FOMC gross mean of +5.66, with NW t = 0.884. |
| H1.4 Development outside month-end | Pass | +17.13 net pbps across 44 meetings, NW t = 1.205. |
| H1.5 Holdout | Pending | The four earlier gates passed. Claude runs the reserved 2023–2026 holdout. |
| H2.1 Development | Pass | +4.43 net pbps per traded press conference. |
| H2.2 Validation | Triggered | −2.42 net pbps per traded press conference. |
| H2.3 Holdout | Gate closed | H2.2 triggered. |

### Part B · H1 refinement

#### Declaration

Declared on 2026-11-30 before evaluating the four combinations below. The round-one review
and validation results were already visible. Only 2010–2018 development returns enter the ranking.

All four candidates buy at 15:00 ET on T−2 of a scheduled meeting if the C2 sum of 20 one-session
ZT returns ending at that clock is strictly positive. They use the registered contract, clock,
and cost rules. A nonpositive or unavailable trend gives a flat, counted as zero per eligible
meeting. Unpriceable trades are excluded and logged. The grid tests two expressions of rates
duration and whether getting flat at the statement-day close improves the trade.

| Candidate | Long contract root | Exit at 15:00 ET |
|---|---|---|
| R2/ZF/T-1..T | ZF | T |
| R2/ZF/T-1..T+1 | ZF | T+1 |
| R2/ZN/T-1..T | ZN | T |
| R2/ZN/T-1..T+1 | ZN | T+1 |

Rank by the highest minimum development Newey–West t across all single-meeting omissions,
using per-eligible-meeting P&L at 1.5 ticks plus the fixed USD 2.50 fee. This penalizes
dependence on a single meeting or a thin cost margin. Break exact ties by more development
trades, then the earlier exit, then the candidate ID in ascending order. Evaluate only the
selected rule in validation. For that rule report base and stressed costs, per-trade economics
alongside the per-eligible headline, and C5 at base costs. All four development scores are
reported, including losing candidates.

#### Development search and selected rule

| Candidate | Development events / trades | Mean net pbps | Base NW t | Worst omission NW t at 1.5 ticks | Rank |
|---|---:|---:|---:|---:|---:|
| R2/ZF/T-1..T | 69 / 35 | +3.57 | 1.283 | 0.760 | 4 |
| R2/ZF/T-1..T+1 | 69 / 35 | +5.81 | 1.236 | 0.984 | 2 |
| R2/ZN/T-1..T | 69 / 35 | +7.09 | 1.372 | 0.914 | 3 |
| **R2/ZN/T-1..T+1** | **69 / 35** | **+12.40** | **1.387** | **1.148** | **1** |

**Selected rule.** At 15:00 ET on T−2, buy one ZN contract if the sum of the 20 gross ZT
one-session returns through that clock exceeds zero. Exit at 15:00 ET on T+1. Choose each
hold’s or link’s entry front, switching to the entry second if first notice is on or before
that hold’s exit. Both marks use the selected contract’s last bar starting strictly before
the clock. Charge the dated tick plus USD 2.50 per round trip, normalized at entry. The
scheduled dates and historical links determine the entry instruction. Missing trend history
and nonpositive trends give flats.

| Refinement window | Basis | n | Mean net pbps | Mean net yield bp | NW t | Hit rate | Mean cost pbps |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | Eligible meetings | 69 | **+12.40** | +1.97 | **1.387** | 33.3% | 0.72 |
| Development | Trades | 35 | +24.44 | +3.88 | 1.370 | 65.7% | 1.43 |
| Seen validation | Eligible meetings | 31 | **+5.45** | +0.87 | **1.099** | 16.1% | 0.44 |
| Seen validation | Trades | 10 | +16.90 | +2.68 | 1.199 | 50.0% | 1.37 |

| Refinement concentration | Median net pbps | Winsorized net pbps (NW t) | Largest gain | Mean net pbps without it (NW t) | Leave-one-out NW t range |
|---|---:|---:|---|---:|---:|
| Development, eligible | 0.00 | +12.14 (1.712) | 2011-08-09, +237.20 pbps | +9.09 (1.187) | [1.187, 1.846] |
| Development, traded | +33.58 | +23.65 (1.639) | 2011-08-09, +237.20 pbps | +18.18 (1.167) | [1.167, 1.877] |
| Seen validation, eligible | 0.00 | +5.05 (1.689) | 2022-07-27, +109.48 pbps | +1.98 (0.489) | [0.489, 1.926] |
| Seen validation, traded | +17.72 | +16.76 (1.291) | 2022-07-27, +109.48 pbps | +6.61 (0.412) | [0.412, 1.843] |

The eligible-meeting mean remains positive at 1.5 ticks plus the fee, at +12.09 pbps
(t = 1.355) in development and +5.26 pbps (t = 1.059) in seen validation. The 95% HAC
intervals at base cost are [−5.44, +30.23] and [−4.68, +15.59] pbps. Trend history was
incomplete at four development and three validation meetings. All eligible meetings
with a positive trend could be priced.

The desk expression uses one listed contract and the front end’s recent direction as
a filter on adding outright duration before a scheduled decision. In development it
took exposure on 35 of 69 meetings and retained a stressed t above 1.0 after every
single-meeting omission. It earned less per scheduled meeting than the primary in seen
validation, where July 2022 accounted for about 65% of cumulative net P&L. This is an
exploratory candidate for comparison in the untouched holdout. The registered H1 primary
governs the holdout decision.

## Placebo, month-end and timing

The placebo opens the same three-session long at 15:00 ET on every eligible start date. All
four dates from entry through exit must lie outside the two-trading-day buffer around each
statement, including unscheduled ones. Both ends must be in the same evaluation window. I used
USMPD release dates for the buffer. For a statement on a non-session day, the next qualified
session anchors the buffer, including March 16 for the Sunday, March 15, 2020 announcement.

| H1 comparison | Development n | Gross pbps | NW t | Validation n | Gross pbps | NW t |
|---|---:|---:|---:|---:|---:|---:|
| Scheduled FOMC | 69 | +11.33 | 1.180 | 31 | +12.54 | 1.132 |
| Other-day placebo | 1,603 | +1.74 | 0.884 | 711 | −3.46 | −1.095 |
| Other-day placebo outside month-end | 1,247 | −0.31 | −0.140 | 561 | −7.58 | −2.230 |

The EOM-1 overlap flag uses the three earned return days, E−2 through E, where E is the last
qualified trading day of the month. For H1, the corresponding dates are T−1 through T+1.
Sharing one of those dates flags an overlap. This yields the pre-registration’s 25 of 69
development meetings. Approximately 97% of cumulative validation P&L comes from the 12 overlaps.

| H1 net return | Development n | Net pbps | NW t | Validation n | Net pbps | NW t |
|---|---:|---:|---:|---:|---:|---:|
| Overlap | 25 | −2.84 | −0.359 | 12 | +27.99 | 1.786 |
| No overlap | 44 | +17.13 | 1.205 | 19 | +0.47 | 0.036 |

The decomposition prices each segment in the primary trade’s contract and divides by that
segment’s opening mark. The largest development contribution comes on T−1. Validation gains
concentrate on statement day. The statement-to-close segment is positive in both windows, and
T+1 contributes very little. Normalizing all pieces by the original H1 entry price gives an
additive attribution in `results.json`.

| Gross ZN segment | Development mean pbps, n = 69 | Validation mean pbps, n = 31 |
|---|---:|---:|
| T−2 close-to-close | −1.24 | −9.59 |
| T−1 close-to-close | +6.82 | +3.62 |
| T close-to-close | +3.58 | +8.43 |
| T+1 close-to-close | +0.89 | +0.50 |
| T+2 close-to-close | +4.35 | +1.19 |
| T−1 15:00 to S−10 | −1.83 | +3.89 |
| S−10 to T 15:00 | +5.41 | +4.54 |

![Average cumulative ZN return from T−5 to T+5](zn_cumulative_event_path.png)

The event path follows the primary trade’s contract and rebases each complete path at T−5.
All 100 primary events have complete paths. Validation’s H1 window starts near the trough
of the average event path.

## Robustness by cost, releases and year

| H1 sensitivity | Development n | Net pbps | NW t | Validation n | Net pbps | NW t |
|---|---:|---:|---:|---:|---:|---:|
| 1.5-tick stress | 69 | +9.27 | 0.966 | 31 | +10.51 | 0.949 |
| Drop payroll or CPI inside the holding clocks | 49 | +19.82 | 1.549 | 27 | +5.14 | 0.409 |
| Entry and exit at 16:00 ET | 69 | +10.11 | 1.027 | 31 | +11.83 | 1.155 |
| 2010–2015 | 45 | +10.14 | 0.711 | — | — | — |
| 2016–2018 | 24 | +9.43 | 1.300 | — | — | — |

The tick stress leaves the development mean positive and puts its t-statistic below 1.0. The
BLS test uses the actual 08:30 ET release clocks from the supplied Employment Situation and CPI
calendars. A morning release on the entry day precedes the H1 hold, while a release on the exit
morning falls inside it. The 16:00 remark applies to H1. H2’s P-to-P+60 window falls after the
BLS releases. H2’s tick stress gives +3.81 development and −3.03 validation net pbps per trade.
The corresponding per-eligible returns are +3.09 and −3.03.
[Employment Situation archive](https://www.bls.gov/bls/news-release/empsit.htm) · [CPI archive](https://www.bls.gov/bls/news-release/cpi.htm)

| Year | H1 n | H1 net pbps/event | H2 n | H2 net pbps/event | H2 statement/presser r |
|---|---:|---:|---:|---:|---:|
| 2010 | 5 | +55.28 | — | — | — |
| 2011 | 8 | +91.31 | 3 | 0.00 | +0.65 |
| 2012 | 8 | −28.68 | 5 | +3.00 | −0.53 |
| 2013 | 8 | −24.76 | 4 | −4.61 | +0.93 |
| 2014 | 8 | −20.61 | 4 | −2.74 | −0.11 |
| 2015 | 8 | +5.22 | 4 | +14.16 | +0.71 |
| 2016 | 8 | +23.37 | 4 | +6.45 | +0.65 |
| 2017 | 8 | +4.39 | 4 | +10.75 | +0.77 |
| 2018 | 8 | +0.53 | 4 | +1.04 | +0.42 |
| 2019 | 8 | +42.06 | 8 | +1.29 | +0.13 |
| 2020 | 7 | +31.66 | 7 | +0.19 | −0.07 |
| 2021 | 8 | −16.96 | 8 | −3.45 | +0.61 |
| 2022 | 8 | −9.70 | 8 | −7.39 | −0.47 |

The eight 2011 meetings contributed +730 cumulative net price bps to H1, exceeding the
+683 for the full development window. Validation gains came in 2019 and 2020. Both years
that followed had negative means.

![Cumulative net P&L for both primaries and the selected refinement](cumulative_net_pnl.png)

The P&L curves sum event returns on equal initial notional per event and reset in each window.
The dashed H1 line shows the conditional ZN trade. Flat meetings contribute zero.

## Conditioners and multiple testing

H1 has 35 trading cells and four two-sided conditioner contrasts. H2 has 47 trading cells.
Both primaries are grid members. The 86 distinct registered tests and four exploratory
refinement candidates give 90 evaluated variants. Four robustness settings and two placebo
definitions appear in the ledger as diagnostics. The strategy cells use one-sided p-values
for positive net returns. The contrasts use two-sided HAC p-values for subgroup differences.
The minimum adjusted p-value exceeds 0.05 in each Holm family.

| H1 conditioner | True n / mean net pbps | False n / mean net pbps | Gap pbps | HAC t | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| H-F1 SEP | 35 / +10.77 | 34 / +8.99 | +1.77 | 0.121 | 0.904 | 1.000 |
| H-F2 Press conference, 2011–2018 | 32 / +4.58 | 32 / +8.11 | −3.52 | −0.226 | 0.822 | 1.000 |
| H-F3 Positive 20-session ZT sum through entry | 35 / +24.44 | 30 / −8.73 | +33.17 | 1.560 | 0.124 | 1.000 |
| H-F4 EOM-1 overlap | 25 / −2.84 | 44 / +17.13 | −19.97 | −1.336 | 0.186 | 1.000 |

The best H1 strategy by per-event Sharpe is TN over return days T through T+1, with 24 events,
+16.49 net pbps, t = 2.261 and Holm p = 0.654. Its Bailey–López de Prado deflated Sharpe
probability is 0.766. This uses 39 trials and the sample variance of the 35 grid Sharpes (0.01128
in per-event units), with expected best null Sharpe 0.231 versus observed Sharpe 0.416. The
smallest raw H1 contrast p-value is H-F3 at 0.124. The H2 grid’s largest development t is 1.507
for ZF always-follow with a P+90 exit, with Holm p = 1.000. The eight- and twelve-meeting ZN
P+60 rules produce the same development positions and a per-trade t of 1.160. Both lookbacks
count as distinct registered settings. [The Deflated Sharpe Ratio](https://doi.org/10.3905/jpm.2014.40.5.094)

## Comparison with the papers

Hillenbrand finds that a large share of the secular Treasury yield decline occurred over the
three trading days around FOMC statements. The registered BIS comparison implies roughly
−1.8 bp of ten-year yield per event. Using the fixed 6.3 ZN duration, the gross futures returns
here correspond to approximately −1.80 and −1.99 bp in yield direction. Both net confidence
intervals include zero. The samples, futures versus cash, and use of transaction closes limit
what this result says about the longer-run cash-yield finding. [Hillenbrand, *The Fed and the Secular Decline in Interest Rates*](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3550593) · [BIS Working Paper 1252](https://www.bis.org/publ/work1252.htm)

FRBSF Working Paper 2025-30 reports surprise correlations of +0.23 before liftoff, +0.44 in
2015–2019, and −0.27 after liftoff. Here the two ZN price moves had Pearson r = +0.486 in
development and −0.223 in validation. Within validation, r was +0.207 across the 24 pressers
before the March 2022 liftoff and −0.621 across the seven from liftoff onward. The directional
shift is consistent with the paper. The ZN correlations describe a single futures contract, and
the paper’s correlations use monetary policy surprise estimates. The trailing rule still followed
at six of eight 2022 pressers and first faded that year in September. Its June and
November follow trades lost 86.0 and 70.5 net pbps. Always following earned +4.09 in development
and −7.04 in validation, while always fading earned −6.96 and +4.21. Those unconditional
diagnostics include all eligible pressers, including the primary rule’s warm-up dates.
[Acosta et al., FRBSF Working Paper 2025-30](https://www.frbsf.org/wp-content/uploads/wp2025-30.pdf)

## Implementation choices and data checks

- **Calendar and clocks.** The scheduled USMPD counts match the amended 69 and 31 H1 meetings
  and 32 and 31 H2 pressers. The local `holdouts.toml` validation comment says 32 meetings and
  33 pressers. The study reads its date bounds and counts the USMPD event rows. The March 2020
  scheduled meeting was replaced by unscheduled actions. The two
  calendars agree on scheduled events used here. The Fed file labels a row dated October 11,
  2019 as the October 4 unscheduled meeting, while USMPD has an October 4 release row. USMPD has
  five unscheduled release dates absent as exact dates from the Fed file. The Fed file also has
  an August 22, 2025 row outside the market-data sample. I retained USMPD dates for both the
  trades and the placebo blackout and used the recorded S and P clocks. [USMPD](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/) · [Federal Reserve 2019 archive](https://www.federalreserve.gov/monetarypolicy/fomchistorical2019.htm) · [Federal Reserve 2020 archive](https://www.federalreserve.gov/monetarypolicy/fomchistorical2020.htm)
- **Sessions and marks.** Of 3,237 ZN session rows, 3,165 met the `regular` flag and own-date
  last-bar start of 13:00 ET or later. One row failed the regular flag and 71 otherwise regular
  rows stopped before 13:00. Every primary required mark, including H2 S−10, used the bar that
  started exactly one minute before its clock. There were 22 degraded UTC dates in the vendor
  calendar, with zero primary holds touching a flagged date under the reported date check.
  October 3, 2014 is absent from the extract’s session table even though the vendor condition says
  `available`. The extract quality file identifies the missing payroll day and flags that MDP 2
  spread-leg prints may enter the one-minute bars through November 19, 2015.
- **Contracts and costs.** I used prior-session volume roles, switched to the entry second if
  the front reached first notice on or before exit, and priced both legs of each round trip in
  the selected contract. First notice uses the preceding month’s last weekday excluding federal
  holidays and Good Friday. Neither ZN primary needed the second. I matched the tick by ID,
  symbol, and lifecycle date. The vendor definitions contain multiple symbols for 98 IDs in the
  roll map. I charged one tick plus USD 2.50 at the entry price, scaling only the tick for the
  stress. The basket fixes equal dollar DV01 across ZF, ZN, ZB and UB at
  entry and reports return on total entry notional. TN cells begin after the January 12, 2016
  Ultra 10-year launch. Every scheduled event in each primary sample was priceable.
- **H-F3 coverage.** The 2010-06-23 meeting has fewer than 20 prior links in the extract.
  The 2015-12-16, 2017-06-14 and 2018-09-26 development meetings lack links ending
  2015-11-27, 2017-05-30 and 2018-08-30, respectively. In validation the affected meetings
  are 2021-12-15, 2022-09-21 and 2022-12-14, with missing link ends on 2021-11-26,
  2022-08-30 and 2022-11-29.
  All six links tried to exit before the entry front’s first notice, after that contract had
  dropped outside the extract’s front and second. C2 leaves incomplete histories out of the
  contrast. The refinement records them as flats.
- **H2 history.** H2 uses the last eight scheduled pressers as slots and
  requires six complete pairs. The secondary P+30 and P+90 variants change the exit, with the
  trailing correlation still defined on P+60 moves in the traded root. The four-meeting variant
  requires four completed pairs and the twelve-meeting variant requires six. These choices pin
  down the secondary details left open in the registration.
- **Inference and causality.** I used the registered floor bandwidth with chronological
  Bartlett Newey–West scores in each window. The round-one primary event records reproduce
  exactly, and an independent Statsmodels calculation verifies Newey–West t and Holm.
  Synthetic checks cover the clock and first-notice boundaries, dated ticks, H2 direction,
  weekend blackout, earned days and C2’s inclusive sum. The raw-bar probes corrupt all
  bars from the entry minute onward and also truncate at that boundary. They cover an H1
  entry, H2 follow, fade and flat examples, and the selected refinement’s ZT history and
  ZN entry. Across probes, 6.85 million bar perturbations preserve the marks and decisions.
  The H-F3 trend and H2 classifier pass the repository’s `assert_causal` check.

`study.py` regenerates `results.json`, the scoped `trials.csv` ledger and both figures from the
configured extract. The JSON includes event-level derived returns, exclusions with dates and
reasons, all test cells, and data and causality diagnostics. All four generated files were
byte-identical across runs with different Python hash seeds. Run from the worktree root with
`.venv/bin/python research/signals/FOMC-1/codex/study.py`.

## What I would change in a new study

For H1, run Claude’s registered holdout and report the split by month-end beside it. In a new
pre-registration, specify a quality-checked session calendar and a quote-based execution
check. The thin development margin and the larger role of month-end in validation make both
checks consequential. The ZT condition needs same-contract marks around rolls and more
scheduled meetings to assess its small traded validation sample. A new H2 hypothesis could use
policy-path surprise measures observed before the presser and price delayed bid/ask fills.
The 2022 sequence illustrates
how slowly the eight-meeting rule can respond even when the correlation changes sign in hindsight.

## Website summary

Buying ten-year Treasury futures before scheduled Fed decisions and selling the day after
earned about 10 price basis points per meeting after estimated costs in each of two historical
samples. The result qualified for a final test on later meetings, though the average gain was
uncertain and the validation gains were concentrated near month-end. A second strategy that used
recent meetings to decide whether to follow or fade the market’s initial reaction made money in
the development sample and lost money in validation, so it was rejected. Filtering the first
trade using a rise in short-term Treasury futures improved its development average and reduced
its average in previously seen validation. That filter remains exploratory.
