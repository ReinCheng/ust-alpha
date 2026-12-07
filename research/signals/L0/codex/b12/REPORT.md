# Batch 12 development screen

## Design and pre-mortem

AUCRV-1 needs temporary supply pressure in the auctioned maturity to reach the futures' deliverable
baskets. It should lose when dealers hedge across maturities, when the auction is absorbed before
the entry, or when the futures' cheapest-to-deliver issue moves independently of the new cash bond.
The 2010–15 zero-rate period can suppress front-end moves. In the 2016–18 hiking period, shifts in
the policy path can mask a small relative-value concession.

EVCRV-1 needs the early curve move to overshoot. It should lose when a release changes the expected
policy path and the move persists, or when the reversal is over by the 08:36 entry bar. Near the zero
bound, small front-end moves can make longer-maturity repricing dominate the signal. In the hiking
period, persistent repricing of the front end is a direct risk to the fade.

I ran J3 and J4 on the frozen 2010-06-07 through 2018-12-31 development extract. The H1 and four
secondaries for each card follow the registered clocks, roots and directions. The auction literature
describes pressure in cash notes. The FOMC paper describes repricing after policy announcements over
a longer horizon. Those are the mechanisms this screen translates to the specified futures trades.
[Batch 12 cards](../../batch_2026-12-07_b12_clocks.md), [Lou, Yan and Zhang](https://doi.org/10.1093/rfs/hht034),
[New York Fed Staff Report 1188](https://doi.org/10.59576/sr.1188),
[Brooks, Katz and Lustig](https://www.nber.org/papers/w25127).

### Implementation choices

- **Bar labels.** The named New York minutes are the start labels of the extract's 1-minute bars.
  Prices become available at the next minute boundary in UTC. The 13:01 and 15:00 auction labels
  therefore fill at 13:02 and 15:01 ET. The scheduled competitive close serves as the auction
  event clock. The release decision is available at 08:36 ET and the 08:36 bar fills at 08:37 ET.
  Each endpoint requires the exact
  paired closes. These are event-specific fills. The daily 15:00 mark elsewhere in PROCESS 2b
  has its own definition. [Batch clock rule](../../batch_2026-12-07_b12_clocks.md),
  [PROCESS](../../../PROCESS.md).
- **Auction universe.** I applied the exact `security_term` field, retained exact-term reopenings,
  and used the ZN roll calendar for the next session in Sb. Sb alone holds across a scheduled
  session break, as registered. A change in either dated front contract invalidates the order.
  Sd trades TN against ZF solely for 10-year auctions in the TN era. The 2016-01-11 cutoff is inclusive.
- **Release universe.** The threshold requires 40 complete, strictly prior calendar events on the
  same pair. An absent signal stays in its calendar slot and makes that threshold unavailable.
  The no-size-filter variant still needs a nonzero observed move. The NFP/CPI secondary restricts
  the trades and retains the H1 threshold built from all BLS dates. The 5s30s secondary uses ZB
  against ZF as specified.
- **Units and costs.** A leg's long return is \(10^4(P_{exit}/P_{entry}-1)/D\), in yield-equivalent bp.
  Gross is the signed difference of the two leg returns. Each leg carries USD 3k DV01 and pays
  one `desk-v1` order on entry and one on exit. Stress substitutes one tick plus USD 2.50 per
  contract per leg round trip. The stress uses the historical ZT grid and the repo specs for the
  other roots, checked against the dated front's OHLC grid. Gross and net use the same fills.
- **Inference and power.** All headline means weight filled trades equally. Newey–West uses five
  Bartlett lags in trade order. Holm adjusts the four one-sided desk-net tests within each card.
  The validation MDE projects four years at the full development-window trade rate and applies
  PROCESS's \(2s/\sqrt{N}\) convention to the development net standard deviation. The JSON also
  gives the normal approximation for 80% power at two-sided 5%. Both are projections from
  development data. The period sign gate uses desk-net means.

## Results

**Both H1 rules fail at L0.** All P&L below is yield bp per trade per USD 3k DV01 per leg.

| H1 | Trades | Gross | Gross NW t | Desk net | Net NW t | Stress net | Gross / desk round trip | Validation MDE | L0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| AUCRV-1 pooled | 263 | +0.068 | +1.54 | −0.018 | −0.40 | −0.428 | 0.80× | 0.144 | Fail |
| EVCRV-1 2s10s | 45 | +0.392 | +2.09 | +0.302 | +1.61 | −0.269 | 4.34× | 0.802 | Fail |

| H1 gate | AUCRV-1 | EVCRV-1 |
|---|---|---|
| Desk-net NW t ≥ 2.0 | Fail | Fail |
| Positive in at least two sub-periods, including 2016–18 | Fail, 1 of 3 | Pass, 3 of 3 |
| Gross ≥ 3× the desk round trip | Fail | Pass |
| Projected validation MDE ≤ development desk net | Fail, 123 projected trades | Fail, 21 projected trades |

**AUCRV-1 in plain language.** Buying the auctioned maturity and selling its neighbor recovered a
little after the result on average. The move fell short of the two-leg trading cost. The 5-year
auctions contributed most of the positive edge. Across all auction maturities, the trade lost money
after costs and showed some exposure to outright 10-year yield moves.

**EVCRV-1 in plain language.** Fading the initial curve move after a release earned enough gross to
clear the desk-cost multiple on the trades the rule could take. Missing minute bars left only 45
trades with the required history. A handful of winners accounted for much of the profit, and the
one-tick stress put the average trade in the red. The sample is too small to establish that the
reversal pays reliably.

### H1 by period

| Period | AUCRV-1 n | Gross | Desk net | Net t | EVCRV-1 n | Gross | Desk net | Net t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2010–12 | 79 | +0.064 | −0.022 | −0.19 | 24 | +0.445 | +0.355 | +1.17 |
| 2013–15 | 92 | +0.000 | −0.085 | −1.21 | 11 | +0.448 | +0.358 | +0.93 |
| 2016–18 | 92 | +0.140 | +0.054 | +1.43 | 10 | +0.203 | +0.113 | +0.57 |
| 2010–15 | 171 | +0.030 | −0.056 | −0.87 | 35 | +0.446 | +0.356 | +1.54 |

| Year | AUCRV-1 n | Gross | Desk net | EVCRV-1 n | Gross | Desk net |
|---|---:|---:|---:|---:|---:|---:|
| 2010, partial | 18 | −0.307 | −0.393 | 0 | — | — |
| 2011 | 31 | +0.106 | +0.020 | 16 | +0.482 | +0.392 |
| 2012 | 30 | +0.243 | +0.158 | 8 | +0.370 | +0.280 |
| 2013 | 30 | −0.015 | −0.101 | 0 | — | — |
| 2014 | 31 | +0.039 | −0.047 | 0 | — | — |
| 2015 | 31 | −0.023 | −0.108 | 11 | +0.448 | +0.358 |
| 2016 | 31 | +0.134 | +0.048 | 7 | +0.327 | +0.237 |
| 2017 | 30 | +0.174 | +0.088 | 0 | — | — |
| 2018 | 31 | +0.113 | +0.027 | 3 | −0.088 | −0.178 |

### H1 by auction tenor and release type

| Card | Event | Trades | Gross | Desk net | Net t |
|---|---|---:|---:|---:|---:|
| AUCRV-1 | 2-year, ZT/ZF | 98 | −0.059 | −0.135 | −1.76 |
| AUCRV-1 | 5-year, ZF/ZN | 97 | +0.240 | +0.146 | +2.14 |
| AUCRV-1 | 10-year, ZN/ZF | 34 | −0.134 | −0.228 | −3.03 |
| AUCRV-1 | 30-year, ZB/ZN | 34 | +0.149 | +0.065 | +0.29 |
| EVCRV-1 | CPI | 8 | +0.617 | +0.527 | +0.75 |
| EVCRV-1 | Employment Cost Index | 2 | −1.382 | −1.472 | — |
| EVCRV-1 | Employment Situation (NFP) | 17 | +0.695 | +0.604 | +1.42 |
| EVCRV-1 | PPI | 9 | −0.216 | −0.306 | −1.84 |
| EVCRV-1 | Import and Export Price Indexes | 9 | +0.622 | +0.532 | +2.02 |

A dash denotes insufficient observations for the statistic. H1 tenor and release slices are
concentration diagnostics. Each L1 decision uses its pooled registered H1.

### Registered secondaries

| Card | Secondary | Trades | Gross | Gross t | Desk net | Net t | Stress net | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| AUCRV-1 | Sa, short before the auction | 256 | −0.003 | −0.04 | −0.089 | −1.49 | −0.495 | 1.000 |
| AUCRV-1 | Sb, exit next session at 10:00 | 262 | +0.194 | +2.28 | +0.108 | +1.27 | −0.302 | 0.409 |
| AUCRV-1 | Sc, 10- and 30-year only | 68 | +0.007 | +0.08 | −0.082 | −0.85 | −0.396 | 1.000 |
| AUCRV-1 | Sd, 10-year with TN | 12 | −0.310 | −1.97 | −0.391 | −2.49 | −0.678 | 1.000 |
| EVCRV-1 | Sa, exit at 11:30 | 38 | +0.332 | +1.31 | +0.242 | +0.96 | −0.328 | 0.338 |
| EVCRV-1 | Sb, 5s30s | 148 | −0.043 | −0.40 | −0.112 | −1.06 | −0.396 | 0.855 |
| EVCRV-1 | Sc, all nonzero moves | 382 | +0.183 | +2.74 | +0.092 | +1.39 | −0.482 | 0.275 |
| EVCRV-1 | Sd, NFP and CPI | 25 | +0.670 | +1.72 | +0.580 | +1.49 | +0.010 | 0.275 |

All eight Holm p-values exceed 0.05. The overnight auction trade and the NFP/CPI release slice had
positive desk net. The first lost under stress, and the second barely covered stress on 25 trades.

### Impulse, concentration and exposure

![AUCRV-1 mean gross yield bp around entry and exit](aucrv-1_impulse.png)

AUCRV-1's pooled path averaged +0.047 bp after 15 minutes, then hovered near zero from 75 to 105
minutes before reaching +0.068 bp at the registered exit.

![EVCRV-1 mean gross yield bp around entry and exit](evcrv-1_impulse.png)

EVCRV-1's pooled path averaged +0.570 bp after 30 minutes on 44 trades and +0.392 bp at the exit on
45. Both plots use signed gross returns relative to entry, with pointwise 95% NW bands. The exact
exit is shown alongside 15-minute marks. Each point counts filled trades with both exact bars
available, on the original contracts. Pre-entry marks are conditional on the eventual trade.
The overnight secondary aligns its first segment to entry and its next-session segment to exit.

| H1 concentration | AUCRV-1 | EVCRV-1 |
|---|---:|---:|
| Top five as share of signed total net | −212% | 143% |
| Top five as share of winning-trade net | 14% | 52% |
| Best day / event share of signed total net | −48% / −48% | 38% / 38% |
| Without highest-net year | 2012 removed, −0.040 bp, t −0.84 | 2011 removed, +0.252 bp, t +1.41 |
| Without best 1% of trades, rounded up | 3 removed, −0.042 bp, t −0.90 | 1 removed, +0.193 bp, t +1.22 |

AUCRV-1's signed shares have a negative denominator because total net was negative. EVCRV-1's top
five exceeded total net because losses offset part of their contribution. The JSON contains all
leave-one-year-out results for each variant.

| H1 exposure or execution check | AUCRV-1 | EVCRV-1 |
|---|---:|---:|
| Joint regression n | 252 | 45 |
| Level beta, per bp of ZN yield change | +0.185 | −0.001 |
| Slope beta, per bp of rolling PCA2 | +0.152 | +0.159 |
| Level-residual desk net, full level coverage | +0.014 bp, t +0.32 | +0.302 bp, t +1.61 |
| Entry one bar later, matched n | 258 | 44 |
| Matched desk net at registered entry / delayed entry | −0.022 / −0.031 bp | +0.293 / +0.221 bp |

PCA2 uses ZT, ZF, ZN and ZB changes from the named 10:00 to 14:00 bars, fitted on the prior 120
sessions with a minimum of 60 complete sessions. The slope sign is oriented toward a rising long
end relative to the short end. The level-only residual removes the fitted ZN beta while retaining
  the intercept. These are descriptive trade-window regressions. AUCRV-1 retained level
exposure under proxy DV01 matching. EVCRV-1's gross edge was smaller in 2016–18 and shrank with a
one-bar entry delay on the same trades.

## Data problems and verification

- The exact auction filter produced 265 events against the card's planning count of about 400.
  Eleven reopenings carried exact selected terms. Another 136 nominal 13:00 10- and 30-year
  reopening rows carried 9-year or 29-year remaining-term labels and fell outside the exact filter.
  AUCRV-1 H1 lost two entries. The overnight rule lost two entries and one exit. Zero attempted
  trades in the registered variants crossed a front roll.
- The BLS calendar supplied 445 unique dates. H1 lacked a paired signal on 27 dates, including
  26 absent ZT bars at 08:35. Eight paired moves were zero. Among dates with nonzero signals,
  39 fell in the initial 40-event warm-up, 281 lacked a complete history afterward, and 44 fell
  below the median. Of 46 orders, 45 filled. Sparse ZT bars made entire 40-event windows unusable,
  leaving zero H1 fills in 2010, 2013, 2014 and 2017. This shortfall dominates EVCRV-1's power.
- OHLCV closes proxy execution at the named minutes. Measuring the release- or auction-minute
  spread and depth would require quote data. The supplied stress is a scenario, and the fixed
  duration proxies leave basis and hedge-ratio risk. The tick check matched the minimum observed
  session grid throughout the four pooled roots. One TN session traded on a coarser observed grid.
- The replay compared both release curves, their medians and both direction columns at all 975
  decision cutoffs, including 445 release decisions and 530 calendar-only auction clocks. Each
  replay changed every strictly later loaded close and contract key. Across the replay, 9,833,824
  distinct bars were changed. A separate DuckDB bar lookup and matrix-form HAC calculation
  reproduced the trade counts, gross, desk net, stress and t for all ten registered variants.
  The synthetic tests also cover exact bars, signs, the next-session rule and the rolling median.

## What a new round would change

**AUCRV-1.** Freeze a calendar with a verified original-tenor field and an explicit treatment of
reopenings. Check the cash auctioned issue's concession against the futures expression and specify
a matched non-auction clock before measuring returns. The gross shortfall and the stress result make
a further search over entry and exit times a low priority.

**EVCRV-1.** First measure whether a synchronized quote extract can recover 40 complete prior events
without changing the signal. If coverage remains inadequate, register a separate missing-event
policy and a minimum realized trade count before scoring. Check the release-minute spread and test
whether CPI and NFP have enough independent events for a dedicated confirmation. The 25-trade
secondary is a planning input for power.

## Reproduce

Run from the worktree root with `USTALPHA_DATA_DIR` set to the frozen `l0b11` extract.

```sh
uv run --locked python research/signals/L0/codex/b12/study.py
uv run --locked pytest research/signals/L0/codex/b12/test_study.py
```

[Results](results.json) records all breakdowns and impulse points. [Trial records](trials.jsonl)
contain one development row per registered variant and four H1 auction-tenor slices. Each row
carries gross mean as its primary metric, plus gross t, gross/cost and the desk-net statistics.

The four generated files reproduced byte for byte under two hash seeds. The repository validator
accepted all 14 records appended to a scratch copy of the L0 ledger. Offline
`make format && make check` passed with 1,690 tests passed, one local-data test skipped and one
network test deselected. Pytest included the eight study tests. Ruff excluded the other screener's
directory to honor the brief's isolation rule.
