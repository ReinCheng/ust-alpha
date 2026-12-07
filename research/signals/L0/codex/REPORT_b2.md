# L0 batch 2 · Codex

Development sessions from 2010-06-07 through 2018-12-31. Returns are signed yield bp using the ZN duration proxy of 6.3 and desk-v1 at USD 3k DV01 per order. [Frozen cards](../batch_2026-12-06b.md) · [Screen and mark rules](../../PROCESS.md)

## FTQ-1

**stops at L0.** H1 missed net Newey-West t of at least 2.0, validation MDE at or below the development net mean.

| Rule | N | N_eff | Gross bp | Net bp | NW t | Net hit rate | Validation MDE bp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 | 25 | 25.0 | +1.14 | +1.09 | +0.93 | 52.0% | 3.12 |
| S1 | 24 | 24.0 | -1.08 | -1.14 | -0.53 | 50.0% | 5.72 |

H1 net means for 2010-12, 2013-15 and 2016-18 were +0.47 / +2.88 / +0.86 bp. Gross was 21.07 times the round trip. The largest entry-day share of net P&L was 52.6%. Expected validation N was 14.6 (14.6 effective).

FTQ dropped 69 joint 15:00 signal-return pairs at an ES or ZN front switch. The 20-return ZN baseline restarts at each ZN switch. S1 starts at the same next session's 15:00 mark and holds for three marked sessions.

Trade skips by roll, missing mark and development end, respectively, were H1 0/1/0 and S1 1/1/0.

## CUST-1

**stops at L0.** H1 missed net Newey-West t of at least 2.0, validation MDE at or below the development net mean.

| Rule | N | N_eff | Gross bp | Net bp | NW t | Net hit rate | Validation MDE bp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 | 111 | 111.0 | +0.20 | +0.15 | +0.14 | 53.2% | 2.91 |
| S1 | 52 | 51.6 | +0.35 | +0.30 | +0.20 | 55.8% | 3.93 |

H1 net means for 2010-12, 2013-15 and 2016-18 were -1.08 / +0.40 / +1.35 bp. Gross was 3.75 times the round trip. The largest entry-day share of net P&L was 202.1%. Expected validation N was 64.8 (64.8 effective).

CUST used pre-development custody levels to warm up the 156-week prior-quintile window and treated 237 zero levels as missing. The frozen series has weekly levels and observation dates. First-release vintages and holiday publication times are unverified under the card's Thursday 16:30 NY clock. [FRED WMTSECL1](https://fred.stlouisfed.org/series/WMTSECL1)

Trade skips by roll, missing mark and development end, respectively, were H1 4/5/0 and S1 7/3/0.

## Conventions

The 15:00 mark follows C1, using the 14:59 NY bar close or the last close in the prior hour. The 07:00 mark requires the 06:59 bar. Multi-session returns stay within the same front-contract segment. The impulse starts at the signal's 15:00 mark for FTQ and the entry Friday's 07:00 mark for CUST. Each horizon uses its available same-contract events with a pointwise 95% Newey-West band.

Newey-West lags are in trading sessions, using one for FTQ H1, three for FTQ S1 and five for the weekly CUST holds. The effective count compares ordinary and HAC variance and is capped at the trade count. The 2019-2023 MDE projects the realized development sample rate and dependence into five years at development volatility. The sign gate counts positive net means and the MDE gate compares to the development net mean. The largest day uses the largest share in the direction of the full-sample net result, which can exceed 100% if other days offset it.

[Aggregate results and impulse paths](results_b2.json) · [Trial log](trials_b2.jsonl)
