# L0 batch 26 (Claude): SBREG-1, EVRP-1, CTACRD-1

Run id `claude-r0-20261208`. Harness `ustalpha.screen`, desk-v1 costs, USD 3k DV01 per leg.
- **Development** 2010-06-07..2018-12-31 decides L0.
- **Validation** 2019-2022 and **recent** 2023-2024 decide book admission. Each window was read once.
- Nothing from 2025 or later was read.
- Units: yield bp per unit. Sharpe is annualised daily. USD/day assumes 3k DV01.

## Verdict

| card / variant | L0 | book candidate |
|---|---|---|
| SBREG-1/H1/fri10 | fail (t 0.74; MDE) | no |
| EVRP-1/H1/zb20 | fail (every gate) | no |
| EVRP-1/S1/flat (secondary) | fail | no (never admitted alone) |
| CTACRD-1/H1/fade10 | **not run: input not held** | unscreened |
| CTACRD-1/P1/levfunds (proxy) | fail (t 1.72; MDE) | no; a proxy cannot admit anyway |

## Rulings (written before any return was computed)

1. Harness conventions are unchanged. Marks are at 15:00 New York. A trade fills at the first mark strictly after its decision. No return crosses a roll. Each window runs flat to flat.
2. "Every Friday (Monday)" means a marked session of the traded leg on that weekday.
   - The decision time is that mark minus one second, so it trades at that same 15:00 mark.
   - A week with no mark on that day makes no decision. No substitute day is used.
3. Inputs are used only once public.
   - ES: front-contract settlement, at its receipt time (running maximum).
   - VIX: the FRED close of day d, public at 24:00 New York on d.
   - ZN: its 15:00 mark.
   - CFTC report: 15:30 New York on the release date, with holiday and shutdown delays.
   - A decision on session F uses the latest input date before F that is public by then. Normally that is Thursday for a Friday decision.
4. "Hold N sessions" counts marked sessions of the first leg. N returns are earned.
   - Each trigger restarts the hold, and the latest trigger's side wins.
   - "Otherwise flat" means no new trigger. It does not cut a running hold.
5. A ZN price return is (mark minus previous mark of the same contract) divided by the previous mark. A roll gap counts as zero. An N-session return is the sum of N daily returns.
6. Rolling statistics include the current row and need the full window. Standard deviations use ddof 1.
7. Verdicts:
   - L0 is the harness development gates.
   - Book admission is the harness development + validation rule, plus two recent checks from this card: mean > 0, and mean without the five best days > 0.
   - The EOM-1 correlation that decides is the harness's pooled development + validation figure. The figure pooled over all three windows is reported only.
   - EVRP S1 is reported with Holm over {H1, S1}.
8. Candidate ids are `SBREG-1/H1/fri10`, `EVRP-1/H1/zb20`, `EVRP-1/S1/flat` and `CTACRD-1/P1/levfunds`.
9. ZN and ES data start 2010-06-08. Each rule stays flat until its longest window is full:
   - SBREG-1 from mid-2011;
   - EVRP-1 first trades in October 2014;
   - CTACRD-1 first trades in January 2012.
   - Flat days count as zero in every statistic.
10. SBREG-1 details:
    - rho is the correlation over the last 63 dates that have both an ES settlement log return and a ZN 15:00 return, paired by date.
    - The card says 15:00-to-15:00 for ES. The harness has no ES 15:00 mark, so ES settlements are used. That one-hour offset is accepted.
    - z = ES 10-day log return / (252-day sd × √10).
    - Trigger when |z| ≥ 1 and rho > 0.2 (ZN takes the sign of z) or rho < −0.2 (ZN takes the opposite sign).
11. EVRP-1 details:
    - EVRP = (VIX/100)² − (252/21) × the sum of the last 21 squared ES log returns (not demeaned).
    - z is taken over the trailing 156 Friday values.
    - S1: z ≥ +1 gives a flattener (ZB +1 / ZT −1); z ≤ −1 gives the steepener.
12. CTACRD-1 details:
    - S = the sum of the signs of the 21-, 63- and 126-session ZN returns, taken through the last session before Monday.
    - Volatility rule: 10-session sd > its 63-session median (strict).
    - zc uses the latest CFTC report public by Monday's decision. A report delayed to Monday 15:30 waits a week.
13. CTACRD-1 input is missing.
    - The only legacy COT table holds open interest only.
    - Downloading the legacy files was outside this brief.
    - So H1 is not run. The proxy P1 uses the CFTC TFF futures-only report for ZN instead: (leveraged-funds long − short) / open interest.
    - P1 decides nothing. A pass would only justify fetching the legacy data.

## Results

### SBREG-1/H1/fri10

| window | trades | net bp/trade | NW t | Sharpe | USD/day |
|---|---|---|---|---|---|
| dev | 43 | +2.13 | 0.74 | 0.27 | +128 |
| val | 18 | +1.13 | 0.24 | 0.12 | +61 |
| recent | 11 | −0.17 | −0.02 | −0.02 | −11 |

L0 gates (development):
- t ≥ 2: fail (0.74).
- Sign right in 2 of 3 sub-periods: pass. Means are −0.050, +0.038 and +0.127 bp/day.
- 2016-18 positive: pass.
- Gross ≥ 3× round trip: pass (40×).
- Validation MDE ≤ development mean per trade: fail (8.76 vs 2.13).

Book checks:

| check | value | result |
|---|---|---|
| dev mean > 0 | — | pass |
| val mean > 0 | 0.020 | pass |
| dev t ≥ 1 | 0.75 | fail |
| dev without best 5 > 0 | 0.006 | pass |
| val without best 5 > 0 | −0.067 | fail |
| dev year share ≤ 40% | 46% (2017) | fail |
| val year share ≤ 60% | 413% (2022) | fail |
| EOM-1 correlation < 0.3 | 0.001 | pass |
| recent mean > 0 | −0.004 | fail |
| recent without best 5 > 0 | −0.189 | fail |

Net by year (bp):

| 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| −56 | +24 | +14 | +8 | +7 | +16 | +42 | +37 | −13 | −41 | −10 | +84 | +36 | −38 |

Long vs short:

| window | long trades | long bp/trade | short trades | short bp/trade |
|---|---|---|---|---|
| dev | 14 | +4.99 | 29 | +0.74 |
| val | 6 | +6.35 | 12 | −1.48 |
| recent | 6 | −3.07 | 5 | +3.31 |

The regime branch was barely tested in development:

| window | Fridays with rho > +0.2 | Fridays with rho < −0.2 |
|---|---|---|
| dev | 0.7% | 78% |
| val | 17% | 49% |
| recent | 44% | 24% |

So development tested only "fade ES when stocks and bonds move opposite". The positive-correlation half of the hypothesis has no development evidence.

### EVRP-1/H1/zb20

| window | trades | net bp/trade | NW t | Sharpe | USD/day |
|---|---|---|---|---|---|
| dev | 25 | −5.22 | −1.38 | −0.44 | −183 |
| val | 12 | −1.53 | −0.26 | −0.11 | −55 |
| recent | 4 | −23.73 | −1.59 | −1.16 | −571 |

- Every L0 gate fails. Sub-periods are 0 (flat), −0.121 and −0.053 bp/day. Gross is negative.
- Book checks: every check fails except EOM-1 correlation (0.015). Year shares are undefined because the totals are negative.
- Recent: mean −0.190, without best 5 −0.299. Both fail.
- By year (bp): 2014 −37, 2015 −54, 2016 −22, 2017 +10, 2018 −27, 2019 +44, 2020 −28, 2021 −34, 2022 0, 2023 −65, 2024 −30.

Long vs short:

| window | long trades | long bp/trade | short trades | short bp/trade |
|---|---|---|---|---|
| dev | 15 | −2.81 | 10 | −8.83 |
| val | 9 | +0.13 | 3 | −6.50 |
| recent | 2 | −13.7 | 2 | −33.7 |

### EVRP-1/S1/flat (secondary)

| window | trades | net bp/trade | NW t | Sharpe | USD/day |
|---|---|---|---|---|---|
| dev | 25 | −2.77 | −1.11 | −0.32 | −97 |
| val | 12 | −4.48 | −1.07 | −0.47 | −162 |
| recent | 4 | +3.04 | 0.32 | 0.18 | +73 |

- Every L0 gate fails.
- Book checks: only EOM-1 correlation passes (0.002). Recent mean +0.024 passes, but recent without best 5 is −0.079 and fails.
- By year (bp): 2014 −29, 2015 −18, 2016 −15, 2017 +10, 2018 −17, 2019 +15, 2020 −35, 2021 −34, 2023 −19, 2024 +31.
- In development, flatteners earned +1.54 bp/trade over 15 trades and steepeners −9.22 over 10.

Holm over {H1, S1}:

| window | H1 Holm p | S1 Holm p |
|---|---|---|
| dev | 0.33 | 0.33 |
| val | 0.80 | 0.57 |
| recent | 0.22 | 0.75 |

### CTACRD-1/P1/levfunds (proxy; H1 not run)

| window | trades | net bp/trade | NW t | Sharpe | USD/day |
|---|---|---|---|---|---|
| dev | 9 | +7.23 | 1.72 | 0.51 | +91 |
| val | **0** | — | — | — | 0 |
| recent | 2 | −17.94 | −0.67 | −0.40 | −216 |

L0 gates (development):
- t ≥ 2: fail (1.72).
- Sign right in 2 of 3: pass.
- 2016-18 positive: pass.
- Gross ≥ 3× round trip: pass (134×).
- Validation MDE ≤ development mean per trade: fail (10.1 vs 7.2).

Book checks:
- Pass: dev mean > 0, dev t ≥ 1 (1.68), dev without best 5 > 0, EOM-1 correlation (0.10).
- Fail: val mean (0, no trades), val without best 5, dev year share (48%, from 2018), val year share (undefined).
- Recent: mean −0.072 and without best 5 −0.213 both fail.

By year (bp): 2012 +3.5, 2013 +5.5, 2015 +25.0, 2018 +31.2, 2023 −35.9.

Long vs short in development: longs earned +11.2 bp/trade over 5 trades, shorts +2.2 over 4. Both recent trades were longs and lost.

### Correlation with EOM-1 (larger of MTM and booked)

| variant | pooled dev + val (deciding) | pooled all three windows |
|---|---|---|
| SBREG-1 | 0.001 | 0.001 |
| EVRP H1 | 0.015 | 0.021 |
| EVRP S1 | 0.002 | 0.023 |
| CTACRD P1 | 0.102 | 0.090 |

All are well below 0.3.

## Doubts

- **CTACRD-1 H1 is unscreened.** Running it needs the CFTC legacy futures-only files with non-commercial long and short columns. The existing fetch script keeps only open interest. The TFF leveraged-funds proxy also carries the basis-trade short. That may be why the proxy never fires in 2019-2022.
- **Few events.** Development has 43, 25 and 9 trades, and the per-trade MDE gate fails for both positive-net rules. EVRP-1 cannot trade before October 2014 because ES data start mid-2010. That leaves the 2010-12 sub-period flat, which counts as not positive.
- **SBREG-1 timing.** ES uses settlements, not a 15:00 mark, so there is a one-hour offset. One development Friday had to use inputs four days old because data were missing.
- **The hold convention changes the hold.** Restarting on each trigger lengthens holds. Overlapping weekly tranches are another possible reading; they were not run.
- **Top-5 share is not meaningful here.** It exceeds 1 where the total net is small.
- **mypy strict on the script is not clean.** The output is mostly untyped-import and pandas-stub notices; `make check` does not cover this folder. I did not edit the script after the run, so the code hash in the trials file still matches it.
