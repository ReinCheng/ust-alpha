# CRV-1 · Intraday curve and butterfly mean reversion

## Round 2

**Reject H1.** The 2s10s fade lost money at desk cost in both windows. The development-selected CRV-1b rule, a 5s30s fade after a partial retracement, earned **+$33/day in development and +$44/day in validation**. It missed the Amendment 2 gate and delivered annual Sharpe **0.52 / 0.41**, below the desk's 2–3 target.

### Changes from Round 1

- **C1** The inclusive 13:59–14:30 ET block on scheduled FOMC days applies to both the decision and the entry. A 13:58 decision can therefore enter at 13:58, and its delayed fill at 13:59 is blocked. The same decision clocks are excluded from the trailing scale on scheduled FOMC dates. Existing positions keep their exit deadlines.
- **C2** Base entry uses joint leg opens at the start of the minute immediately following the completed decision bar. The delay check enters one minute later at the same exit deadline. It reruns the entry schedule with the delayed joint-open requirement. Both H1 and its random-day placebo have the delay check.
- **C3** Each leg pays the desk's all-in round trip at its own order DV01. Every new test uses USD 3,000 per curve leg or fly wing and USD 6,000 on a fly belly. The stress charges one dated tick plus USD 2.50 per contract round trip on every leg. Historical size exhibits were moved to a restricted local archive.
- **C4** Strategy tests are one-sided for positive development desk net. The five H1 event and volatility contrasts and the H1-minus-placebo contrasts are two-sided. Holm and the Deflated Sharpe Ratio use the complete development search. CRV-1b also has a 20-test correction that includes its delay checks.
- The runner now reproduces the registered H1, its controls and the declared same-session follow-up. The trial ledger preserves Round 1 history and records all new trials. The historical tests enter only the multiplicity adjustment. [Pre-registration](../README.md) · [Round 1 review and conventions](../review_r1.md)

### Part A · H1

Fade the 60-minute move in long ZN / short ZT when its absolute z-score reaches 2. Decisions run 08:35–14:55 ET inclusive. The deadline is 60 minutes after the decision, so 327 development and 103 validation base trades exited after 15:00. Use the deadline-minute open per leg or its last close from a bar starting strictly before that deadline. The first-notice roll rule and same-session contracts are inherited from Round 1.

The development window has 2,142 regular sessions (2010-06-07 through 2018-12-31) and validation has 1,001 (2019-01-01 through 2022-12-31). Daily means include flat sessions at zero. Newey–West uses Bartlett weights with seven and six daily lags respectively. Sharpe uses daily sample volatility and √252. The USD figures use the USD 3,000 base DV01 unit.

| Window | Entry | Trades (per day) | Cost | Net bp/trade | Net bp/day | USD/day | NW t | Annual Sharpe |
|---|---|---:|---|---:|---:|---:|---:|---:|
| Development | Base | 3,403 (1.589) | Desk | −0.0454 | −0.0722 | −216.60 | −2.57 | −0.88 |
| Development | Base | 3,403 (1.589) | One tick | −0.6191 | −0.9836 | −2,950.72 | −25.35 | −10.06 |
| Development | +1 min | 3,390 (1.583) | Desk | −0.0618 | −0.0979 | −293.64 | −3.64 | −1.22 |
| Development | +1 min | 3,390 (1.583) | One tick | −0.6355 | −1.0058 | −3,017.33 | −26.30 | −10.49 |
| Validation | Base | 1,403 (1.402) | Desk | −0.0398 | −0.0558 | −167.53 | −1.13 | −0.60 |
| Validation | Base | 1,403 (1.402) | One tick | −0.4243 | −0.5947 | −1,784.05 | −10.00 | −5.96 |
| Validation | +1 min | 1,402 (1.401) | Desk | −0.0376 | −0.0527 | −157.97 | −1.09 | −0.58 |
| Validation | +1 min | 1,402 (1.401) | One tick | −0.4221 | −0.5912 | −1,773.55 | −10.10 | −6.05 |

The base H1 results reproduce Round 1. Gross P&L was +0.0448 bp/trade in development and +0.0504 in validation. The delay changes those figures to +0.0284 and +0.0526. Desk hit rates were 49.0% and 46.3% at base entry. The delay shares 2,953 development and 1,377 validation decision clocks with the base fills. The fresh-signal, exact-exit check kept 2,401 and 1,329 trades on the base schedule and had negative desk means in both windows. Yearly results, hit rates and the precise-mark checks are in the JSON. [H1 results](results.json)

- **Development, kill 1 triggered.** The desk-net mean is −0.0722 bp/day with NW t −2.57. The 95% HAC interval is [−0.1272, −0.0172] bp/day.
- **Validation, kill 2 not reached.** The descriptive desk-net mean is −0.0558 bp/day, below the positive-mean requirement. Its 95% HAC interval is [−0.1529, +0.0412] bp/day.
- **Holdout, kill 3 not reached.** The 2023–2026 holdout was outside the supplied extract and went unread.

H1 desk P&L had zero daily median in both windows. The daily means after 5% winsorization were −$211 and −$206. The top five dates accounted for 4.6% and 11.9% of positive-day P&L. Removing them gives −$266 and −$294 per day.

The placebo draws one donor date 1–20 sessions back per receiver date, seed 7, and uses the donor's signal at the same decision clocks. Positive H1-minus-placebo differences coexist with negative absolute H1 net.

| Placebo window | Entry | Trades/day | Gross USD/day | Desk USD/day | One-tick USD/day |
|---|---|---:|---:|---:|---:|
| Development | Base | 1.535 | −21.37 | −436.97 | −3,079.74 |
| Development | +1 min | 1.549 | −39.78 | −458.91 | −3,124.38 |
| Validation | Base | 1.387 | −112.84 | −488.14 | −2,083.87 |
| Validation | +1 min | 1.384 | −124.88 | −499.37 | −2,091.63 |

The paired base desk difference was +$220/day in development and +$321/day in validation. The two-sided raw p-values were 0.045 and 0.100. The delayed desk contrast has development p 0.121. Both development Holm p-values were 1.00 in the full study. H1's own one-sided development p was 0.995, with Holm p 1.00 and a study-wide Deflated Sharpe probability of approximately 3.1 × 10⁻¹¹⁶.

### Part B · CRV-1b

**Hypothesis.** A large relative move on a session without scheduled FOMC, a recorded 08:30 BLS release, or a nominal auction matching a leg tenor could reflect temporary flow. A partial retracement might help distinguish that flow from continuing repricing. One trade to the 15:00 clock limits turnover and keeps both legs in the same session. The release filter covers the supplied BLS calendar. [Round 1 review](../review_r1.md) · [BLS release calendar](../../../../configs/events/us_bls_0830_2009_2026.csv) · [FOMC calendar source](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/) · [Treasury auction data](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)

**Signal and execution.** For a leg with fixed duration D, use (end price / start price − 1) × 10,000 / D in yield bp. Sum the signed leg returns. Curve weights in short-to-long order are (−1, +1) for ZT–ZF and ZF–UB. Fly weights are (−1, +2, −1) for ZT–ZF–ZN and ZF–ZN–ZB. A positive curve move says the long-tenor leg outperformed. A fade sells the weighted structure when z is positive and buys it when z is negative.

- Decision clocks are 10:16–14:00 ET inclusive. Use the first qualifying signal with joint entry opens and at most one ticket per session. Use same-date contracts and exit at the 15:00 trade-bar settlement proxy. Execution and fallback follow C1–C3.
- **Direct** compares the completed closes at t−180 and t. **Confirm 15** computes the excursion ending at t−15 and starting at t−195. It uses the same starting prices to measure the remaining move at t. The remaining move must retain the original sign and shrink in absolute value. All required endpoint closes come from the exact completed minute on every leg.
- The uncentered excursion is divided by its pooled sample SD across eligible decision clocks of the previous 20 regular sessions, with observations from at least ten dates. The scale uses exact endpoints and the C1 FOMC clock mask. Release and auction filters, the whole-day scheduled FOMC exclusion and the partial retracement apply to entries.

**Declaration and development selection.** The following 20 variants were written to the JSON before running them. Each row enumerates a candidate and its declared one-minute delay check. The ranking uses the highest finite development desk-net NW t of the ten base candidates, then development annual Sharpe and ascending ID. The development choice was saved before producing validation P&L. Development results below are base / delayed.

| Candidate / delay | Structure | Absolute z threshold | Confirm minutes | Trades | Desk bp/day | Desk NW t | One-tick bp/day |
|---|---|---:|---:|---:|---:|---:|---:|
| B01 / B01-D | 2s5s | 2.5 | 0 | 247 / 247 | +0.0010 / +0.0033 | +0.11 / +0.33 | −0.0646 / −0.0623 |
| B02 / B02-D | 2s5s | 2.5 | 15 | 219 / 220 | −0.0025 / −0.0013 | −0.26 / −0.14 | −0.0607 / −0.0598 |
| B03 / B03-D | 5s30s | 2.5 | 0 | 207 / 208 | +0.0061 / +0.0042 | +0.58 / +0.39 | −0.0173 / −0.0194 |
| B04 / B04-D | 5s30s | 2.5 | 15 | 189 / 188 | −0.0036 / −0.0046 | −0.36 / −0.45 | −0.0251 / −0.0259 |
| B05 / B05-D | 2s5s10s | 2.5 | 0 | 274 / 271 | +0.0141 / +0.0092 | +1.33 / +0.89 | −0.0994 / −0.1031 |
| B06 / B06-D | 2s5s10s | 2.5 | 15 | 252 / 257 | −0.0075 / −0.0033 | −0.78 / −0.34 | −0.1119 / −0.1097 |
| B07 / B07-D | 5s10s30s | 2.5 | 0 | 354 / 352 | +0.0023 / −0.0057 | +0.27 / −0.69 | −0.1037 / −0.1110 |
| B08 / B08-D | 5s10s30s | 2.5 | 15 | 338 / 336 | −0.0159 / −0.0163 | −1.80 / −1.90 | −0.1172 / −0.1170 |
| B09 / B09-D | 2s5s | 3.5 | 15 | 56 / 57 | −0.0060 / −0.0057 | −1.27 / −1.23 | −0.0208 / −0.0208 |
| **B10 / B10-D** | 5s30s | 3.5 | 15 | 56 / 56 | +0.0110 / +0.0113 | +1.61 / +1.65 | +0.0046 / +0.0049 |

At 2.5σ the confirmation filter lowered development desk t in all four structures. The selected 3.5σ 5s30s cell had 56 development trades. The direct 2s5s10s fly earned the most desk P&L per development day in this grid (+$42/day, t 1.33). The rule was locked by t. Validation was scored for B10 and B10-D.

**Locked rule.** Fade the ZF–UB structure at 3.5σ with 15-minute confirmation. On a positive excursion, buy ZF and sell UB, both at USD 3,000 DV01. Reverse those positions for a negative excursion. There were no exit fallbacks or unpriced days. The delayed pair used the same trade dates, and 54 of 56 development decisions and all 40 validation decisions were at the same clocks. Gross P&L per trade was +0.5096 bp and +0.4548 bp at base entry, and +0.5209 bp and +0.4348 bp at the delay.

| Window | Entry | Trades (per day) | Cost | Net bp/trade | Net bp/day | USD/day | NW t | Annual Sharpe |
|---|---|---:|---|---:|---:|---:|---:|---:|
| Development | Base | 56 (0.026) | Desk | +0.4224 | +0.0110 | +33.13 | +1.61 | +0.52 |
| Development | Base | 56 (0.026) | One tick | +0.1778 | +0.0046 | +13.94 | +0.69 | +0.22 |
| Development | +1 min | 56 (0.026) | Desk | +0.4337 | +0.0113 | +34.02 | +1.65 | +0.54 |
| Development | +1 min | 56 (0.026) | One tick | +0.1891 | +0.0049 | +14.83 | +0.73 | +0.24 |
| Validation | Base | 40 (0.040) | Desk | +0.3676 | +0.0147 | +44.07 | +0.88 | +0.41 |
| Validation | Base | 40 (0.040) | One tick | +0.1442 | +0.0058 | +17.29 | +0.35 | +0.16 |
| Validation | +1 min | 40 (0.040) | Desk | +0.3476 | +0.0139 | +41.67 | +0.86 | +0.41 |
| Validation | +1 min | 40 (0.040) | One tick | +0.1242 | +0.0050 | +14.89 | +0.31 | +0.15 |

**Concentration.** Daily medians and 5% winsorized daily means were zero at both cost bases in both windows because trade dates were sparse. The top-five percentage uses the sum of positive-day P&L as its denominator.

| Window | Cost | Top-five share | USD/day excluding top five | Best day (USD) | Worst day (USD) | Max drawdown (USD) |
|---|---|---:|---:|---|---|---:|
| Development | Desk | 35.4% | +5.16 | 2011-03-14 (+15,000) | 2012-05-17 (−15,949) | −24,021 |
| Development | One tick | 37.9% | −12.29 | 2011-03-14 (+14,175) | 2012-05-17 (−16,628) | −35,696 |
| Validation | Desk | 67.3% | −47.76 | 2020-03-10 (+27,602) | 2021-02-25 (−15,413) | −33,943 |
| Validation | One tick | 71.6% | −71.31 | 2020-03-10 (+27,018) | 2021-02-25 (−16,048) | −37,584 |

Desk means by validation year were +$6/day in 2019, +$142 in 2020, +$39 in 2021 and −$12 in 2022. The best validation day contributed about 63% of cumulative validation desk P&L. The remaining dates after the five best averaged −$48/day at desk cost and −$71 at one tick. [Yearly and concentration results](results.json)

**Amendment 2 fails.** Development desk t was 1.61 versus the required 2.50. Validation satisfied the positive-mean condition at +0.0147 bp/day. The desk 95% HAC intervals were [−0.0024, +0.0245] in development and [−0.0182, +0.0476] in validation. The holdout went unread.

**Why a desk would consider it.** The matched DV01 limits first-order outright duration exposure, one package per eligible session limits turnover, and the delayed entry preserves positive mean P&L under both costs. The evidence supports keeping the rule in research. It traded 96 times across both windows and depended heavily on a few winners, with validation Sharpe 0.41 at desk cost and 0.16 at one tick.

### Inference and reproducibility

The 20-cell development family has cross-sectional daily Sharpe variance 0.000474. B10 has one-sided raw p 0.054, Holm p 1.00 and Deflated Sharpe probability 0.345. No cell survived Holm at 5%. The full study correction counts 5,135 development hypotheses, comprising 5,128 strategy tests and seven two-sided contrasts. Its 4,948 finite strategy Sharpes give cross-sectional daily Sharpe variance 0.013817. B10's full-study Holm p is 1.00 and its Deflated Sharpe probability is about 1.8 × 10⁻⁸⁰. The DSR uses daily skewness and kurtosis and the expected maximum under the standard trial approximation. The gate uses the daily HAC statistic and the validation mean directly. [Bailey and López de Prado, 2014](https://doi.org/10.3905/jpm.2014.40.5.094)

The study checks UTC bar ordering, joint contract identity and the absence of holdout data. It passes synthetic exit, FOMC entry, missing-open, retracement and prior-window tests. The repo causality check passes ten fixtures, including each follow-up signal and the placebo. Corrupting roughly 2.83 million H1 and 2.88 million B10 price fields from a decision boundary forward left the corresponding signal history through that decision unchanged.

The extract contains outright trade prints. It leaves executable synchronized package prices, queue depth, partial fills and live capacity unmeasured. Prices are retained within the chosen dated contracts, and fixed durations approximate leg DV01 through changes in the cheapest-to-deliver bond. The latest validation window was already seen in Round 1. [Data layout](../../../../docs/DATA_LAYOUT.md) · [Round 1 review](../review_r1.md)

From the worktree root, run `.venv/bin/python -B research/signals/CRV-1/codex/study.py` with the supplied extract and local historical archive. The runner regenerates the JSON and local trial ledger. [Study runner](study.py) · [Results](results.json) · [Decision-size trial ledger](trials.csv)
