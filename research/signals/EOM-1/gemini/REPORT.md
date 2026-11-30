# EOM-1 · Month-End Duration Bid — Independent Study (Gemini)

**Verdict: `advance_to_holdout`.** The pre-registered month-end trade (long front ZN over the last three trading days of the month, 15:00 ET to 15:00 ET) replicates Hartley and Schwarz (2019) in development (`2010-06..2018-12`: **+16.01 pbps** / **+2.54 bp** net per month, NW *t* = **+3.70**, Sharpe **+1.19**, *n* = 99), remains positive after the paper's sample in validation (`2019-01..2022-06`: **+17.14 pbps** / **+2.72 bp** net, NW *t* = **+1.88**, Sharpe **+1.16**, *n* = 27; or **+14.96 pbps** / **+2.37 bp**, NW *t* = **+1.76**, *n* = 40 under a strictly causal roll-aware contract rule that recovers 13 roll months dropped by an extract defect), and decisively passes the other-days placebo (**-0.11 pbps** net in development, **-7.11 pbps** net in validation). All three pre-holdout kill criteria pass. Virtually **none** of the 3-day price gain occurs inside the 15:00–16:00 ET close window (`-0.62 pbps` in development, `+0.05 pbps` in validation), even though month-end volume in 15:45–16:00 ET surged to **7.19×** normal levels in 2021–2022.

> **Critical pre-holdout warning:** An extract construction defect (`rolls_volume.parquet` retains only strictly later-expiring `second_id` contracts) deletes the expiring entry front contract on `E_m` whenever the roll completes on or before month-end—dropping **14 of 42 validation months** (100% of validation Feb/May/Aug/Nov roll months) under the literal contract rule. Claude should fix the extract or pre-register a causal no-FND contract amendment before running the one-time `2022-07..2026-10` holdout.

---

## (a) Methodology, Implementation, and Deviations

All calculations are produced deterministically from the read-only EOM-1 extract (`ustalpha.studies.eom1`, `2010-06-07..2022-06-30`; holdout `2022-07-01..2026-10-31` physically absent) and public calendars in `configs/` by [study.py](study.py), writing [results.json](results.json) and two figures ([fig1_daily_profile.png](fig1_daily_profile.png), [fig2_cumulative_pnl.png](fig2_cumulative_pnl.png)).

- **Pre-registered primary specification (implemented literally):**
  - **Trading days:** Regular CME sessions (`sessions.parquet` with `regular == True`, >300 1-minute ZN bars on own New York date; 3,106 sessions across 145 months: 103 development, 42 validation).
  - **Contract:** Front contract (`front_id`) of entry session $E_m - 3$ from `rolls.parquet` (previous session's volume leader), held unchanged to $E_m$, never spliced.
  - **Clock:** Close of the last 1-minute bar starting strictly before `15:00:00` America/New_York (`16:00:00` secondary); on early-close days this automatically selects the day's last trade when at least one bar exists before the clock.
  - **Units & costs:** Gross return $r = 10^4 (P_{\text{exit}} - P_{\text{entry}}) / P_{\text{entry}}$ (`_pbps`), yield-equivalent bp $= r / D$ (`_bp`, fixed durations ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5). Cost = 1 tick of that contract on the entry date (`instruments.parquet` matched on `instrument_id`, `raw_symbol`, and `first_seen <= date <= last_seen`) + USD 2.50 round trip at entry price (face value $200k ZT, $100k others). Stress = 1.5 ticks.
  - **Inference:** Development and validation evaluated strictly separately (never pooled). Bartlett Newey-West HAC *t*-statistics with lag $\lfloor 4 (T/100)^{2/9} \rfloor$, annualised Sharpe ($\times \sqrt{12}$), step-down Holm-Bonferroni across the 74-test pre-registered family (70 grid cells + 4 conditioners), and Bailey & López de Prado (2014) Deflated Sharpe Ratio using the cross-sectional variance of the 70 strategy cells' per-month Sharpes.

- **Clarifications and minor implementation choices (zero deviations from the primary trade):**
  1. **Roll-dropped months under literal `front_id`:** We keep the literal pre-registered `front_id(E_m - 3)` rule as headline `primary` (never splicing and never using future `front_id(E_m)`), excluding and logging all 19 unpriceable months (4 dev, 15 val). Because 17 of those 19 drops stem solely from an extract defect in roll weeks (Section (e)), we also compute a strictly causal **"no-FND" contract rule** (entering `second_id` in Feb/May/Aug/Nov whenever `front_symbol` expires in month $m+1$) alongside every major table (`n = 103` dev, `n = 40` val) and count it in our exploratory ledger.
  2. **Strict window isolation for post-month-end diagnostics:** In `daily_profile` ($E+1..E+3$) and `first_3d_next_month`, exit dates are clamped inside each window so `2018-12`'s January 2019 returns never leak validation prices into development (`n = 102` vs `103`).
  3. **H-E1 warm-up and fixed-rate coupon filter:** Uses the 2009-01..2010-05 FiscalData auction calendar (`configs/calendars/treasury_auctions_notes_bonds.csv`) as causal warm-up so all 99/103 development months have a full 12-month trailing median. Excludes floating-rate notes (zero duration) and <$1B small-value test auctions; excludes TIPS in the nominal baseline (TIPS-inclusive sensitivity reported alongside). Remaining maturity (`security_term`) is mapped to nearest standard duration proxy (`2y=1.9, 3y=2.8, 5y=4.1, 7y=5.8, 10y=8.4, 20y=13.5, 30y=18.5`) so 2-year reopenings of older 5-year CUSIPs receive 2-year duration rather than 5-year duration.
  4. **H-E3 exact 20-day volatility window:** Requires exactly 20 prior splice-free daily ZN returns ending at `15:00` on $E_m - 3$ (`2010-06` has only 13 prior sessions and `2010-07` seeds the expanding median, giving `n = 97` valid development months).
  5. **Causal and integrity self-checks (all passed):** Across all 145 months, `study.py` corrupts every ZN bar with `ts >= 15:00 ET` on $E_m - 3$ (**90,547,089** future bar observations replaced by `999,999.0`) and asserts exact bit-for-bit equality of entry contract choice (both literal and no-FND), entry price, eligibility, and pre-entry conditioners (`H-E1..H-E3`). Independent raw-bar recomputation of all 126 primary trades matches to `0.0` pbps, and a synthetic clock fixture confirms `14:59` is included, `15:00` is excluded, and early-close fallback picks the day's last bar.

---

## (b) Primary Result and Kill-Criteria Verdicts

Primary trade: **long ZN over the last 3 trading days ($E_m - 3 \to E_m$), 15:00 ET to 15:00 ET.**

| Window | Contract rule | Months (*n*) | Gross (pbps) | Gross *t* | Cost (pbps) | Net (pbps) | Net (bp) | Median (bp) | NW *t* (lag) | 95% HAC CI (pbps) | Hit rate | Sharpe (ann.) | Max DD (pbps) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| **Development** (`2010-06..2018-12`) | **Primary literal front** | **99** | +17.45 | +4.03 | 1.43 | **+16.01** | **+2.54** | +3.68 | **+3.70** (3) | [+7.43, +24.59] | 64.6% | +1.19 | -171.1 |
| Development (`2010-06..2018-12`) | *Causal no-FND (robustness)* | 103 | +17.17 | +4.16 | 1.44 | +15.74 | +2.50 | +3.51 | +3.81 (4) | [+7.54, +23.93] | 65.0% | +1.17 | -168.5 |
| **Validation** (`2019-01..2022-06`) | **Primary literal front** | **27** | +18.53 | +2.03 | 1.39 | **+17.14** | **+2.72** | +1.11 | **+1.88** (2) | [-1.58, +35.85] | 55.6% | +1.16 | -143.0 |
| Validation (`2019-01..2022-06`) | *Causal no-FND (robustness)* | 40 | +16.35 | +1.93 | 1.39 | +14.96 | +2.37 | +1.08 | +1.76 (3) | [-2.19, +32.11] | 55.0% | +0.92 | -259.5 |

Per-contract net USD averages **+$201.10/month** in development and **+$213.36/month** in validation (literal; **+$197.29** and **+$188.13** under causal no-FND). Transaction costs (1.39–1.44 pbps = 0.22 bp of yield) consume less than 9% of the gross move.

### Kill-criteria verdicts (fixed in `README.md` Section 6)

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 1 | **Development:** mean net ≤ 0, or NW *t* < 2.0 → reject | **PASS** | Literal (`n=99`): **+16.01 pbps** (+2.54 bp), NW *t* = **+3.70**. Causal no-FND (`n=103`): +15.74 pbps (+2.50 bp), NW *t* = +3.81. |
| 2 | **Validation:** mean net ≤ 0 → reject | **PASS** | Literal (`n=27`): **+17.14 pbps** (+2.72 bp), NW *t* = **+1.88**. Causal no-FND (`n=40`): +14.96 pbps (+2.37 bp), NW *t* = +1.76. |
| 3 | **Placebo:** other-days 3-day hold earns ≥ half month-end mean with *t* ≥ 2 → reject | **PASS** | Dev other-days: net **-0.11 pbps** (*t* = -0.04), gross **+1.32 pbps** (*t* = +0.46). Val other-days: net **-7.11 pbps** (*t* = -1.66), gross **-5.72 pbps** (*t* = -1.34). Far below half of EOM and never *t* ≥ 2. |
| 4 | **Holdout:** run once by Claude (`2022-07..2026-10`) only if 1–3 pass | **PENDING** | Holdout rows physically absent from extract. All pre-holdout gates pass → **eligible for one-time holdout run**. |

![Cumulative net P&L by window](fig2_cumulative_pnl.png)

---

## (c) Comparison with Hartley and Schwarz (2019)

Our 2010–2018 development sample sits inside Hartley and Schwarz's 1990–2018 futures sample and matches their reported magnitudes across the curve remarkably closely (last 3 trading days, 15:00 ET, gross vs net pbps):

| Tenor (CME root) | Hartley & Schwarz (1990–2018) | Dev gross (pbps) | Dev net (pbps) | Dev net (bp) | Dev NW *t* | Dev Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| 2-year (`ZT`, *n*=90) | — | +3.81 | +2.99 | +1.57 | +2.99 | +1.23 |
| 5-year (`ZF`, *n*=93) | ~+12 pbps | +12.91 | +12.05 | +2.94 | +4.09 | +1.39 |
| **10-year (`ZN`, *n*=99)** | **~+17 pbps** | **+17.45** | **+16.01** | **+2.54** | **+3.70** | **+1.19** |
| Ultra 10y (`TN`, *n*=32, from 2016) | — | +26.08 | +24.73 | +2.94 | +2.84 | +1.58 |
| 30-year (`ZB`, *n*=99) | ~+27 pbps | +31.82 | +29.46 | +2.18 | +3.82 | +1.17 |
| Ultra Bond (`UB`, *n*=99) | — | +42.23 | +40.04 | +2.16 | +3.84 | +1.17 |
| DV01 basket (`ZF ZN ZB UB`, *n*=93) | — | — | — | +2.46 | +4.00 | +1.29 |

Three key comparisons with Hartley and Schwarz stand out:
1. **Cross-tenor structure:** Price returns scale almost linearly with duration (`+3.0` to `+40.0` pbps net), while **yield-equivalent returns peak in the 5y–10y belly** (`ZF` +2.94 bp, `TN` +2.94 bp, `ZN` +2.54 bp vs `ZT` +1.57 bp and `ZB`/`UB` +2.18/+2.16 bp)—consistent with index duration extension concentrated where newly issued 2y/5y/7y notes enter and sub-1-year bonds roll off.
2. **Post-2014 moderation inside development:** Just as the paper's subperiod table shows a smaller effect after 2014, ZN net returns moderate from **+19.16 pbps** (*t* = +3.14, Sharpe +1.41) in `2010–2014` to **+12.23 pbps** (*t* = +2.06, Sharpe +0.91) in `2015–2018`, while remaining statistically significant.
3. **Post-sample persistence (`2019-01..2022-06`):** Contrary to our prior (informed by AUC-1's post-publication decay), the month-end bid did **not** vanish in 2019–2022. Even as the 2021–2022 rate-hike cycle drove other-days 3-day ZN returns to **-5.72 pbps gross (-7.11 pbps net)**, the last three trading days earned **+18.53 pbps gross / +17.14 pbps net** (literal, *n*=27) and **+16.35 gross / +14.96 net** (causal no-FND, *n*=40). However, validation dispersion is roughly twice as large (`NW SE` 8.48–9.10 pbps vs 4.13–4.33 pbps in dev), hit rate drops from 64.6% to 55.0–55.6%, and median drops from +3.68 bp to +1.08–1.11 bp.

---

## (d) Placebo, Daily Profile, Robustness, Conditioners, and Multiple Testing

### 1. Placebos

| Placebo (ZN, 15:00 ET) | Window | *n* months | Gross (pbps) | Gross *t* | Net (pbps) | Net (bp) | Net *t* |
|---|---|---:|---:|---:|---:|---:|---:|
| Other-days 3-day hold (`6th..E-6`) | Development | 103 (1,069 win) | +1.32 | +0.46 | **-0.11** | -0.02 | -0.04 |
| Other-days 3-day hold (`6th..E-6`) | Validation | 42 (442 win) | -5.72 | -1.34 | **-7.11** | -1.13 | -1.66 |
| *Paired EOM minus other-days (literal)* | Development | 99 | +16.08 | +2.84 | **+16.08** | +2.55 | **+2.84** |
| *Paired EOM minus other-days (literal)* | Validation | 27 | +28.44 | +2.12 | **+28.44** | +4.51 | **+2.12** |
| *Paired EOM minus other-days (no-FND)* | Validation | 40 | — | — | **+23.22** | +3.69 | **+2.28** |
| First 3 days of next month (`E -> E+3`, literal) | Development | 72 (31 excl) | -0.34 | -0.06 | -1.77 | -0.28 | -0.33 |
| First 3 days of next month (`E -> E+3`, no-FND) | Development | 102 (1 excl) | **-8.52** | -1.36 | **-9.95** | -1.58 | -1.59 |
| First 3 days of next month (`E -> E+3`, lit & no-FND) | Validation | 39 (3 excl) | **-5.40** | -0.50 | **-6.79** | -1.08 | -0.63 |

The month-end return is **not** a passive long-duration term premium: on all other days of the month, 3-day ZN returns are indistinguishable from zero in development and negative in validation, making the paired month-end minus other-days spread positive and significant (*t* > 2.1) in **both** windows. Over the first three trading days of the next month ($E_m \to E_m + 3$), roughly 35–50% of the month-end rally reverses (`-8.52 pbps` gross in dev under full-coverage no-FND, `-5.40 pbps` gross in val), consistent with a temporary rebalancing demand shock. (Under literal `front_id(E_m)`, 30 of 34 dev roll months are dropped in `E -> E+3` because `rolls` rolls on $E_m + 1$, masking the reversal.)

### 2. Daily Profile (`E-9 .. E+3`)

In development, daily gross returns (15:00→15:00, splice-free `front_id(d)`) are flat/negative from `E-9` through `E-5` (`-0.11, -1.71, -2.86, +0.97, -0.38` pbps), turn mildly positive on `E-4` (+2.68) and `E-3` (+2.70), and surge across the primary 3-day window **`E-2` (+7.79, *t* = +2.25, 67.0% hit)**, **`E-1` (+4.80, *t* = +1.66)**, and **`E+0` (+4.80, *t* = +2.17)**, before reversing on **`E+1` (-5.06)**, `E+2` (-1.26), and `E+3` (-2.21). In validation, the concentration on **`E-2` (+9.06, *t* = +2.44, 66.7% hit)** and **`E+0` (+10.23, *t* = +2.99, 62.5% hit)** persists (`E-1` is -2.24; `E-7` is an isolated +10.01 spike), with net negative drift after month-end (`E+1` -1.75, `E+3` -3.77).

![Daily return profile and close-window volume surge](fig1_daily_profile.png)

### 3. Pre-Registered Conditioners (`H-E1 .. H-E4`, development only, inside 74-test Holm family)

| Conditioner (development, literal ZN) | High bucket | Low bucket | Diff (High − Low) | NW *t* | Raw *p* | Holm *p* (74) |
|---|---|---|---:|---:|---:|---:|
| **H-E1** Index extension (nominal `[E-5, E+1]` > prev-12m med) | +22.71 pbps (*n*=11) | +15.17 pbps (*n*=88) | +7.53 pbps | +0.86 | 0.390 | 1.000 |
| **H-E2** Quarter-ends (`Mar/Jun/Sep/Dec` vs other) | +17.35 pbps (*n*=35) | +15.28 pbps (*n*=64) | +2.07 pbps | +0.19 | 0.851 | 1.000 |
| **H-E3** Trailing 20d realized vol > expanding med | +13.96 pbps (*n*=33) | +14.37 pbps (*n*=64) | -0.41 pbps | -0.05 | 0.963 | 1.000 |
| **H-E4** Close window `15:00->16:00` on `E_m` vs other days | -0.62 pbps (*n*=100) | -0.13 pbps (*n*=2,042) | -0.49 pbps | -0.78 | 0.433 | 1.000 |

None of the four conditioners reaches significance—the month-end bid is broad across regimes rather than concentrated in a single subgroup:
- **H-E1 diagnostic:** Strict `>` fires in only 11/99 dev months because Treasury held 2y/5y/7y offering sizes flat across 2010–2017, creating exact ties with the 12-month median in **49 of 99** development months. Including TIPS (`n_hi=51`, diff `-1.77 pbps, t=-0.22`) or full-month nominal issuance including 15th-of-month 3y/10y/30y refundings (`n_hi=42`, diff `+0.66 pbps, t=+0.08`, exploratory) also shows no significant split.
- **H-E2:** Quarter-ends (+17.35 pbps) and non-quarter-ends (+15.28 pbps) earn nearly identical returns, pointing to monthly bond-index extension rather than quarterly balance-sheet window dressing.
- **H-E3:** High-vol and low-vol months earn essentially identical price bps (+13.96 vs +14.37 pbps), USD (+$173.6 vs +$182.6), and yield bp (+2.22 vs +2.28 bp; vol-scaled `net / rv20`: 0.36 vs 0.60, *t* = -0.83).
- **H-E4 & answering the close-window question:** How much of the month-end bid falls in the `15:00–16:00` ET close window? **Effectively zero.** On `E_m`, `15:00 → 16:00` averages **-0.62 pbps** (*t* = -1.02, *n*=100) in development and **+0.05 pbps** (*t* = +0.03, *n*=38) in validation (vs `-0.13` and `+0.07` pbps on other days). Yet intraday 15-minute volume ratios (Figure 1, Panel B) show why NY Fed studies find massive close-window activity: in 2010–2018 and 2019–2020, month-end ZN volume spiked **2.64×** and **5.16×** normal in `14:45–15:00` (with `15:45–16:00` flat at `0.97×` in dev); in **2021–2022**, the spike shifted abruptly to **`15:45–16:00` (`7.19×` normal volume, 173k contracts)** and `16:00–16:15` (`5.78×`, with a `-2.86 pbps` immediate post-16:00 giveback). That close-window surge is high-volume execution matching at the index snap—the directional price appreciation is already embedded over $E_m - 2$ through $E_m$ before 15:00 ET.

### 4. Robustness Checks

| Robustness cut (ZN, `t=3`, 15:00, net pbps) | Dev literal (*n*, mean, *t*) | Dev no-FND (*n*, mean, *t*) | Val literal (*n*, mean, *t*) | Val no-FND (*n*, mean, *t*) |
|---|---|---|---|---|
| Baseline (1.0 tick + $2.50) | 99, **+16.01** (+3.70) | 103, **+15.74** (+3.81) | 27, **+17.14** (+1.88) | 40, **+14.96** (+1.76) |
| Cost stress (1.5 ticks + $2.50; ~2.0 pbps) | 99, +15.39 (+3.56) | 103, +15.12 (+3.66) | 27, +16.54 (+1.82) | 40, +14.36 (+1.69) |
| Subperiod `2010–2014` vs `2015–2018` | 54, +19.16 (+3.14) / 45, +12.23 (+2.06) | 55, +19.47 (+3.26) / 48, +11.46 (+2.19) | — | — |
| Roll months (`Feb/May/Aug/Nov`) vs other | 30, +10.93 (+1.79) / 69, +18.22 (+3.32) | 34, +10.69 (+1.85) / 69, +18.22 (+3.32) | 0 (dropped) / 27, +17.14 (+1.88) | 13, +10.43 (+0.59) / 27, +17.14 (+1.88) |
| Ex FOMC statements in `(E-3, E]` | 82, **+17.72** (+3.80) | 86, **+17.31** (+3.87) | 18, +9.90 (+1.05) | 31, +10.12 (+1.07) |
| *Only* FOMC statements in `(E-3, E]` | 17, +7.76 (+0.80) | 17, +7.76 (+0.80) | 9, +31.63 (+1.90) | 9, +31.63 (+1.90) |
| Ex FOMC statements + minutes `(E-3, E]` | 79, +18.08 (+3.84) | 83, +17.74 (+3.93) | 18, +9.90 (+1.05) | 31, +10.12 (+1.07) |
| Ex `degraded` sessions in `[E-3, E]` | 98, +16.24 (+3.73) | 102, +15.95 (+3.84) | 26, +18.48 (+1.95) | 39, +15.80 (+1.80) |
| Ex US-holiday half-session endpoints | 96, +14.65 (+3.40) | 100, +14.34 (+3.53) | 27, +17.14 (+1.88) | 38, +12.66 (+1.56) |
| Concentration: drop top 3 months | 96, **+13.18** (+3.24) | 100, **+13.01** (+3.31) | 24, +5.49 (+0.64) | 37, +5.87 (+0.72) |

- **Payrolls:** Zero BLS Employment Situation (`empsit`) releases fall inside `[E_m - 3, E_m]` across 2010–2022.
- **By year:** 8 of 9 development years are positive under literal (`2017` is `-1.39` pbps; **9 of 9** positive under causal no-FND, `2017` `+0.35`). In validation, 3 of 4 years are positive (`2019` +24.18 / +17.33 no-FND; `2020` +21.47 / +20.73; `2021` -9.99 / -4.44; `2022 H1` +49.73 / +39.39 right through the 2022 rate-hike selloff).
- **Important honest caveats in validation:** Unlike development (where dropping FOMC meetings *improves* net return to `+17.72 pbps, t=+3.80`), in validation the 9 FOMC-statement months earned `+31.63 pbps` (`t=+1.90`), while non-FOMC months earned `+9.90` literal / `+10.12` no-FND (`t=+1.05 / +1.07`). Dropping the top 3 validation months (`2022-06` +145.6, `2021-11` +134.2, `2022-02` +101.3 under no-FND) reduces validation net to `+5.87 pbps (t=+0.72)`—still positive, but far less certain than development (`+13.01 pbps, t=+3.31` ex-top-3).
- **Roll weeks (`Feb/May/Aug/Nov`):** In both windows, roll-week month-ends average ~`+10.5 pbps` versus ~`+17–18 pbps` in non-roll months, though positive in both. On the 30 common dev roll months where both contracts exist, `causal_no_fnd` and `literal_front` returns have correlation `0.9934` and mean difference `-0.72 pbps` (median `+0.01 pbps`).

### 5. Secondary Family, Multiple Testing, and Exploratory Variants

- **Pre-registered family (`n = 74` = 70 secondary grid cells + 4 conditioners, development only):**
  - **70 of 70** grid cells have positive mean net return; **29 of 70** survive two-sided **Holm-Bonferroni at $\alpha = 0.05$** across all 74 tests (including the primary cell `ZN_t3_1500` at `holm_p = 0.0191`). Across horizons on ZN (15:00), net return grows smoothly from `t=1` (+3.01 pbps, *t*=+1.31) and `t=2` (+8.04, *t*=+2.13) to `t=3` (+16.01, *t*=+3.70), `t=4` (+18.01, *t*=+4.00), and `t=5` (+20.58, *t*=+3.94); 15:00 slightly beats 16:00 across nearly every cell.
  - **Deflated Sharpe Ratio (Bailey & López de Prado 2014, cross-sectional std of 70 per-month Sharpes = 0.0926):**
    - Highest raw Sharpe cell: `TN_t5_1500` (`SR_ann = +1.64`, *n*=32 post-2016) → **DSR = 0.909** (*N*=70), **0.908** (*N*=74), **0.906** (*N*=78 all evaluated).
    - Highest NW *t* and full-sample DSR cell: `ZF_t5_1500` (`SR_ann = +1.43`, NW *t* = +4.42, *n*=93) → **DSR = 0.943** (*N*=70), **0.941** (*N*=74), **0.939** (*N*=78). Under causal no-FND (`n=103`), `ZF_t5_1500` reaches `SR_ann = +1.49`, NW *t* = +5.04, **DSR = 0.969** (*N*=70) / **0.968** (*N*=74).
    - Pre-registered primary `ZN_t3_1500` (`SR_ann = +1.19`, skew = -0.63, kurtosis = 4.56, *n*=99) has DSR = **0.849** if treated as searched across 70 trials (though it was pre-registered, not selected from the grid).
- **EXPLORATORY variants evaluated (`n = 4`; total `n_variants_evaluated = 78`):**
  1. `exp_causal_no_fnd_zn_t3_1500` (**EXPLORATORY**): Causal no-FND roll rule on ZN (`t=3, 15:00`): dev **+15.74 pbps** (*t*=+3.81, *n*=103), val **+14.96 pbps** (*t*=+1.76, *n*=40).
  2. `exp_long_short_cycle_zn_no_fnd` (**EXPLORATORY**): Duration-neutral 6-day cycle (Long $E-3 \to E$ + Short $E \to E+3$, 2 round trips): dev **+22.14 pbps** (+3.51 bp, *t*=+2.59, SR +1.02, *n*=102), val **+15.63 pbps** (+2.48 bp, *t*=+1.07, SR +0.62, *n*=39). Adds mean return over long-only, but the short leg adds substantial variance (including payrolls in $E+1..E+3$), lowering Sharpe and deepening max drawdown (-517 pbps dev).
  3. `exp_belly_fly_2s5s30s_no_fnd` (**EXPLORATORY**): DV01-neutral 2s5s30s butterfly (`+1.0 ZF - 0.5 ZT - 0.5 ZB`, zero outright duration): dev **+0.94 bp gross (*t*=+3.08)** / **+0.42 bp net (*t*=+1.39, *n*=103)**; val **+0.73 bp gross (*t*=+1.20)** / **+0.31 bp net (*t*=+0.52, *n*=40)**. Confirms statistically real gross 5-year belly richening at month end, but three-leg costs (0.41–0.51 bp) absorb over half of it.
  4. `exp_he1_full_month_nominal_issuance` (**EXPLORATORY**): Full-month nominal issuance conditioner on dev ZN: high +16.39 vs low +15.73 pbps (diff +0.66, *t*=+0.08).

---

## (e) Data Problems Found (with Exact Evidence)

1. **Extract roll-drop bug (critical):** In `src/ustalpha/data/reference.py` (`choose_fronts`), `second_id` is defined strictly as a *later-expiring* contract (`exp > front.exp`), never the expiring front contract after a roll. Because `scripts/study_extract_eom1.py` filters `bars_1m` to `instrument_id IN (front_id, second_id)`, whenever a contract rolls on or before $E_m$, the entry front contract vanishes from `bars_1m` on $E_m$. For ZN (`t=3`), this happened in 4 dev months (`2014-11`, `2015-11`, `2016-05`, `2017-08`) and **all 14 validation Feb/May/Aug/Nov roll months** (`2019-02` through `2022-05`, dropping `n` from 40 to 27), and up to 26–27 roll months in `ZT` and `ZF`. It also drops 30/34 dev roll months in `first_3d_next_month`.
2. **Databento `degraded` month-end outages (`dataset_condition.parquet`):**
   - **`2020-06-30` (`E_m` of June 2020):** Marked `degraded`; `sessions.parquet` stops at `last_hm_own_date = 10:10`, yielding **0 rows** in the 11:00–17:00 ET extract for all 6 roots (`ZT, ZF, ZN, TN, ZB, UB`). Excluded from all 15:00 and 16:00 calculations.
   - **`2020-02-28` (`E_m` of Feb 2020) and `2020-02-27` (`E_m - 1`):** Both marked `degraded`. On `2020-02-28`, bars `11:00–14:59` ET are completely absent across all 6 roots (`120` bars in `[15:00..16:59]` only), making the primary `15:00` trade unpriceable (`2020-02` excluded). On `2020-02-27`, ZN front has a 3h11m outage from `13:19` to `16:30` ET.
3. **US Federal Holiday Globex half-sessions marked `regular == True`:** 89 regular sessions end before 15:00 ET, including **Memorial Day `2021-05-31`** landing directly on `E_m` (`n_bars=655`, `last_hm_own_date=12:59`, ZN 11:00–12:59 vol = 22,077 vs ~500k normal) and Thanksgiving/Memorial Day landing on $E_m - 3$ (`2010-11-25`, `2012-05-28`, `2018-05-28`, `2021-11-25`). Moreover, the same federal holidays between `2012-11-22` and `2014-02-17` are absent from `sessions.parquet`, creating a calendar inconsistency across eras. Dropping holiday endpoints leaves dev (`+14.65 pbps, t=+3.40`) and val (`+12.66 pbps` no-FND, *t*=+1.56) intact.
4. **Pre-launch `TN` rows:** `bars_1m('TN')` contains **7,040 rows** from the old pre-2016 TN contract (2010–2012, including 3 days with zero `is_front` bars), cleanly excluded via `quality.csv` (`separate`, `< 2016-01-12`).
5. **Phantom Sunday session:** `sessions.parquet` contains `2018-08-05` (`n_bars = 1`, `17:59`, `regular = False`), cleanly excluded by `regular == True`.
6. **`ZT` tick-change metadata discrepancy:** `instruments.parquet` assigns `min_price_increment = 1/256` to `ZTH9` starting `2018-12-03`, whereas actual front ZT trades remain strictly on the `1/128` grid through `2019-01-11` and first trade at `1/256` on `2019-01-14`. This affects only 1 month (`2018-12`) by 0.37 pbps (`ZT` dev mean net moves from +2.986 to +2.982 pbps).
7. **Other minor gaps:** `2014-10-03` vendor gap (`quality.csv` `exclude`, absent from `sessions.parquet`, coincides with the 3rd trading day of Oct 2014); `2010-07-05` (July 4th observed) has 0 bars in 11:00–17:00 for `UB`. Zero duplicate `(ts, instrument_id)` rows and zero non-positive/NaN prices exist in any root.

---

## (f) What We Would Change and Why (Before Running the Holdout)

1. **Fix the extract and amend the contract rule to causal no-FND before running the `2022-07..2026-10` holdout:** Since 2019, 100% of quarterly ZN rolls finish before $E_m$. Running the holdout with the current extract and literal `front_id(E_m - 3)` would silently drop ~17 of the 52 holdout months. Updating the extract to retain the outgoing front contract for 5 sessions post-roll fixes the literal rule; better yet, adopting the causal no-FND rule (entering `second_id` in Feb/May/Aug/Nov) matches live Treasury desk practice by avoiding First Notice Day physical delivery risk while preserving 100% causality.
2. **Keep the v1 specification (`ZN`, `t=3`, `15:00`) locked for the holdout, but note portfolio implementation options:** We do **not** propose switching to `ZF t=5` before holdout—that would incur selection bias. If v1 passes holdout, an equal-DV01 basket (`ZF, ZN, ZB, UB`, dev Sharpe +1.29, `holm_p = 0.0086`) or belly-tilted execution is a natural production refinement.
3. **Adopt a US cash-market (SIFMA) trading-day calendar for future versions:** Excluding US Federal Holiday Globex half-sessions (such as Memorial Day `2021-05-31`) aligns $E_m$ with the actual cash bond-index rebalancing day.
4. **Honest risks going into the `2022-07..2026-10` holdout:** Passing development and validation is **not** a guarantee of holdout survival (as AUC-1b demonstrated). Validation volatility doubled, non-FOMC validation months averaged `+10.12 pbps` (*t* = +1.07), ex-top-3 validation averaged `+5.87 pbps` (*t* = +0.72), and heightened awareness after Hartley and Schwarz (2019) plus elevated post-2022 rate volatility and Treasury supply could compress or overwhelm the ~2.5 bp/month signal over a 52-month holdout.

---

## (g) Plain-Language Summary (for Website)

At the end of every month, major bond indices add newly issued U.S. Treasuries and drop bonds with less than a year left to maturity, which raises the index's average maturity and forces index-tracking funds and insurers to buy longer-dated bonds. Testing CME 10-year Treasury futures from 2010 through mid-2022, we find that buying three trading days before month-end at 3:00 p.m. New York time and selling at 3:00 p.m. on the final trading day earned about +16 price basis points (+2.5 basis points of yield, roughly $200 per contract) per month after trading costs during 2010–2018, and +15 to +17 price basis points per month during 2019–2022 even as bonds suffered a severe bear market on all other days of the month. Almost none of this price gain happens during the final 3:00–4:00 p.m. close window—even though closing-hour trading volume jumped more than sevenfold in 2021–2022—because the buying pressure builds over the preceding three days and partially reverses in the first three days of the next month. Because the trade passed all three pre-registered development, validation, and placebo checks, it now advances to a single, untouched out-of-sample test on 2022–2026 data.
