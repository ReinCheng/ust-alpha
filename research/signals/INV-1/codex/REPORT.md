# INV-1 · Dealer inventory compensation after coupon settlement

**H1 fails both Round 1 gates.** The five-session long ZN rule earned +0.009 bp per hold in
development with a Newey–West t of 0.018. Validation lost 0.800 bp per hold. Under the registered
tick-and-fee stress, both windows had negative mean P&L.

## Registered results

Returns are yield-equivalent bp per USD 3,000 DV01 at the held weight. Positive returns are gains
to a long. Dollar P&L multiplies this return by USD 3,000 per bp. The yearly dollar figure divides
total cohort P&L by elapsed calendar years in the declared window.

| H1 sample | Clusters | Holds | Mean w | Gross bp/hold | Desk net bp/hold | Stress net bp/hold | Desk net NW t (lag) | Net hit rate | Daily net Sharpe | Net USD/hold | Net USD/year |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 207 | 182 | 0.566 | +0.039 | +0.009 | −0.089 | +0.018 (4) | 51.1% | +0.007 | +26 | +546 |
| Validation | 97 | 94 | 0.666 | −0.764 | −0.800 | −0.911 | −0.971 (3) | 42.6% | −0.484 | −2,401 | −56,420 |

The 95% Newey–West intervals for desk net P&L were [−0.949, +0.967] bp in development and
[−2.437, +0.836] bp in validation. At the observed development standard error of 0.486 bp, a mean
of about +0.728 bp would have cleared the registered t threshold. The intervals leave room for
an effect smaller than the study could reliably detect.

| Sample | Mid-month clusters / holds | Month-end clusters / holds | Other clusters / holds | Warm-up | Overlap | Too short | Data drops |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 103 / 91 | 100 / 88 | 4 / 3 | 24 | 1 | 0 | 0 |
| Validation | 48 / 48 | 47 / 45 | 2 / 1 | 0 | 1 | 2 | 0 |

With overlap and EOM-1 skips counted as zero after warm-up, desk net was +0.009 bp across 183
eligible development clusters and −0.776 bp across 97 eligible validation clusters.

All 276 completed H1 holds lasted five marked sessions. The overlap skips were 2015-11-05 and
2021-12-06. The EOM-1 cutoff left fewer than two sessions for the 2019-06-26 and 2020-06-30
clusters. The first trade was 2011-06-15. The 2018-12-31 settlement trade belongs to development
and completes on 2019-01-08 under the registered settlement-date assignment.

### Placebo and concentration

| Sample | Placebo holds | Placebo desk net bp/hold | Placebo NW t | H1 less placebo bp/hold | Welch t | Two-sided p |
|---|---:|---:|---:|---:|---:|---:|
| Development | 166 | +0.279 | +0.368 | −0.270 | −0.280 | 0.779 |
| Validation | 78 | −1.864 | −1.348 | +1.063 | +0.632 | 0.529 |

The registered placebo held at unit weight for five marked sessions after a clean entry week.
Later weeks can contain settlements or EOM-1 sessions. In development, 109 placebo holds shared
return intervals with H1 and 49 reached a later EOM-1 window. The validation counts were 62 and
24. One development placebo also overlapped another after its anchor shifted to the next
available mark. The Welch
calculation is therefore descriptive. The validation gap also compares a weighted long with a
full-weight long during a period of negative placebo returns.

| Desk net series | Best anchor and bp | Mean excluding best | Worst anchor and bp | Mean excluding worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development H1 | 2011-09-15, +18.849 | −0.096 | 2013-06-17, −30.953 | +0.180 | [−0.986, +0.427] |
| Validation H1 | 2020-03-02, +27.471 | −1.104 | 2021-12-31, −18.221 | −0.613 | [−1.350, −0.231] |
| Development placebo | 2011-03-09, +30.394 | +0.097 | 2012-03-07, −29.898 | +0.462 | [−0.114, +1.277] |
| Validation placebo | 2022-11-09, +40.910 | −2.419 | 2022-06-08, −39.105 | −1.380 | [−1.872, +0.047] |

The development H1 mean falls below zero when its best hold is omitted. Validation remains
negative after removing its worst hold and after omitting any one year. The H1-minus-placebo
leave-one-year-out Welch t ranges are [−0.904, +0.049] and [−0.175, +1.185], respectively.

| H1 settlement year | Sample | Holds | Desk net bp/hold | Total desk net USD |
|---|---|---:|---:|---:|
| 2010 | Development | 0 | — | 0 |
| 2011 | Development | 13 | +5.571 | +217,281 |
| 2012 | Development | 25 | −1.077 | −80,799 |
| 2013 | Development | 24 | −1.266 | −91,130 |
| 2014 | Development | 24 | −0.304 | −21,878 |
| 2015 | Development | 24 | +0.635 | +45,732 |
| 2016 | Development | 23 | −0.005 | −343 |
| 2017 | Development | 24 | +0.366 | +26,330 |
| 2018 | Development | 25 | −1.207 | −90,511 |
| 2019 | Validation | 24 | +0.932 | +67,096 |
| 2020 | Validation | 23 | −0.685 | −47,282 |
| 2021 | Validation | 24 | −0.926 | −66,655 |
| 2022 | Validation | 23 | −2.592 | −178,843 |

### Six secondary tests

All six tests use development. The p-values test for a positive desk-net mean using the
hold-order Newey–West t and a Student reference with \(n-1\) degrees of freedom. Holm adjusts
across the six secondaries. Best and worst values and their omission means are in bp per hold.

| Variant | Holds | Net bp/hold | NW t | One-sided p | Holm p | Best / omit best | Worst / omit worst | Leave-one-year-out t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S1 Total accepted | 182 | +0.016 | +0.030 | 0.488 | 1.000 | +19.705 / −0.093 | −29.584 / +0.179 | [−0.803, +0.488] |
| S2 Tenor-matched | 182 | −0.089 | −0.279 | 0.610 | 1.000 | +11.572 / −0.153 | −17.276 / +0.006 | [−1.282, +0.167] |
| S3 Three sessions | 183 | −0.428 | −1.020 | 0.846 | 1.000 | +14.171 / −0.508 | −20.355 / −0.318 | [−2.200, −0.104] |
| S4 Mid-month | 91 | −0.140 | −0.200 | 0.579 | 1.000 | +18.849 / −0.351 | −30.953 / +0.202 | [−0.742, +0.149] |
| S5 Month-end | 88 | +0.171 | +0.291 | 0.386 | 1.000 | +18.788 / −0.043 | −10.664 / +0.295 | [−0.862, +0.771] |
| S6 Excluding FOMC | 153 | −0.044 | −0.103 | 0.541 | 1.000 | +18.788 / −0.168 | −15.444 / +0.057 | [−0.919, +0.439] |

The development deflated Sharpe probability is 0.264 for H1 and ranges from 0.033 to 0.352
across the six secondaries. It uses the cross-candidate standard deviation of the seven
unannualized net Sharpes on the same development daily grid, with flat sessions and the cohort's
closing marks. The probability is descriptive given dependence among returns and candidates.
Per-year means, dated extremes and omission results for each secondary are in the results file.
The trial log has eight candidate IDs, including the descriptive placebo, and 20 metric records
covering ten candidate-window evaluations. The Sharpe adjustment counts the seven tested rules.

### Kill criteria

1. **Development failed.** Desk net was positive at +0.009 bp per hold and t = 0.018 fell short
   of 1.5.
2. **Validation failed.** Desk net was −0.800 bp per hold against the positive-mean requirement.
3. **L1 to L2 was inapplicable.** The prerequisite gates failed. The 2023–2026 holdout remains
   unscored.

## Implementation and conventions

- I used fixed-coupon nominal notes and bonds, including reopenings, and retained auctions only
  when their auction date preceded their issue date. The cluster inventory weights primary-dealer
  allotment by the registered tenor duration divided by 6.3. Each settlement uses the median of
  earlier clusters starting on 2010-06-07, including clusters that were skipped by the trading
  rule. The 24-cluster warm-up and the formula \(w=\min(I_s/\operatorname{median}_{u<s}I_u,1.5)/1.5\)
  are unchanged. [Treasury FiscalData auction dataset](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)
- The C1 mark is the last completed bar in the 14:00–14:59 New York interval for the dated
  contract. The clock uses marked sessions, with the previous marked session for a settlement
  without its own mark. EOM-1's third-to-last trading day comes from its greater-than-300-bar
  session rule. INV-1 closes by the preceding marked session and can enter at the month-end
  15:00 boundary where EOM-1 exits. An entry at an existing INV-1 exit is allowed. Gross P&L sums
  the daily terms \(10^4(P_t/P_{t-1}-1)/D\), with both marks in the same dated contract and
  each term scaled by the held weight.
  [Shared conventions](../../PROCESS.md) · [EOM-1 definition](../../EOM-1/README.md)
- The desk charge is two orders per hold using the fixed USD 3,000 DV01 lookup, scaled by the
  position weight. In S2 this is applied separately to each leg. The stress uses one tick of the
  effective entry contract plus USD 2.50 per contract round trip, using the entry mark for the
  conversion to yield bp. Tick identity uses instrument ID, symbol and live session date.
  The roll accounting follows the registered two-order charge, including for the one development
  placebo that rolled during its hold. H1 had zero rolls inside its holds.
  [Registered assumptions](../README.md)
- To resolve the secondary-rule timing, I used each root's share of raw primary-dealer allotment
  for the S2 legs and retained duration weighting for total cluster size. S4 and S5 replay
  their eligible clusters with the full historical normalization. S6 omits completed H1 holds
  with a statement dated after entry and through exit, assuming release before the session's
  15:00 mark for boundary dates. This dropped 29 development holds and preserves the H1 overlap
  decisions. The available calendar includes unscheduled statements, making S6 a retrospective
  sensitivity. [Federal Reserve FOMC calendars](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)
- For the placebo I used Monday–Sunday weeks, excluded weeks touching either boundary date of
  the EOM-1 window, and assigned the window by the Wednesday anchor. The five-session horizon
  applies after any move to the next available mark. For all reported Sharpe ratios, daily P&L
  includes zeros while flat, daily mark-to-market while exposed, and costs on entry and exit.
  The annualization is \(\sqrt{252}\). The date grid includes the closing marks of each cohort.
  These are implementation conventions for details the registration leaves open. The sample
  windows, registered variants and gates were used as written.

## Data and causal audit

The manifest and bars matched for all four roots. The extract has 3,238 sessions and the roots
share the same 3,141 C1-marked sessions. The other 97 sessions are listed in the results. ZT fell
back from 14:59 twice, on 2017-05-26 and 2018-11-30. Two settlements lacked their own C1 mark.
The 2010-12-31 cluster used 2010-12-30 during warm-up and the 2020-06-30 cluster used 2020-06-29
and fell inside EOM-1's window. In both cases the latest component auction preceded the
substituted entry date. Every used tick definition matched on all three identifiers and each
required mark-to-mark pair used one dated contract.

At each of the 3,141 marks for each root, the OHLC audit replaced the full suffix of still
unavailable bar prices and regenerated the available mark values from their source rows.
Across 304 settlement cutoffs, 318,577 auction-row perturbations tried to move same-day and
future auctions into the current cluster while changing their terms and allotments. The
perturbations preserved the auction-date availability field. The clusters, expanding sizes
and position plans through each cutoff matched exactly. Synthetic checks cover the 15:00-start
bar, the roll gap, stress at a roll mark, entry and exit costs, overlap, EOM truncation and
right-edge censoring. An independent reconstruction matched the gross and desk net P&L of all
276 H1 and 244 placebo holds, including four HAC checks against statsmodels.

The extract defines its roll schedule from full-session volume. On seven ZN roll dates the
incoming contract trailed or tied the outgoing contract in volume available at the mandated
15:00 mark. The affected dates for all four roots are in the results. No H1 or placebo hold
entered or rolled on the seven flagged ZN dates. Twenty development H1 holds opened directly
in the incoming contract at an unflagged roll mark. The causality checks take the supplied
roll metadata as fixed. A live version would need a roll schedule available by the entry
clock. [Extract roll construction](../../../../src/ustalpha/data/reference.py)

## Comparison with Fleming, Nguyen, and Rosenberg

The authors use weekly cash Treasury data from 1990–2020 and report positive next-week excess
returns following issuance-driven dealer inventory increases, with weaker compensation after
the financial crisis. The local evidence notes quote 3.23 bp of next-week 10-year note excess
return per USD 1 billion of issuance-driven inventory. Table 7 was unavailable in the offline
inputs, so I could not verify the column normalization or whether that inventory billion is
measured in par or duration-weighted units. I have used no numeric mapping from the coefficient
to H1. [New York Fed Staff Report 299](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr299.pdf) · [Local evidence summary](../../QUEUE_proposal_2026-12-04.md)

INV-1 tests settlement-timed positions in outright ZN after 2010, using auction allotment as a
proxy for inventory and applying trading costs. The paper models weekly cash-note excess
returns against an issuance-driven component of dealer position changes. Its longer sample,
different outcome and different inventory measure limit comparisons of magnitudes. H1 gives
little evidence of a tradable compensation premium under this futures rule.

## Round 2

If the review reopens the question, I would register a single exposure-matched control with the
same position weight and holding length, comparable month and event timing, and no shared
return intervals. I would use paired inference and retain the original H1 rule and the sealed
holdout. That design would help distinguish the settlement effect from the impact of carrying
less duration in a falling Treasury market.

## In plain language

The strategy buys Treasury futures after new notes and bonds settle and buys more when dealers
take an unusually large share. Over the first window its gains were close to zero after costs.
It lost money in the later window, and the six planned variations gave no clear evidence of a
repeatable gain. Those results reject this trading rule. A smaller dealer inventory premium
could still be present in cash Treasuries.

Run from the repository root with the frozen extract selected by `USTALPHA_DATA_DIR`. The
replay writes the results, hold ledgers and trial records. [Results](results.json) · [Trial log](trials.jsonl)

```sh
uv run --locked python research/signals/INV-1/codex/study.py
```
