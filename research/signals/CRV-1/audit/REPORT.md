# CRV-1b Independent Audit: Gemini Round-2 Pick (`V18`)

**Verdict: REJECT — DO NOT RUN HOLDOUT.**

Gemini's CRV-1b Round-2 pick (`V18`) is **implemented cleanly and causally** with no lookahead bug, and our independent re-implementation ([`audit.py`](audit.py), [`results.json`](results.json)) reproduces Gemini's signal, trade timestamps, and decision-size daily P&L bit-for-bit (`max |diff| = 0.0` bp). However, **V18 fails the Amendment-2 gate at the decision size** (`USD 3k` DV01 per wing / curve leg, `USD 6k` DV01 on fly bellies): development daily net Newey–West `t` is **`+2.15`** (below the `2.5` threshold; `+1.84` at `+1m` entry delay), and validation daily net is statistically indistinguishable from zero (**`+0.0015` bp/day**, **`+$5/day`**, `NW t = +0.03`, `Sharpe = +0.02`, negative in 3 of 4 years). Even apart from the gate failure, `Port3_CurvRV` was already selected from 3,106 Round-1 exploratory trials and seen on validation before Round 2 was declared, fails one-tick stress decisively in both windows, and has zero deflated Sharpe. It must not consume the holdout.

---

## 1. Step 1: Code, Causality, Data, Overlap, and Cost Audit

We audited Gemini's [`research/signals/CRV-1/gemini/study.py`](../gemini/study.py) line-by-line for `V18` (`V18|Port3_CurvRV|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|unit|...|delay0`) and verified every component empirically in [`audit.py`](audit.py):


---

## 2. Step 2: Independent Results at the Decision Size (`USD 3k` wing / `USD 6k` belly)

Sample: `3,143` regular CME trading days (`2010-06-08`–`2022-12-30`): `2,142` development (`2010-06-08`–`2018-12-31`) and `1,001` validation (`2019-01-01`–`2022-12-31`). Portfolio daily net bp is the sum of the three members' daily net bp per `USD 3k` unit (`1.0` bp = `USD 3,000`).

### 2.1 Headline performance (base `0m` and `+1m` delayed entry)

| Window & Entry | Days | Trades (per d) | Daily Net bp | Net/tr bp (hit) | NW `t` | Ann. Sharpe | USD/day | Gross bp/d (`t`; SR) | 1-tick Stress bp/d (`t`; USD/d) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Development (`0m` base)** | 2,142 | 505 (0.236) | **+0.0345** | +0.146 (49.9%) | **+2.15** | **+0.80** | **+$103** | +0.0717 (+4.30; +1.63) | -0.0909 (-5.31; -$273) |
| Development (`+1m` entry) | 2,142 | 505 (0.236) | +0.0281 | +0.119 (48.1%) | +1.84 | +0.69 | +$84 | +0.0654 (+4.10; +1.56) | -0.0975 (-5.79; -$293) |
| **Validation (`0m` base)** | 1,001 | 244 (0.244) | **+0.0015** | +0.006 (48.0%) | **+0.03** | **+0.02** | **+$5** | +0.0418 (+0.90; +0.55) | -0.1128 (-2.30; -$339) |
| Validation (`+1m` entry) | 1,001 | 244 (0.244) | +0.0050 | +0.021 (48.0%) | +0.12 | +0.07 | +$15 | +0.0454 (+1.06; +0.65) | -0.1100 (-2.44; -$330) |

### 2.2 Amendment-2 gate check at the decision size

| Criterion | Threshold | V18 at Decision Size | Result |
|---|---:|---:|---|
| Development daily net NW `t` | `>= 2.50` | **+2.15** (`+1m`: +1.84) | **FAIL** |
| Validation daily net mean | `> 0.00` | +0.0015 bp/d (+$5/d; `t = +0.03`) | Pass (borderline noise) |
| **Combined Amendment-2 Gate** | Both | — | **FAIL** |

### 2.3 Concentration

| Window & Entry | Median bp | 5% Wins. mean bp (`t`) | Largest `\|day\|` (date) | Largest `\|day\|` bp (USD) | Mean without it bp (USD) | `t` without it | Top-20 LOO `t` range |
|---|---:|---:|---|---:|---:|---:|---:|
| **Development (`0m`)** | 0.000 | +0.0083 (+2.39) | `2010-12-08` | +9.099 (+$27,297) | +0.0302 (+$91) | +1.93 | [+1.93, +2.35] |
| Development (`+1m`) | 0.000 | -0.0004 (-0.10) | `2010-12-08` | +9.004 (+$27,012) | +0.0240 (+$72) | +1.60 | [+1.60, +2.04] |
| **Validation (`0m`)** | 0.000 | +0.0086 (+1.54) | `2021-02-25` | -15.719 (-$47,157) | +0.0172 (+$52) | +0.41 | [-0.33, +0.41] |
| Validation (`+1m`) | 0.000 | +0.0025 (+0.41) | `2020-03-23` | +14.953 (+$44,858) | -0.0099 (-$30) | -0.27 | [-0.27, +0.34] |

### 2.4 Per-member breakdown and sensitivities (decision size)

| Member / Sensitivity | Dev Trades (per d) | Dev Net bp/d (USD/d) | Dev NW `t` (SR) | Val Trades (per d) | Val Net bp/d (USD/d) | Val NW `t` (SR) |
|---|---:|---:|---:|---:|---:|---:|
| Member: `2s5s10s` (`+2 ZF - ZT - ZN`) | 151 (0.070) | +0.0077 (+$23) | +0.82 (+0.29) | 75 (0.075) | -0.0291 (-$87) | -1.84 (-0.96) |
| Member: `5s10s30s_UB` (`+2 ZN - ZF - UB`) | 164 (0.077) | +0.0249 (+$75) | +2.27 (+0.82) | 90 (0.090) | +0.0181 (+$54) | +0.56 (+0.36) |
| Member: `ZB_UB` (`+UB - ZB`) | 190 (0.089) | +0.0019 (+$6) | +0.55 (+0.17) | 79 (0.079) | +0.0125 (+$38) | +1.14 (+0.49) |
| Sensitivity: Excl. 16 degraded days | 505 (0.237) | +0.0346 (+$104) | +2.15 (+0.81) | 244 (0.246) | +0.0015 (+$5) | +0.03 (+0.02) |
| Sensitivity: Non-blocking missing entry | 522 (0.244) | +0.0363 (+$109) | +2.25 (+0.84) | 245 (0.245) | +0.0015 (+$4) | +0.03 (+0.02) |
| Sensitivity: C1 keep FOMC in `sd20` | 503 (0.235) | +0.0362 (+$109) | +2.27 (+0.85) | 244 (0.244) | +0.0034 (+$10) | +0.07 (+0.04) |

Pairwise daily net correlations among the three members are low in development (`-0.013` for `2s5s10s` vs `5s10s30s_UB`, `-0.017` for `2s5s10s` vs `ZB_UB`, `+0.176` for `5s10s30s_UB` vs `ZB_UB`), rising to `+0.352` between the two flies in validation.

### 2.5 By-year breakdown (decision size, `0m` base)

| Year | Window | Days | Trades (per d) | Daily Net bp | Daily Gross bp | 1-tick Stress bp | NW `t` | Ann. Sharpe | USD/day |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2010 | Dev | 143 | 43 (0.301) | +0.1874 | +0.2351 | +0.0209 | +2.10 | +2.42 | +$562 |
| 2011 | Dev | 251 | 53 (0.211) | +0.0456 | +0.0784 | -0.0693 | +0.94 | +0.96 | +$137 |
| 2012 | Dev | 249 | 57 (0.229) | -0.0394 | -0.0020 | -0.1610 | -1.09 | -1.20 | -$118 |
| 2013 | Dev | 250 | 70 (0.280) | +0.1331 | +0.1782 | -0.0151 | +1.77 | +2.07 | +$399 |
| 2014 | Dev | 249 | 35 (0.141) | +0.0032 | +0.0215 | -0.0544 | +0.19 | +0.20 | +$10 |
| 2015 | Dev | 250 | 49 (0.196) | +0.0783 | +0.1096 | -0.0219 | +1.75 | +1.91 | +$235 |
| 2016 | Dev | 251 | 47 (0.187) | +0.0052 | +0.0360 | -0.0991 | +0.23 | +0.21 | +$16 |
| 2017 | Dev | 250 | 64 (0.256) | +0.0023 | +0.0419 | -0.1286 | +0.10 | +0.08 | +$7 |
| 2018 | Dev | 249 | 87 (0.349) | -0.0408 | +0.0164 | -0.2425 | -1.09 | -1.15 | -$122 |
| 2019 | Val | 250 | 52 (0.208) | -0.0113 | +0.0223 | -0.1107 | -0.42 | -0.43 | -$34 |
| 2020 | Val | 250 | 67 (0.268) | +0.2128 | +0.2573 | +0.0934 | +1.77 | +2.05 | +$638 |
| 2021 | Val | 251 | 71 (0.283) | -0.0758 | -0.0284 | -0.2038 | -0.93 | -1.04 | -$228 |
| 2022 | Val | 250 | 54 (0.216) | -0.1193 | -0.0836 | -0.2299 | -1.37 | -1.55 | -$358 |

---

## 3. Step 3: Verdict and Blockers Against Using the Holdout

1. **Is V18 implemented correctly?**
   **Yes, with one scope violation and two minor technical caveats.** The signal (`mday`), trailing volatility (`sd20`), scheduled news filters (FOMC + BLS 08:30), next-minute open entry, 15:00 exit, causal volume/FND roll logic, and per-leg desk-cost arithmetic are all causal and bug-free; our independent re-implementation matches Gemini's formulas identically at the decision size. The substantive defect is that Gemini ran V18 at a smaller leg size (`USD 1k` wing / `2k` belly) instead of the decision size (`USD 3k` wing / `6k` belly). Minor technical caveats: `5s10s30s_UB` and `ZB_UB` enter in the same direction on `UB` in the exact same minute on 22 days (representing `6k` simultaneous `UB` flow costed as two separate `3k` orders), and `exact_dynamic_cost_and_stress` omits a lower-bound range check.

2. **Does V18 pass the Amendment-2 gate at the decision size?**
   **No.** At `USD 3k` DV01 per wing (`USD 6k` per belly), development daily net Newey–West `t` is **`+2.15`** (`< 2.50`), dropping to **`+1.84`** under the `+1m` bounce check and **`+1.93`** without the single largest day (`2010-12-08`). None of the audited sensitivities (`2.15` ex-degraded, `2.25` non-blocking, `2.27` keeping FOMC clocks in `sd20`) reaches `2.50`. Validation daily net is `+0.0015` bp/day (`+$5/day`, `NW t = +0.03`, `Sharpe = +0.02`), effectively zero.

3. **Additional reasons V18 must not use the holdout:**
   - **Round-1 data snooping and validation contamination:** `Port3_CurvRV` (`2s5s10s`, `5s10s30s_UB`, `ZB_UB`) with `mday`, `z_pool`/`sd20`, `to_1500`, `|z| >= 2.5`, and `fade` was already selected from 3,106 Round-1 exploratory trials in Gemini's Block E3 and its validation performance was already observed in Round 1 prior to declaring Round 2's 20 variants. Gemini's own deflated Sharpe across all 3,379 trials is `0.00`.
   - **Severe post-2015 decay and regime failure:** Outside the 2020 COVID liquidity shock (`+$638/day`, which includes trades on unscheduled emergency FOMC days), V18 lost money across `2016`–`2022` combined and lost **before costs** in both `2021` (`gross -0.028` bp/day) and `2022` (`gross -0.084` bp/day) during the Fed hiking cycle, led by `2s5s10s` (`val net -$87/day`, `NW t = -1.84`).
   - **Fails one-tick stress badly:** `-0.0909` bp/day (`-$273/day`, `NW t = -5.31`) in development and `-0.1128` bp/day (`-$339/day`, `NW t = -2.30`) in validation; positive in only 2 of 13 years (`2010` and `2020`).
   - **Negligible standalone economics vs tail risk:** Earning `+$103/day` in development and `+$5/day` in validation at the decision size does not justify a `-$47k` single-day loss (`2021-02-25`).

**Recommendation:** Reject `V18` and preserve the CRV-1 holdout (`2023-01-01`–`2026-11-20`).
