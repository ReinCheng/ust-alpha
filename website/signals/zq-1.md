# Risk premium in Fed funds futures `ZQ-1`

Rate risk premia › Fed funds and SOFR futures &nbsp;·&nbsp;
<span class="badge rejected">rejected</span> &nbsp;·&nbsp; Book E (weeks to months), STIR &nbsp;·&nbsp;
updated 2026-12-01

!!! abstract "In one sentence"
    Buying the 30-day Fed funds future six months ahead and holding it to settlement, a strategy
    that earned a steady premium in 1988-2005, earned nothing in 2010-2018 (−0.5 bp of rate per
    trade, t −0.25): small gains while rates sat at zero, losses whenever the Fed hiked faster than
    priced; the published forecasting rule failed in validation.

!!! info "How to read this page"
    Sections 1-5 are the **pre-registration** (`README.md`). Sections 6-9 are the results of three
    independent studies (Codex, Grok, Claude), which agree to the last digit. The holdout was not
    run, because the trade failed before it. The [notebook](../notebooks/10_zq1_fed_funds_premium.ipynb)
    recomputes every number.

## 1. The idea

A 30-day Fed funds future settles at 100 minus the average overnight Fed funds rate (EFFR) of its
month. Its price at any earlier date is the market's forecast of that average, plus or minus a risk
premium. Piazzesi and Swanson ("Futures prices as risk-adjusted forecasts of monetary policy",
*Journal of Monetary Economics* 2008) found that over 1988-2005 the buyer earned on average 2.9 bp
(one month ahead) to 30.7 bp (six months ahead) per trade, t 2.7-3.7, more in recessions and when
payroll growth was weak. Diercks and Carl (FEDS Notes 2019) estimated the premium near −1 bp a month
after 2000; Cieslak (RFS 2018) found that forecast errors are largest in Fed easings. The question:
is there still money in it?

## 2. Data in

| Input | Source | Known at |
|---|---|---|
| ZQ daily settlements, every listed month, 2010-2026 | Databento CME Globex statistics (study extract to 2022-12-30) | the settlement |
| Realized rate of each month | official EFFR, calendar-day average (FRED) | after the month |
| Nonfarm payrolls (H2) | BLS via FRED, latest vintage, month t−1 | early in month t |
| SOFR and 3-month SOFR futures (secondary) | NY Fed via FRED; Databento | after the quarter |

The calendar-day EFFR average reproduces all 68 exchange final settlements present in the data to
within 0.05 bp, so the realized rate is computed the same way for every contract.

## 3. Step by step

!!! example "Recipe (pre-registered)"
    1. On the last trading day of each month, buy the ZQ contract for the month six months later
       at the settlement price.
    2. Hold it to final settlement: profit (bp of rate) = futures rate at entry − realized rate.
    3. Cost: one tick (0.25 bp for these months) + USD 2.50 (0.06 bp), once.
    4. **H2**: instead, go long or short by the sign of a regression forecast fitted only on
       contracts that have already settled (futures rate and payroll growth), as in the paper.

## 4. The decision

**Rejected.** In 2010-2022 Fed funds futures were close to fair forecasts; their misses were the
policy surprises themselves.

## 5. Costs

About 0.31 bp per trade, tiny next to the swings (one USD 41.67 per bp contract).

## 6. Results

| bp of rate per trade | Trades | Gross | Net (t) | Median | Hit |
|---|---|---|---|---|---|
| H1 development (contract months 2010-12 .. 2018-12) | 97 | −0.19 | **−0.50 (−0.25)** | +1.36 | 60% |
| H1 validation (2019 .. 2022) | 48 | +1.85 | +1.54 (0.09) | −0.57 | 44% |
| H2 development | 55 | +2.10 | +1.79 (0.57) | +1.87 | 65% |
| H2 validation | 48 | −14.98 | **−15.29 (−1.11)** | −4.43 | 27% |

![Each trade by contract month](../figures/zq-1/claude/trades_zq1.png)

Read the picture from left to right: at the zero lower bound (grey) the market kept pricing the first
hike too early, so buyers earned a few bp every month; in 2017-2018 the Fed hiked faster than
priced (losses); the 2019-2020 cuts paid up to +144 bp a trade; the 2022 hikes lost up to −134.

## 7. Robustness and the family

- Entered at the zero lower bound: +3.4 bp a trade (t 2.9, 61 trades); otherwise −8.5 (t −2.2).
- Horizons from one to twelve months: every development t between −0.9 and +0.2.
- The paper's predictors: weak payroll growth went with *losses* (the 2016-2018 slowdown during
  hikes); a high futures rate did not help.
- 3-month SOFR futures (2019-2022): +2 to +5 bp a trade, t at most 0.5.

## 8. Kill criteria

| # | Criterion | Outcome |
|---|---|---|
| 1 | Development net ≤ 0 or t < 1.0 | **fires**: −0.50, t −0.25 |
| 2 | Validation net ≤ 0 | does not fire: +1.54 (one trade, June 2020, carries it) |
| 3 | 2016-2018 net ≤ 0 (outside the zero lower bound) | **fires**: −7.14 |
| H2 | Validation net ≤ 0 | **fires**: −15.29 |

## 9. How we got here and what it leaves

Pre-registration, extract and an exact settlement check; three independent studies with identical
numbers; no second round (nothing to refine without spending the holdout). The Fed funds data are
loaded and the 2023-2026 holdout is untouched, available for a better-founded short-rate design.
Every study: [research/signals/ZQ-1](https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ZQ-1).

## 10. Reproduce

```bash
uv run --locked python scripts/fetch_macro.py
uv run --locked python scripts/study_extract_zq1.py
uv run --locked python research/signals/ZQ-1/claude/study.py
```
