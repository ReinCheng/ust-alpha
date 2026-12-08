# L0 batch 24, rule R3: BILLSR3-1/H1/z175 on the recent window 2023-2024 (Claude agent P)

Run `claude-r1-20261208`, sample `recent` (2023-01-01 to 2024-12-31), read once. Cost ID `desk-v1+tick-v1`.

The rule is the batch-20 E5 file, imported byte for byte: rulings R1-R9, E5-1 to E5-8, and amendment R3a (bill EOD prices are T+1). Its sha256 `f7dc98a6…37b58` is checked at import. Only its readers and calendars are pointed at the new window. Script sha256 `26437ff1…9405e`.

**Verdict: fails.** Three of the five tests fail: net without the best five days, gross ≥ 3× round trip, and cost stress. The rule is closed until the sealed 2025+ years.

## Rulings for this window (written before any 2023-2024 return)
- **W1 Window.** Entries only from 2023-01-03. By R9, no entry whose latest possible exit falls after 2024-12-31. Statistics use the 501 sessions of 2023-2024 (flat sessions count as zero).
- **W2 Input lookback, for inputs only.** The 60-observation z needs each bill's own spread history. No trade, return or statistic is computed before 2023. Inputs read before 2023:
  - FedInvest bill prices from 2022-01-03;
  - SR3 and SR1 strip partitions for 2022 (first trade date 2022-01-03);
  - SOFR and EFFR fixings from the validation sample (first fixing read 2021-01-04; only 2022+ is used);
  - every auction up to 2024-12-30, as in batch 20, for outstanding amounts and net issuance.
- **W3 Settlement calendar.** The batch-20 holiday list covers 2018-2021 only. This run uses the FedInvest operating calendar: closures are weekdays with no FedInvest price, plus 2025-01-01, which is needed only to settle 2024-12-31 trades.
  - On 2018-2020 this construction equals the development holiday list exactly.
  - In 2022-2024 it equals the rule calendar except three days FedInvest priced: 2023-04-07 and 2024-03-29 (Good Friday) and 2023-11-10 (Veterans Day observed). These are treated as sessions.
- **W4 Early closes.** The 2023-2024 dates in `cashrv.windows`, plus the two priced Good Fridays as noon closes. That they were noon closes is my recollection of SIFMA's recommendation, not checked. Treating them as early closes only removes entries and moves exits, so it is the conservative side.
- **W5 EOM-1 correlation.** Daily net against the EOM-1 ledger stream on common 2023-2024 sessions.
- **W6 Test (batch 24).**
  - Daily net mean > 0 with floored t ≥ 1.0 (SE = max(iid, NW 10, NW 21)).
  - Net positive in 2023 and in 2024.
  - Net without the five best days > 0.
  - Gross ≥ 3× the round trip.
  - Cost stress net > 0 (desk-v1 × 2, SR3 at 1.5 ticks, longs at SOFR + 10 bp).

## Last date read
- FedInvest prices: 2024-12-31.
- Auctions: 2024-12-30.
- SR3 strip: 2024-12-31.
- SR1 strip: 2024-12-31.
- SOFR/EFFR: 2024-12-30.
- EOM-1 stream: 2024-12-31.
- ZN/ZT marks: recent sample only.

Nothing dated 2025 or later was read.

## Round trips (stated before returns; bp of the 3k entry DV01 per trade)
- Cash leg: 0.030 bp. SR3 leg: 0.944 bp. Total: 0.974 bp.
- Nominal cash round trip at 3k (2-year bucket): 0.034 bp.
- No cash order fell outside the cost table's fitted size range.

## Results

| item | value |
|---|---|
| trades | 16 (2023: 4, 2024: 12); mean hold 11.6 sessions; hit rate 69% |
| gross / net per trade | 2.88 / 1.90 bp |
| daily mean net | 0.061 bp, about USD 182/day at 3k DV01 |
| floored SE | 0.052 bp (the iid SE binds) |

| test | number | result |
|---|---|---|
| net > 0, floored t ≥ 1.0 | t = 1.17 | pass |
| net positive in 2023 and 2024 | 2023: +3.1 bp total (4 trades, 0.77 bp each); 2024: +27.4 bp total (12 trades, 2.28 bp each) | pass |
| net without the best five days > 0 | −0.32 bp (the best five days are 101% of total net) | **fail** |
| gross ≥ 3× round trip | 2.95× | **fail** |
| cost stress > 0 | −0.009 bp/day (−0.27 bp per trade) | **fail** |

## Legs, concentration, exposure and other diagnostics
- **Legs:** bill +0.72 bp per trade, SR3 hedge +2.16 bp per trade. Most of the gross came from the hedge leg. The daily correlation of the two legs is −0.65.
- **Concentration:**
  - The best day is 26% of net; the best trade is 29%.
  - Without the best 1% of trades, net is 1.45 bp per trade.
  - 2024 gives 90% of total net.
- **Exposure:** 0.10 bp per bp of ZN and 0.12 bp per bp of ZT. Net t after removing it: 0.92 (ZN), 0.81 (ZT).
- **Correlation with EOM-1:** −0.14 on 500 common sessions.
- **Exits:** 13 by z (net +2.98 bp each), 3 at 20 sessions (−2.77 bp each).
- **Delay and session one (reported, not gated):** 16 delayed trades with gross +3.25 bp per trade; session-one share 0.20.
- **Cost variants:**
  - Desk-only stress: +0.047 bp/day.
  - Funding-only stress: +0.005 bp/day.
  - Half-tick SR3 cost: net t 1.42.

  Neither cost stress alone turns net negative; together they do.
- **Mechanism paths:**
  - The spread rises about 7 bp in the 10 sessions before entry, then falls back about 6-8 bp over 20 sessions.
  - Mean cumulative gross on a fixed 20-session hold climbs steadily to about +5 bp by session 13, then holds.
- **Funnel:**
  - 8,985 eligible bill-days have a spread, but only 2,159 have the 60-observation z.
  - Net issuance was positive on 73% of days.
  - 40 signal bill-days lead to 16 trades.
  - Eligible spreads: 10th percentile −12.7 bp, median −3.2 bp, 90th percentile +2.2 bp.

## Doubts
1. **Too few trades.** 16 trades, again limited by the per-bill 60-observation z. That rule is frozen, so the window cannot say much either way.
2. **Unchecked early closes.** The two Good Friday early closes are my recollection, not checked against SIFMA. No trade was affected (no entry was blocked by an early close).
3. **Clock mismatch.** As in batch 20, SR3 is marked at its about-15:00 settlement while bills are at 15:30.
4. **Lookback and R9.** The lookback reads 2022 prices from the validation sample as inputs only. R9 blocks any entry whose latest possible exit falls after 2024-12-31, so no entries after about late November 2024.
