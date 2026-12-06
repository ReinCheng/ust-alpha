# SEP-1 and DOT-1 · Codex round 1

**Reject both rules at L1.** SEP-1 earned **+0.30 bp per eligible release** in development, with a Newey–West t of **+0.08** against the 1.5 gate. It lost **9.09 bp per release** in validation. DOT-1 lost **2.99 bp per release** in development and trailed its six-week trend benchmark by **1.78 bp**. Its **+12.48 bp** validation result cannot reverse the development rejection. The holdout and forward windows remain reserved.

## Registered run

The ZT roll table supplied the session grid. I scored 29 development and 14 validation releases by the manifest's release-date windows. SEP-1 enters the session after the statement. DOT-1 enters 30 sessions after the statement when at least 10 remain. Both close on the session before the next SEP in the same next-year December contract. The December 2022 release sets the September 2022 exit and sits outside both scoring windows. The April 25, 2012 release leaves fewer than 10 sessions at the proposed DOT-1 decision and is the only primary exclusion. Each primary ledger reconciles releases to trades, flats and exclusions.

I matched the bars and settlements to dated definitions by root, instrument ID and symbol, with named month and historical expiry month checked for STIR. The policy adjustment uses the last 60 ZT sessions before the mark, retaining dates with all three dated settlements already published. The 40-date minimum applies to the basis. The EFFR offset uses the observable EFFR subset of those same dates and the midpoint effective on each observation date. The fresh dot is available by entry. The pre-session surprise uses the pre-session mark and adjustments, and becomes observable only when the fresh dot is published. The primary results use the registered same-close mark accounting. [Pre-registration](../README.md), [daily mark and cost conventions](../../PROCESS.md)

## Primary results and concentration

P&L is in bp per eligible release at USD 3,000 DV01 per unit. The net per trade equals the net per eligible release in all four primary cells because every eligible release had a nonzero position.

| Rule and window | Eligible / releases | Gross | Cost | Net | Stress net | NW t | Plain t | Net per unit | Hit rate | Mean \|w\| |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 development | 29 / 29 | +0.59 | 0.29 | **+0.30** | +0.20 | +0.08 | +0.08 | +0.37 | 59% | 0.82 |
| H1 validation | 14 / 14 | −8.82 | 0.28 | **−9.09** | −9.19 | −0.78 | −0.72 | −11.84 | 64% | 0.77 |
| H2 development | 28 / 29 | −2.72 | 0.27 | **−2.99** | −3.08 | −1.49 | −1.21 | −3.87 | 32% | 0.77 |
| H2 validation | 14 / 14 | +12.78 | 0.30 | **+12.48** | +12.37 | +1.00 | +0.84 | +15.63 | 50% | 0.80 |

| Rule and window | Best release and net | Mean excluding best | Worst release and net | Mean excluding worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| H1 development | 2017-12-13, +45.51 | −1.31 | 2018-09-26, −37.35 | +1.65 | −0.37 to +0.46 |
| H1 validation | 2022-06-15, +61.65 | −14.53 | 2019-12-11, −128.35 | +0.08 | −2.48 to +0.56 |
| H2 development | 2018-09-26, +37.41 | −4.48 | 2016-09-21, −35.85 | −1.77 | −2.89 to −0.98 |
| H2 validation | 2019-12-11, +114.15 | +4.66 | 2022-06-15, −128.85 | +23.35 | −0.12 to +2.47 |

The December 2019 trade was open from December 12 through June 9, a 125-session H1 hold spanning the emergency cuts. H2 entered January 24 and held for 96 sessions. This one event contributed −9.17 bp to the H1 validation mean and +8.15 bp to H2's. H1's remaining releases averaged only +0.08 bp. H2 retained +4.66 bp, with materially less support than the full sample.

| Release year or registered regime | H1 eligible | H1 net | H2 eligible | H2 net |
|---|---:|---:|---:|---:|
| 2012 | 5 | +2.41 | 4 | −1.78 |
| 2013 | 4 | +8.19 | 4 | −0.84 |
| 2014 | 4 | −8.50 | 4 | −3.34 |
| 2015 | 4 | −9.85 | 4 | −7.73 |
| 2016 | 4 | +7.71 | 4 | −9.87 |
| 2017 | 4 | +10.62 | 4 | −3.07 |
| 2018 | 4 | −8.97 | 4 | +5.71 |
| 2012-01 through 2015-06 | 15 | −1.29 | 14 | −1.72 |
| 2015-09 through 2018-12 | 14 | +2.01 | 14 | −4.26 |
| 2019 | 4 | −45.85 | 4 | +47.90 |
| 2020 | 3 | −0.28 | 3 | −0.52 |
| 2021 | 4 | −15.22 | 4 | +18.28 |
| 2022 | 3 | +39.28 | 3 | −29.47 |
| Validation GE | 12 | −15.88 | 12 | +26.71 |
| Validation SR3 | 2 | +31.65 | 2 | −72.91 |

The actual release counts for the two registered development date ranges are 15 and 14. The pre-registration lists those counts in reverse. I kept its date boundary.

## Benchmarks and kill criteria

Each momentum benchmark uses the rule's window mean absolute weight on nonzero signs and records ties as flats. The stale-dot benchmark substitutes the preceding SEP's projection for the same target year and uses the same clipping rule as H1. The standing short uses one unit. The differences and t statistics below are paired on common eligible releases. The zero benchmark gives the primary results against zero shown above.

| Comparison | Development benchmark net | H minus benchmark, NW t | Validation benchmark net | H minus benchmark, NW t |
|---|---:|---:|---:|---:|
| H1 vs reaction | −2.03 | +2.33, +0.51 | −4.96 | −4.14, −0.36 |
| H1 vs stale dots | +0.81 | −0.45, −0.69 | −37.74 | +28.65, +1.40 |
| H1 vs standing short | −3.51 | +3.81, +1.65 | +11.20 | −20.30, −1.32 |
| H2 vs six-week trend | −1.21 | −1.78, −0.46 | +6.78 | +5.70, +1.99 |
| H2 vs standing short | +1.88 | −4.87, −1.09 | +2.20 | +10.28, +0.39 |

The H1 stale-dot comparison has 28 common development events because January 2012 has no preceding SEP. Standing short is the mirror in direction of ZQ-1's unconditional long. ZQ-1 used different contracts and a hold to maturity. Its sensitivity to easing and tightening cycles is visible here as well. [ZQ-1 final report](../../ZQ-1/FINAL.md)

| Registered criterion | H1 | H2 |
|---|---|---|
| 1. Positive development net and NW t ≥ 1.5 | **Reject.** +0.30 bp, t +0.08. | **Reject.** −2.99 bp, t −1.49. |
| 2. Beat matched market momentum in development | Passes by +2.33 bp. | **Reject.** Trails by 1.78 bp. |
| 3. Positive validation net | **Reject.** −9.09 bp. | Passes at +12.48 bp. |
| 4. Concentration, stress and H1 caps | Gate unreached. Stale dots, the early regime and dropping the best release would cap H1. Stress stays positive at +0.20 bp. | Gate unreached. Best-event and stress decay checks are inapplicable to the already negative development result. |
| 5. L2 eligibility | Unreached. | Unreached. |

## Secondary tests and diagnostics

All six secondaries ran in development with their registered settings. One-sided p values use the NW t with the event count minus one degrees of freedom. Holm uses the complete six-test family.

| Secondary | Eligible / traded | Net bp per event | NW t | One-sided p | Holm p |
|---|---:|---:|---:|---:|---:|
| S1 Current-year January ZQ | 22 / 22 | +0.27 | +0.46 | 0.326 | 1.000 |
| S2 H1, 20 sessions | 29 / 29 | −4.43 | −1.32 | 0.900 | 1.000 |
| S3 H1 sized by pre-session surprise | 29 / 29 | −0.30 | −0.08 | 0.532 | 1.000 |
| S4 H1 in ZT at desk-v1 | 29 / 29 | +1.11 | +0.37 | 0.356 | 1.000 |
| S5 H2 at T+20 | 29 / 29 | −5.01 | −1.98 | 0.971 | 1.000 |
| S6 H2 only beyond 15 bp | 28 / 20 | −3.11 | −1.56 | 0.934 | 1.000 |

S4 uses USD 3,000 DV01 per unit and a fixed duration of 1.9. Each leg fixes DV01 at entry and uses same-contract price changes through exit. Its tick-v1 stress earns +0.46 bp per release. Four holiday roll dates used the last earlier session with C1 marks on both contracts. [Roll dates](results.json)

There are 19 candidate IDs and 32 candidate-window records. Estimated per-event Sharpe dispersion uses all 24 development return series, including both hypotheses where one diagnostic ID covers both. The 19-ID deflated Sharpe probabilities are 0.082 and 0.008 for H1 and H2 in development and 0.032 and 0.429 in validation using the same development reference. The 24-series correction gives development probabilities of 0.071 and 0.006. These are descriptive because the candidate returns share contracts and events.

- **Hold split.** Across the 28 development pairs with D, H1 earned −1.99 bp gross before D and +2.43 bp thereafter. The latter had −0.95 correlation with H2 gross. Validation had −2.00 bp early and −6.81 bp late, with correlation −0.84. The netted cycle book returned −2.34 bp in development and +3.61 bp in validation.
- **Basis and marks.** Removing both adjustments gave H1 +0.83 and H2 −2.49 bp in development and H1 −4.77 and H2 +9.66 bp in validation. It changed 3 of 29 H1 signs and 6 of 28 H2 signs in development. Settlement-only marks preserved every primary sign and gave development nets of +0.41 and −3.02 bp. The JSON records basis-only and EFFR-only results.
- **Timing.** The 40-session H1 diagnostic returned −1.82 bp in development and −9.05 in validation. Moving H2 to T+40 returned −2.65 and +7.57 bp. H1 and H2 pointed the same way at D in 4 of 28 development pairs and 2 of 14 validation pairs.
- **Portfolio overlap.** Development correlations for H1/H2 were −0.13/+0.02 with FOMC-1, +0.09/+0.12 with PFD-1, and −0.48/+0.48 with EQS-1. In validation the FOMC-1 figures were −0.20/+0.48. Each peer trade's P&L is prorated by calendar overlap because the logs provide whole-hold P&L. These correlations describe overlapping trade outcomes and have sparse matched samples.

## Literature and power

| OLS diagnostic | Development slope, NW SE | Validation slope, NW SE |
|---|---:|---:|
| Reaction on S | −0.026, 0.038 | −0.017, 0.126 |
| Reaction on S controlling for R | +0.000, 0.021 | −0.001, 0.116 |
| Reaction on R controlling for S | +0.197, 0.045 | +0.043, 0.028 |
| Hold rate change on G | +0.081, 0.054 | −0.541, 0.292 |
| Hold rate change on G controlling for R | +0.100, 0.071 | −0.321, 0.245 |

SR 1204 Figure 1 reports next-year pass-through of 0.34 for daily OIS and 0.26 intraday against a survey-based SEP surprise. Our reaction spans T−1 through T+1, and S embeds the standing market-dot gap. The positive development loading on the dot revision is consistent with the market reacting to changed guidance. Its smaller validation coefficient and the near-zero S slopes give little support to the survey-free proxy. Figure 3's VECM gives market error correction of 0.27 at four quarters and 0.13 at eight quarters. Our simple hold regression gives +0.081 in development with a 95% NW interval of [−0.029, +0.190]. Its slope changes sign in validation. The VECM uses OIS forward horizons and a different period. The figure and table comparisons use the pre-registration's checked literature notes. [D'Amico, King and Torralba, Staff Report 1204](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1204.pdf)

Engstrom's market SEP-gap estimates load positively in Tables 9–10. Table 9 Panel A coefficients range from 0.05 to 0.76 at one through four quarters, with weak significance. With macro-financial controls, the reported p value is 0.07 at three and four quarters. Table 10 Panel A gives coefficients of 0.19–1.28 and bootstrap p values of 0.14–0.24. The outcome is a futures forecast error at maturity. DOT-1 needs the intervening path to continue away from the dot and to beat recent price momentum before the next release. The development result rejects that rule on this clock. [Engstrom, FEDS 2026-026](https://www.federalreserve.gov/econres/feds/files/2026026pap.pdf)

The registered development MDEs at t = 1.5 were 4.2 bp for H1 and 3.0 bp for H2. Using the observed NW standard errors gives 5.66 and 3.01 bp. The corresponding 95% NW intervals for net are [−7.42, +8.03] and [−7.10, +1.13] bp. Validation's observed MDEs were 17.54 and 18.80 bp versus priors of 10 and 7, reflecting policy shocks and the extended 2019-12 hold. The intervals leave room for small positive effects, particularly for H1.

## Data, implementation choices and verification

- **C1 coverage.** All 43 primary pre marks, 43 primary exits and 42 eligible DOT-1 decision marks came from 14:59 bars. The June 15, 2017 and March 21, 2019 H1 entries use 14:57 bars closing at 14:58 New York. The primary ledgers needed zero settlement fallbacks or moved exits. The October 3, 2014 quality exclusion was masked at the bar layer. In the MDP 2 period, 24 of 50 distinct paired C1 marks differed from settlement by more than their dated definition tick. The largest difference was 1.00 bp. Close timing and the MDP 2 trade feed both matter for interpreting this comparison.
- **Basis and EFFR.** The primary pre, entry and D windows had 56–60 complete settlement dates and 54–60 available EFFR observations. EFFR is aligned to the following observation business day's 09:00 publication clock, using the extract's vintage. The full tapes contain 274 nonpositive GE, 81 SR3 and 861 ZQ settlement observations, treated as unavailable. No primary event failed the basis gate. The near-IMM basis is a proxy for the deferred reference quarter, and each traded quarterly contract extends into the following year's expected policy path.
- **Splice and ticks.** The March 2022 release uses GEZ3 through exit under the frozen GE/SR3 cutoff. GEZ3's retained expiry was overwritten to April 2023. The earlier GEZ23 listing for the same ID and activation date establishes its original December 2023 expiry. The mark and tick match the dated GEZ3 symbol. The two SR3 events provide weak evidence on the post-splice rule, and their entry basis was −4.09 and −1.47 bp. The frozen tick field is 0.25 bp at every development entry and at 13 of 14 entries in each validation rule, with 0.50 bp for the March 2022 GE series. I used those fields as directed by definition 7. A flat 0.50 bp tick as in the illustrative pre-registration cost gives development nets of +0.10 and −3.18 bp and validation nets of −9.28 and +12.30 bp. The verdicts agree under both cost calculations. The catalog contains one tick field per retained symbol definition, so historically effective tick schedules remain a replication question.
- **Zero-lower-bound dots.** Nine development next-year dots equal 0.125%. The frozen midpoint recoding turns these into small or zero revisions even when GE pricing moves. Dates and vintages are preserved as registered. Early H1 net was −1.29 bp and late H1 net was +2.01 bp, each below the development gate's expected detectability.
- **Causal replay.** The study ran 43 H1 entry replays, 42 H2 decision replays and 43 exit replays. It changed 715,308,915 OHLC and settlement price fields across those replays, with repeated changes to the same future rows at different cutoffs. Earlier features, weights and completed P&L reconciled exactly. The study also checks that basis and EFFR dates precede the mark, their releases are available by the mark, and the dot vintages precede or match the statement date. Synthetic checks cover DST, symbol reuse, fallback priority, moved exits, a signed trade and the exact close boundary.

Independent calculations reconciled all 85 primary trades to the minute closes and dated ticks, both t statistics in each window, and the basis and EFFR adjustments at all 128 primary pre, entry and decision marks. A rerun with a different Python hash seed produced byte-identical CSV, JSON and JSONL outputs. The repository gate passed with 677 tests. The run excluded network tests, tests that access out-of-extract local data, the full SEP calendar test, and two credential-file fixture tests.

## Round 2 and plain-language conclusion

The registered gates close both rule variants at this stage. If independent replication reopens the study, the first round-2 change would be to freeze historically effective tick and expiry definitions for an identical replay. A survey surprise would require a separate registration with archived NY Fed survey vintages and a fresh out-of-sample plan. Any later claim about SOFR futures would need more than the two observed SR3 releases and would retain the emergency window in the headline denominator.

The Fed's dots and futures prices sometimes pointed in different directions. In these data, buying or selling on that difference the day after the dots came out was close to flat. Taking the opposite approach six weeks later lost money in the earlier sample. It gained in the later sample, helped by the extraordinary 2020 cuts. Neither result clears the evidence required for a trading rule.

From the repository root, reproduce the public outputs with `uv run --locked python research/signals/SEP-1/codex/study.py` and the frozen SEP-1 extract. [Event ledger](events.csv), [results and diagnostics](results.json), [trial records](trials.jsonl)
