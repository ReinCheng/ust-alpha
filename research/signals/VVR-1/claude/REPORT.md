# VVR-1 round 1, Claude: equity volatility-to-volume ratio and ZF in 12 monthly tranches

Run `claude-r1-20261204`. Code: `study.py`; its sha256 is in `results.json` and `trials.jsonl`.
Every number below is in yield bp per month per unit (USD 3k DV01). Net uses the `desk-v1` cost at
USD 3k DV01 per order, and the stress uses `tick-v1`. Data are the VVR-1 study extract, read only
through `ustalpha.studies.vvr1`, and nothing after 2022-12-31.

**Verdict: rejected at L1.** Kill criterion 1 fails: the development NW t is 1.12, below 1.5.
Kill criterion 2 passes: the validation mean is positive.

## (a) What I did, and every deviation

I implemented the pre-registration (`research/signals/VVR-1/README.md`) as written.

- **Equity inputs.** For each CME equity session I took the ES front's same-contract 15:59 log
  return, r_d = log(close / prev_close), using the extract's columns. Dollar volume V_d is
  all-outright ES contracts × the ES front close × 50, plus MES contracts × the MES close × 5
  (MES is in the table from its 2019-05 listing).
- **Month windows.** Month m's window holds the rows that became available (`available_at`,
  17:00 New York) after decision m−1 and before decision m. The decision session therefore falls
  into the next month. I checked the window by hand for 2011-07: sessions 2011-06-30 to
  2011-07-28. Windows hold 16-24 sessions.
- **Signal and position.** VVR_m = mean |r_d| / mean V_d, and S_m = log VVR_m − log VVR_{m−12}.
  The first full month is 2010-07 and the first S is at the 2011-07-29 decision. H1 opens a
  tranche of sign(S)/12 ZF units at each decision and holds it 12 months. The position is the sum
  of the live tranches.
- **Marks, returns and rolls.** The mark is the close of the 14:59 front bar, with the last bar in
  14:00-14:59 as the fallback (no fallback was needed on ZF). Returns use D = 4.1 for ZF, 6.3 for
  ZN and 1.9 for ZT, and each return is measured inside one contract. A position rolls at 15:00 on
  the last marked session before the front switches: 50 rolls per root.
- **Costs.** A trade pays |Δw| orders. A roll pays 2|w|, or |w_prev| + |w_new| when it falls on a
  decision. The stress is one tick + USD 2.50 per contract per round trip. I looked up each tick
  by instrument id, symbol and date.
- **P&L months.** A P&L month runs from decision m−1 to decision m and is labelled m.
  Development covers 2011-08 to 2018-12 (89 months) and validation 2019-01 to 2022-12 (48 months).
  The months 2010-07 to 2011-07 carry no position and are listed as excluded. The code asserts
  150 = 137 scored + 13 excluded. The tranche opened on 2022-12-30 has no P&L inside the extract.
- **Benchmarks, diagnostics, secondary family and trials.** I ran both benchmarks, the
  diagnostics and the five secondary tests (development only, Holm one-sided). I computed a
  deflated Sharpe over all 8 candidates and logged 22 trial records.
- **Causality check.** For each of the 151 decisions I randomised the close, previous close and
  volume of every equity row (all 5 roots) completed after that decision's 15:00. All signals and
  all positions up to that decision were unchanged.

  I also randomised every ZF bar starting at or after 15:00 New York (1,170,720 bars), and every
  15:00 mark was unchanged. Positions read no Treasury price at all. The code also asserts that
  each return stays inside one contract.

Deviations and interpretations (each is stated in `results.json` or in the code):

1. **Seven decisions moved because they had no 15:00 mark.** On these sessions no root (ZF, ZN or
   ZT) has a bar from 14:00 on: holiday half-sessions and vendor gaps. Following C1, I used the
   last session of the month with a mark in every root:

   | scheduled | used |
   |---|---|
   | 2010-12-31 | 2010-12-30 |
   | 2013-11-29 | 2013-11-27 |
   | 2014-11-28 | 2014-11-26 |
   | 2019-11-29 | 2019-11-27 |
   | 2020-02-28 | 2020-02-26 |
   | 2020-06-30 | 2020-06-29 |
   | 2021-05-31 | 2021-05-28 |

   For these months the equity window ends one or two sessions earlier.
2. **Equity sessions without a 15:59 close** (holiday half-sessions). The next return spans the gap
   inside one contract (C1): 85 spanned returns for ES. No close was left without a return. Such a
   session's volume still counts in mean V; it is converted at the last earlier close.
3. **MES** is priced at its own 15:59 close, or at the ES close when MES has none. Leaving MES out
   changes no tranche sign.
4. **S1 averages yearly changes, not ratios.** The "equal-weighted VVR" is the equal-weighted
   yearly change in log VVR across ES, NQ and YM, plus RTY once its yearly change exists. I chose
   this because VVR levels are not comparable across contracts. In development, RTY enters only in
   the last 4 months.
5. **S2 scales S without demeaning it:** z = S / (standard deviation of all earlier S, at least 24
   values). The first z is at 2013-07; S2 is flat before that, and those flat months count in its
   statistics.
6. Secondary tests are run in development only, as section 5 says.
7. Benchmark (a), always long, starts at the first H1 decision (2011-07), so it covers the same
   months.
8. **XMOM-1's 12-month ES sign** was rebuilt from the sum of ES 15:59 log returns over the same 12
   monthly windows. XMOM-1 itself used 14:55 month-end marks, so the sign can differ near zero.
9. Hit rate counts only months with a position.
10. Neither the start nor the end of the extract charges a close-out.
11. **Added diagnostic (no positions, not counted):** the correlation of S_t with the next 12
    months of the long-ZF return. It is overlapping and there for comparison with the paper only.

## (b) Results

**H1** (`VVR-1/H1/base`):

| | development (89 m) | validation (48 m) |
|---|---|---|
| mean net bp / month | **+1.00** | **+1.25** |
| NW t (lag 3) / lag-12 t | **1.12 / 1.14** | **0.58 / 0.61** |
| mean gross | +1.00 (t 1.13) | +1.26 (t 0.59) |
| stress net | +0.96 (t 1.08) | +1.21 (t 0.57) |
| mean \|w\| | 0.46 | 0.375 |
| long / short / flat | 38% / 54% / 8% | 56% / 31% / 13% |
| annual Sharpe | 0.37 | 0.37 |
| hit rate (active months) | 0.50 | 0.55 |
| best month, mean without | 2016-01 +40.2, +0.55 | 2022-03 +50.4, +0.20 |
| worst month, mean without | 2015-01 −25.1, +1.29 | 2022-09 −24.5, +1.80 |
| leave-one-year-out t | 0.30 (drop 2016) .. 1.75 (drop 2014) | −0.11 (drop 2022) .. 0.85 (drop 2020) |
| USD / month at one unit | about 3,000 | about 3,700 |

Mean net by year, development: 2011 +0.3, 2012 +1.0, 2013 +1.4, 2014 −2.8, 2015 −2.7, 2016 +5.6,
2017 +0.0, 2018 +4.8. Validation: 2019 +1.8, 2020 −2.0, 2021 −0.2, 2022 +5.4.

Costs are negligible: the monthly turnover is a twelfth of a unit, so gross and net differ by
less than 0.01 bp a month. The signal itself is too weak.

**Benchmarks** (reported, not tests):

| | development | validation |
|---|---|---|
| (a) always long ZF | +1.57 (t 0.93) | −2.80 (t −0.60) |
| (b) volatility only | +1.16 (t 1.42, lag-12 1.49) | +0.60 (t 0.29) |
| H1 − (b) | −0.16 (t −0.45) | +0.65 (t 0.99, lag-12 0.80) |

In development, the volume part adds nothing over volatility alone. The tranche sign of S equals
the sign of its volatility part in 87% of development months and 92% of validation months.

**Diagnostics.**

- **Volatility and volume parts move together** (the same direction) in 75% of development months
  and 77% of validation months. Volume rises with volatility, which damps S.
- **Overlap with XMOM-1.** The H1 position correlates with the sign of the ES 12-month return at
  −0.31 in development and −0.35 in validation: H1 leans long ZF after equity losses. That is the
  same side as XMOM-1's equity-only rule (H1b), at about +0.3.
- **Paper-style check** (overlapping, not counted). The correlation of S_t with the next 12 months
  of long-ZF return is 0.50 in development (90 decisions, about 7 independent years) and 0.23 in
  validation (36 decisions).

**Secondary family** (development only, Holm one-sided over 5):

| test | mean net | NW t | lag-12 t | p | Holm p |
|---|---|---|---|---|---|
| S1 three-index | +0.74 | 0.72 | 0.70 | 0.235 | 0.455 |
| S2 z-scored | +0.88 | 1.23 | 1.27 | 0.110 | 0.439 |
| S3 one-month hold | +2.58 | 1.60 | 2.14 | 0.054 | **0.272** (best) |
| S4 ZN | +0.95 | 1.03 | 0.99 | 0.152 | 0.455 |
| S5 ZT | +0.57 | 0.89 | 0.84 | 0.187 | 0.455 |

No secondary test survives Holm.

**Deflated Sharpe** over the 8 candidates (H1, S1-S5, two benchmarks; monthly SR0 0.041). For H1
in development, the monthly Sharpe is 0.105 and the DSR 0.74. The best development candidate is
the volatility-only benchmark: Sharpe 0.143, DSR 0.86. Neither reaches 0.95.

**Kill criteria** (section 7):

1. **Development: reject.** The mean is +1.00 > 0, but the NW t is 1.12 < 1.5. The lag-12 t is
   1.14, which would satisfy its own ≥ 1.0 condition.
2. **Validation: pass.** The mean is +1.25 > 0, at t 0.58. Without the best month (2022-03) the
   mean falls to +0.20, and without 2022 the t is −0.11.
3. **L1 → L2: not reached.**

**Status: rejected.** As section 4 warned, this is a test without power. The point estimate has
the paper's sign in both windows, so the rejection does not refute the paper.

## (c) Comparison with Schraeder, Sojli, Subrahmanyam and Tham (2023)

The paper is "Equity Trading Activity and Treasury Bond Risk Premia", JFQA 58(2), 677-710. Its
figures here are as quoted in the pre-registration's lineage block; I could not re-read the
paper offline. Using CRSP stocks for 1964-2018, the paper finds that the yearly change in log
equity volatility-to-volume predicts 12-month Treasury excess returns. The 5-year coefficient is
1.756 (bootstrap p 0.03), with R-squared 0.03-0.05.

- **The signs agree.** With ES futures as the equity proxy and ZF as the bond, a rise in VVR is
  followed by better ZF returns: +1.0 bp a month in development and +1.25 in validation. The
  overlapping correlation with the next 12 months is positive in both windows: 0.50 in
  development, an R-squared far above the paper's, and 0.23 in validation. With about 7 and 3
  independent years these correlations are very noisy, and the trading t is only 1.1.
- **The volume channel, the paper's mechanism, is not visible here.** Volatility alone does at
  least as well as the ratio in development (+1.16 against +1.00). The two parts usually move
  together, so the ratio's sign is mostly the volatility sign.

  This fits ES futures volume being a poor proxy for "uninformed trading": futures volume rises
  with hedging in volatile months, while the paper's CRSP turnover is cash-equity activity.
  Volatility-driven bond rallies, which are flight to quality, explain most of what H1 earns.
- **The cross-asset overlap matters.** H1's position correlates about +0.3 with XMOM-1's
  equity-only direction. That direction is long ZF after equity losses, and XMOM-1 was rejected.

## (d) Data problems

- **96 Treasury sessions without a 15:00 front mark** (ZF; the same days in ZN and ZT). Most are
  holiday half-sessions. Vendor gaps on full days include 2020-02-27, 2020-02-28 (bars only from
  03:00 New York, none 14:00-15:00) and 2020-06-30 (bars stop at 10:10). The extract also has a
  session dated 2018-08-05, a Sunday, with no 15:00 mark. These gaps moved seven decisions; see
  (a) 1.
- **Equity holiday half-sessions have no 15:59 close.** They are handled by C1 spanning: no
  returns were lost at rolls. Their (small) volume enters mean V.
- **MDP 3 change.** Before 2015-11-20 the vendor's outright volume may include spread-leg prints
  (data report). If so, ES volume falls at the switch, and S is biased upward for the decisions
  2015-11 to 2016-10. That is exactly the stretch of 2016 that drives the development result.
  The extract does not let me measure this bias; it is the most important open data question for
  this signal.
- **MES (2019)** adds volume but flips no tranche sign. Options and ETF volume, which grew over
  the sample, are not in the measure (section 6 of the pre-registration).
- **RTY** volume starts 2017-07-10, so it enters S1 only from 2018-08.

## (e) What I would change in round 2

1. Measure the MDP 3 volume break in the source data (outright-only volume before and after
   2015-11-20). Then rerun with the 2015-11..2016-10 decisions excluded, or with volume adjusted.
2. Replace raw dollar volume with turnover: volume over open interest, or volume detrended by its
   own 12-month mean. This would remove growth and listing effects. A better proxy for the
   paper's uninformed activity would be ETF or cash-equity volume.
3. Report the predictive regression the paper uses (12-month excess return on S, Hodrick or
   bootstrap errors) beside the trading rule. This would separate "no effect" from "no power".
4. Do not search further on this extract. The best secondary (S3, one-month hold, Holm 0.27) is
   mostly the volatility signal, and the development result depends on 2016. Any round-2 change
   should be argued from the data problem, not from these numbers.

## (f) In plain words

The idea comes from a 2023 paper. When stock prices swing a lot but trading volume does not keep
up, investors may be nervous about the economy, and Treasury bonds tend to do well over the next
year.

I measured this with S&P 500 futures: price swings divided by dollars traded, compared with a
year earlier. Each month I took a small long or short position in 5-year Treasury futures in
that direction and held it a year, so twelve small positions overlap.

The rule made about 1 bp a month per USD 3k DV01 (about USD 3,000 a month at full size) both
before 2019 and after. Trading costs are tiny. But the gain is too uneven to be distinguished
from luck: a t of 1.1 where the bar was 1.5. Most of it came from 2016 and from March 2022. A
rule using price swings alone did as well, so the "volume" part of the idea adds nothing here.
The signal is rejected.
