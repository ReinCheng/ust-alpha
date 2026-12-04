# POL-1 · Claude, round 1 (run `claude-r1-20261204`)

Code: `study.py` (sha256 in `results.json` and `trials.jsonl`). Every number below is in
`results.json`. Units: monthly P&L in yield bp per unit; one unit = USD 3k DV01 per leg, both legs
summed. Desk cost `desk-v1` at USD 3k DV01 per order; stress `tick-v1`.

**Verdict: reject.** Kill criterion 1 fails: development net is −0.01 bp a month, NW t −0.01.
Kill criterion 2 also fails: validation net is −1.17 bp a month, NW t −0.84.

## (a) What I did, and every deviation

Implemented as pre-registered (`research/signals/POL-1/README.md`; `PROCESS.md` 2b and 3):

- **Marks.** The close of the 14:59 New York bar of the extract's front contract. Fallback: the
  last bar from 14:00 to 14:59 of the same session and contract.
- **Grid.** Sessions where ZT, ZF, ZN and ZB all have a mark. The four roots miss exactly the same
  96 sessions, and 2010-06-07 has no front record. All are listed in
  `data_checks.sessions_without_a_common_15h_mark_listed`.
- **Returns.** r = (P_i/P_{i−1} − 1)·10⁴/D, with D = 1.9 / 4.1 / 6.3 / 11.5. Each return is
  measured in the front contract at session i. A leg therefore rolls at the 15:00 mark of the
  session before its front switches, and no return spans two contracts. The code checks this.
- **Decisions.** The last marked session of each month. In 7 months this is not the last extract
  session (C1); they are listed.
- **Signal and position.** At each decision: GPU_{m−1} = ½ Fiscal + ¼ Taxes + ¼ Government
  spending. Then the expanding z of log GPU from 1985-01, then the target clip(z, −1, 1). The
  position trades only when |target − held| ≥ 0.25, starting flat.
- **Costs per leg.** A change pays |Δw| orders. A roll pays |w_old| + |w_new| orders, which is
  2|w| when no trade falls on that session. 25 to 33 of the 50 rolls per root fall on a decision
  session, where the two trades combine.

Month identity: 151 calendar months = 150 scored + 1 listed (2022-12, whose decision has no later
mark in the extract). Development has 103 months, validation 47. No month is truncated.

The causality check runs at each of the 151 decisions. It corrupts:

- every later 15:00 mark;
- categorical EPU months from the decision month on;
- daily EPU and VIX values dated on or after the decision date;
- GSW rows not yet available at 15:00;
- EFFR values dated on or after the decision date.

z-scores, held weights and position paths of all variants were unchanged (1.9 M values compared).
So were the rebuilt HLW-1 and CARRY-1 positions. The static benchmark is excluded from the check
by design, because its weight is a development average.

Interpretations and deviations, all mine:

1. **Expanding z includes the current month.** The mean and sd use observation months 1985-01 to
   m−1, including m−1 itself, as the pre-registration's formula reads (ddof 1).
2. **S2 (daily index).**
   - The signal is the log of the mean over the 21 sessions before the decision, so day t−1 is the
     latest value used.
   - Its expanding z needs month-end values from 1985. Before the extract (before 2010-06-07),
     "sessions" are weekdays with no holiday calendar, and the month's decision day is its last
     weekday.
   - I took the log so that S2 matches H1. The pre-registration says only "expanding z".
3. **VIX benchmark.** The value is the last close dated before the decision. Before the extract,
   the decision is taken as the month's last VIX date. Expanding z of log VIX from 1990-01.
4. **Stress at a roll.** The closing order uses the old contract's tick and price, and the opening
   order the new one's. Ticks are looked up by instrument id + symbol, and the code checks that the
   contract is live on that date.
5. **Static benchmark (b).** It holds a constant 0.62 units: H1's development mean |w|, used in
   both windows.
6. **HLW-1 and CARRY-1 positions** were rebuilt from their READMEs, not read from their studies:
   - HLW-1: the sign of −Σ126 ZT returns at the 10th grid session.
   - CARRY-1: the weekly sign of the 2s10s slope carry from GSW and EFFR, decided on the last grid
     session of each ISO week.
   - The comparison uses the position in force at each POL-1 decision.
7. **Card falsifier.** The card's "no gain over (b)" falsifier is not one of the pre-registered
   kill criteria. I report it but do not use it.

## (b) Results

**H1, ZT-ZN, desk cost at USD 3k DV01 per order.**

| | development | validation |
|---|---|---|
| months | 103 | 47 |
| mean gross (bp) | +0.02 | −1.14 |
| mean net (bp), NW t | −0.01, −0.01 | −1.17, −0.84 |
| stress net (bp), NW t | −0.18, −0.17 | −1.32, −0.94 |
| Sharpe (annual, net) | −0.00 | −0.49 |
| hit rate | 0.45 | 0.62 |
| mean \|w\| | 0.62 | 0.52 |
| long / short curve share | 0.50 / 0.50 | 0.81 / 0.19 |
| trades | 46 | 31 |
| USD per month at one unit | −32 | −3,521 |
| best / worst month (bp) | +35.4 / −32.2 | +10.3 / −33.8 |
| mean without best / without worst | −0.36 / +0.31 | −1.42 / −0.47 |
| leave-one-year-out t range | −1.17 .. +0.42 | −1.09 .. −0.46 |

**Mean net and mean w by year.**

| year | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mean net (bp) | −2.96 | +8.72 | −1.29 | −2.65 | −3.83 | +0.83 | +0.90 | −0.49 | −0.57 | +0.77 | −1.30 | −1.81 | −2.47 |
| mean w | 0.87 | 0.83 | 0.70 | 0.31 | −0.54 | −0.77 | −0.54 | 0.32 | 0.07 | 0.05 | 0.78 | 0.59 | 0.16 |

The only strong year is 2011 (the debt ceiling and the August rally).

**Benchmarks (reported, not tests).**

| | development: net, t | validation: net, t |
|---|---|---|
| (b) static long curve at 0.62 units | +1.22, 1.42 | +1.13, 1.00 |
| H1 − (b) | −1.23, −1.05 | −2.30, −2.70 |
| (c) same rule on log VIX | +0.19, 0.20 | −0.19, −0.11 |
| H1 − (c) | −0.20, −0.17 | −0.98, −0.61 |

H1 does worse than simply holding the curve, and no better than the same rule on the VIX.

**Diagnostics.**

- **Correlation of H1's position with other studies' positions.**
  - HLW-1: +0.20 in development, −0.23 in validation.
  - CARRY-1: +0.59 in development, +0.18 in validation.
  - CARRY-1 and POL-1 were both long the curve in 2010-2013.
- **Legs (development).** The gross mean is about zero (ZN leg −0.12 bp, ZT leg +0.14 bp), so
  shares of a near-zero total are not meaningful.
- **Legs (validation).** The loss is the ZN leg: −1.62 bp a month, against +0.48 bp from the ZT
  leg. In 2020-2021 H1 was long the curve while the front was pinned and the 10-year rose.
- **Months in which ZT moved less than 1 bp.** 0-8% each year in 2010-2019. Then 33% in 2020 and
  25% in 2021. The 15:00 single-contract ZT return includes carry and roll-down, so it rarely sits
  at exactly zero even under the zero lower bound.

**Secondary family (development, one-sided p from the NW t, Holm over 6).**

| test | net (bp) | NW t | p | Holm p |
|---|---|---|---|---|
| S1 monetary policy uncertainty | −1.46 | −1.57 | 0.94 | 1.00 |
| S2 daily EPU, 21-session mean | +1.20 | 1.03 | 0.15 | 0.90 |
| S3 ZT outright | −0.15 | −0.21 | 0.58 | 1.00 |
| S4 ZN outright | −0.14 | −0.08 | 0.53 | 1.00 |
| S5 ZF-ZB curve | −0.66 | −0.88 | 0.81 | 1.00 |
| S6 trailing 60-month z | −0.37 | −0.32 | 0.62 | 1.00 |

No test survives Holm. The best, S2, has Holm p 0.90. Its sign agrees with H1 in 85 of 103 months
(correlation of w 0.81); it is long the curve in different months, not a different idea.

**Deflated Sharpe** of H1 in development, against 9 trials (H1, 6 secondaries, 2 benchmarks):
0.08.

**Kill criteria.**

1. Development (mean net ≤ 0 or NW t < 1.5 → reject): **reject.** −0.01 bp, t −0.01.
2. Validation (mean net ≤ 0 → reject): **reject.** −1.17 bp, t −0.84.
3. L1 → L2: not reached.

The decision is not close. Costs do not matter: the gross is +0.02 bp in development.

## (c) Comparison with Leippold and Matthys (2022)

What the paper reports (from the pre-registration's lineage notes; I had no network and read nothing
else):

- Policy uncertainty lowers short-maturity bond risk premia and raises long-maturity ones.
- The 2015 draft finds government-policy uncertainty significant for medium and long maturities at
  a one-year horizon, in overlapping in-sample regressions.

What this study finds:

- At a one-month horizon, traded on DV01-neutral futures, with a z-score built only from earlier
  data, 2010-2022 shows no such effect.
- Development gross is zero. Validation has the wrong sign: high GPU in 2020-2021 put H1 long the
  long end just before the 2021 steepening.
- Monetary policy uncertainty (S1) is negative too.

The two are not strictly comparable, for three reasons:

1. **Horizon.** One month against the paper's twelve.
2. **Index.** This GPU leaves out the tax-expiration and purchases-disagreement components.
3. **Sample.** The paper's sample reaches back decades; ours is the post-crisis period, mostly at or
   near the zero lower bound.

So this study does not contradict a slow, one-year risk-premium effect. It shows that the effect
cannot be harvested monthly in 2010-2022 at the desk's size.

## (d) Data problems

- **2018-08-05**, a Sunday, is an extract session with no 14:00-14:59 marks; it is listed.
- **Missing marks on all four roots** (vendor gaps):
  - 2012-10-29 (Hurricane Sandy);
  - 2020-02-27 and 2020-02-28;
  - 2020-06-30, so the June 2020 decision moved to 06-29 (C1);
  - 2022-06-20.
- **Revised indices.** The EPU indices are the vintage downloaded on 2026-12-04, and Baker-Bloom-Davis
  revise them. A real-time vintage would differ. This look-ahead cannot be removed with the data
  held, and it favours H1, which still fails.
- **Daily EPU** has values on calendar days including weekends. Only session dates (weekdays before
  the extract) enter S2.

## (e) What I would change in round 2

None of these changes can rescue the verdict on H1.

- **Horizon.** Test the paper's horizon: 12-month holding, as overlapping monthly cohorts, with
  NW or Hansen-Hodrick errors.
- **Index.** Rebuild the full Leippold-Matthys GPU if the tax-expiration and disagreement series
  can be obtained.
- **Inputs.** Use real-time vintages, or a GPU orthogonal to VIX and to the current curve level.

## (f) Plain language

The idea: when newspapers write a lot about uncertain fiscal policy (taxes, spending, debt ceilings),
investors should demand more for holding long bonds than short ones, so a position long the 10-year
and short the 2-year (equal rate risk) should pay over the next month.

I built the uncertainty score month by month using only information available at the time. I traded
it on Treasury futures at the desk's real costs from mid-2010 to 2022.

- **2010-2018:** it made nothing, about zero per month before and after costs.
- **2019-2022:** it lost about 1.2 bp a month, roughly USD 3,500 a month at USD 3k DV01.
- **Against simpler rules:** it did worse than always holding the curve position, and no better than
  the same rule driven by the stock market's fear index (VIX).
- **Variations:** none of the six pre-registered variations survives a correction for testing
  several ideas.

The signal is rejected.
