# SPK-1 · Fed Chair speeches and testimony

**Round 1 verdict. Reject H1 and H2 independently.** H1 earned +0.143 bp per eligible event in development at `desk-v1`, with Newey–West t = 0.83 against the 1.50 gate. It trailed its matched non-speech benchmark by 0.021 bp. H2 lost 0.219 bp per event in development and 0.035 bp in validation. Both rules lost money under `tick-v1` in both windows. The 2023–2026 holdout remains sealed.

## Primary results

Returns are yield bp of profit per USD 3,000 DV01 base unit. Development runs from 2010-06-07 through 2018-12-31. Validation runs from 2019-01-01 through 2022-12-31. A flat signal contributes zero P&L to the event mean. Hits are strictly positive desk-net outcomes per event. Sharpe uses the event standard deviation and the number of events per sample year.

| Rule | Window | Events / trades | Gross bp / event | Desk net bp / event | Stress net bp / event | Desk net bp / trade | Net USD / event | NW t | Annual Sharpe | Hit rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 · ZF continuation | Development | 82 / 78 | +0.237 | +0.143 | −0.113 | +0.150 | +429 | +0.83 | +0.23 | 50.0% |
| H1 · ZF continuation | Validation | 30 / 28 | +0.288 | +0.196 | −0.053 | +0.210 | +588 | +0.45 | +0.23 | 46.7% |
| H2 · long ZN | Development | 82 / 82 | −0.083 | −0.219 | −0.507 | −0.219 | −658 | −0.52 | −0.17 | 48.8% |
| H2 · long ZN | Validation | 30 / 30 | +0.101 | −0.035 | −0.309 | −0.035 | −106 | −0.05 | −0.02 | 50.0% |

| Rule | Window | Best event bp | Mean without best | Worst event bp | Mean without worst | Leave-one-year-out t range | Net 95% HAC interval, bp |
| --- | --- | --- | ---: | --- | ---: | --- | --- |
| H1 | Development | 2010-08-27 10:00 · +6.375 | +0.066 | 2013-05-22 10:00 · −7.006 | +0.231 | +0.20 to +1.32 | [−0.195, +0.481] |
| H1 | Validation | 2022-06-17 08:45 · +8.335 | −0.085 | 2019-10-09 11:00 · −3.593 | +0.327 | −0.39 to +0.98 | [−0.653, +1.045] |
| H2 | Development | 2011-11-09 09:30 · +10.544 | −0.352 | 2015-07-10 12:30 · −8.947 | −0.111 | −1.46 to +0.06 | [−1.046, +0.608] |
| H2 | Validation | 2022-06-22 09:30 · +15.923 | −0.586 | 2022-03-02 08:30 · −8.999 | +0.274 | −0.96 to +0.38 | [−1.363, +1.292] |

| Year | Events | H1 desk net bp / event | H2 desk net bp / event |
| --- | ---: | ---: | ---: |
| 2010 | 7 | +1.350 | −1.531 |
| 2011 | 15 | +0.180 | +1.445 |
| 2012 | 15 | +0.239 | −0.348 |
| 2013 | 5 | −0.308 | +1.895 |
| 2014 | 12 | −0.469 | −1.669 |
| 2015 | 5 | −0.610 | −3.453 |
| 2016 | 7 | +0.670 | −0.657 |
| 2017 | 8 | +0.046 | −0.021 |
| 2018 | 8 | +0.144 | +1.106 |
| 2019 | 11 | −0.224 | −0.536 |
| 2020 | 8 | −0.637 | −1.076 |
| 2021 | 7 | +0.561 | +0.499 |
| 2022 | 4 | +2.377 | +2.487 |

By Chair in development, H1 and H2 net bp per event were +0.380 and +0.337 for Bernanke (43 events), −0.186 and −1.333 for Yellen (31), and +0.144 and +1.106 for Powell (8). All 30 validation events were Powell's. Development had 54 speeches and 28 testimonies, and validation had 24 and 6. The JSON carries each kind and time-source breakdown, event clocks and derived returns. [Results](results.json)

The registered power calculation expected detectable effects of about 0.33 bp for H1 and 0.84 bp for H2 at t = 1.5. The intervals above leave room for economically relevant effects, especially for H2. The correlation between the initial signed ZF move and its subsequent price return before applying trade direction was +0.142 in development and +0.265 in validation. [Pre-registration, sections 3–4](../README.md)

## Matched non-speech days and gates

For each traded speech, I replayed the rule at the same New York clock on the registered ±7 and ±14 day offsets, applying the CME, Board-item, blackout, statement, minutes and release filters. Controls within a pair receive equal weight. A speech with any available controls contributes one paired difference. A flat control contributes zero. Controls were confined to the speech's sample, so two candidate dates before the development extract opens were unavailable. The paired t values are descriptive and use the speech sequence. Some control dates recur.

| Rule | Window | Matched / traded speeches | Control replays / distinct dates | Control net bp / event | Speech minus control bp | Paired NW t |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| H1 | Development | 73 / 78 | 143 / 138 | +0.193 | −0.021 | −0.09 |
| H1 | Validation | 28 / 28 | 56 / 54 | +0.185 | +0.025 | +0.06 |
| H2 | Development | 77 / 82 | 158 / 152 | +0.348 | −0.383 | −0.72 |
| H2 | Validation | 30 / 30 | 58 / 56 | +0.535 | −0.570 | −0.82 |

| Kill criterion | H1 | H2 |
| --- | --- | --- |
| 1 · Development mean > 0 and t ≥ 1.50 | **Reject.** t = 0.83. Holm one-sided p = 0.407. | **Reject.** Mean = −0.219 bp and t = −0.52. Holm p = 0.698. |
| 2 · Validation mean > 0 | Pass at +0.196 bp. | **Reject** at −0.035 bp. |
| 3 · Beat benchmark after passing 1–2 | Inapplicable. The development paired gap was −0.021 bp. | Inapplicable. The development paired gap was −0.383 bp. |
| 4 · Positive development mean without the best event | Pass at +0.066 bp. The validation mean falls below zero on the same check. | Inapplicable to a negative development mean. Removing its best event gives −0.352 bp. |
| 5 · L1 to L2 | Ineligible after gate 1. | Ineligible after gates 1 and 2. |

Both development Holm p-values also exceed 0.067, the threshold that caps a hypothesis at `watch`. The primary Holm family was calculated within each window. Development deflated Sharpe probabilities were 0.217 for H1 and 0.026 for H2. The DSR uses development dispersion across eight distinct scored rules and the standard skewness and kurtosis adjustment. Benchmarks and other descriptive diagnostics are outside that multiplicity count as registered.

## Secondary family · development

| Test | Events / trades | Desk net bp / event | Stress net bp / event | NW t | Raw one-sided p | Holm p | DSR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S1 · ZN continuation | 82 / 78 | −0.044 | −0.317 | −0.21 | 0.585 | 1.000 | 0.052 |
| S2 · Monetary-policy titles | 47 / 44 | +0.541 | +0.288 | +1.91 | 0.028 | 0.169 | 0.725 |
| S3 · Testimony to S+210 | 27 / 25 | −0.030 | −0.279 | −0.06 | 0.523 | 1.000 | 0.191 |
| S4 · Other Board members | 173 / 157 | −0.113 | −0.271 | −1.30 | 0.902 | 1.000 | 0.0004 |
| S5 · Trailing-median sizing | 58 / 55 | −0.023 | −0.184 | −0.18 | 0.571 | 1.000 | 0.090 |
| S6 · Long ZN to the pre-release close | 82 / 82 | −0.117 | −0.290 | −0.31 | 0.620 | 1.000 | 0.038 |

S2 is the strongest secondary. Removing its best event, 2010-08-27 (+6.375 bp), leaves +0.414 bp. Removing its worst, 2013-05-22 (−7.006 bp), leaves +0.705 bp. Its leave-one-year-out t ranges from 1.32 to 2.87. With Holm p = 0.169 and development-only evidence, it stays a research lead. S5 uses the median absolute signal from the previous 24 available H1 signals, including zeros. Its first 24 events are burn-in. S4 had 183 clock-eligible candidates before the proximity rules removed five near a Chair item and five near an earlier retained Board item. The full concentration and subgroup tables for each secondary are in the JSON. [Results](results.json)

## Impact and timing diagnostics

**Impact (i).** Following the paper's clocks, I measured the signed yield proxy from S−15 to S+105 for speeches and S−15 to S+195 for testimony. The longer endpoint was unavailable for the 2010-07-21 14:00 testimony in both futures. The 81 development and 30 validation events below otherwise include the H1 flats. Paper values are from the 1988–2019 v1.0 tables transcribed in the registration. [Swanson and Jayawickrema (2023), Tables 1–2](https://conference.nber.org/conf_papers/f189220.pdf)

| Tenor | Development SD / mean absolute bp | Validation SD / mean absolute bp | Paper Chair SD (Table 1) / mean absolute bp (Table 2) | Paper FOMC mean absolute bp |
| --- | ---: | ---: | ---: | ---: |
| ZF · five-year proxy | 2.92 / 2.12 | 3.72 / 2.22 | — / 3.34 | 2.98 |
| ZN · ten-year proxy | 3.13 / 2.28 | 3.36 / 2.10 | 3.80 / 2.71 | 2.28 |

The ten-year proxy's mean yield change was +0.175 bp in development and +0.036 bp in validation, versus about −0.1 bp in the paper's Chair sample. Table 1 reports a 3.7 bp ten-year SD for FOMC announcements. The paper selects 364 of 847 Chair items ex post based on press coverage of rate implications. SPK-1 uses predeclared event filters and duration-scaled futures closes. The selection, instruments and sample dates can all affect the size of the measured moves. The paper's tables quantify price impact around the communication. H1 and H2 address directional returns after costs. [Swanson and Jayawickrema (2023), sections 2–3](https://conference.nber.org/conf_papers/f189220.pdf)

Bauer and Swanson expand the monetary-policy announcement set with Chair speeches and find that measured surprises are related to public information from before the event. They orthogonalize the surprises against those information variables. H2 tests whether a fixed long futures position earns a positive mean over a specific overnight-to-intraday window. Both H2 and the development pre-release-only rule S6 lost money after desk cost. The comparison uses the paper's abstract as summarized in the registration. [Bauer and Swanson (2022), NBER Working Paper 29939](https://www.nber.org/papers/w29939)

**Calendar (iii).** Thirteen of 16 eligible 2017–2018 Chair items matched a Board calendar item by date, Chair and kind. Eleven matched the cover clock as well (68.75%). The extract's calendar starts on 2017-03-23 and has no listing publication timestamps. H2 conditions on the realized set of items and assumes their schedules were known before the previous 15:00 entry. The calendar match is partial evidence for that assumption. [Board calendar feed](https://www.federalreserve.gov/json/calendar.json)

**Releases during the hold (iv).** The hold diagnostic counts known releases or auctions from entry up to exit, outside the closed signal exclusion window. It uses the actual competitive closing times for notes and bonds, including early auctions. The strata are descriptive. The positive H2 averages in the release strata allow scope for concurrent news to influence the result.

| Rule | Window | With release · events / desk-net bp | Without release · events / desk-net bp |
| --- | --- | ---: | ---: |
| H1 | Development | 4 / +0.364 | 78 / +0.132 |
| H1 | Validation | 0 / — | 30 / +0.196 |
| H2 | Development | 26 / +0.175 | 56 / −0.402 |
| H2 | Validation | 10 / +1.609 | 20 / −0.857 |

**H2 split at 09:00 (v).** On the 78 development holds spanning 09:00, gross bp averaged −0.139 from the prior mark to the close of the 08:59 bar and +0.167 thereafter. Four trades exited at 08:30, averaging −2.256 gross bp. They remain in H2 and appear separately in the diagnostic. On all 30 validation events, the two legs averaged +0.031 and +0.070 gross bp. Both legs use the prior mark as the price denominator so their sum reconciles to each event's gross P&L.

## Implementation, data and verification

- **Events and exclusions.** The primary windows contain 516 and 280 Board items, including 157 and 56 Chair items. The development Chair exclusions were 31 outside the clock window, 13 without cover time, 12 in blackout, nine with a nearby release, six prerecorded and four outside CME sessions. Validation removed 14 outside the clock window, five with a release, three without cover time, two in blackout and two prerecorded. Same-day proximity is measured against the earlier retained item. S4 extends that rule to the eligible Board roles and checks proximity to every timed Chair item. All 842 extract items reconcile, including 46 dated before development.
- **Clock and rolls.** P(t) uses the latest bar start in [t−5 minutes, t) on the selected session and dated contract. For H1 and its continuation variants the entry must close one full minute after the decision. An earlier fallback close would precede that fill, so the replay lists a missing latency bar. Seven development H1 control attempts were affected. One H1 speech exit in each window used the permitted earlier close. H2 uses the prior session with a C1 mark and the event session's contract at both endpoints. The primary H2 entries all used 14:59 bars with the same front contract on both sessions. The synthetic test exercises a skipped half-session and a roll using the incoming contract at the earlier mark. Every evaluated return stays within a single dated contract.
- **Costs and inference.** `desk-v1` uses the registered base unit with fourfold cost on event-time orders and linear weighting for S5. S6's specific pre-release close receives the registered normal exit cost. `tick-v1` adds an extra tick per event-time order to the round-trip tick and fee. Tick definitions match on instrument ID, symbol and date. I used the requested Bartlett Newey–West lag with a floor of two, three for each primary full-window series, and normal reference p-values and intervals. [Process, sections 2b and 3](../../PROCESS.md)
- **Time sources.** The sealed extract contains 788 cover-timed items and 54 feed-only items. The cover and feed clocks disagree on 51 cover-timed rows. The cover is an embargo clock for the prepared text. Delivery and questions can follow later. The Board's item feed misses remarks without a prepared text, such as some interviews, panels and moderated discussions, and this extract covers Board items. The older blackout flags follow the builder's documented reconstruction, including its uncertainty about the pre-2017 policy. [Fed speech data report](../../../data_reports/fed_speeches.md)
- **Causality.** Each price-complete event was replayed with all later closes corrupted in its root, including both contracts in the panel. Signals, positions and entry and exit endpoints agreed on 693 rule-event replays. A separate signal-cutoff test corrupted closes after the final H1 signal input for all 112 events, including the flats. Moving all 842 timed items forward by one hour changed eligible Chair counts from 82 to 84 in development and from 30 to 30 in validation, with five validation substitutions. Non-Chair development eligibility changed from 173 to 163. The changed memberships reconcile to the clock and release filters. A direct bar lookup matched all 224 primary events and 415 matched controls, and an independent HAC regression matched the four primary and four paired t values.
- **Scope.** The study follows the frozen rules with the timing, matched-sample and diagnostic conventions above. The eight scored rules and two descriptive benchmarks produce 14 trial records across the authorized windows. Each record holds the mean net bp per event and gives the associated NW t in its note. The study-folder ledger is the handoff for intake. [Trial ledger](trials.jsonl)

## Round 2 and plain-language interpretation

If independent review reopens SPK-1, I would first audit dated weekly calendar snapshots and item identity to establish exactly which releases were public before the prior mark. I would also reconcile actual testimony and question clocks against the cover before considering any timing change. The policy-title subgroup is the only positive secondary at both cost models. A confirmation of that subgroup would need a frozen title rule and an independent sample.

Fed Chair remarks can move Treasury prices by several basis points. In this sample, following the first move yielded a small average profit after desk costs, with similar returns available on matched ordinary days. Buying the previous afternoon ahead of a speech lost money on average after costs. The few events and the influence of individual days leave both trades short of the registered evidence standard.

To reproduce the outputs, point `USTALPHA_DATA_DIR` at the sealed SPK-1 extract and run `uv run --locked python research/signals/SPK-1/codex/study.py` from the worktree. [Study script](study.py)

A second execution produced byte-identical results and trial records. `make format`, `make check` and strict mypy on the study script passed. Pytest reported 672 passed and five deselected, comprising one network test and four tests that require local data beyond the study scope.
