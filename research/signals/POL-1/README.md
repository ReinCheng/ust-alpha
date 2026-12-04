# POL-1 · News-based policy uncertainty and the ZT-ZN curve (DV01-neutral, monthly): pre-registration

Written by Claude on 2026-12-04, before any uncertainty-conditioned statistic was computed (only the
downloaded files' column names, first and last dates and row counts were looked at). Changes after
this point go under "Amendments" with a date and a reason; the original text stays.

Category: Macro and policy › Policy uncertainty (book E: a month). Study level **L1** (`PROCESS.md`
section 1; candidate card 26 in `QUEUE_proposal_2026-12-04b.md`), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: POL-1 / macro_policy.policy_uncertainty_curve / v1
lineage:        Leippold and Matthys, "Economic Policy Uncertainty and the Yield Curve", Review of
                Finance 26(4), 2022, 751-797: higher policy uncertainty goes with lower yields, predicts
                lower short rates, and "short-maturity bond risk premia respond negatively to policy
                uncertainty, and long-maturity premia respond positively" (abstract; the published
                tables were not readable here, so the size is unknown). The 2015 draft (FRBSF
                conference version, read) finds government policy uncertainty significant for medium
                and long maturities at a one-year horizon.
mechanism:      Uncertainty about fiscal policy raises the premium investors demand for holding
                duration and lowers expected short rates; both favour the long end per DV01 against the
                front over the following months.
question:       Does a DV01-neutral long-ZN/short-ZT position sized by government policy uncertainty,
                held a month, earn money after the desk's cost after 2010, and more than the static
                curve position and the same rule on the VIX?
target:         H1 (decides). Monthly P&L in yield bp per unit (USD 3k DV01 per leg), and USD.
inputs+latency: Baker-Bloom-Davis US categorical news-based indices (monthly; month m used at the end
                of month m + 1); the daily news-based index (day d usable from the next session); VIX
                close (usable from the next session); ZT, ZF, ZN, ZB 1-minute bars (15:00 marks).
universe/time:  month ends 2010-06 .. 2026-10; signal history from 1985.
landing shape:  book E, one decision a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN), 11.5
   (ZB); rolls at 15:00 on the session before the front switches.
2. **Decision.** 15:00 New York on the last trading session of each month (decision t); hold to the
   next decision.
3. **Index.** GPU_m = ½ "Fiscal Policy (Taxes OR Spending)" + ¼ "3. Taxes" + ¼ "4. Government
   spending" (the categorical file's columns). Deviation from the paper, stated now: the paper's
   government index also weights the tax-expiration and purchases-disagreement components, which the
   free categorical file does not hold; the news-based parts carry their relative weights.
4. **Signal.** At decision t (end of month m) use GPU_{m−1}. z_t = (log GPU_{m−1} − mean of log GPU
   over observation months from 1985-01 to m − 1) / their standard deviation.
5. **H1.** Target w_t = clip(z_t, −1, 1) units; one unit = long ZN USD 3k DV01 and short ZT USD 3k
   DV01 (high uncertainty: long the long end against the front). Trade to the target only when
   |w_t − w_held| ≥ 0.25. P&L = w × (ZN yield-bp return − ZT yield-bp return) per USD 3k DV01.
6. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01, both legs: a
   change of |Δw| pays 2|Δw| orders; a roll of either leg pays 2|w| orders for that leg. **Stress
   (`tick-v1`):** one tick + USD 2.50 per contract per round trip, both legs.

## 2. Windows (`configs/holdouts.toml`, `[pol1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (2010-2014 inside the paper's sample) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

Data: `data/studies/pol1` (reader `ustalpha.studies.pol1`, built by `scripts/study_extract_pol1.py`
from `scripts/fetch_epu.py` (download of 2026-12-04; the indices are revised, so the vintage is
recorded) and `scripts/fetch_macro.py`): the CARRY-1 extract copied unchanged, categorical months
through 2022-11, the daily index and VIX before 2023.

**Prior exposure, stated now.** EOM-1's holdout read ZN month-end 15:00 prices 2022-07..2026-10;
HLW-1 and CARRY-1 (both rejected) read ZT-ZN curve marks before 2023 for other signals. No statistic
conditioned on policy uncertainty or the VIX was ever computed.

## 3. Statistics

Per window: months, mean |w|, share long-curve / short-curve, turnover, mean monthly gross and net (bp
per unit), NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, best and worst month
and the mean without each, leave-one-year-out t range, the stress, USD per month at one unit; by year.

**Benchmarks (reported, not tests).** (a) Zero. (b) The static long-ZN/short-ZT position at the
development mean |w| (the unconditional curve premium); H1 minus (b) with its NW t. (c) The same rule
on log VIX (the month's last close usable at the decision; expanding z from 1990): "policy
uncertainty, not risk in general"; H1 minus (c) with its NW t. **Diagnostics:** correlation of w with
HLW-1's and CARRY-1's curve positions where they can be rebuilt from their READMEs (else say so); the
share of the H1 P&L from the ZN leg versus the ZT leg; by year, the share of months ZT moved less than
1 bp (the zero lower bound pins the front).

## 4. Power, written down now

About 100 development months; the index is persistent, so about 15-25 independent spells. A
DV01-neutral ZT-ZN position has monthly noise of about 12 bp; t ≥ 1.5 needs a mean of about 1.8 bp a
month at |w| = 1 (annual Sharpe about 0.55). The paper's size at a one-month horizon is unknown.
Under-powered unless the effect is strong.

## 5. Secondary family (development only; every variant counted; Holm)

1. Monetary policy uncertainty ("2. Monetary policy" column) instead of GPU.
2. The daily news-based index: the mean over the 21 sessions before the decision, expanding z.
3. ZT outright: w = clip(z, −1, 1) units of ZT long (uncertainty predicts lower short rates).
4. ZN outright: w = clip(z, −1, 1) units of ZN long.
5. The ZF-ZB curve (long ZB, short ZF, USD 3k DV01 per leg) instead of ZT-ZN.
6. A trailing 60-month z-score instead of the expanding one.

6 tests. Reported, not counted: the stress, by year, the benchmarks, the diagnostics.

## 6. Expectations written down now

Fiscal-policy uncertainty was high in 2010-2013 (debt ceiling, fiscal cliff, sequester), 2017 (tax
reform) and 2020; the curve flattened from 2014 to 2019 as the Fed hiked. H1 is long the curve in the
early years, when the front was pinned at zero, so it behaves like an outright ZN position there; the
flattening years decide whether its sign turns at the right time. A flat development result is
plausible.

## 7. Kill criteria (fixed now)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[pol1]` before any study; Claude and Codex study it alone from
`research/briefs/signal_pol1_study.md`; review; FINAL, `decision.json`, trials, registry, page.

## Amendments
