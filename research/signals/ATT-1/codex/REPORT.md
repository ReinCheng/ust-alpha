# ATT-1 · Pre-release attention after BLS releases

## Round 2

**Reject R2-04.** The low-attention ZN fade ranked first by development desk-net Newey–West t.
It passed the development gate and lost money in validation at both cost assumptions. The
rule fades a large 08:30–08:35 release reaction on low-attention mornings, entering at 15:00
New York on T+1 and exiting at 15:00 on T+5, subject to the registered early roll close.
The holdout remains reserved.

Results use USD 3k DV01 per order. Eligible-event means include flats at zero. The t-statistics
use completed trades in chronological event order.

| Window | Eligible events | Trades | Desk net bp/event | Desk net bp/trade | NW t | Stress bp/event | Stress bp/trade | Stress NW t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 279 | 35 | +0.262 | +2.09 | +2.18 | +0.241 | +1.92 | +2.00 |
| Validation | 179 | 25 | −0.039 | −0.28 | −0.21 | −0.065 | −0.46 | −0.34 |

All ten declarations cleared the 20-trade minimum. Selection used development returns
through 2018. The 2019–2023 validation results were scored after the pick. The unfiltered
ZN parent had development t +0.33 and validation net −0.48 bp per trade. Its T+3 exit made
+0.79 bp per trade in validation with development t +0.05. The CPI-only fade also passed
the development gate (t +1.65) and lost 0.16 bp per trade in validation. Neither of the two
development passes cleared validation. [Declaration](round2_declared.json) · [All trial results](round2.json)

R2-04's one-sided development Holm p was 0.147. Its deflated Sharpe probabilities were
0.787 across the ten Round 2 trials and 0.543 across all 24 trials. The latter family uses
the 14 originally scored Round 1 cells plus Round 2. Both benchmarks use development
Sharpe dispersion. Sparse, overlapping trades make these per-trade Sharpe diagnostics
approximate. The development desk-net t ranged from +1.75 to +3.29 on single-trade deletions.
Validation reached a mean of +0.34 bp per trade after deleting its worst trade, with a
maximum leave-one-out t of +0.26. [Results](round2.json)

### Round 1 under convention C1

C1 takes the last 20 sessions before each event with positive 06:00–08:25 volume and no
08:30 BLS release of any type. It reproduces every Round 1 primary attention value and
trade in this extract. The side-by-side figures use desk net at USD 3k DV01 per order.

| Rule | Window | Original eligible / trades | C1 eligible / trades | Original net bp/event | C1 net bp/event | Original net bp/trade (NW t) | C1 net bp/trade (NW t) |
|---|---|---:|---:|---:|---:|---:|---:|
| H1 | Development | 279 / 43 | 279 / 43 | +0.044 | +0.044 | +0.28 (+0.21) | +0.28 (+0.21) |
| H1 | Validation | 179 / 29 | 179 / 29 | −0.440 | −0.440 | −2.72 (−1.45) | −2.72 (−1.45) |
| H2 | Development | 279 / 35 | 279 / 35 | −0.332 | −0.332 | −2.65 (−1.80) | −2.65 (−1.80) |
| H2 | Validation | 179 / 25 | 179 / 25 | −0.107 | −0.107 | −0.76 (−0.35) | −0.76 (−0.35) |

The September 14, 2011 H1 trade still qualifies. Its 20 positive-volume controls span
August 10 to September 12. Its attention ratio was 1.306 against a high cutoff of 1.246.
The absolute reaction was 1.908 bp against a large-move cutoff of 1.878 bp. The source of
the difference documented in the Round 1 review remains open. Both primary rules still
fail the development and validation gates. [Round 1 review](../review_r1.md) · [C1 comparison](round2.json)

### Timing and verification

The low-attention filter uses C1 and the prior-event 30th percentile. The policy variants
use target-range change announcements published by the named entry time, over the preceding
six calendar months. The benchmark histories pool CPI, payrolls and PPI on each root before
applying release or regime filters. [Federal Reserve target history](https://www.federalreserve.gov/monetarypolicy/openmarket.htm) ·
[Repository FOMC statement calendar](../../../../configs/calendars/fomc_events.csv)

An independent event-by-event replay matched all 1,595 Round 2 trades, desk and stress means,
Newey–West t-statistics, Holm p-values and deflated Sharpe calculations. The shortened trades
all used May 28, 2015 exits ahead of scheduled first notice on May 29. The selected rule had
one development entry and two development exits marked at earlier closes, 105–120 minutes
old under the registered fallback. All 25 validation trades used named-minute opens. These
are bar-mark returns with limited evidence of executable fills on early-close sessions.
[Runner](round2.py) · [Results](round2.json)

Run from the repo root with `USTALPHA_DATA_DIR` set to the permitted extract.

```sh
uv run --locked python research/signals/ATT-1/codex/round2.py
```

## Round 1

**Reject H1 and H2.** The high-attention fade made 0.28 bp per trade in development with a
Newey–West t of 0.21. It lost 2.72 bp per trade in validation. The low-attention follow lost money
in both windows. All 12 secondary cells fell short of the development t hurdle. The holdout remains
reserved for Claude.

## Implementation

I ran the two primary rules and all 12 development-only secondary rules on the permitted
extract. Development covers June 7, 2010 through 2018 and validation covers 2019 through
2023. The registration fingerprint is
`7eb217909028f8af1605c8556a5ba00cd415e6fabe937f03631520b5a924d0a2`.
The 14 strategy cells are recorded individually in the results for the central trial ledger.
CPI, payrolls, year, regime and stress are diagnostics of the registered cells. I scored zero
exploratory rules. [Pre-registration](../README.md) · [Results and trade ledger](results.json)

- I collapsed the scheduled 08:30 New York Employment Situation, CPI and PPI rows to one
  event per date. The control pool excludes every 08:30 BLS date, including import prices and
  ECI. The expanded-calendar secondary also includes those two releases in the event history.
  [BLS Employment Situation archive](https://www.bls.gov/bls/news-release/empsit.htm) ·
  [CPI archive](https://www.bls.gov/bls/news-release/cpi.htm) ·
  [PPI archive](https://www.bls.gov/bls/news-release/ppi.htm)
- Attention uses the sum of selected-contract volume in bars starting at 06:00 through
  08:24, divided by the median of the preceding 20 non-release sessions. Each expanding
  cutoff uses at least 24 earlier observations of its own input. High attention is at or
  above the prior 70th percentile and low attention is at or below the prior 30th percentile.
  The variance alternative sums squared log changes between successive observed closes
  wholly within the morning window. The ZF and ZB alternatives substitute the root in the
  features and the traded leg.
- The reaction is the 08:29 close to the 08:35 open. A positive reaction is a rise in yields.
  I divided minus the entry-relative return in price bps by fixed duration, 6.3 for ZN,
  4.1 for ZF and 13.5 for ZB. A large reaction is at or above the prior median absolute move.
  A positive position in the ledger means short the futures price. [Duration convention](../../GK-112/README.md)
- H1 fades a large reaction in the high attention tail from T+1 at 15:00 to T+5 at 15:00.
  H2 follows a large reaction in the low attention tail from T at 08:45 to T+5 at 15:00.
  Each scheduled mark uses the named minute's open or the last same-session close
  available by that minute. I used the extract's prior-volume front and switched to its
  second contract from first notice. An intervening switch closes the trade at the
  preceding session's 15:00 mark. Under the literal rule a roll immediately after an
  afternoon entry can produce a costed round trip at the same mark. The actual exit
  determines any window reassignment. No primary event moved across a window boundary.
  [Extract construction](../../../../scripts/study_extract_att1.py) ·
  [CME delivery process](https://www.cmegroup.com/trading/interest-rates/files/us-treasury-futures-delivery-process.pdf)
- Each trade has two desk-cost orders at USD 3k DV01 per order. Stress prices the same trades
  with a separate total round-trip cost of one outright tick plus USD 2.50 per contract.
  I used the entry mark and fixed duration for the contract DV01 proxy, with continuous
  sizing in DV01. Overlapping trades retain separate returns. [Outright contract specifications](../../../../src/ustalpha/units.py)
- Newey–West uses Bartlett weights on chronological trades within each window and the lag
  `max(floor(4*(T/100)^(2/9)), 4)`. One-sided p-values use the normal tail of the HAC t.
  Holm adjusts the 12 secondary cells together and the two primary cells within each
  window. Deflated Sharpe uses per-trade desk-net Sharpes, their dispersion across all 14
  development cells, and the full trial count. The same development hurdle is carried
  into validation. The Sharpe calculation is an approximate diagnostic with sparse,
  overlapping trades. The pre-registered gates use the HAC t and the mean.
  [Statistics implementation](../../../../.claude/skills/quant-alpha-research/scripts/qar.py)

The implementation removes the stray Sunday print described below. I kept January and
February 2022 as a descriptive transition bin because the registered ranges leave those
months open. Those conventions apply to both H1 and H2. An eligible event has computable
inputs, thresholds and a trade path with both marks. Its return is zero when the rule goes
flat. Trade statistics use completed trades.

## Primary results and kill criteria

Returns are yield bp. Net USD is per trade at USD 3k DV01 per order. The net median and hit
rate are per trade. Best and worst dates identify the release day.

| Rule | Window | Events | Eligible | Trades | Net bp/event | Gross bp/trade | Net bp/trade | Stress bp/trade | Net USD | NW t | Median | Hit rate | DSR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | Development | 308 | 279 | 43 | +0.044 | +0.34 | +0.28 | +0.11 | +854 | +0.21 | −1.20 | 46.5% | 0.0580 |
| H1 | Validation | 180 | 179 | 29 | −0.440 | −2.66 | −2.72 | −2.90 | −8,153 | −1.45 | −1.19 | 41.4% | 0.0047 |
| H2 | Development | 308 | 279 | 35 | −0.332 | −2.59 | −2.65 | −2.82 | −7,946 | −1.80 | −3.39 | 37.1% | 0.0008 |
| H2 | Validation | 180 | 179 | 25 | −0.107 | −0.71 | −0.76 | −0.95 | −2,290 | −0.35 | +1.82 | 56.0% | 0.0493 |

| Rule | Window | Best date, then mean without it (bp) | Worst date, then mean without it (bp) | Leave-one-out t range |
|---|---|---|---|---|
| H1 | Development | 2014-12-05 +16.65 → −0.10 | 2011-09-14 −15.57 → +0.66 | −0.08 to +0.48 |
| H1 | Validation | 2023-05-11 +20.79 → −3.56 | 2023-10-12 −33.90 → −1.60 | −1.98 to −0.98 |
| H2 | Development | 2015-03-13 +18.47 → −3.27 | 2013-12-17 −16.61 → −2.24 | −2.29 to −1.52 |
| H2 | Validation | 2022-06-03 +22.14 → −1.72 | 2023-12-12 −28.80 → +0.40 | −0.79 to +0.21 |

| Kill criterion | H1 verdict | H2 verdict |
|---|---|---|
| 1. Development requires positive mean and NW t ≥ 1.5 | **Reject.** Positive mean, t 0.21. | **Reject.** Negative mean and t −1.80. |
| 2. Validation requires positive mean | **Reject.** −2.72 bp per trade. | **Reject.** −0.76 bp per trade. |
| 3. Holdout requires passes at both earlier gates | Ineligible. | Ineligible. |

The best H1 development trade accounts for the positive mean. Its validation mean is negative
after dropping any one trade. H2's positive validation median and 56% hit rate coexist with a
negative mean. Dropping the worst trade flips the mean barely above zero, with t no higher
than 0.21 under any single deletion.

## Registered secondary family

Development only. Gross, net and stress are bp per trade. The first net column includes
eligible flat events. Adjusted p-values refer to the positive desk-net alternative.

| ID and change | Trades | Net bp/event | Gross | Net | Stress | NW t | Raw p | Holm p | DSR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S01 H1 variance | 33 | −0.174 | −1.42 | −1.47 | −1.64 | −0.95 | 0.829 | 1.000 | 0.006 |
| S02 H2 variance | 40 | −0.171 | −1.14 | −1.19 | −1.36 | −1.00 | 0.841 | 1.000 | 0.006 |
| S03 H1 80th percentile | 28 | +0.013 | +0.18 | +0.13 | −0.05 | +0.09 | 0.464 | 1.000 | 0.087 |
| S04 H2 20th percentile | 25 | −0.227 | −2.48 | −2.53 | −2.70 | −1.36 | 0.914 | 1.000 | 0.006 |
| S05 H1 exits T+3 | 43 | +0.106 | +0.74 | +0.69 | +0.51 | +0.92 | 0.178 | 1.000 | 0.140 |
| S06 H1 enters 15:00 T | 43 | +0.230 | +1.55 | +1.49 | +1.32 | +0.90 | 0.183 | 1.000 | 0.173 |
| S07 H1 adds imports and ECI | 54 | +0.100 | +0.82 | +0.77 | +0.60 | +0.58 | 0.282 | 1.000 | 0.087 |
| S08 H2 adds imports and ECI | 52 | −0.174 | −1.34 | −1.39 | −1.56 | −1.01 | 0.844 | 1.000 | 0.002 |
| S09 H1 ZF | 50 | −0.009 | −0.01 | −0.05 | −0.22 | −0.04 | 0.515 | 1.000 | 0.024 |
| S10 H2 ZF | 31 | −0.326 | −2.89 | −2.93 | −3.10 | −2.29 | 0.989 | 1.000 | 0.001 |
| S11 H1 ZB | 37 | −0.072 | −0.52 | −0.55 | −0.69 | −0.40 | 0.656 | 1.000 | 0.021 |
| S12 H2 ZB | 46 | −0.294 | −1.76 | −1.79 | −1.92 | −1.46 | 0.928 | 1.000 | 0.001 |

| ID | Best date, then mean without it (bp) | Worst date, then mean without it (bp) | Leave-one-out t range |
|---|---|---|---|
| S01 | 2011-08-05 +15.96 → −2.02 | 2013-06-14 −37.45 → −0.35 | −1.40 to −0.31 |
| S02 | 2014-04-04 +20.68 → −1.75 | 2012-11-02 −17.85 → −0.77 | −1.78 to −0.59 |
| S03 | 2011-08-05 +15.96 → −0.46 | 2015-05-08 −14.13 → +0.65 | −0.35 to +0.43 |
| S04 | 2015-03-13 +18.47 → −3.41 | 2013-12-17 −16.61 → −1.95 | −1.88 to −0.96 |
| S05 | 2011-08-05 +18.46 → +0.26 | 2011-09-14 −13.08 → +1.01 | +0.31 to +1.34 |
| S06 | 2011-08-05 +35.48 → +0.68 | 2013-08-15 −15.47 → +1.90 | +0.40 to +1.22 |
| S07 | 2014-12-05 +16.65 → +0.47 | 2011-09-14 −15.57 → +1.08 | +0.34 to +0.82 |
| S08 | 2011-07-29 +23.52 → −1.88 | 2013-12-17 −16.61 → −1.09 | −1.54 to −0.79 |
| S09 | 2011-08-05 +14.88 → −0.36 | 2013-06-14 −35.66 → +0.68 | −0.25 to +0.60 |
| S10 | 2015-03-13 +19.50 → −3.68 | 2016-03-16 −19.19 → −2.39 | −2.71 to −1.74 |
| S11 | 2012-09-07 +19.72 → −1.11 | 2012-03-09 −21.12 → +0.03 | −0.81 to +0.02 |
| S12 | 2015-03-13 +19.81 → −2.26 | 2012-11-02 −20.26 → −1.37 | −2.00 to −1.12 |

The earlier exit had the highest secondary t, 0.92. The earlier entry had the highest
mean, 1.49 bp per trade. Both have Holm p = 1.00 and neither reaches t = 1.5 under any
single deletion. ZF and ZB produce negative means for both directions.

## Release cohorts and the literature

The cohort figures use the full registered BLS decision rule and then filter by release
type. Net is bp per trade. CPI and payrolls remain diagnostic subsets.

| Rule | Window | Release | Trades | Net | NW t | Best date, then mean without it (bp) | Worst date, then mean without it (bp) | Leave-one-out t |
|---|---|---|---:|---:|---:|---|---|---|
| H1 | Development | CPI | 11 | −1.37 | −0.88 | 2015-06-18 +12.29 → −2.73 | 2013-08-15 −9.18 → −0.58 | −3.22 to −0.32 |
| H1 | Development | Payrolls | 29 | +1.18 | +0.80 | 2014-12-05 +16.65 → +0.63 | 2015-05-08 −14.13 → +1.73 | +0.42 to +1.12 |
| H1 | Validation | CPI | 10 | −4.62 | −1.32 | 2022-03-10 +20.04 → −7.36 | 2023-10-12 −33.90 → −1.36 | −2.49 to −0.82 |
| H1 | Validation | Payrolls | 10 | −3.10 | −0.86 | 2020-06-05 +16.56 → −5.28 | 2023-07-07 −20.14 → −1.21 | −2.09 to −0.40 |
| H2 | Development | CPI | 12 | −6.81 | −4.82 | 2011-04-15 +9.07 → −8.26 | 2013-12-17 −16.61 → −5.92 | −8.33 to −3.06 |
| H2 | Development | Payrolls | 15 | −0.46 | −0.24 | 2015-02-06 +12.99 → −1.42 | 2015-04-03 −13.23 → +0.45 | −0.70 to +0.26 |
| H2 | Validation | CPI | 10 | −2.57 | −0.61 | 2021-12-10 +11.37 → −4.12 | 2023-12-12 −28.80 → +0.35 | −1.04 to +0.15 |
| H2 | Validation | Payrolls | 10 | +1.23 | +0.36 | 2022-06-03 +22.14 → −1.10 | 2022-03-04 −27.92 → +4.46 | −0.28 to +1.68 |

The supplied summary of Kroner (FEDS 2025-022) describes high news attention amplifying
the initial move, then reversing over days 2–8, with weaker evidence of drift at low
attention. ATT-1 finds little support for trading either pattern using futures activity.
The tests differ in attention proxy, tail cutoffs, release universe and horizon. ATT-1
conditions on the size and sign of an immediate futures move in place of the paper's
news-surprise design. Those differences limit what the trade results say about the
paper's mechanism. [Supplied literature summary](../../../lit/gemini_app/attention_2026-12-03.md)

The supplied summary of Benamar, Foucault and Vega (RFS 2021) describes a stronger
initial move at high attention and little evidence of multi-day payroll reversal or
drift. The payroll subset offers no stable direction across windows. The H1 mean flips
from positive to negative and the H2 validation t is 0.36. This is consistent with a
lack of dependable multi-day payroll P&L here. Paper details are attributed to the
supplied unverified literature summary. [Supplied literature summary](../../../lit/gemini_app/attention_2026-12-03.md)

## Regimes and years

The split uses event dates and keeps development and validation apart. The hiking and
plateau observations here end in December 2023. The post-September 2024 regime has zero
observations in this extract.

| Rule | Window | Regime | Trades | Net bp/trade | NW t | Best date, then mean without it (bp) | Worst date, then mean without it (bp) | Leave-one-out t |
|---|---|---|---:|---:|---:|---|---|---|
| H1 | Development | 2010–2015 | 29 | +0.48 | +0.36 | 2014-12-05 +16.65 → −0.10 | 2011-09-14 −15.57 → +1.05 | −0.09 to +0.76 |
| H2 | Development | 2010–2015 | 24 | −1.31 | −0.76 | 2015-03-13 +18.47 → −2.17 | 2013-12-17 −16.61 → −0.64 | −1.21 to −0.41 |
| H1 | Development | 2016–2018 | 14 | −0.12 | −0.05 | 2016-01-08 +13.38 → −1.16 | 2017-09-14 −8.69 → +0.54 | −0.56 to +0.23 |
| H2 | Development | 2016–2018 | 11 | −5.57 | −4.79 | 2018-11-02 +3.51 → −6.48 | 2016-03-16 −14.18 → −4.71 | −5.62 to −2.91 |
| H1 | Validation | 2019–2021 | 12 | +0.09 | +0.07 | 2020-06-05 +16.56 → −1.41 | 2019-11-01 −14.60 → +1.43 | −1.15 to +1.18 |
| H2 | Validation | 2019–2021 | 10 | +0.19 | +0.06 | 2021-12-10 +11.37 → −1.05 | 2020-04-09 −8.67 → +1.18 | −0.43 to +0.40 |
| H1 | Validation | Jan–Feb 2022 | 0 | — | — | — | — | — |
| H2 | Validation | Jan–Feb 2022 | 1 | +7.56 | — | 2022-02-04 +7.56 → — | 2022-02-04 +7.56 → — | — |
| H1 | Validation | Mar 2022–Dec 2023 | 17 | −4.70 | −1.84 | 2023-05-11 +20.79 → −6.29 | 2023-10-12 −33.90 → −2.87 | −2.73 to −1.14 |
| H2 | Validation | Mar 2022–Dec 2023 | 14 | −2.04 | −0.60 | 2022-06-03 +22.14 → −3.90 | 2023-12-12 −28.80 → +0.02 | −1.08 to +0.01 |

The 2010–2015 fade was near flat after removing its best trade. During the 2019–2021
portion of validation both means were close to zero. Both fell during the hiking and
plateau regime. The 2023 net means were −6.22 bp for H1 over 13 trades and −6.26 bp for
H2 over six. Annual summaries carry the full concentration, coverage and both cost
views in `by_year`. Short samples can produce unstable yearly t-statistics. [Annual results](results.json)

## Data and verification

- The extract has 3,495 usable session dates after removing the Sunday 2018-08-05
  pseudo-session, whose only ZN bar started at 17:59 New York. Counting it would have
  shifted the prior payroll event's T+1 and inserted an empty morning into the control
  pool. The first session, 2010-06-07, lacks an assigned front. Both primary rules
  lost 27 development events to absent inputs or expanding warm-up.
- Three calendar releases lack a session in the extract. The 2014-10-03 payroll release
  is a documented vendor gap. The other dates are 2017-04-14 and 2020-04-10 CPI, both
  Good Fridays. The study leaves those returns unavailable. No completed primary trade
  crosses the documented October 2014 gap. Early MDP 2 OHLCV can include spread-leg
  prints, which can distort the older volume attention proxy.
  [Repository data quality notes](../../../../configs/data_quality.csv)
- The first-notice override applied on 30 ZN sessions, 24 ZF sessions and 30 ZB
  sessions. Two development H2 trades shortened on the known FND schedule, for the
  2015-02-26 and 2015-05-22 releases. The February trade closed at 15:00 on its
  entry date and the May trade closed on May 28. For a switch driven by the prior
  session's final volume, the registered 15:00 pre-roll mark can precede confirmation
  of the switch. That timing limits how literally the backtest can be executed.
- All measured reactions had both named price inputs. Five completed ZN trades used
  an earlier close for an order mark. H1 entered on 2015-01-19, 2016-01-18 and
  2017-09-04 using closes 120 minutes old. H2 exited on 2013-12-24 and 2014-11-27
  using closes 105 and 120 minutes old. These are marks under the registered fallback.
  The extract supports bar-price P&L, with no quote or depth evidence for the fills.
- I corrupted all four prices on 1,445,706 bars starting after 08:35 New York on BLS
  dates and the high, low and close on all 2,455 bars starting exactly at 08:35. Both
  contract roles in all three scored roots were included. Attention, reactions, prior
  cutoffs and positions were identical for all 14 cells. The repository causality
  harness also checked corruption, truncation and input purity on the event inputs.
  Synthetic checks cover DST, both reaction endpoints, the morning cutoff, the
  control pool, round-trip signs and units, and a roll at a window boundary.
- A separate ZN replay reconciled all 132 primary trades, including dates, positions,
  same-contract exits and normalized P&L. An intercept-only HAC regression independently
  reproduced the primary Newey–West t values. [Reproducible study](study.py)

Run from the repo root with `USTALPHA_DATA_DIR` set to the permitted extract.

```sh
uv run --locked python research/signals/ATT-1/codex/study.py
```

## What I would change

The main research question is whether volume distinguishes information demand from
risk transfer before a release. A fresh test would pre-register a direct, time-stamped
attention measure and a real-time surprise series. I would match on release type and
surprise magnitude before comparing high- and low-attention paths, and keep CPI and
payrolls distinct from the start. I would also set an executable early-close mark and
an announced roll schedule in advance. The registered timing alternatives remain too
weak to justify using the reserved window to select one.

## In plain language

I looked at unusually busy and unusually quiet Treasury futures mornings before
government reports. After a big move on a busy morning, I tested whether betting on a
reversal over the following week paid. On a quiet morning, I tested whether betting
that the move would continue paid. The reversal made a little in the earlier period
because of one standout day and lost money later. The continuation lost money in
both periods. Neither rule earned a test on the reserved data.
