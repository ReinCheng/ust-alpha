# L0 batch screen 1

Development spans 2010-06-07 through 2018-12-31. The screen uses desk-v1 at USD 3k DV01 and a single round trip for each scored hold. The ZN H1 row decides each card. [Fixed cards](../batch_2026-12-06.md)

The 15:00 New York mark uses the 14:59 bar close or the last close in the preceding hour. Sessions without a mark are skipped. The front-only extract has no same-contract roll bridge. Adjusted price levels carry forward across the switch, volatility omits the unavailable return within its 20-mark window, and holds spanning a switch are excluded. Entries and exits use the stipulated marks. [Daily mark conventions](../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews)

Newey-West uses Bartlett weights with the hold length in marked sessions. Impulse bands are pointwise and gross from the event in each row's trade direction. The validation MDE uses five years at the card's forecast event rate, scaled by development N_eff/N, and is compared with the development net mean. The CVX-1 and RPV-1 power estimates assume higher event rates than observed in development. The sub-period gate compares net signs with the full development net sign. The largest single-day share divides the largest absolute entry-day net total by the absolute sample net total. [Aggregates and skip counts](results.json)

## CTA-1 Trend-follower signal flips

**stops at L0**. Failed rules were net Newey-West t ≥ 2.0 and validation MDE ≤ development net mean.

ZF and ZB each use their own trend flips. S1 trades the reversal from +1 to +10, covering returns ending at +2 through +10.

| Hold | Root | N | N_eff | Gross bp | Net bp | NW t | Hit rate | Validation MDE bp |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 | ZN | 130 | 123.68 | 0.42 | 0.36 | 0.87 | 51.5% | 1.09 |
| H1 | ZF | 128 | 128.00 | 0.04 | -0.00 | -0.00 | 51.6% | 0.87 |
| H1 | ZB | 123 | 123.00 | 0.14 | 0.11 | 0.40 | 49.6% | 0.73 |
| S1 | ZN | 113 | 113.00 | 1.24 | 1.18 | 1.55 | 59.3% | 3.23 |
| S1 | ZF | 113 | 113.00 | 0.70 | 0.66 | 0.97 | 51.3% | 2.85 |
| S1 | ZB | 114 | 114.00 | 1.43 | 1.40 | 2.05 | 57.0% | 2.42 |

## CVX-1 Mortgage convexity hedging

**stops at L0**. Failed rules were net Newey-West t ≥ 2.0 and validation MDE ≤ development net mean.

The first strict record requires nine prior marks without either kind of record. S1 and S2 use one- and five-session holds.

| Hold | Root | N | N_eff | Gross bp | Net bp | NW t | Hit rate | Validation MDE bp |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 | ZN | 25 | 25.00 | 0.34 | 0.29 | 0.17 | 52.0% | 1.65 |
| S1 | ZN | 26 | 26.00 | 0.70 | 0.64 | 0.79 | 65.4% | 0.83 |
| S2 | ZN | 25 | 25.00 | -0.82 | -0.88 | -0.41 | 36.0% | 2.11 |

## RPV-1 Volatility-target de-risking

**stops at L0**. Failed rules were net Newey-West t ≥ 2.0 and validation MDE ≤ development net mean.

The first upward volatility crossing requires 19 prior marks without a crossing. S1 stays short from +5 to +15, covering returns ending at +6 through +15.

| Hold | Root | N | N_eff | Gross bp | Net bp | NW t | Hit rate | Validation MDE bp |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 | ZN | 11 | 11.00 | 0.24 | 0.19 | 0.06 | 54.5% | 3.12 |
| S1 | ZN | 12 | 12.00 | -3.44 | -3.49 | -0.60 | 50.0% | 6.32 |
