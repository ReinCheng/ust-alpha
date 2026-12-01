# FOMC-1 · Treasury futures around scheduled FOMC meetings

**H1 qualifies for Claude’s holdout run. H2 is rejected at validation.** The H1 development
Newey–West t-statistic is 1.031 against the registered threshold of 1.0. Validation is positive,
with most of the net gains on meetings overlapping month-end.

## Primary results

Each headline is per eligible event. Price basis points (pbps) use the entry futures price as
the denominator. Yield-equivalent bp divide price bps by the fixed ZN duration of 6.3, with
positive values denoting gains on a long position. Hit rates count strictly positive net P&L.

### H1 · Long ZN at 15:00 ET from T−2 through T+1

| Window | Events | Mean gross pbps | Gross NW t | Mean cost pbps | Mean net pbps | Mean / median net bp | Net NW t | Hit rate | 95% HAC CI, net pbps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 69 | +11.33 | 1.180 | 1.44 | **+9.89** | +1.57 / +1.62 | **1.031** | 60.9% | [−9.26, +29.04] |
| Validation | 31 | +12.54 | 1.132 | 1.42 | **+11.12** | +1.77 / +2.62 | **1.004** | 51.6% | [−11.50, +33.74] |

### H2 · Follow or fade the statement move from P through P+60 minutes

| Window | Eligible / traded | Follow / fade | Mean gross pbps | Mean cost pbps | Mean net pbps/event | Mean net pbps/trade | Net NW t | Hit rate/event | 95% HAC CI, net pbps/event |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 32 / 26 | 22 / 4 | +4.77 | 1.17 | **+3.60** | +4.43 | 1.513 | 50.0% | [−1.25, +8.45] |
| Validation | 31 / 31 | 23 / 8 | −1.00 | 1.42 | **−2.42** | −2.42 | −0.744 | 48.4% | [−9.06, +4.22] |

The first six press conferences are flat during warm-up and contribute zero return and zero
cost. Development hit rate among the 26 trades is 61.5%.

## Registered kill criteria

| Gate | Verdict | Evidence |
|---|---|---|
| H1.1 Development | Pass | +9.89 net pbps and NW t = 1.031, just above 1.0. |
| H1.2 Validation | Pass | +11.12 net pbps. |
| H1.3 Other-day placebo | Pass | Development control +1.74 gross pbps, below half the FOMC gross mean (+5.66), with NW t = 0.884. |
| H1.4 Development outside month-end | Pass | +17.13 net pbps across 44 meetings, NW t = 1.205. |
| H1.5 Holdout | Pending | The four earlier gates passed. The extract stops in 2022 and the holdout is reserved for Claude. |
| H2.1 Development | Pass | +3.60 net pbps per eligible presser. |
| H2.2 Validation | Triggered | −2.42 net pbps per eligible presser. |
| H2.3 Holdout | Gate closed | H2.2 triggered. |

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
BLS releases. H2’s tick stress gives +3.09 development and −3.03 validation net pbps per event.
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

![Cumulative net P&L for both hypotheses, separately by window](cumulative_net_pnl.png)

The P&L curves sum event returns on equal initial notional per event and reset in each window.

## Conditioners and multiple testing

H1 has 35 trading cells and four two-sided conditioner contrasts. H2 has 47 trading cells.
Each primary is already a grid member. The total is 86 distinct registered family tests, with
zero discretionary strategy trials. The four robustness settings and two placebo definitions
are logged separately. I used one-sided positive-net p-values for strategy cells and two-sided
HAC p-values for subgroup mean differences, with Holm correction across 39 and 47 tests,
respectively. No adjusted p-value is below 0.05.

| H1 conditioner | True n / mean net pbps | False n / mean net pbps | Gap pbps | HAC t | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| H-F1 SEP | 35 / +10.77 | 34 / +8.99 | +1.77 | 0.121 | 0.904 | 1.000 |
| H-F2 Press conference, 2011–2018 | 32 / +4.58 | 32 / +8.11 | −3.52 | −0.226 | 0.822 | 1.000 |
| H-F3 Positive prior 20-session ZT return | 38 / +28.20 | 27 / −17.72 | +45.92 | 2.786 | 0.007 | 0.275 |
| H-F4 EOM-1 overlap | 25 / −2.84 | 44 / +17.13 | −19.97 | −1.336 | 0.186 | 1.000 |

The best H1 strategy by per-event Sharpe is TN over return days T through T+1, with 24 events,
+16.49 net pbps, t = 2.261 and Holm p = 0.637. Its Bailey–López de Prado deflated Sharpe
probability is 0.766. This uses 39 trials and the sample variance of the 35 grid Sharpes (0.01128
in per-event units), with expected best null Sharpe 0.231 versus observed Sharpe 0.416. The
least-adjusted H1 contrast is H-F3. For H2, the eight- and twelve-meeting ZN P+60 rules produced
the same development positions and led the grid by t (1.513), with Holm p = 1.000. Both lookbacks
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

- **Calendar and clocks.** The scheduled USMPD counts match the pre-registration’s 69 and 31 H1
  meetings and 32 and 31 H2 pressers. The comment next to the validation range in `holdouts.toml`
  says 32 meetings and 33 pressers. I used its date bounds and the USMPD event rows. The two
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
- **H-F3 and H2 history.** H-F3 compounds 20 daily same-contract ZT links through 15:00 on
  the session before entry. The June 2010 meeting has insufficient extract history. The trend
  for December 2015, June 2017 and September 2018 has a link where the selected ZT contract
  drops out of the front/second extract. H2 uses the last eight scheduled pressers as slots and
  requires six complete pairs. The secondary P+30 and P+90 variants change the exit, with the
  trailing correlation still defined on P+60 moves in the traded root. The four-meeting variant
  requires four completed pairs and the twelve-meeting variant requires six. These choices pin
  down the secondary and conditioner details left open in the registration.
- **Inference and causality.** I used the registered floor bandwidth with chronological
  Bartlett Newey–West scores in each window. An independent calculation reproduced each primary
  contract, dated cost, event return, H2 position and Newey–West t, and verified Holm via
  Statsmodels. Synthetic checks cover a bar starting exactly at the clock, the first-notice
  boundary, dated tick matching and the H2 sign. The script corrupts every ZN bar from the
  entry minute onward and also truncates at that boundary for one H1 event and H2 follow, fade
  and flat examples, totaling 4.52 million bar perturbations. Both checks preserved the
  pre-entry close and instruction. The
  H-F3 trend and trailing H2 classifier pass the repository’s `assert_causal` check.

`study.py` regenerates `results.json`, the scoped `trials.csv` ledger and both figures from the
configured extract. The JSON includes event-level derived returns, exclusions with dates and
reasons, all test cells, and data and causality diagnostics. Run from the worktree root with
`.venv/bin/python research/signals/FOMC-1/codex/study.py`.

## What I would change in a new study

For H1, run Claude’s registered holdout and report the split by month-end beside it. In a new
pre-registration, specify a quality-checked session calendar and a quote-based execution
check. The thin development margin and the larger role of month-end in validation make both
checks consequential. H-F3 merits a separately registered test with an extract that preserves
same-contract marks across roll dates. For H2, start a new test with policy-path surprise
measures observed before the presser and with delayed bid/ask fills. The 2022 sequence illustrates
how slowly the eight-meeting rule can respond even when the correlation changes sign in hindsight.

## Website summary

Buying ten-year Treasury futures before scheduled Fed decisions and selling the day after
earned about 10 price basis points per meeting after estimated costs in each of two historical
samples. The result qualified for a final test on later meetings, though the average gain was
uncertain and the validation gains were concentrated near month-end. A second strategy that used
recent meetings to decide whether to follow or fade the market’s initial reaction made money in
the development sample and lost money in validation, so it was rejected.
