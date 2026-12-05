# SUP-1 · Codex round 1

**Reject H1 at the development gate.** The rule earned **+1.012 yield bp per month** after
desk costs during development, with Newey–West t **1.136** against the registered minimum of
1.5. Validation passed its positive-mean gate at **+2.479 bp per month** (t **2.003**).
Development also trailed the static and gross-supply curves, the two invested benchmarks.

| Window | Scored / scheduled | Gross bp/mo | Desk net bp/mo | Stress net bp/mo | Desk net USD/mo | NW lag | NW t | 95% NW interval, bp/mo | Annual Sharpe | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| Development | 103 / 103 | +1.031 | +1.012 | +0.889 | +3,037 | 4 | 1.136 | [−0.734, +2.758] | 0.437 | 50.5% |
| Validation | 47 / 48 | +2.510 | +2.479 | +2.345 | +7,437 | 3 | 2.003 | [+0.053, +4.905] | 0.838 | 55.3% |

One unit is long ZN and short ZT at USD 3,000 DV01 per leg. A yield bp of P&L on one unit
is USD 3,000. The hit rate is the share of scored months with positive desk-net P&L.

| Kill criterion | Result | Verdict |
|---|---|---|
| 1. Development mean positive and NW t ≥ 1.5 | +1.012 bp/mo, t 1.136 | Reject |
| 2. Validation mean positive | +2.479 bp/mo | Pass |
| 3. Both gates pass before blind L2 escalation | Development failed | Ineligible for L2. Holdout unspent. |

## Concentration and positioning

| Window and P&L | Best decision (bp) | Mean without best | Worst decision (bp) | Mean without worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development gross | 2010-07-30 (+27.06) | +0.776 | 2010-11-30 (−37.74) | +1.412 | [0.38, 1.71] |
| Development desk net | 2010-07-30 (+27.06) | +0.757 | 2010-11-30 (−37.83) | +1.393 | [0.35, 1.69] |
| Development stress net | 2010-07-30 (+27.06) | +0.633 | 2010-11-30 (−38.41) | +1.275 | [0.22, 1.54] |
| Validation gross | 2022-10-31 (+26.65) | +1.986 | 2022-04-29 (−21.71) | +3.037 | [1.42, 2.83] |
| Validation desk net | 2022-10-31 (+26.56) | +1.955 | 2022-04-29 (−21.80) | +3.007 | [1.40, 2.81] |
| Validation stress net | 2022-10-31 (+26.13) | +1.828 | 2022-04-29 (−22.21) | +2.879 | [1.29, 2.71] |

The absolute position averaged 0.589 units in development and 0.802 in validation. H1 spent
89.3% and 89.4% of scored months long the flattener, respectively, and the rest short.
The rule rebalanced 11 and 12 times, trading an average of 0.040 and 0.136 units per month
before rolls. It carried exposure through 68 and 32 leg rolls. Decisions in 2011 earned about
73% of aggregate development desk-net P&L. Removing those months brings development t to 0.35.

| Decision year | Months | Gross bp/mo | Desk net bp/mo | Stress net bp/mo | Desk net NW t | ZT moves under 1 bp |
|---|---:|---:|---:|---:|---:|---:|
| 2010 | 7 | −2.55 | −2.58 | −2.79 | −0.34 | 0/7 |
| 2011 | 12 | +6.33 | +6.31 | +6.16 | +3.21 | 0/12 |
| 2012 | 12 | +0.54 | +0.53 | +0.48 | +0.63 | 1/12 |
| 2013 | 12 | −0.47 | −0.48 | −0.52 | −0.43 | 1/12 |
| 2014 | 12 | −0.35 | −0.36 | −0.38 | −2.66 | 0/12 |
| 2015 | 12 | +1.04 | +1.02 | +0.88 | +0.53 | 0/12 |
| 2016 | 12 | −1.20 | −1.22 | −1.39 | −0.36 | 0/12 |
| 2017 | 12 | +2.37 | +2.35 | +2.18 | +2.15 | 0/12 |
| 2018 | 12 | +2.08 | +2.05 | +1.86 | +2.32 | 1/12 |
| 2019 | 12 | +2.48 | +2.45 | +2.31 | +1.38 | 0/12 |
| 2020 | 12 | −1.39 | −1.42 | −1.56 | −2.94 | 3/12 |
| 2021 | 12 | +4.32 | +4.30 | +4.19 | +1.66 | 3/12 |
| 2022 | 11 | +4.82 | +4.78 | +4.64 | +1.30 | 0/11 |

The final column counts absolute unweighted ZT returns under 1 yield bp over the same holding
intervals. Newey–West inference uses Bartlett weights and the registered lag
`max(floor(4(T/100)^(2/9)), 2)`. The annualised Sharpe is the monthly sample Sharpe times
√12. The leave-one-year-out t-statistics recompute both the lag and mean on the retained
months and preserve their calendar spacing. The intervals and one-sided tests use the
normal approximation.

## Benchmarks and attribution

| Window | Benchmark | Benchmark net bp/mo | Benchmark NW t | H1 minus benchmark bp/mo | Paired NW t | Paired leave-one-year-out t |
|---|---|---:|---:|---:|---:|---:|
| Development | Zero | 0.000 | Undefined | +1.012 | +1.136 | [0.35, 1.69] |
| Development | Static curve | +1.156 | +1.416 | −0.144 | −0.316 | [−0.72, +0.60] |
| Development | Gross-supply curve | +1.839 | +1.507 | −0.827 | −1.026 | [−1.55, −0.37] |
| Validation | Zero | 0.000 | Undefined | +2.479 | +2.003 | [1.40, 2.81] |
| Validation | Static curve | +1.072 | +1.006 | +1.407 | +1.693 | [0.76, 2.40] |
| Validation | Gross-supply curve | +0.963 | +0.600 | +1.516 | +1.444 | [1.17, 1.58] |

The static benchmark holds the development mean absolute H1 weight of 0.589 throughout both
windows. Its development result is retrospective by construction. The two invested benchmarks
use the same execution marks and cost accounting as H1. Development H1 trails gross supply in
every leave-one-year-out comparison. Validation H1 takes 0.802 units of average absolute exposure
against the static 0.589 and gross-supply 0.668, so the paired validation gains include a change
in directional exposure. The benchmark comparisons are descriptive under the registration.
`results.json` includes extrema, means without them and yearly results for each benchmark and
paired spread.

The supply decomposition is exact. Private supply growth is the 12-month change in gross
TYE/GDP minus the 12-month change in SOMA TYE/GDP. The gross component incorporates net issuance,
duration changes and the GDP denominator.

| Window | Mean private growth, pp of GDP | Gross component | SOMA component | SOMA share of absolute component moves | Months with offsetting components |
|---|---:|---:|---:|---:|---:|
| Development | +1.396 | +1.909 | −0.514 | 41.5% | 51.5% |
| Validation | +1.708 | +3.522 | −1.814 | 38.4% | 68.1% |

The absolute share divides summed absolute SOMA contributions by the sum of both components'
absolute contributions. The signed SOMA share of summed private growth is −36.8% in development
and −106.2% in validation, reflecting the offset against a larger gross contribution.
The H1–POL-1 position correlation is unresolved because the extract lacks EPU. The registered
development threshold for merging the exposures is 0.5.

## Secondary family

| Development test | Net bp/mo | NW t | One-sided p | Holm p | Leave-one-year-out NW t |
|---|---:|---:|---:|---:|---:|
| S1 ZN outright | +1.327 | +0.862 | 0.194 | 0.583 | [+0.05, +1.20] |
| S2 Private supply level | +1.963 | +1.416 | 0.078 | 0.330 | [+0.58, +1.79] |
| S3 Negative bill-share change | +0.679 | +0.844 | 0.199 | 0.583 | [−0.24, +1.47] |
| S4 Long ZB, short ZF | −0.198 | −0.260 | 0.602 | 0.602 | [−0.90, +0.58] |
| S5 Gross supply change | +1.839 | +1.507 | 0.066 | 0.330 | [+0.58, +2.01] |

All five tests scored 103 development months. S2 held a full long unit in every month, explaining
its identical t-statistic to the scaled static benchmark. S5 clears 1.5 on its raw development t
and has Holm p of 0.330. The six hypothesis variants are H1 and S1–S5. The ledger also records the
static benchmark, for seven distinct logged IDs. H1's deflated Sharpe probabilities across all
seven logged rules are 0.642 in development and 0.851 in validation. Across the six hypothesis
variants they are 0.647 and 0.853. Both calculations use dispersion of development monthly Sharpe
ratios. The moment-based deflation is descriptive with serially dependent monthly returns.

## Implementation and data checks

- The frozen extract, `[sup1]` windows and pre-registration including Amendment 1
  govern the replay. The study uses each previous-month MSPD statement's release timestamp and
  checks SOMA and GSW availability by publication and GDP quarter eligibility. The July 2004
  statement gives the first 12-month change, used at the August 2004 decision. H1 divides that
  change by the expanding sample standard deviation of at least 36 earlier changes. S2 centers
  the level on its earlier expanding mean. S3 replaces the supply ratio with private bill share,
  keeps the 12-month change and reverses the sign. The variants share the ±1 clip and the 0.25
  unit rebalance threshold. [SUP-1 pre-registration](../README.md)
- The decision clock is the last weekday trading session in each month from the extract. The
  mark is the 14:59 New York bar close or the last close from 14:00–14:59. An unmarked month-end
  keeps its scheduled decision and trades at the next common C1 mark. The preceding position
  carries through the missing mark. The decisions dated 2010-12-31, 2013-11-29, 2014-11-28,
  2019-11-29, 2020-02-28, 2020-06-30 and 2021-05-31 filled late. ZT used an in-hour fallback on
  2017-05-26 and 2018-11-30. Each root had 96 weekdays without a usable C1 mark. These sessions
  are listed in `results.json`. The calendar's Sunday 2018-08-05 label was outside the weekday
  mark clock. [Shared C1 conventions](../../PROCESS.md)
- Each leg's return sums daily same-contract simple price returns multiplied by `10,000 / D`.
  The old contract is marked and closed at the last common mark before its volume-front switch.
  The new contract starts its return path at the same clock mark. If a decision coincides with
  a roll, the carried units roll first and the target change trades in the new contract. The
  registered `desk-v1` routine is evaluated at USD 3,000 DV01. Every rebalance pays by absolute
  change and every leg roll pays for both orders. `tick-v1` charges half a round trip per order
  using the traded contract's marked DV01, its dated outright tick and the registered fee. All
  selected closes agree with the date-aware tick grid, including the January 2019 ZT tick change.
- Dates and windows follow the scheduled decision. The December 2018 decision is a development
  observation whose exit is in January 2019. Positions carry across the sample boundary. The
  December 30, 2022 decision's next monthly exit falls outside the extract, so it is the one
  excluded month. The replay values final inventory at the December mark and books charges on
  scored decisions and intervening rolls.
- The known-answer ledger exercises the 15:00 boundary, fallback, missing mark, roll, reversal
  and separate costs. The causal audit covers all 151 decision cuts. At each cut it corrupts
  every later OHLC bar, with eligibility based on the bar's completion time, and every unpublished
  supply payload. The audit verifies earlier marks and the four dynamic signals and position
  paths. It covers 1,225,259,046 future bar-row and cutoff pairs and 11,325 unpublished supply
  row and cutoff pairs. A separate event-by-event replay matched all 150 H1 monthly positions,
  gross P&L, both cost-adjusted series and both window t-statistics.
- The volume-front schedule is supplied by the extract and fixed during price corruption. Its
  designation of the next day's front uses full-session volume, while the registration rolls
  at the preceding 15:00. For both ZT and ZN the incoming contract had yet to lead session
  volume at that mark on 7 of 50 rolls. That timing is an execution approximation. The
  underlying signals and unit targets use the supply release clock.
  [Reference construction](../../../../src/ustalpha/data/reference.py)
- Publication dates are modeled. GSW and GDP use the extract's latest vintages with release
  lags, so revisions can affect historical exposures. The fitted GSW curve at MSPD publication
  is the explicit Amendment 1 convention. The supply build also flags a June 2012 bill detail
  discrepancy of about USD 25 billion against the unmatured subtotal. S3 inherits the frozen
  funded-detail series for that month. [Supply data report](../../../data_reports/sup1_supply.md)

The no-mark execution policy, the S3 transform, roll-before-rebalance ordering and the terminal
mark are the implementation choices where the registration leaves operational details open.
Section 1.7 defines the positive position as a flattener. It gains when long-end yields fall
relative to front-end yields. That sign determines the replay and the reading of the flattening
episodes described in Section 6.

## Comparison with Greenwood and Vayanos

Greenwood and Vayanos (2014) study maturity-weighted Treasury debt relative to GDP and report
that greater supply predicts higher one-year excess bond returns, with stronger effects at
longer maturities. The pre-registration records their estimate of +259 bp of one-year long-bond
return for a one-standard-deviation increase in supply over 1952–2007. SUP-1 uses 12-month
growth of ex-SOMA duration supply, a one-month holding period, and DV01-neutral futures P&L
from 2010–2022. The registered paper estimate is in bond return units and cannot be mapped
directly to this monthly curve result. S1 moves closer to the outright exposure and still
has a monthly horizon. S2 moves closer to a supply-level predictor and saturates its position
cap. The development interval [−0.734, +2.758] bp per month is wide given the small number
of distinct supply regimes. The rejection concerns this implementation of the monthly rule.
[Greenwood and Vayanos, *Bond Supply and Excess Bond Returns*](https://personal.lse.ac.uk/vayanos/Papers/BSEBR_RFS14.pdf)

## Round 2

The failed development gate leaves H1 ineligible for escalation. If a follow-up is registered,
I would replay a predetermined roll clock with real-time GDP and GSW vintages first. A separate
test of the paper's mechanism would pre-register a longer-horizon outright excess-return target
and a static benchmark, with a sample sized for the overlap and the number of distinct supply
regimes. S5's isolated raw t and the positive validation contrast provide little basis for
choosing a new specification on these windows.

## Plain language

The strategy buys longer Treasury futures and sells shorter ones when investors outside the
Fed have more interest-rate exposure to absorb. It made money on average after costs in both
periods. In the earlier period, a steady curve position and a rule using total supply both
made more, and much of the strategy's gain came from decisions in one year. The later period
was better for the signal, but the earlier evidence fell short of the hurdle set before the test.

## Reproduce

Run from the worktree root with `USTALPHA_DATA_DIR` pointing at the frozen SUP-1 extract.

```sh
uv run --locked python research/signals/SUP-1/codex/study.py
```

The script writes `results.json` and `trials.jsonl` next to itself. The results record the
pre-registration SHA-256 and each trial metric records the script SHA-256. The historical
`research/trials.csv` index remains in the maintainer's intake and closeout scope.
