# SWSP-1 development screen

## Round-trip cost

At USD 3,000 DV01 per leg, H1's GE strip costs **0.595 bp** per round trip and the complete trade costs **0.634 bp**. The strip costs 0.588–0.600 bp across H1 tickets, below one third of the gap scan's 5 bp upper plausible move. The combined cost is the sum of the strip charge and the two Treasury desk orders at the decision size. [Batch 15 cost rules](../../batch_2026-12-07_b15_slow.md) · [Gap scan](../../../../ideas/gap_scan_2026-12-07/GAP_SCAN.md)

| Candidate | GE deliveries | GE contracts per delivery | Mean strip cost (bp) | Mean combined cost (bp) |
| --- | ---: | ---: | ---: | ---: |
| H1, 5-year | 20 | 6 | 0.595 | 0.634 |
| S1, 2-year | 8 | 15 | 0.585 | 0.621 |
| S2, no inventory condition | 20 | 6 | 0.595 | 0.635 |
| S3, 30 sessions | 20 | 6 | 0.593 | 0.633 |

## Rulings recorded before calculating returns

- The signal uses the primary GE-based 15:00 swap rate less the same-date GSW par yield, as in the gap scan. A spread becomes usable at the later of the two recorded publication times. At each cutoff, use the most recent observation date then available and standardise it against the preceding 504 available observation sessions, with sample standard deviation and a full warm-up. Skip absent spread observations and carry the most recent available z-score between releases. S1 applies this rule to the 2-year tenor.
- Inventory means net nominal fixed-coupon positions. Sum the four legacy `PDPUSGCS...NOP` maturity buckets in SBP2013 and the six `PDPOSGSC-...` coupon buckets in SBN2013 and SBN2015. The total cited in the gap scan includes bills. Each latest available weekly report is compared to the preceding 52 consecutive weekly reports from its own break. Require all bucket values and all 52 weeks. An inventory position exactly at the median permits neither side. S2 removes the inventory inputs and conditioning.
- Evaluate each calendar Friday at 15:00 New York, including Fridays without a fill mark. Entry requires a joint mark at or after the Friday decision and strictly after the latest input used. The Friday mark can fill when all inputs were known earlier. A close from the Treasury minute starting at 15:00 is too late. Use the last completed minute in the 14:00 hour under PROCESS 2b.
- Each signal opens a separate ticket. H1, S1 and S2 can exit on the first post-entry joint mark when the known z-score is at least −0.25 for widening or at most +0.25 for narrowing, or on the 15th post-entry marked session. S3 holds up to 30 sessions with no z exit. Use the last joint mark before a Treasury front roll or before the first fixed GE contract's last trade date if either boundary arrives sooner. GE expires before 15:00 on its last trade date. The front roll is the panel's historical schedule, as stipulated by the card. A missing joint mark is skipped within the held contracts. A ticket whose rule calls for an exit beyond the last usable development mark is censored before scoring.
- The five-year strip is the first 20 live quarterly forward positions. S1 uses the first eight. Use the position map available by the fill mark and require a settlement and tick for every required contract. Use each date's official GE settlement as the card's 15:00 execution and marking proxy. The settlement receipt does not enter the signal. A settlement published outside development cannot supply a fill or mark. Treasury DV01 uses the library's CTD proxy on the most recently published GSW curve, held fixed from entry, under the GSW reader's ten-weekday publication rule.
- Cost ID is `desk-v1+tick-v1`. Charge two desk orders at USD 3,000 DV01 and, for each GE delivery, half the dated tick plus USD 1.25 per contract on each side. The aggregate GE leg uses 120 contracts, in equal lots of six or 15, for USD 3,000 DV01. Sum all dated delivery costs and divide by USD 3,000. Compare gross per trade with three times the mean paid round trip. Use 5 bp from the gap scan as the upper plausible move for the strip cost check.
- Book mark-to-market changes and charges on their session dates, with zero P&L on flat Treasury-marked days. Attribute trade counts and trade means to the decision date. Use the completed tickets' net sample SD and the development trade rate over the full calendar span to project four validation years, as in batch 13. For the MDE, count overlapping holding intervals as one connected episode and project that effective count at the same rate. A shared boundary without a shared holding interval does not connect episodes. Use one-sided normal p-values from the daily Newey–West t and Holm across the three registered secondaries at 5%.
- The book comparison uses the bounded EOM-1 H1 development `net_bp` sleeve stream on shared dates. The PROCESS 2c fits use same-contract ZN yield changes for level and the library's causal PCA2 on ZT, ZF and ZN for slope. The level-residual statistic subtracts the fitted level contribution while preserving the intercept. The one-bar delay diagnostic delays H1 by one eligible joint daily mark. The impulse path holds entry contracts and DV01 fixed, ends at contract boundaries and uses pointwise Newey–West bands across trades.

[Batch 15 card](../../batch_2026-12-07_b15_slow.md) · [Research process](../../../PROCESS.md) · [Batch 13](../../batch_2026-12-07_b13_stir.md) · [Gap scan](../../../../ideas/gap_scan_2026-12-07/GAP_SCAN.md#rank-1--swsp-1-dealer-inventory-conditioned-synthetic-2y5y-swap-spread-reversion-deserves-l0-screen) · [New York Fed dealer statistics](https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics) · [GSW publication convention](../../../../data_reports/gsw_curve.md)

## L0 verdict

**SWSP-1 stops at L0.** H1 earned **+0.019 bp gross and −0.615 bp net per trade** on 37 completed trades. Across 230 eligible Fridays, including 193 flat Fridays, it earned +0.003 bp gross and −0.099 bp net per Friday. Gross and net daily Newey–West t were +0.02 and −0.70, respectively, across 2,142 marked days. [Full results](results.json)

| Gate | Required | H1 result |
| --- | --- | --- |
| Daily net Newey–West t, lag 10 | At least 2.0 | Fail, −0.70 |
| Positive net by sub-period | At least two of three | Fail, one of three |
| 2016–18 net P&L | Positive | Fail, −15.950 bp total |
| Mean gross per trade | At least 3× the round trip | Fail, 0.030×, or +0.019 bp against 1.903 bp |
| Projected validation minimum detectable effect | At most the development net mean | Fail, 2.587 bp against −0.615 bp per trade |

H1's net trade standard deviation was 3.535 bp. Its 37 trades formed 16 nonoverlapping episodes. A four-year projection gives 17.27 tickets and 7.47 effective episodes, yielding a 2.587 bp MDE per trade. Counting the projected tickets at face value gives a 1.701 bp MDE. The EOM-1 H1 development sleeve correlation was **+0.0005** over 2,142 shared dates. The EOM-1 stream comes from the ledger's exit-booked sleeve series. [Ledger conventions](../../../../book/ledger.md)

## Year, sub-period and side results

Calendar totals and t statistics follow accrual dates. Trade counts and per-trade means follow Friday decision dates, so a ticket that remains open across a year boundary contributes to both calendar totals. Dashes indicate a mean or t statistic that could not be estimated.

| H1 window | Eligible Fridays | Trades | Gross / net calendar total (bp) | Gross / net per trade (bp) | Net daily t |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2010 | 0 | 0 | 0.00 / 0.00 | — | — |
| 2011 | 0 | 0 | 0.00 / 0.00 | — | — |
| 2012 | 21 | 16 | −13.23 / −22.70 | −0.35 / −0.98 | −1.73 |
| 2013 | 14 | 3 | +18.44 / +15.89 | +3.61 / +2.97 | +1.36 |
| 2014 | 38 | 0 | 0.00 / 0.00 | — | — |
| 2015 | 2 | 0 | 0.00 / 0.00 | — | — |
| 2016 | 51 | 14 | −17.13 / −26.01 | −1.22 / −1.86 | −0.98 |
| 2017 | 52 | 0 | 0.00 / 0.00 | — | — |
| 2018 | 52 | 4 | +12.62 / +10.06 | +3.16 / +2.52 | +1.13 |
| 2010–12 | 21 | 16 | −13.23 / −22.70 | −0.35 / −0.98 | −1.69 |
| 2013–15 | 54 | 3 | +18.44 / +15.89 | +3.61 / +2.97 | +1.33 |
| 2016–18 | 155 | 18 | −4.51 / −15.95 | −0.25 / −0.89 | −0.56 |
| 2010–15 | 75 | 19 | +5.21 / −6.82 | +0.27 / −0.36 | −0.44 |

| H1 side | Trades | Gross / net per trade (bp) | Net total (bp) | Net daily t |
| --- | ---: | ---: | ---: | ---: |
| Widening, long ZF | 33 | −0.361 / −0.995 | −32.83 | −1.06 |
| Narrowing, short ZF | 4 | +3.156 / +2.516 | +10.06 | +1.10 |

Total turnover was 74 Treasury order sides and 8,880 GE contract sides, or USD 444,000 per bp of absolute DV01 traded across both legs. The four narrowing trades all came in 2018. The 2013–15 profit came from three trades decided in 2013. Removing that calendar year leaves −38.65 bp in total, while removing 2016 leaves +3.25 bp. [Year, side and turnover details](results.json)

## Registered secondaries

The three secondary p-values were Holm-adjusted together. All three had negative gross and net means.

| Candidate | Trades | Gross / net per trade (bp) | Gross / net daily t | Gross / cost | Validation MDE (bp) | EOM-1 corr. | Raw p / Holm p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S1, 2-year | 29 | −0.093 / −0.714 | −0.10 / −0.71 | −0.15× | 2.898 | +0.0078 | 0.761 / 1.000 |
| S2, no inventory condition | 70 | −0.472 / −1.107 | −0.62 / −1.42 | −0.74× | 2.690 | +0.0238 | 0.922 / 1.000 |
| S3, 30 sessions | 37 | −0.489 / −1.122 | −0.37 / −0.83 | −0.77× | 3.112 | +0.0088 | 0.796 / 1.000 |

| Candidate | 2010–12 net (bp) | 2013–15 net (bp) | 2016–18 net (bp) | Widening trades / net per trade | Narrowing trades / net per trade | Best five net (bp) / signed share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| S1 | −3.50 | +5.44 | −22.64 | 16 / −1.00 | 13 / −0.37 | +16.97 / −82.0% |
| S2 | −34.30 | −28.78 | −14.43 | 57 / −1.70 | 13 / +1.47 | +36.72 / −47.4% |
| S3 | −27.69 | +24.08 | −37.89 | 33 / −1.70 | 4 / +3.64 | +22.36 / −53.9% |

Complete year, regime, turnover and concentration tables for each candidate are in the results. The four rows in the trial file carry the gross-edge register and net inference. [Full results](results.json) · [Trial records](trials.jsonl)

## Concentration, exposure and execution

- H1's best five trades contributed +26.25 bp, or −115.3% of signed net P&L on a losing total. The best trade earned +6.69 bp, or −29.4% of signed net. The best day earned +11.29 bp, or −49.6%. Dropping the best 1% of trades removes one ticket and takes net to −29.45 bp and daily t to −0.92.
- H1's ZN level beta was −0.0059 bp per bp of ZN yield change on 2,107 shared same-contract days. Removing that fitted exposure gives −0.0120 bp/day and t −0.78. The causal PCA2 slope beta was +0.0143 bp per factor bp on 1,832 days. The betas describe the level and slope sensitivity of the development P&L. [Library DV01 and PCA](../../../../../src/ustalpha/risk/dv01.py) · [Causal PCA](../../../../../src/ustalpha/risk/pca.py)
- Delaying entry by one eligible joint mark produced 37 trades, +0.133 bp gross and −0.502 bp net per trade, with net t −0.52. H1 had 22 time exits, nine exits at the last mark before the Treasury roll and six before GE expiry. The z exit never bound. Three entries waited beyond Friday, with a maximum delay of three calendar days.
- The impulse path uses the entry contracts on both sides of the entry date. Its eligible sample shrinks at rolls, expiry and missing marks. At offset +15, the mean was +1.317 bp on nine trades in 2010–15 and −0.069 bp on 13 trades in 2016–18. The dotted line shows the 15-session horizon and the shaded areas show descriptive pointwise bands. [Aggregate impulse figure](h1_impulse.png)

## Data coverage and uncertainty

- The reader retained **110,524 source rows** and the last date read was **2018-12-31**. The three Treasury roots had 2,142 C1 marks each from 366,987 eligible minute bars, with 61 sessions per root missing a mark. The 5-year signal used 2,006 available spread observations and the 2-year signal 2,008. The most recent observable H1 spread was 14 calendar days old at the median eligible Friday. The first usable H1 decision was August 10, 2012. [Swap source and availability](../../../../data_reports/swap_curve.md)
- The mid-2013 and early-2015 reporting changes each required a new 52-week warm-up. All 502 read weekly reports had complete selected coupon buckets. The four legacy buckets reconciled to the legacy total less bills and TIPS. The six later coupon buckets gave a different series from the published total less bills and separately reported floating-rate notes. The study uses the coupon fields directly. Historical release-clock estimates and revisions in the FR 2004 and GSW snapshots remain replay uncertainties. [Dealer data report](../../../../data_reports/primary_dealer.md) · [GSW vintage and timing](../../../../data_reports/gsw_curve.md)
- There were 2,100 complete entry marks in each expression. On December 31 the required GE settlement receipts fell outside the development cutoff. S1's December 21 and 28 decisions passed the entry rule but could not complete their holds within development. Of the 43,135 retained settlements for GE's first 20 forward positions, 43,134 had receipts after their same-day 15:00 mark. Settlement execution is a pricing assumption with no fill-depth evidence here. [Strip build and timing](../../../../data_reports/stir_strip.md)
- Treasury roll exits use the panel's front switches, determined from the prior full session's volume. The study follows the card's last pre-roll mark convention. The ability to anticipate each switch at that mark was unverified. Sizing uses a published-curve CTD proxy and exact DV01 normalisation, so actual CTD changes, prices available for size, and integer Treasury contract rounding remain uncertainties. [Panel roll selection](../../../../../src/ustalpha/data/reference.py) · [CME Treasury delivery grades](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html)

## Reproduction

```sh
uv run --locked python research/signals/L0/codex/b15/screen_b15_codex.py
uv run --locked pytest research/signals/L0/codex/b15/test_screen_b15_codex.py
```

The screen reproduced the JSON, trial records and impulse image byte for byte. `make format && make check` passed with 1,701 tests, including the 12 study tests. The usual network test and two tests that would read post-2018 market data were deselected. Strict mypy also passed on both study files.
