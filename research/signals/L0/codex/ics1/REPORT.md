# ICS-1 · Listed Treasury curve reversion

**Stop at L0.** The pooled fade earned **+0.0096 bp gross** and **−0.2012 bp net per
trade** on 1,891 fills. Daily net Newey–West t was **−11.37** at lag 10 and **−10.42**
at lag 20. The listed round trip averaged **0.2109 bp**. The same sample's two-leg
desk-v1 charge averaged **0.0885 bp** at USD 3k DV01 per leg order.

![H1 signed curve movement around the modeled entry](impulse.png)

The path uses H1 fills and shows the same-contract move in the direction of the trade, relative to
the modeled entry price. It extends through +120 minutes even when the strategy has already exited.
The bands are pointwise 95% intervals using session-level Newey–West lag 10. Each minute uses the
prints available at that horizon, with a five-minute maximum mark age. Coverage drops from 1,891
at entry to 1,418 at +120. The pooled +120 markout was +0.0025 bp
(95% interval −0.0445 to +0.0495). The 2016–18 path averaged +0.0376 bp at +120
(interval −0.0228 to +0.0980).

## Design and pre-mortem

The card tests whether a large move in a listed Treasury curve reverses enough to pay for one
spread order at entry and one at exit. The proposed counterparties are hedgers and index trackers
whose orders move one tenor ahead of another. Arbitrageurs should close those gaps quickly. The
fade should lose when the move reflects a repricing of monetary policy or term premium, and its
gross edge should decay if competing liquidity providers react faster. Persistent policy-driven
moves and thin spread liquidity are risks in the early development years. Renewed hiking and large
term-premium moves are adverse scenarios outside this extract. The later development years showed
some gross reversion with losses after costs. [Batch 11, card I2](../../batch_2026-12-07_intraday.md),
[CRV-1 pre-registration](../../../CRV-1/README.md).

- **Front selection.** For each spread and trade date I summed the current Globex session's listed
  pack volume through the 09:00 New York close, including its preceding evening. Highest volume
  won, with raw symbol then instrument ID breaking ties. The choice stayed fixed for the session.
  A spread needed both matching outright expiries to submit an order. The extract's outright front
  map uses previous-session volume. The first extract session had spread data and lacked prior-volume
  outright fronts. Its P&L is zero and it cannot seed the normalizer. TN data starts on 2016-01-11.
- **Risk and sign.** Buying buys the shorter future. With leg quantities `q`, dollar point values
  `m` and outright prices `P`, the listed quote moves with
  `ΔP_short − (q_long × m_long)/(q_short × m_short) × ΔP_long`. A full spread pack pays
  `q_short × m_short` dollars per quote point. I used the engine duration proxies and the
  most recent prices at decision time, with proxy DV01 equal to `duration × price × point value / 10,000`.
  I sized each spread to USD 3k of long-leg proxy DV01 and divided cash P&L by 3,000. The resulting
  bp reflect the actual listed hedge ratio. Sizing used fractional pack equivalents for exact
  risk normalization. [CME ratio-spread pricing and reset](https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457092911),
  [CME Treasury curve trading](https://www.cmegroup.com/education/articles-and-reports/treasury-curve-trading-surges-in-q1-2020.html).
- **Signal and timing.** At each completed minute from 09:00 through 14:55 I faded the signed
  60-minute move when its magnitude exceeded two sample standard deviations. The SD uses the
  same-clock change in the previous 20 sessions, with at least 10 usable observations following
  CRV-1. Marks up to five minutes old can supply each change endpoint and the decision-time
  outright prices. A fresh spread print of at least two packs was required for the deciding bar
  and the one-minute-later entry. A missed entry expired when that minute closed. I kept one live
  order or trade per spread, using the CRV-1 inventory convention, and added the three daily
  sleeves. Returns and fills stay within one session and dated contract.
- **Events and flattening.** I blocked decisions and modeled entries in the half-open 10-minute
  windows from the 08:30 BLS releases, 13:00 coupon auctions and time-stamped FOMC statements. The
  extract lacks a 10:00 release calendar, so I blocked 10:00 through 10:09 every session, allowing
  the 10:10 close. Holdings could run through events. Exits were scheduled 60 minutes after entry
  or at 15:00, whichever came first. An offline holiday schedule moved the deadline earlier on
  shortened sessions. It accounted for all 60 jointly shortened outright sessions, including the
  2012-10-29 Sandy closure. If the deadline had no print, I marked at the last print of the same
  instrument at or before it, following the engine's clock convention. The mark is a modeled exit
  and can be stale.
- **Costs.** The tick used at decision time came from the grid visible through 09:00 over the
  current and prior 19 sessions. It agreed with the full-day grid on every selected FYT, NOB and
  BOB session with tape. Two half ticks and two per-leg fees sum to the requested stress of one
  tick and USD 2.50 per leg contract per round trip, so aggressive listed stress and base are
  identical. S3 also pays the full registered model. The desk comparison uses desk-v1 on two
  outright legs with USD 3k DV01 per order. S4 holds those outright legs at equal DV01 and uses
  their own one-tick-plus-fee stress.
- **Statistics.** Development covers 2010-06-07 through 2018-12-31. I summed trade P&L into
  zero-filled daily series on 2,204 sessions, computed Newey–West t with Bartlett lags 10 and 20,
  and kept bp per session alongside bp per executed trade. The projected validation MDE uses
  1,008 sessions, consistent with the four-year CRV-1 validation horizon, at the development
  trade rate and lag-10 long-run net variance. Effective sessions are capped at the projected
  session count. I divided daily MDE by the trades per session. [Process, sections 1 and 2c](../../../PROCESS.md).
- **Execution limits.** There are no listed spread bid/ask quotes, queue observations or depth in the
  extract. For S3 I used the decision minute's last trade as the resting-touch proxy. A buy needed a
  strictly lower low and a sell a strictly higher high in the next minute, with the same two-pack
  floor. The fill was at the proxy limit. The OHLC bar does not reveal the actual touch or queue.
  S4 starts from the same signal and deciding-bar liquidity filter. Its next-minute fills require
  prints on the two outright legs and its inventory evolves from those fills. No release-minute
  depth cost could be measured.

## Results and gates

P&L and round trips are in yield bp per trade at the prescribed USD 3k DV01 risk unit. Both
t-statistics in each cell are from daily series and shown as lag 10 / lag 20.

| H1 book | Trades | Gross | Gross t | ICS round trip | Desk round trip | ICS net | ICS net t |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pooled | 1,891 | +0.0096 | +0.65 / +0.63 | 0.2109 | 0.0885 | −0.2012 | −11.37 / −10.42 |
| FYT | 950 | −0.0225 | −1.18 / −1.12 | 0.2268 | 0.0940 | −0.2493 | −10.17 / −9.17 |
| NOB | 813 | +0.0353 | +1.48 / +1.48 | 0.2030 | 0.0838 | −0.1678 | −6.92 / −6.79 |
| BOB | 128 | +0.0850 | +2.51 / +2.40 | 0.1419 | 0.0770 | −0.0569 | −2.21 / −2.21 |

| Pooled H1 window | Trades | Gross bp/trade | Net bp/trade | Net bp/session | Gross t | Net t |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2010–12 | 690 | −0.0157 | −0.2181 | −0.2263 | −0.52 / −0.50 | −6.04 / −5.44 |
| 2013–15 | 639 | +0.0071 | −0.2030 | −0.1693 | +0.30 / +0.29 | −7.72 / −7.58 |
| 2016–18 | 562 | +0.0436 | −0.1786 | −0.1298 | +2.37 / +2.47 | −7.49 / −7.05 |
| 2010–15 | 1,329 | −0.0048 | −0.2108 | −0.1958 | −0.24 / −0.24 | −9.25 / −8.51 |
| 2010 | 189 | −0.0399 | −0.2425 | −0.3076 | −0.56 / −0.55 | −2.87 / −2.65 |
| 2011 | 337 | −0.0119 | −0.2166 | −0.2830 | −0.29 / −0.28 | −4.99 / −4.64 |
| 2012 | 164 | +0.0043 | −0.1930 | −0.1227 | +0.09 / +0.09 | −3.16 / −2.97 |
| 2013 | 168 | +0.0403 | −0.1614 | −0.1076 | +0.79 / +0.68 | −3.53 / −3.44 |
| 2014 | 151 | −0.0098 | −0.2130 | −0.1261 | −0.30 / −0.36 | −5.44 / −5.42 |
| 2015 | 320 | −0.0024 | −0.2201 | −0.2719 | −0.07 / −0.07 | −5.89 / −6.65 |
| 2016 | 299 | +0.0344 | −0.1772 | −0.2054 | +1.20 / +1.19 | −5.29 / −5.27 |
| 2017 | 149 | +0.0560 | −0.1790 | −0.1038 | +2.02 / +2.28 | −5.21 / −5.61 |
| 2018 | 114 | +0.0517 | −0.1815 | −0.0802 | +1.44 / +1.81 | −3.86 / −3.46 |

| L1 requirement | Pooled H1 observation | Result |
| --- | --- | --- |
| Net NW t ≥ 2.0 | −11.37 | Fail |
| Positive net in at least 2 of 3 sub-periods | 0 of 3 | Fail |
| Positive net in 2016–18 | −0.1786 bp/trade | Fail |
| Mean gross ≥ 3× the listed round trip | 0.046×, or +0.0096 bp against +0.6326 bp required | Fail |
| Projected validation MDE ≤ development net mean | +0.0523 bp/trade at about 865 projected trades, versus −0.2012 bp/trade | Fail |

The extract ends in 2018. The 2019–21, 2022–23 and 2024–26 regime fields are unavailable.
The 2019–22 projection gives a daily MDE of 0.0449 bp. The development MDE was 0.0354 bp
per trade. Full annual, sub-period and per-spread statistics for every rule are in
[results.json](results.json).

### Registered secondaries and execution

The six pooled secondaries use a one-sided test of positive net daily P&L with Holm across the
six lag-10 p-values. The passive entry estimates are conditional on the touch proxy.

| Variant | Trades | Gross bp/trade | Gross t | Net bp/trade | Net t | Holm p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.5 SD | 3,134 | +0.0141 | +1.20 / +1.20 | −0.1963 | −14.06 / −12.69 | 1.000 |
| 2.5 SD | 1,158 | +0.0052 | +0.23 / +0.23 | −0.2062 | −8.50 / −8.33 | 1.000 |
| Hold 30 min | 2,263 | +0.0266 | +1.72 / +1.74 | −0.1844 | −11.54 / −11.20 | 1.000 |
| Hold 120 min | 1,679 | +0.0222 | +1.02 / +0.99 | −0.1887 | −8.11 / −7.53 | 1.000 |
| Passive entry proxy | 800 | −0.1130 | −3.86 / −3.69 | −0.3231 | −8.69 / −7.83 | 1.000 |
| Equal-DV01 legs at desk-v1 | 3,267 | +0.0320 | +2.73 / +2.70 | −0.0560 | −4.93 / −4.86 | 1.000 |

H1 filled 37.4% of 5,059 submitted orders. The passive proxy filled 9.4% of 8,552
submissions. The legged strategy filled 99.7% of 3,277 submissions. Its greater fill rate and
equal-DV01 exposures change both the sample and the gross return. Charging the desk round
trip on the exact H1 gross fills would yield −0.0788 bp per trade. Entry one minute later,
with the same eligibility and hold rules, gave 1,755 fills, +0.0212 bp gross, −0.1898 bp net
and daily net t of −10.55 / −10.31. The outright one-tick stress on S4 gave −0.3589 bp net.

### Concentration and exposure

The best pooled day contributed +5.718 bp and the best event, defined as a filled signal,
contributed +4.754 bp. These were 1.5% and 1.2% of absolute cumulative net P&L, so the
percentages remain interpretable on a losing book. Removing the 19 best trades moved net
to −0.2280 bp/trade and t to −11.41 / −10.24. The pooled lag-10 t stayed between −11.61 and
−10.08 when each year was omitted in turn. BOB's best trade was 18.4% of its absolute net total.
Without its two strongest trades, BOB net fell to −0.0760 bp/trade with lag-10 t −2.35.
BOB's gross covered 0.60× its round trip and its projected MDE was
+0.0771 bp/trade against −0.0569 bp/trade in development.

The pooled empirical loadings were +0.054 bp on a 1 bp signed ZN yield move and +0.527 bp
on a 1 bp signed slope move, on 857 jointly matched trading days. For slope I used PC2
from four outright yield proxies with a trailing 250-complete-observation covariance fit
based on prior marks. The fit refreshes monthly. The residual removes each trade's parallel
DV01 mismatch using its decision-time hedge weight and the realized ZN yield move.
The level-residual result was +0.0133 bp gross, −0.1975 bp net and daily net t −10.52 / −10.01
on 1,890 matched trades. Listed ratios can leave meaningful residual duration.
The median short/long proxy DV01 ratio was 0.99 in FYT, 0.78 in NOB and 0.93 in BOB.

## Data checks and limitations

The ratio audit matched each spread symbol's expiry to both outright fronts and used simultaneous
bar closes from 08:00 to 15:00. The raw level comparison contains the prior settlement offset.
The comparable residual centers both series at the same first matched print for each
contract and date. The median absolute errors below are in listed quote points. Raw level
errors, signed comovement, sample counts, the annual distribution of ratios, daily grids and
by-year no-trade shares are in [results.json](results.json).

| Calendar year | FYT | NOB | BOB | TUF | TUT | NON |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2010 | 0.00521 | 0.01250 | 0.02083 | 0.00391 | 0.00469 | — |
| 2011 | 0.00521 | 0.01250 | 0.02083 | 0.00391 | 0.00000 | — |
| 2012 | 0.00781 | 0.01562 | 0.01875 | 0.00391 | 0.00000 | — |
| 2013 | 0.00521 | 0.01562 | 0.02083 | 0.00391 | 0.00000 | — |
| 2014 | 0.00521 | 0.01562 | 0.01042 | 0.00391 | 0.00000 | — |
| 2015 | 0.00521 | 0.01042 | 0.01786 | 0.00391 | 0.00000 | — |
| 2016 | 0.00521 | 0.01042 | 0.01562 | 0.00391 | 0.00391 | 0.01562 |
| 2017 | 0.00521 | 0.01042 | 0.01562 | 0.00313 | 0.00391 | 0.01562 |
| 2018 | 0.00521 | 0.00937 | 0.01042 | 0.00313 | 0.00391 | 0.01562 |

| Spread | Parsed short:long pack ratios | Observed grid in every covered year | No-trade minutes, selected front | No-trade minutes, any listed |
| --- | --- | --- | ---: | ---: |
| FYT | 3:2, 5:3 | 1/128, 2010–18 | 76.8% | 76.5% |
| NOB | 2:1, 3:1, 5:2, 5:3 | 1/64, 2010–18 | 78.7% | 78.5% |
| BOB | 3:2, 4:3, 5:3, 5:4, 6:5, 7:6 | 1/32, 2010–18 | 87.0% | 86.8% |
| TUF | 1:1, 4:3, 5:4, 7:6 | 1/128, 2010–18 | 92.5% | 92.4% |
| TUT | 2:1, 3:2, 5:3, 7:4, 9:5 | 1/128, 2010–18 | 99.3% | 99.2% |
| NON | 1:1 | 1/64, 2016–18 | 88.6% | 88.3% |

The no-trade denominator is scheduled minutes from 09:00 through the session cutoff, including
dates without a selected front. The selected maturity lacked one or both corresponding outright
fronts on 31 FYT, 32 NOB and 29 BOB sessions. The recorded volume counts spread packs. The OHLC bars give
limited evidence of executable size. H1 had 1,105 fills in minutes with fewer observed packs
than the modeled order. At exit,
1,234 marks used earlier prints, 325 were over five minutes old and 60 were over 15 minutes old.
The median age among stale marks was three minutes. The model's ability to flatten at the
scheduled minute is uncertain in those cases. TUT's thin data produced 118 differences between
its 09:00 grid estimate and the full-day grid. TUT was a data check only.

Reconstructing gross H1 P&L from both legs at the exact spread print minutes matched 1,889 of
1,891 trades. The listed and reconstructed P&L correlations were 0.960 in FYT, 0.976 in NOB
and 0.957 in BOB. Their median absolute differences of 0.100, 0.130 and 0.080 bp are large
relative to the gross edge. The matched upper tail of BOB trades also showed large gains in the legs.

The causality self-check corrupted all post-09:00 bars for contract selection and tick inference
across the six spread roots. For all 2,353,872 spread/session/minute decisions, the check poisoned
later same-day prices and volumes in batches by clock and compared the decision snapshots and
directions at all three thresholds. It separately poisoned the current and later sessions before
evaluating each prior-20-session SD. The repository's `assert_causal` also passed 17 corruption
and truncation cuts on the actual feature path in a controlled panel. The fill fixture verified
the next close, the 14:59 bar for a 15:00 exit, a passive touch with no trade-through, insufficient
entry volume and transaction costs against a hand calculation.

## What a second round would change

The pooled rule stops here. A new BOB or NOB card would need dated spread quotes and same-expiry
outrights with enough depth to verify entry and exit at USD 3k DV01, including the provenance of
implied orders. Its first test would pair executable spread P&L with the contemporaneous
ratio-weighted leg move, so last-trade bounce and residual duration can be separated from curve
reversion. The full-sample threshold and hold results give little reason to tune either parameter.

## Plain-language result

The listed spreads made it possible to trade the curve as a package. Prices moved back only
slightly after entry, and the modeled cost was far larger than that gain. Even BOB, which had
the largest gross reversal, lost money after costs. The pooled strategy lost money in every
period and is too weak to advance.

## Reproduction

Set `USTALPHA_DATA_DIR` to the frozen `l0b11` extract and run
`uv run --locked python research/signals/L0/codex/ics1/study.py` from the repository root.
[trials.jsonl](trials.jsonl) carries one record per candidate and development window,
with the code SHA-256, the gross edge, and the accompanying net, cost and power statistics.
