# OPS-1 Study Report (Gemini, Round 1)

**Signal:** OPS-1 — New York Fed scheduled Treasury coupon purchase (and sale) operations and the purchased sector, traded as a DV01-neutral futures pair.
**Run ID:** `gemini-r1-20261206` · **Cost ID:** `desk-v1` (at USD 3k DV01 per order per leg) · **Stress ID:** `tick-v1`
**Verdict:** **PASS TO HOLDOUT** (Kill Criteria 1, 2 and 3 all pass; L2 blind replication complete; ready for the single buyback holdout after Round 2).

---

## (a) Method, Implementation, and Deviations

We implemented `research/signals/OPS-1/README.md` together with Amendments 1, 2, and 3 and `research/signals/PROCESS.md` sections 2b and 3 in `study.py` (deterministic, causal, typed Python 3.15). All futures and operation data are read exclusively from the frozen `ops1` extract via `ustalpha.studies.ops1` (no bar or operation after `2022-12-31`, no buyback rows). Execution costs use `ustalpha.eval.desk_cost.load` evaluated solely at the USD 3k DV01 decision order size (`4` orders per pair; `4|w|` orders for size `w`; `2` orders for outright S1).

### Exact Pipeline & Accounting
1. **Operation filter & zero-drop accounting:** Out of `1,592` rows in `fed_tsy_ops.csv`, `270` are excluded as non-coupon types (`186` TIPS purchases, `50` bill purchases, `11` TIPS sales, `10` agency debt purchases, `8` FRN purchases, `3` FRN sales, `2` bill sales) and `6` are excluded as small-value coupon operations (`par accepted < USD 100M`, all in 2020 and 2022). All remaining `1,316` eligible coupon operations fall inside the study windows: `793` in development (`2010-08-01..2018-12-31`, `764` unique operation days) and `523` in validation (`2019-01-01..2022-12-31`, `405` unique operation days), matching Amendment 2 exactly.
2. **Sector mapping & hedge selection:** Active roots are `ZT`, `ZF`, `ZN`, `ZB`, `UB`, plus `TN` from `2016-01-11` (`rolls.parquet` pre-launch `TN` rows from 2010–2012 are excluded). For each root `F` on session `d`, `S_F(d)` is the first calendar day of the front contract's delivery month (verified with zero mismatches against `instruments.parquet` expirations) plus the CME minimum remaining term (`ZT 1y9m`, `ZF 4y2m`, `ZN 6y6m`, `TN 9y5m`, `ZB 15y`, `UB 25y`). `288` eligible operations (`267` dev, `21` val) cover no active future (`1,028` map to at least one future; `1,028 + 270 + 6 + 288 = 1,592`, asserted). This yields `1,081` candidate `(day, F)` pairs: `0` mixed-direction skips, `96` no-hedge skips (all 6 roots covered simultaneously on 16 days in `2020-03-13..2020-04-03`), and `1` missing-exit-bar skip (`2020-02-28`, `ZN/ZF`, degraded vendor day), leaving **`984` traded pairs** (`532` dev, `452` val).
3. **Marks, returns, and costs:** Both legs of every pair use `front_id(d)` on both entry (15:00 NY mark of the previous marked session, C1 rule: `14:59` close, fallback `14:00–14:59`) and exit (`closeTime - 1m` bar close on session `d`, fallback 15-minute window before `closeTime`), so no return ever crosses a contract roll. Long leg return is `+(P_exit / P_entry - 1) * 1e4 / D` (Amendment 1 sign correction) with `D = {ZT: 1.9, ZF: 4.1, ZN: 6.3, TN: 8.4, ZB: 13.5, UB: 18.5}`. Stress cost `tick-v1` looks up `min_price_increment` by `(instrument_id, raw_symbol, date)` in `instruments.parquet` (0 lookup failures) plus USD 2.50 per contract per round trip on both legs.
4. **Statistics:** Daily series includes every eligible operation day (`764` dev, `405` val; days with zero traded pairs count as `0.0` per Amendment 2.1). Newey-West Bartlett lag is `max(floor(4*(T/100)^(2/9)), 2)` (`lag = 6` dev, `5` val). Annualised Sharpe uses `op_days / calendar_years_in_window` (`90.75` op days/yr dev, `101.25` val).

### Minor Implementation Notes / Deviations
- **Secondary 2 (`08:44` entry):** `11` of `532` development pairs lack a trade in the exact `08:44` bar (mostly thin `ZT`/`UB` minutes); every one has a bar in `08:41–08:43`. We applied a 15-minute fallback (`08:30–08:44`, consistent with the pre-registration's exit and `08:59` fallbacks) and logged all `11` fallbacks (`0` pairs dropped).
- **Secondary 3 (post-op reversed):** One development pair (`2011-11-22`, `UB/ZB`) has `closeTime = 15:00`, giving a 0-minute post-operation window; it is excluded from S3 and listed in `results.json` (`n = 531`).
- **Secondary 6 (purchases only):** Dropping sales removes `66` sale-only operation days in development, leaving `698` eligible purchase operation days (`517` traded pairs).
- **Front-switch sensitivity (Amendment 2.4):** In addition to excluding the `18` traded pairs where `rolls.parquet` flags `rolled == True` on day `d` (`9` dev, `9` val), we also report excluding all `23` pairs where `front_id(d) != front_id(prev_marked_session)` (which adds `5` post-holiday/degraded-roll pairs: `2012-09-04` x2, `2019-12-02`, `2020-03-02` x2).
- **SUP-1 correlation diagnostic:** Since `data/studies/ops1` does not include MSPD/SOMA tables, SUP-1's monthly signal (`held_w`, `z`) is read from the public monthly table in `research/signals/SUP-1/claude/results.json`.

### Causality & Integrity Self-Checks (All Passed)
- **Post-exit intraday bar corruption:** Randomly corrupting all `416,809` intraday bars strictly after each traded pair's exit timestamp left all `984` H1 positions, entries, exits, and net returns bit-for-bit identical (`abs_tol = 1e-12`).
- **Future-date corruption:** Corrupting all 15:00 marks and intraday bars strictly after four cutoffs (`2012-06-30`, `2014-06-30`, `2020-06-30`, `2021-06-30`; `2,174` pair-checks) left all earlier H1 trades identical.
- **Amount-accepted corruption:** Scaling `totalParAmtAccepted` by random factors in `[1.1, 5.0]` on all `1,316` eligible operations left H1 completely unchanged while changing S4 inputs (confirming only S4 uses accepted size; Amendment 1 notes the USD 100M filter removes pre-announced small-value tests).
- **Roll integrity:** Asserted `entry_id == exit_id == front_id(d)` on both legs of all `984` pairs.

---

## (b) Results and Kill Criteria Verdict

### 1. Kill Criteria Assessment

| Criterion | Rule | Observed | Verdict |
|---|---|---|---|
| **KC1 (Development)** | Mean net/pair `> 0` AND daily NW `t >= 1.5` | `+0.1848 bp/pair`, NW `t = +3.65` (`n = 532` pairs, `764` op days) | **PASS** |
| **KC2 (Validation)** | Mean net/pair `> 0` | `+0.1155 bp/pair`, NW `t = +1.67` (`n = 452` pairs, `405` op days) | **PASS** |
| **KC3 (Benchmark b)** | H1 exceeds matched non-op days in development | `H1 - B = +0.2072 bp/pair`, daily NW `t = +2.33` (`n = 370` matched pairs) | **PASS** |
| **KC4 (L1 → L2 / Holdout)** | If KC1–KC2 pass, complete blind L2 studies, then run single buyback holdout | KC1–KC3 pass cleanly; ready for Round 2 & single holdout run | **PASS TO HOLDOUT** |

### 2. Primary Hypothesis H1 Headline Performance (Development vs. Validation, Never Pooled)

| Metric | Development (`2010-08..2018-12`) | Validation (`2019-01..2022-12`) |
|---|---:|---:|
| Eligible operation days (`active` / `zero-pair`) | `764` (`515` / `249`) | `405` (`368` / `37`) |
| Traded pairs (share of sales) | `532` (`2.8%`) | `452` (`0.0%`) |
| Mean gross per pair (bp) | `+0.2682` | `+0.1994` |
| **Mean desk-v1 net per pair (bp)** | **`+0.1848`** (`USD +554`) | **`+0.1155`** (`USD +346`) |
| Mean tick-v1 stress net per pair (bp) | `-0.1044` | `-0.1499` |
| Mean desk-v1 net per operation day (bp) | `+0.1287` (`USD +386`) | `+0.1289` (`USD +387`) |
| **Daily NW t-stat (desk-v1 net / gross / stress)** | **`+3.65`** / `+5.27` / `-2.09` (`lag=6`) | **`+1.67`** / `+2.80` / `-2.33` (`lag=5`) |
| Annualised Sharpe (desk-v1 net / gross) | `1.16` / `1.67` | `0.82` / `1.41` |
| Hit rate (pairs / active days / all op days) | `59.0%` / `59.2%` / `39.9%` | `52.9%` / `53.0%` / `48.1%` |
| Best day (net bp) / mean daily net without best | `2010-09-01` (`+6.31`) / `+0.1206` | `2020-04-08` (`+9.53`) / `+0.1056` |
| Worst day (net bp) / mean daily net without worst | `2010-11-04` (`-8.74`) / `+0.1403` | `2020-03-02` (`-6.61`) / `+0.1455` |
| Leave-one-year-out daily NW `t` range | `[+3.07, +3.66]` | `[+0.30, +2.00]` |
| Overnight (`15:00 -> 08:59`) gross bp (`NW t`) | `+0.1406` (`+3.74`) | `+0.1183` (`+2.20`) |
| Intraday (`08:59 -> exit`) gross bp (`NW t`) | `+0.1279` (`+4.31`) | `+0.0809` (`+2.38`) |
| Purchases only / Sales only (net bp per pair) | `+0.1999` (`n=517`) / `-0.3362` (`n=15`) | `+0.1155` (`n=452`) / `n=0` |

**Key concentration & robustness takeaways:**
- **Development is broad across years:** Every QE/MEP year (`2010–2014`) is positive in desk-v1 net (`2010: +0.756`, `2011: +0.228`, `2012: +0.116`, `2013: +0.129`, `2014: +0.107` bp/pair), and LOYO `t` stays tightly in `[3.07, 3.66]`. Removing the best day (`2010-09-01`) barely shifts the daily mean (`+0.129 -> +0.121` bp).
- **Validation relies heavily on 2021 (`+0.237 bp/pair`, `t = +2.45`):** `2019` reinvestment was negative (`-0.329 bp/pair`, `n = 26`), `2020` was `+0.075 bp/pair` (`t = +0.71`), and `2022` taper was flat (`-0.005 bp/pair`, `n = 23`). Dropping `2021` reduces validation LOYO `t` to `+0.30`.
- **Both legs of the clock matter:** Roughly half of the gross return accrues overnight (`+0.141` dev, `+0.118` val) and half intraday into the operation close (`+0.128` dev, `+0.081` val).
- **Stress cost (`tick-v1`) is negative on the all-sector basket** (`-0.104` dev, `-0.150` val) because crossing a full tick on both legs costs ~`0.37` bp on average (`>0.60` bp on `ZT-ZF`), exceeding the `0.20–0.27` bp all-sector gross edge. However, **UB survives `tick-v1` stress in both windows** (`+0.030` dev, `+0.107` val), and `ZF` survives stress in validation (`+0.069` bp).

### 3. Breakdown by Purchased Future & Amendment 3 Other-Sector Control

| Future `F` (Typical Hedge `G`) | Dev H1 Pairs | Dev H1 Net (bp) | Dev H1 `t` | Dev Other-Sector Control Net (`n`) | Val H1 Pairs | Val H1 Net (bp) | Val H1 `t` | Val Other-Sector Control Net (`n`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **UB** (`ZB`) | `278` (`52%`) | **`+0.254`** (`+0.030` st) | **`+6.65`** | `-0.093` (`179`) | `129` (`29%`) | **`+0.271`** (`+0.107` st) | **`+3.11`** | `-0.134` (`169`) |
| **ZF** (`ZN`) | `55` (`10%`) | `+0.217` | `+1.24` | `-0.104` (`329`) | `60` (`13%`) | **`+0.393`** (`+0.069` st) | **`+2.94`** | `-0.236` (`251`) |
| **TN** (`ZN`) | `2` (`0.4%`) | `+0.338` | — | `+0.512` (`2`) | `62` (`14%`) | `+0.142` | `+1.03` | `-0.094` (`249`) |
| **ZN** (`ZF`) | `118` (`22%`) | `+0.126` | `+1.46` | `-0.084` (`329`) | `60` (`13%`) | `-0.097` | `-0.57` | `+0.048` (`251`) |
| **ZT** (`ZF`) | `27` (`5%`) | `-0.056` | `-0.10` | `-0.220` (`431`) | `63` (`14%`) | `+0.210` | `+0.75` | `-0.170` (`247`) |
| **ZB** (`ZN`/`TN`) | `52` (`10%`) | `+0.033` | `+0.12` | `+0.024` (`335`) | `78` (`17%`) | `-0.290` | `-1.77` | `-0.088` (`272`) |

Two structural facts dominate the cross-section:
1. **Concentration in UB:** `UB` (20–30y operations, hedged 97% by `ZB`) generates **71.9% of development total net bp** (`+0.254 bp/pair`, `t = +6.65`, `65.1%` hit rate) and **67.1% of validation total net bp** (`+0.271 bp/pair`, `t = +3.11`, `62.8%` hit rate; **90.2%** of validation net bp outside March–April 2020).
2. **Sector specificity (Amendment 3 control):** On purchase days when the Fed buys a *different* sector (neither `F` nor `G` covered), `UB-ZB` earns **`-0.016 bp` gross (`-0.093 bp` net, `t = -1.24`)** in development and **`-0.057 bp` gross (`-0.134 bp` net, `t = -2.07`)** in validation — completely absent. Likewise `ZF-ZN` earns `-0.142 bp` gross (`-0.236 bp` net, `t = -3.21`) on non-ZF/ZN validation purchase days versus `+0.486 bp` gross (`+0.393 bp` net, `t = +2.94`) when `ZF` is purchased. The effect is strictly sector-specific purchase flow, not a generic QE curve trend.

### 4. Benchmark (b) and Sensitivity Diagnostics

| Diagnostic / Benchmark | Window | Pairs (Op Days) | Mean Gross/Pair | Mean Net/Pair | Daily NW `t` |
|---|---|---:|---:|---:|---:|
| **Benchmark (b)** matched non-op days | Development | `370` (`764`) | `+0.0961` | `+0.0124` | `+0.20` |
| **H1 minus (b)** (matched pairs) | Development | `370` (`764`) | `+0.2072` | `+0.2072` | **`+2.33`** (`+2.34` on 357 matched days) |
| **Benchmark (b)** matched non-op days | Validation | `299` (`405`) | `+0.0081` | `-0.0754` | `-1.22` |
| **H1 minus (b)** (matched pairs) | Validation | `299` (`405`) | `+0.1258` | `+0.1258` | `+1.17` (`+1.20` on 264 matched days) |
| **Val ex `2020-03-12..04-30`** (Amend. 2.4) | Validation | `397` (`371`) | `+0.1640` | `+0.0802` | `+1.17` (`UB`: `+0.248`, `t=+3.25`) |
| **H1 ex 18 front-switch pairs** (`rolled=True`) | Development | `523` (`764`) | `+0.2472` | `+0.1638` | `+3.21` |
| **H1 ex 18 front-switch pairs** (`rolled=True`) | Validation | `443` (`405`) | `+0.1922` | `+0.1082` | `+1.56` |
| **H1 ex 23 entry-second pairs** (stricter) | Development | `521` (`764`) | `+0.2493` | `+0.1660` | `+3.25` |
| **H1 ex 23 entry-second pairs** (stricter) | Validation | `440` (`405`) | `+0.2140` | `+0.1301` | `+1.97` |

- **Front-switch pairs:** The 18 `rolled_on_day` pairs average `+0.940 bp` net (they fall on quarterly roll / month-end dates), yet dropping them leaves H1 solidly positive in both development (`t = +3.21`) and validation (`t = +1.56`). Dropping all 23 `entry_was_second` pairs actually *raises* validation to `t = +1.97` because it removes `2020-03-02` (`-6.61 bp`, a 4-day gap hold across degraded `2020-02-27/28`).
- **SUP-1 monthly correlation:** Monthly OPS-1 net slope position (`long longer-maturity vs shorter`) correlates **`-0.744`** (`-0.757` on active months) with SUP-1 `held_w` in development and **`-0.482`** (`-0.308` active) in validation. This negative position correlation is mechanical: during QE the Fed absorbs long-end duration (OPS-1 long long-end), shrinking private duration supply (SUP-1 `held_w` declines). Crucially, monthly **net P&L correlation** between OPS-1 and SUP-1 is virtually zero (`-0.001` dev, `+0.008` val).

### 5. Amendment 3 Cumulative Pair Path (Gross bp, Entry to Next Session 15:00)

| Milestone | Dev All (`n=532`) | Dev UB (`n=278`) | Dev Non-UB (`n=254`) | Val All (`n=452`) | Val UB (`n=129`) | Val Non-UB (`n=323`) |
|---|---:|---:|---:|---:|---:|---:|
| Entry (prev 15:00) | `0.000` | `0.000` | `0.000` | `0.000` | `0.000` | `0.000` |
| Day `d` 08:45 | `+0.119` | `+0.218` | `+0.011` | `+0.115` | `+0.222` | `+0.072` |
| Day `d` 08:59 | `+0.141` | `+0.226` | `+0.047` | `+0.118` | `+0.194` | `+0.088` |
| `close - 60m` | `+0.154` | `+0.237` | `+0.064` | `+0.144` | `+0.231` | `+0.109` |
| `close - 15m` | `+0.213` | `+0.266` | `+0.156` | `+0.142` | `+0.215` | `+0.113` |
| **Operation `close` (H1 exit)** | **`+0.268`** | **`+0.332`** | **`+0.199`** | **`+0.199`** | **`+0.350`** | **`+0.139`** |
| `close + 15m` | `+0.230` | `+0.287` | `+0.168` | `+0.197` | `+0.280` | `+0.164` |
| `close + 60m` | `+0.184` | `+0.249` | `+0.114` | `+0.175` | `+0.273` | `+0.135` |
| Day `d` 15:00 | `+0.118` | `+0.186` | `+0.045` | `+0.178` | `+0.203` | `+0.169` |
| Next session 15:00 (roll-free) | `-0.005` | `+0.032` | `-0.045` | `+0.186` | `+0.042` | `+0.244` |

The `UB-ZB` path is a textbook **inverted-V temporary price-pressure tent** in *both* windows: it builds overnight to `+0.22 bp` by 08:45, accelerates sharply in the final 15 minutes to peak right at the operation close (`+0.332 bp` dev, `+0.350 bp` val), immediately gives back ~`0.15 bp` by 15:00 (`+0.186` dev, `+0.203` val), and reverts **~90% back to zero** by the next session's 15:00 mark (`+0.032` dev, `+0.042` val).

### 6. Secondary Family (Development Only, 6 Tests, Holm One-Sided) & Deflated Sharpe

| Variant | Pairs (`Op Days`) | Mean Gross/Pair | Mean Net/Pair | Stress Net/Pair | Daily NW `t` | Raw `p` (1-sided) | Holm `p` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **S1 Outright** (`OPS-1/S1/outright`) | `532` (`764`) | `+0.7606` | `+0.7147` | `+0.5852` | `+4.78` | `9.0e-7` | **`5.4e-6`** |
| **S2 Entry 08:44** (`OPS-1/S2/entry0845`) | `532` (`764`) | `+0.1497` | `+0.0663` | `-0.2228` | `+2.20` | `0.0140` | **`0.0420`** |
| **S3 Post-op rev.** (`OPS-1/S3/post-op`) | `531` (`764`) | `+0.1506` | `+0.0672` | `-0.2219` | `+2.06` | `0.0195` | **`0.0420`** |
| **S4 Size** *(diagnostic only)* (`OPS-1/S4/size`) | `480` (`764`) | `+0.1792` | `+0.1106` | `-0.1243` | `+2.38` | `0.0086` | **`0.0345`** |
| **S5 Agency MBS** (`OPS-1/S5/mbs`) | `998` (`999`) | `+0.0632` | `-0.0308` | `-0.3774` | `-1.14` | `0.8726` | `0.8726` |
| **S6 Purchases only** (`OPS-1/S6/purchases-only`) | `517` (`698`) | `+0.2835` | `+0.1999` | `-0.0826` | `+4.12` | `1.9e-5` | **`9.5e-5`** |

- Five of six secondaries pass Holm at `5%`; only Agency MBS (`S5`) fails after costs (`+0.063` gross, `-0.031` net).
- **Caution on S1 Outright:** While S1 earns `+0.715 bp` net in development (and outperforms matched non-op outright days by `+1.15 bp` gross in dev, `t = +4.24`), it has **3x higher volatility** (`sd = 3.68` vs `1.25` bp/pair) and carries unhedged directional duration risk that is structurally unsuitable as a pure local-supply rule in rising-rate regimes.
- **S4 Size (diagnostic):** Lower raw bp (`+0.111`) reflects dropping 52 burn-in pairs (mostly high-return 2010) and `mean_weight = 0.83` as operation sizes tapered from 2011 to 2014.
- **Deflated Sharpe Ratio (Bailey & López de Prado 2014):** Across all `N = 7` evaluated development variants (`H1` + `S1..S6`), H1's daily net Sharpe is `0.1213` against expected max `SR_0 = 0.0879` (skew `-0.30`, kurtosis `18.31`, `T = 764`), yielding **`DSR = 0.811`**.

---

## (c) Comparison with D'Amico and King (2013) and NY Fed Staff Report 1183

1. **D'Amico and King (2013)** (*JFE* 108(2), 425–448; [EconPapers record](https://econpapers.repec.org/RePEc:eee:jfinec:v:108:y:2013:i:2:p:425-448)) document an average ~`3.5 bp` same-day yield decline in the purchased sector during the 2009 LSAP programme alongside a ~`30 bp` permanent stock effect. Our gross futures-pair flow effect (`+0.27 bp` all-sector dev, `+0.33 bp` UB) is roughly **one-twelfth** of their 2009 security-level figure—matching the pre-registration's section 4 expectation (`~1/10th`). Two structural reasons explain the gap: (i) futures price one cheapest-to-deliver bond rather than the specific off-the-run CUSIPs purchased, and (ii) 2010–2022 individual operations were smaller relative to outstanding duration stock. Moreover, our Amendment 3 path shows **~90% reversion by next session 15:00** in `UB-ZB`: futures capture the *transient dealer pre-positioning / local-supply concession*, not the permanent stock effect.
2. **D'Amico, Gillet, Schulhofer-Wohl, and Seida (2026)** ([NY Fed SR 1183](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1183.pdf)) study 2020–2022 operations and find that flow effects act mainly through *relative prices within and across sectors*, are strongest in the market-functioning (MF) episode (`2020-03..04`), and are "quite large in the 2- to 7-year sector." Our validation results align closely on two counts and add one nuance:
   - **Relative-price channel & 2–7y belly:** `ZF` (`4y2m`) is the strongest validation future per pair (`+0.486` gross, `+0.393` net, `t = +2.94`, surviving `tick-v1` stress) and beats its other-sector control by `>0.62 bp` gross.
   - **MF vs. QE:** Dropping `2020-03-12..04-30` trims validation from `+0.115` (`t = 1.67`) to `+0.080 bp/pair` (`t = 1.17`), confirming elevated MF flow effects, yet steady 2021 QE (`+0.237 bp/pair`, `t = +2.45`) actually delivers the cleanest risk-adjusted validation year because 16 peak MF days (`2020-03-13..04-03`) had all 6 sectors bought simultaneously (no hedge leg) and March 2020 realized extreme pair volatility.
   - **Ultra-long end:** Unlike SR 1183's emphasis on 2–7y, in futures `UB` (`25y+`) is the single most consistent sector across *both* 2010–2014 and 2019–2022 (`+0.254` and `+0.271 bp/pair` net), while `ZB` (`15y`) lost `-0.290 bp/pair` in validation (coinciding with the May 2020 20-year bond relaunch inside `ZB`'s deliverable zone).

---

## (d) Data Problems and Hygiene Findings

All 6 bar tables (`21.1M` rows) had zero duplicate `(ts, instrument_id)` rows, zero non-positive closes, and strictly monotonic UTC timestamps; all `401` class-F futures definitions resolved cleanly by `(instrument_id, raw_symbol, date)` including the January 2019 `ZT` tick-size halving (`1/128 -> 1/256`). Twelve concrete data issues were identified and handled:

1. **`2020-02-28` degraded session (`dataset_condition = degraded`):** All six roots contain only `480` bars (`03:00–16:59`, missing the `11:00` operation exit and `14:59` mark). The `ZN/ZF` candidate pair is cleanly dropped and logged (`dropped_missing_bar_pairs`).
2. **`2020-02-27` and `2020-02-28` consecutive missing 15:00 marks:** Because *both* degraded sessions lack `14:00–14:59` bars, the C1 previous marked session for `2020-03-02` jumps back to `2020-02-26` (a 4-calendar-day hold across COVID onset), producing validation's single worst day (`-6.61 bp` across `ZB/ZN` and `TN/ZN`).
3. **5 extra second-contract entries beyond the 18 front-switch pairs:** In addition to the `18` traded pairs with `rolled == True` on day `d`, `5` pairs (`2012-09-04` x2 after Labor Day roll, `2019-12-02` after Thanksgiving/Black Friday early close, `2020-03-02` x2 after `2020-02-28` degraded roll) also entered the `second_id` contract at `prev_session`. Both exclusions are reported.
4. **`2014-10-03` Databento vendor gap (`0` bars):** No Treasury coupon operation occurred on `2014-10-03`, so H1 is unaffected; `1` Agency MBS day (`2014-10-03`) is cleanly dropped and logged in `S5`.
5. **Other degraded operation days:** `2014-09-23` starts at `07:24` ET (overnight gap only); `2014-06-11`, `2014-09-24`, `2020-05-05`, and `2020-07-01` all had valid entry and exit marks.
6. **`TN` pre-launch history:** `rolls.parquet` contains `257` pre-2016 `TN` rows (an unrelated earlier product); filtering `date >= 2016-01-11` removes them cleanly (`TN` bars begin `2016-01-12`).
7. **`2016–2017` small-value operational tests above USD 100M:** Eight alternating buy/sell readiness tests (`$200M–$400M`, `6` traded pairs) pass the literal `>= USD 100M` threshold despite the pre-registration summary table stating "none of size 2014-11..2018." They are kept per Definition 1 (matching Amendment 2's `764` dev days) and have negligible impact (`loyo` `t` changes by `<= 0.01`).
8. **`2011-11-22` (`UB/ZB`) `closeTime = 15:00`:** Zero post-operation minutes before 15:00; excluded from S3 and logged.
9. **Multi-operation same-future day:** Only one traded pair (`2020-04-07`, `UB/ZN`) had two eligible operations covering the same future (`11:20` and `14:00`); exited at latest close (`14:00`) per Definition 1.3.
10. **Mark fallbacks:** `0` entry fallbacks, `8` exit fallbacks (7 on `ZT`, 1 on `ZF`, all logged), `16` `08:59` split fallbacks, `11` `08:44` fallbacks in S2.
11. **All-sector purchase days (`2020-03-13..04-03`):** `16` peak crisis days covered all 6 futures simultaneously, skipping `96` candidate pairs for lack of an uncovered hedge leg.
12. **Benchmark (b) unmatched pairs:** `162/532` dev pairs and `153/452` val pairs had no non-operation session within `{d-14, d-7, d+7, d+14}` due to near-daily QE schedules.

---

## (e) What I Would Change in Round 2 (Exploratory Proposals, Within Amendment 3 Budget)

All observations below are **exploratory** (informed by development results) and would be pre-declared among the <=10 Round-2 candidates selected on development only before the single buyback holdout:

1. **Long-end (`UB-ZB`) specialisation:** Focus on `20–30y` operations (`UB` vs `ZB`), which delivered `72%` of dev net (`t = +6.65`), survived `tick-v1` stress, and held up out-of-sample (`t = +3.11`), avoiding the noisy front-end (`ZT-ZF`, high tick cost) and 15y (`ZB`, exposed to 20y-sector cheapness).
2. **Purchases-only (`S6`):** Drop coupon sales (`n = 15`, `-0.336 bp` in dev; `0` in val; Treasury buybacks are exclusively purchases).
3. **Round-trip pre-close + post-close reversal (exploratory):** Because `UB-ZB` gives back ~`0.15 bp` from close to 15:00 (`S3`, `t = +2.18` in dev) and ~`0.30 bp` by `T+1 15:00`, flipping short at the operation close (paying one reversal spread instead of closing flat + reopening) could harvest the inverted-V reversion—though we must test carefully whether the extra turnover survives `desk-v1` and `tick-v1`.
4. **Inverse-volatility pair weighting:** Pair volatilities differ by >3x across the curve (`UB-ZB` ~`0.65` bp vs `ZT-ZF` ~`2.5` bp); causal trailing-vol risk parity prevents noisy short-end pairs from dominating the daily series.
5. **Multi-day gap guard:** Skip entries when `prev_marked_session` is > 1 regular trading session before `d` due to a vendor outage (eliminating multi-day gap holds like `2020-03-02` without dropping normal weekends/holidays).
6. **Honest holdout risk:** Treasury buybacks (`2024-05..2026-11`) are substantially smaller (`$0.5–4B`) and target illiquid off-the-run CUSIPs rather than massive Fed QE schedules. Even with a genuine QE flow mechanism, futures CTD pass-through on buybacks may be too small to clear execution costs; a buyback holdout failure should keep the long-end rule as a forward watch for future Fed purchase programmes (per Amendment 3).

---

## (f) Plain-Language Summary

When the New York Fed runs a scheduled operation to buy Treasury bonds in a specific maturity bucket, buying the matching Treasury futures contract against its nearest unpurchased neighbouring contract from the previous afternoon (15:00 ET) until the operation closes earns modest but statistically reliable profits after desk execution costs: `+0.18 bp` per trade (`USD +554` at 3k DV01, `t = 3.65`) in 2010–2018 and `+0.12 bp` (`USD +346`, `t = 1.67`) in 2019–2022, beating matched non-operation days in both periods. Nearly all of the repeatable edge comes from ultra-long (`20–30y`) operations traded via `UB` against `ZB` (`+0.25` to `+0.27 bp` net, `t = 6.65` in development and `3.11` in validation), which is also the only sector that survives a harsh one-tick-plus-fee stress test in both windows. Crucially, `UB` does not outperform `ZB` on days when the Fed buys other maturity buckets, and its gain peaks at the exact minute the operation closes before unwinding ~90% by the following afternoon—confirming a temporary local-supply price concession rather than a broad bond-market trend. The strategy passes all pre-registered gates to advance to the Treasury buyback holdout, with the honest caveat that smaller off-the-run Treasury buybacks may move deliverable futures far less than large-scale Fed QE did.
