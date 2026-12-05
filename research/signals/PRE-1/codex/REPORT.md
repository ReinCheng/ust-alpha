# PRE-1 round 1 · ZN drift before 10:00 ET releases

**Verdict — reject H1.** Development earned **+0.0237 yield bp per scored event** after desk costs
at USD 3k DV01, with Newey–West t **0.47** against the registered threshold of 1.5. Net P&L was
**−0.0019 bp per event** in April 2014–December 2018 and **−0.0175 bp per event** in validation.
The two-tick stress lost money in both windows.

## H1 replay

| Window | Events / trades | Gross bp/event | Desk net bp/event | Stress net bp/event | Desk NW t | Desk annual Sharpe | Desk USD/event |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development, 2010-06-07 to 2018-12-31 | 263 / 223 | +0.0945 | +0.0237 | −0.1256 | +0.47 | +0.16 | +71 |
| Validation, 2019-01-01 to 2022-12-31 | 136 / 128 | +0.0622 | −0.0175 | −0.1839 | −0.15 | −0.07 | −53 |

The 95% Newey–West intervals for desk net are [−0.0754, +0.1228] and [−0.2486, +0.2136] bp per
event. At the observed development standard error, the 1.5 t threshold corresponds to +0.0758 bp
per event. Mean absolute positions were 0.521 and 0.587 units. Long/short shares of trades were
52.9%/47.1% and 55.5%/44.5%, respectively. Net hit rates were 51.6% and 54.7% among trades and
43.7% and 51.5% across scored events. Desk net per trade was +0.0280 bp in development and
−0.0186 bp in validation. Pearson correlations of pre-release drift with the subsequent **price**
return were +0.147 and +0.037, with the opposite signs for yield changes.

| Registered gate | Round-1 result |
|---|---|
| Development mean > 0, NW t ≥ 1.5 and April 2014–December 2018 mean > 0 | **Fail.** The full mean is positive. Both the t threshold and the post-paper mean condition fail. |
| Validation mean > 0 | **Fail.** Desk net is −0.0175 bp per event. |
| Beat the development non-release benchmark if the first two gates pass | **Inactive.** The observed spread is +0.0935 bp per event. |
| One L2 holdout run after four studies | **Sealed.** The registered owner-run gate requires positive mean net and NW t ≥ 1.0 for `validated`. |

## Benchmarks and paper-sample diagnostic

Zero is the flat-position benchmark. The H1 desk means and t statistics above give the comparison with
zero. The second benchmark uses the identical ZN rule and cost multipliers on CME session dates
without a calendar row, including the exclusion of the recorded January ISM placeholders. Its
normalizer uses its own prior 24 observed control drifts.

| Window | Control events / trades | Control net bp/event | Control NW t | H1 minus control bp/event | Welch t |
|---|---:|---:|---:|---:|---:|
| Development | 1,865 / 1,702 | −0.0698 | −7.09 | +0.0935 | +1.76 |
| Validation | 885 / 813 | −0.0810 | −3.92 | +0.0634 | +0.52 |

The Welch comparisons are descriptive and use two-sample standard errors without adjustment for
serial dependence. Other releases can occur on control dates. The positive spreads therefore
measure the difference against this rule calendar and cost convention.

| Development slice | Events / trades | Gross bp/event | Desk net bp/event | Stress net bp/event | Desk NW t |
|---|---:|---:|---:|---:|---:|
| Through March 2014 | 103 / 88 | +0.1310 | +0.0636 | −0.0749 | +0.63 |
| April 2014 onward | 160 / 135 | +0.0710 | −0.0019 | −0.1582 | −0.04 |

Kurov, Sancetta, Strasser and Wolfe (2019) report that about 40% of the price adjustment occurred
before release for the announcements that showed informed trading. In the ECB working-paper
version, five of the seven affected releases occur at 10:00, in a January 2008–March 2014 study
using E-mini S&P 500 and 10-year note futures. PRE-1 uses three rule-dated series and asks whether
a public price move predicts enough *remaining* movement to pay for entry and exit. Within the
overlapping period, the price-return correlation was +0.198, with a +0.0636 bp desk mean and a
95% interval of [−0.1353, +0.2626]. From April 2014 it was +0.097 and the net interval was
[−0.1015, +0.0976]. The weaker later point estimates are consistent with attenuation. The wide
intervals and the calendar proxies leave the size and cause of any change uncertain.
[Published abstract record](https://econpapers.repec.org/RePEc:cup:jfinqa:v:54:y:2019:i:01:p:449-479_00) ·
[ECB Working Paper 1901](https://ecb.europa.eu/pub/pdf/scpwps/ecbwp1901.lv.pdf)

## Six registered development tests

The one-sided p-values use the upper tail of the normal reference distribution for the HAC t.
Holm covers the six secondary tests. Development deflated Sharpe uses the seven distinct trading
rules and their cross-trial dispersion. The benchmark is descriptive under the registration.
H1's deflated Sharpe probability was 0.189 and the highest secondary value was 0.437 for S1.

| Variant | Events / trades | Desk net bp/event | Stress net bp/event | Desk NW t | One-sided p | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| S1, 10:30 exit | 263 / 223 | +0.0885 | −0.1033 | +1.10 | 0.135 | 0.813 |
| S2, ES signal | 261 / 250 | −0.0014 | −0.1522 | −0.03 | 0.511 | 1.000 |
| S3, 09:45 drift start | 263 / 221 | −0.0908 | −0.2400 | −1.85 | 0.968 | 1.000 |
| S4, ISM only | 162 / 138 | −0.0331 | −0.1782 | −0.49 | 0.689 | 1.000 |
| S5, ZF | 263 / 233 | +0.0132 | −0.1285 | +0.25 | 0.401 | 1.000 |
| S6, trade at \|z\| ≥ 1 | 263 / 133 | +0.0488 | −0.0730 | +1.04 | 0.150 | 0.813 |

## Concentration

The means after omitting a trade retain all other realised positions, including flat events. The
leave-one-year-out t range likewise uses the original decisions and recomputes the HAC lag.

| Desk series | Best date / bp | Mean without best, bp | Worst date / bp | Mean without worst, bp | Leave-one-year-out t |
|---|---|---:|---|---:|---|
| H1 development | 2011-08-01 / +3.409 | +0.0108 | 2013-09-03 / −6.152 | +0.0473 | [−0.47, +0.97] |
| H1 validation | 2019-10-03 / +6.198 | −0.0636 | 2019-09-03 / −6.728 | +0.0322 | [−0.71, +0.19] |
| Control development | 2012-09-14 / +2.306 | −0.0711 | 2015-01-21 / −2.965 | −0.0682 | [−7.46, −6.29] |
| Control validation | 2022-10-13 / +3.679 | −0.0852 | 2022-10-04 / −4.773 | −0.0757 | [−4.60, −2.64] |
| Through March 2014 | 2011-08-01 / +3.409 | +0.0308 | 2013-09-03 / −6.152 | +0.1246 | [−0.63, +1.05] |
| April 2014 onward | 2015-05-05 / +2.392 | −0.0170 | 2017-02-01 / −2.333 | +0.0127 | [−0.54, +0.80] |
| S1 | 2011-07-01 / +5.929 | +0.0662 | 2013-09-03 / −7.474 | +0.1173 | [+0.48, +1.35] |
| S2 | 2013-06-03 / +4.507 | −0.0188 | 2013-06-25 / −3.677 | +0.0127 | [−0.74, +0.72] |
| S3 | 2011-08-01 / +3.409 | −0.1042 | 2013-06-03 / −5.899 | −0.0687 | [−2.10, −1.33] |
| S4 | 2011-08-01 / +3.409 | −0.0545 | 2013-09-03 / −6.152 | +0.0049 | [−0.95, −0.12] |
| S5 | 2011-08-01 / +3.034 | +0.0017 | 2013-09-03 / −5.368 | +0.0337 | [−0.51, +0.64] |
| S6 | 2011-08-01 / +3.409 | +0.0360 | 2013-09-03 / −6.152 | +0.0725 | [+0.30, +1.58] |

| H1 year | Events / trades | Gross bp/event | Desk net bp/event | Stress net bp/event | Desk NW t |
|---|---:|---:|---:|---:|---:|
| 2010 | 0 / 0 | — | — | — | — |
| 2011 | 29 / 24 | +0.460 | +0.394 | +0.254 | +1.99 |
| 2012 | 33 / 30 | −0.050 | −0.113 | −0.237 | −1.23 |
| 2013 | 34 / 28 | +0.066 | −0.007 | −0.156 | −0.03 |
| 2014 | 33 / 28 | +0.111 | +0.041 | −0.111 | +0.47 |
| 2015 | 34 / 30 | +0.112 | +0.030 | −0.141 | +0.28 |
| 2016 | 34 / 29 | +0.031 | −0.031 | −0.156 | −0.21 |
| 2017 | 34 / 29 | +0.183 | +0.108 | −0.053 | +1.03 |
| 2018 | 32 / 25 | −0.120 | −0.194 | −0.364 | −3.00 |
| 2019 | 34 / 34 | +0.248 | +0.161 | −0.022 | +0.45 |
| 2020 | 34 / 29 | +0.064 | +0.007 | −0.100 | +0.13 |
| 2021 | 34 / 33 | −0.011 | −0.098 | −0.268 | −0.84 |
| 2022 | 34 / 32 | −0.052 | −0.140 | −0.345 | −0.44 |

By release, ISM Manufacturing netted −0.0914 bp in development (86 events) and −0.2119 bp in
validation (44). The respective means were +0.0830 and +0.1246 bp for ISM Services (85 and 44),
and +0.0766 and +0.0303 bp for Conference Board Consumer Confidence (92 and 48). All three release
groups were negative under stress in both windows. Full subgroup results are in `results.json`.

## Implementation and data quality

- The unit is USD 3k DV01. The CARRY-1 `is_front` row at 09:30 selects the day's dated outright.
  All marks and fills use its instrument ID, symbol and session date. Bar starts are UTC and the
  clock is New York time with DST. Signal closes come from starts in the five minutes before each
  mark. Entry uses the first open from 09:58:00 through 09:59:00 inclusive. The exit uses the
  final close of a one-second bar completed by 10:05:00, or 10:30:00 for S1. Every trade starts and
  ends flat within the same session. The daily 15:00 mark and overnight roll rules are inapplicable
  to these morning holdings.
- The median uses the 24 preceding observable drifts. A date lacking a signal mark is excluded
  from that history. A known drift enters the history even if a later execution bar is unavailable.
  Histories carry forward across windows. S4 calculates its history on ISM dates, and S6 retains
  flat decisions in event means. P&L is signed in yield bp using 6.3 for ZN and 4.1 for ZF. Desk costs
  apply to absolute position changes, with the exit priced at four times the entry rate in H1
  and the same rate as entry in S1. Stress uses one dated outright tick and USD 2.50 per contract
  round trip plus one exit tick, converted at the entry price with the registered duration. Annual
  Sharpe uses scored events per elapsed calendar year, and the HAC lag is
  `max(floor(4(T/100)^(2/9)), 2)`.
- The ES front is the greatest total outright volume over 09:25–10:35 ET. Ranking only completed
  minutes by 09:58 produced the same contract on every covered development date; the feature code
  uses that causal ranking. ES marks use minute bars ending by 09:30 and 09:58. S2 had no eligible ES
  front on 2012-10-30 and 2015-04-03. The code uses the PRE-1 reader for calendar, sessions and
  manifest, and projects columns from the same frozen Parquet tables because the bar-reader
  signatures load all columns.
- Of 468 calendar rows, 17 precede development and 24 are January placeholders. The 427 in-window
  rule dates represent single releases. H1 development reconciles 291 eligible dates to 263
  scored, 24 burn-in and four without a ZN session in the extract (2012-12-25, 2014-10-03,
  2018-12-05 and 2018-12-25). Validation scored all 136 eligible dates. The control excludes 24
  burn-in dates plus 16 dates missing a 09:30 front or timely entry. The longest scored H1 entry
  delay was 30 seconds in development and 17 in validation. Its exit bars ended up to 20 and 23
  seconds before the deadline, compared with up to 130 and 237 seconds in the controls. The rule
  calendar can misdate releases outside January. Trade-bar opens and closes provide price proxies
  with desk cost and stress overlays. Executable depth remains unmeasured.
- Synthetic checks cover DST, price-window boundaries, both entry-latency endpoints, direction,
  costs, clipping scale and a reused contract ID on a roll. The real-data replay perturbs every
  loaded price at or after 09:58 within its signal inputs. It also replaces prices on dates after
  each daily 15:00 cutoff, reusing date-local reductions to recompute positions. Signals
  and positions matched in every comparison. The library causality test separately checks
  corruption and truncation of the resulting chronological feature inputs.
  A separate DuckDB reconstruction of the marks and a statsmodels HAC calculation reproduced
  the event counts, means and t statistics for H1, both diagnostics, the control and S1.

Reproduce `results.json` and `trials.jsonl` from the frozen `USTALPHA_DATA_DIR` extract with
`uv run --locked python research/signals/PRE-1/codex/study.py`. The 10 trial records cover H1 and
the non-release benchmark in both windows and each secondary in development. Each record includes
the primary net mean, its HAC t in the note and the SHA-256 of `study.py`.

## Round 2

If another independent study clears the development gate, first verify the three release calendars
against timestamped historical records, especially holidays and exceptional dates. The 10:30 exit
adds +0.0223 gross bp per event relative to H1. A fresh registration could specify separate tests
for the longer hold and for the lower exit cost, which also contributes to S1's net improvement.

In practical terms, if Treasury futures had risen by 09:58, the rule bought and closed the trade a
few minutes after the news. Prices tended to move a little further in the same direction in the
earlier years. With execution costs included, a few large trades could change the sign of the later
result. I would leave the rule out of the trading book.
