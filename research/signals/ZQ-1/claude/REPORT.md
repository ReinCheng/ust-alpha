# ZQ-1 study: Claude

## Round 1

Script `study.py` (reads only the study extract), results `results.json`, per-trade table
`trades_h1.csv` (derived columns only), figure `trades_zq1.png` (`figures.py`).

## (a) What I did

The pre-registration as written. Entry: the settlement on the last date of each month with a ZQ
settlement; the contract six months ahead; realized rate = calendar-day average of the official
EFFR (previous business day on non-business days). Check: on the 68 contracts whose exchange final
settlement is in the extract, the largest difference is 0.05 bp; for SR3, compounded SOFR over the
reference quarter matches the 16 exchange finals within 0.005 bp. Costs: one tick (0.25 or 0.5 bp)
+ USD 2.50 (0.06 bp). Newey-West lag max(floor(4(T/100)^(2/9)), 5) for the five overlapping
months. Self-check passes (entry prices and H2 positions unchanged after corrupting every later
settlement).

One clarification: the pre-registration's H2 text says the regression uses trades with "contract
month ≤ t", but a contract for month t settles on the first business day of month t+1, after the
entry. I use only trades whose contract month is before t (settled at entry), which is the
principle the same sentence states.

## (b) Primary results

**H1** (long ZQ six months ahead, held to settlement), bp of rate per trade:

| window | trades | gross | cost | net (t) | median | hit | annualized net |
|---|---|---|---|---|---|---|---|
| development (contract months 2010-12..2018-12) | 97 | −0.19 | 0.31 | **−0.50 (−0.25)** | +1.36 | 60% | −1.0 |
| validation (2019..2022) | 48 | +1.85 | 0.31 | +1.54 (0.09) | −0.57 | 44% | +3.1 |

Kill criteria: (1) **fires** (development mean negative); (2) does not fire (+1.54); (3) **fires**
(2016-2018: −7.14, t −1.90, 36 trades). **H1 is rejected.**

**H2** (long or short by the sign of a real-time Piazzesi-Swanson forecast):

| window | trades | long / short | net (t) | hit |
|---|---|---|---|---|
| development | 55 | 36 / 19 | +1.79 (0.57) | 65% |
| validation | 48 | 32 / 16 | **−15.29 (−1.11)** | 27% |

Kill criterion 2 fires: **H2 is rejected.** The fitted slope on the futures rate was −9.0 through
2018 (Piazzesi and Swanson: +0.44); the slope on payroll growth stayed negative (−0.013 bp per bp,
their −0.73 for annualized returns; the same sign). The rule went long into 2022.

## (c) Versus Piazzesi and Swanson

Their 1988-2005 six-month premium was +30.7 bp per trade (t 2.7); post-1994 about +21. Ours in
2010-2018 is zero. It is +3.4 bp per trade (t 2.9) for the 61 development trades entered at the
zero lower bound and −8.5 (t −2.2) for the others; the figure shows why: at the zero lower bound
the futures priced a liftoff that kept arriving later (small, steady gains); in 2017-2018 they
priced fewer hikes than the Fed delivered (steady losses); in 2019-2020 the cuts paid +15 to +144 bp
a trade, and 2022 lost up to −135. That is Cieslak's finding (forecast errors are largest in
easings and turns) without the steady premium Piazzesi and Swanson measured in a period of falling
rates, and consistent with Diercks and Carl's estimate of a premium near or below zero since 2000.

## (d) Family, conditioners, SR3, robustness

- Horizons 1-12 months: development means between −0.6 and +1.1 bp, every t between −0.9 and +0.2;
  none survives Holm; deflated Sharpe of the best 0.38.
- Conditioners (development, H1 trades): H-Z1 payrolls below their expanding median −11.8 versus
  +1.4 (t −6.1; wrong sign for the theory: 18 of the 19 "weak payroll" entries fall in 2016-2018,
  when growth slowed from its 2014-2015 peak while the Fed hiked); H-Z2 futures rate above median −3.7
  vs +1.2; H-Z3 curve prices hikes −0.8 vs +0.9; H-Z4 easing +3.4 vs −2.7 (t 1.9); H-Z5 zero lower
  bound +3.3 vs −8.5 (t 3.0, Holm p 0.05).
- SR3 in validation (1-4 quarters ahead, held to settlement): +4.2, +2.2, +5.1 bp per trade with t
  at most 0.5.
- Robustness: costs at 1.5 ticks −0.62; mid-month entry −0.42 (development).

## (e) Data problems

The exchange final settlement is present for only 68 of the ZQ contracts; the EFFR average
reproduces all of them (0.05 bp), so the realized rate is computed for every contract. CME reuses
ZQ symbols by decade; the extract resolves them with the definition's expiration.

## (f) What I would change

Nothing to rescue H1: a long-only receive-rates premium did not exist outside the zero lower bound.
The one stable pattern is the zero-lower-bound drift (+3.4 bp per trade), which is small, belongs
to a regime that may not recur, and is a liftoff-timing bet, not a risk premium. The honest
summary is that Fed funds futures were close to unbiased in 2010-2022; their errors are the policy
surprises themselves.

## (g) Plain-language explanation

Thirty-day Fed funds futures let you lock in the average overnight rate of a future month. Research
on 1988-2005 found that buying them, betting that rates will turn out lower than priced, earned a
steady premium. We tested buying the contract six months ahead every month from 2010 to 2022 and
holding it to settlement. It earned nothing on average: small gains while rates were stuck at zero
and markets kept expecting the first hike too early, losses in 2017-2018 and 2022 when the Fed hiked
faster than priced, and large gains in 2019-2020 when it cut. The published forecasting rule did
not fix it. The futures were, in this period, fair forecasts whose misses were the Fed's surprises.
