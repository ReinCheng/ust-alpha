# SEAS-2 · Time-of-Day Drift Across the 23-Hour CME Session (Gemini)

## Round 2

**Final Verdict: `REJECT` (`passes_gate: false`) — close SEAS-2 without spending the 2023–2026 holdout.**

Following Amendment 1 ([`README.md`](../README.md)) and the round-1 review ([`review_r1.md`](../review_r1.md)), Round 2 tested a narrow follow-up strictly limited to the Globex reopen (`18:00–19:00` NY) at the decision size of **USD 3k DV01 per order**. Expected outcome stated in advance: **`rejected`**.

### Pre-declared variants (declared in [`round2.py`](round2.py) and written to [`results.json`](results.json) before scoring)

We declared `10` variants inside Amendment 1's exact grid (contract in `{ZN, ZF, UB}`, entry `18:00` or `18:05` NY, hold `30`, `45`, or `60` minutes, unconditional or conditioned on the previous full session's `15:00–17:00` NY move `r_post15` measured causally in today's traded contract without splicing across rolls or crossing the `17:00–18:00` halt). Causal corruption self-checks pass (`all_passed: true`: corrupting all validation bars leaves the development pick and t-statistic unchanged; corrupting session `t` bars leaves `r_post15[t]` unchanged).

| # | Variant ID | Spec (`contract`, `entry->exit`, `condition`) | Dev trades | Dev desk bp/d (NW t; SR) | Dev stress bp/d | Val trades | Val desk bp/d (NW t; SR) | Val stress bp/d |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | `R2_ZN_1800_60m_uncond` | `ZN`, `18:00->19:00`, long uncond | 1,606 | −0.0077 (−0.48; −0.19) | −0.1514 | 991 | +0.0393 (+1.36; +0.69) | −0.1306 |
| 2 | `R2_ZF_1800_60m_uncond` | `ZF`, `18:00->19:00`, long uncond | 1,606 | −0.0201 (−1.20; −0.47) | −0.1625 | 991 | +0.0454 (+1.44; +0.74) | −0.1261 |
| 3 | `R2_UB_1800_60m_uncond` | `UB`, `18:00->19:00`, long uncond | 1,237 | −0.0214 (−1.99; −0.68) | −0.0638 | 981 | +0.0500 (+1.21; +0.74) | −0.0025 |
| 4 | `R2_UB_1800_30m_uncond` | `UB`, `18:00->18:30`, long uncond | 1,237 | −0.0390 (−4.04; −1.42) | −0.0814 | 981 | +0.0258 (+0.83; +0.46) | −0.0267 |
| 5 | `R2_UB_1805_45m_uncond` | `UB`, `18:05->18:50`, long uncond | 1,445 | −0.0139 (−1.74; −0.66) | −0.0638 | 991 | −0.0263 (−1.09; −0.59) | −0.0793 |
| **6** | **`R2_ZN_1800_60m_post15_neg`** | **`ZN`, `18:00->19:00`, long iff `r_post15 < 0`** | **773** | **+0.0149 (+1.41; +0.55)** | **−0.0543** | **477** | **+0.0771 (+3.76; +1.93)** | **−0.0044** |
| 7 | `R2_UB_1800_60m_post15_neg` | `UB`, `18:00->19:00`, long iff `r_post15 < 0` | 577 | −0.0062 (−0.85; −0.31) | −0.0261 | 458 | +0.0981 (+4.43; +2.11) | +0.0739 |
| 8 | `R2_ZN_1800_60m_post15_le_m1bp` | `ZN`, `18:00->19:00`, long iff `r_post15 <= -1 bp` | 240 | +0.0035 (+0.51; +0.20) | −0.0181 | 166 | +0.0466 (+3.10; +1.47) | +0.0177 |
| 9 | `R2_UB_1800_60m_post15_le_m1bp` | `UB`, `18:00->19:00`, long iff `r_post15 <= -1 bp` | 190 | +0.0023 (+0.47; +0.17) | −0.0042 | 184 | +0.0756 (+3.77; +1.78) | +0.0657 |
| 10 | `R2_ZN_1800_30m_post15_rev` | `ZN`, `18:00->18:30`, `-sign(r_post15)` | 1,458 | −0.0187 (−1.45; −0.54) | −0.1491 | 913 | +0.0618 (+2.51; +1.27) | −0.0947 |

### Development pick (`R2_ZN_1800_60m_post15_neg`) and holdout gate

Selected strictly by highest development desk-net daily Newey–West t: **`R2_ZN_1800_60m_post15_neg`** (`ZN` long `18:00->19:00` NY iff previous full session's `15:00->17:00` return `< 0 bp`).

| Window / entry check | Days | Trades (t/d) | Gross daily bp (t; SR) | Desk net daily bp (per trade) | Desk NW t (hit; SR) | Desk USD/day (3k) | Stress daily bp (t; SR; USD/d) |
|---|---:|---:|---|---:|---|---:|---|
| **Development** (`18:00->19:00`) | 1,926 | 773 (0.401) | +0.0367 (+3.44; +1.35) | **+0.0149** (+0.0372) | **+1.41** (50.5%; **+0.55**) | **+45** | **−0.0543** (−5.08; −1.98; −163) |
| **Validation** (`18:00->19:00`) | 991 | 477 (0.481) | +0.1033 (+4.98; +2.57) | **+0.0771** (+0.1602) | **+3.76** (57.9%; **+1.93**) | **+231** | **−0.0044** (−0.22; −0.11; −13) |
| **1m-later entry** (`18:01->19:00`) Dev | 1,926 | 773 (0.401) | +0.0392 (+4.23; +1.67) | +0.0174 (+0.0433) | +1.90 (49.4%; +0.74) | +52 | −0.0518 (−5.59; −2.19; −156) |
| **1m-later entry** (`18:01->19:00`) Val | 991 | 477 (0.481) | +0.0617 (+2.88; +1.49) | **+0.0355** (+0.0738) | **+1.67** (51.4%; **+0.86**) | **+107** | **−0.0460** (−2.19; −1.11; −138) |
| **1m-later, same hold** (`18:01->19:01`) Dev | 1,926 | 773 (0.401) | +0.0397 (+4.16; +1.63) | +0.0179 (+0.0445) | +1.89 (49.4%; +0.74) | +54 | −0.0514 (−5.38; −2.10; −154) |
| **1m-later, same hold** (`18:01->19:01`) Val | 991 | 477 (0.481) | +0.0559 (+2.65; +1.37) | **+0.0297** (+0.0618) | **+1.42** (51.4%; **+0.73**) | **+89** | **−0.0518** (−2.50; −1.27; −155) |
| Exact-minute bars only Dev | 1,926 | 635 (0.330) | +0.0223 (+2.22; +0.85) | +0.0044 (+0.0132) | +0.44 (48.5%; +0.17) | +13 | −0.0526 (−5.14; −1.98; −158) |
| Exact-minute bars only Val | 991 | 435 (0.439) | +0.0962 (+4.71; +2.42) | +0.0724 (+0.1649) | +3.58 (57.2%; +1.83) | +217 | −0.0021 (−0.10; −0.05; −6) |

- **Holdout gate (`dev desk-net NW t >= 2.5` AND `val desk-net > 0`)**: **FAILS (`passes_gate: false`)**. Development desk-net NW t is **`+1.41`** (`< 2.5`), and not a single one of the 10 pre-declared variants exceeds development `t = 1.41`.
- **Concentration lines (desk net, yield bp/day)**:
  - **Development**: median `0.0000`, 5% winsorised mean `+0.0077 (t = +1.26)`, largest `|day|` `+4.069 (2015-06-29)`, mean without it `+0.0128 (t = +1.24)`, LOO t range `[+1.24, +1.59]`.
  - **Validation**: median `0.0000`, 5% winsorised mean `+0.0703 (t = +5.47)`, largest `|day|` `+9.257 (2020-03-09)`, mean without it `+0.0678 (t = +3.41)`, LOO t range `[+3.41, +4.01]`.
- **By year (`R2_ZN_1800_60m_post15_neg`, desk net bp/day, USD/day at 3k, stress bp/day)**:
  - Development: `2010` (`0` trades — pre-`2011-10-03` `18:30` Globex open), `2011` (`29` tr, `+0.0185 bp, t +0.84, SR +1.00, +$55/d`, stress `-0.0019`), `2012` (`113` tr, `-0.0150 bp, t -0.49, SR -0.53, -$45/d`, stress `-0.1010`), `2013` (`98` tr, `-0.0824 bp, t -2.28, SR -2.61, -$247/d`, stress `-0.1640`), `2014` (`92` tr, `+0.0207 bp, t +0.82, SR +0.87, +$62/d`, stress `-0.0592`), `2015` (`109` tr, `+0.0302 bp, t +0.79, SR +0.91, +$91/d`, stress `-0.0536`), `2016` (`107` tr, `+0.0330 bp, t +1.21, SR +1.28, +$99/d`, stress `-0.0406`), `2017` (`107` tr, `+0.0595 bp, t +1.79, SR +1.82, +$178/d`, stress `-0.0191`), `2018` (`118` tr, `+0.0487 bp, t +1.78, SR +1.79, +$146/d`, stress `-0.0466`). Every single development year is negative at one-tick stress.
  - Validation: `2019` (`126` tr, `+0.0771 bp, t +2.73, SR +2.90, +$231/d`, stress `-0.0107`), `2020` (`128` tr, `+0.1080 bp, t +2.31, SR +2.01, +$324/d`, stress `+0.0265`), `2021` (`113` tr, `+0.0239 bp, t +0.78, SR +0.84, +$72/d`, stress `-0.0498`), `2022` (`110` tr, `+0.1001 bp, t +1.97, SR +2.24, +$300/d`, stress `+0.0170`).

### Round 2 conclusion

Conditioning the `18:00–19:00` Globex reopen long on a negative previous-session `15:00–17:00` move is the only variant structure that turns positive at desk cost in development, but it still fails the Amendment 1 gate decisively (`dev NW t = +1.41 < 2.5`, `SR = +0.55`, `USD +45/day`) and loses under one-tick stress in **both** windows (`dev -0.0543 bp/day, t = -5.08`; `val -0.0044 bp/day, t = -0.22`). Although the in-bar validation headline looks superficially stronger (`+0.0771 bp/day, t = +3.76, SR = +1.93, USD +231/day`), delaying entry by a single minute to `18:01` destroys more than half of the validation net edge (`+0.0355 bp/day, t = +1.67, SR = +0.86, USD +107/day`, stress `-0.0460 bp/day, t = -2.19`; and the `18:05` entry variant `R2_UB_1805_45m_uncond` loses money in both windows). That first-minute cliff (`+0.0416 bp/day`, or `+0.086 bp/trade` inside `18:00->18:01` alone) shows the validation spike is dominated by opening-print microstructure bounce at the thinnest minute of the 23-hour CME session, where US-hours desk cost understates real execution cost and one-tick stress is negative. Even at optimistic desk costs, the signal cannot reach the desk's net Sharpe 2–3 bar or meaningful USD P&L. **Final recommendation: reject and close SEAS-2; do not spend the 2023–2026 holdout.**

---

## Round 1 (baseline study)

**Verdict: H1 `reject` · H2 `reject` · Exploratory best fails validation (`Sharpe 0.19, t 0.41`, negative at one-tick stress).** Do not spend the 2023–2026 holdout on fixed clock-hour seasonality.

Deliverables: [`study.py`](study.py) (recomputes round-1 outputs deterministically from the extract), [`round2.py`](round2.py) (pre-declared round-2 reopen follow-up), [`results.json`](results.json) (all tables at USD 3k DV01 per order, concentration lines, diagnostics, and `round2_followup`), and [`diurnal_profile_dev_vs_val.png`](diurnal_profile_dev_vs_val.png). (Multi-size desk views are kept strictly separate in `desk_view_private.json`.)

---

## (a) What we did and every deviation

We implemented the pre-registration ([`README.md`](../README.md)) verbatim on the SEAS-2 extract (`ustalpha.studies.seas2`, sessions `2010-06-07..2022-12-30`; all rows from `2023-01-01` onward are physically absent) and the public calendars in `configs/`:

1. **Sessions and contracts**: Full CME sessions from `seas2.sessions()` satisfying `n_bars >= 1,200`, `has_first_hour`, and `has_last_hour` (`2,917` sessions: `1,926` development `2010-06-07..2018-12-31`, `991` validation `2019-01-01..2022-12-31`). Traded contract per session is the front from `rolls.parquet`, switching causally to `second_id` on and after the front's first notice day (last business day of the month preceding expiry); `TN` starts `2016-01-12` (`706` development, `991` validation sessions). Fixed durations: `ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5`.
2. **Dense 23-hour grids & clock prices**: Per root, a dense `1,380`-minute grid covering `18:00..16:59` New York (strictly before the `17:00-18:00` daily halt) within the session's single traded contract. Price at clock `k` is `open[k]` if a bar exists, else the last close strictly before `k` within the same session and contract (`ffclose[k-1]`). Returns are yield bp per unit long (`1e4 * (p_exit / p_entry - 1) / duration`).
3. **H1 & H2**: For H1 (`ZN`, 60-minute hours), all 23 hourly means and Newey–West t-statistics (Bartlett weights, lag `floor(4 * (T/100)^(2/9))`) are estimated on development only; hours with `|t| >= 2.0` are frozen with `sign(mean)` and traded one round trip per selected hour in both windows. For H2 (`ZN`, `08:20 -> 15:00`), `r_on` runs from the previous full session's 15:00 mark (in today's traded contract, never spliced) to `08:19` close, entering at `08:20` open (else `08:19` close) with position `-sign(r_on)`.
4. **Costs & conventions (C1–C4)**: Decision basis is the desk's all-in cost model at USD 3k DV01 per order (two orders per round trip); one-tick + USD 2.50 stress is reported beside every headline. Holm uses one-sided p-values on the 42-book family (validation daily net, per Section 4 of the pre-registration) and two-sided Welch p-values on the 5 conditioners; Deflated Sharpe (Bailey and López de Prado, 2014) uses the cross-sectional variance of trial Sharpes.
5. **Exploratory firewall**: All exploratory hypothesis formation and selection across `105` counted variants (`154` total trials including the 42 family books, 5 conditioners, and 2 placebos) were executed strictly on development before validation was read.
6. **Causal self-checks**: All four corruption tests in `study.py` pass (`all_passed: true`): corrupting all validation bars (`×1.37`) leaves H1's selected hours and signs unchanged; corrupting bars from `08:20` onward leaves H2's position unchanged across sampled sessions; corrupting bars from `18:30` onward (and future days) leaves the exploratory Asia weights unchanged; corrupting bars from `00:00` onward leaves the exploratory Europe weights unchanged.

**Edge-case decisions & deviations (all audited with sensitivities):**
- **Halt boundary (`17:00:00`)**: Excluded stray `17:00:00` prints (`236` in ZN, `105` in ZF) so `16:00-17:00` always exits at `ffclose(16:59)`, matching `17:00-18:00 is the halt`. Including `17:00:00` does not change ZN H1 selection (`16:00-17:00` dev `t = -1.25` vs `-1.18`).
- **Session open (`18:00`)**: Kept strict `open[18:00]` at `k = 0` without crossing the halt or looking ahead into `18:30`. Because CME opened at `18:30` ET before `2011-10-03`, `18:00-19:00` has `1,606` development trades (`t = +2.36`; entering at the session's first bar in the 18:00 hour gives `1,926` trades and `t = +2.32`, leaving H1's selection identical).
- **H2 prior close (C1)**: Used the previous full session's `14:59` close (`k < 1260`) per SEAS-1 convention C1; substituting `open(15:00)` gives nearly identical H2 results (`dev +0.0499 bp, t +0.56; val -0.1652 bp, t -1.25`).
- **ZT stress tick**: Used verified `1/128` prior to `2019-01-14` and `1/256` from `2019-01-14` onward (see Section (e)), rather than the retroactively overwritten `instruments.parquet` entry.

---

## (b) Results and kill verdicts

### Pre-registered H1 (ZN hour book, `|t| >= 2.0`) and H2 (ZN overnight reversal, `08:20 -> 15:00`)

All P&L figures are yield bp per day (and per trade) at USD 3k DV01 per order (`1 bp = USD 3,000`).

| Strategy & window | Days | Trades (t/d) | Gross daily bp (t; SR) | Desk net daily bp (per trade) | Desk NW t (hit; SR) | Desk USD/day | Stress daily bp (t; SR) | Kill verdict |
|---|---:|---:|---|---:|---|---:|---|---|
| **H1** Dev (2010–18) | 1,926 | 9,310 (4.83) | +0.2523 (+5.21; +1.99) | **−0.0104** (−0.0021) | **−0.21** (48.0%; −0.08) | −31 | −0.8476 (−17.44; −6.67) | **Kill 1 fires** |
| **H1** Val (2019–22) | 991 | 4,955 (5.00) | +0.0447 (+0.65; +0.34) | **−0.2270** (−0.0454) | **−3.30** (46.4%; −1.70) | −681 | −1.0761 (−15.21; −8.04) | **Kill 2 fires → REJECT** |
| **H2** Dev (2010–18) | 1,925 | 1,881 (0.98) | +0.1210 (+1.37; +0.48) | **+0.0679** (+0.0695) | **+0.77** (48.1%; +0.27) | +204 | −0.1015 (−1.15; −0.41) | **Kill 1 fires (t < 2.0)** |
| **H2** Val (2019–22) | 991 | 963 (0.97) | −0.1111 (−0.84; −0.41) | **−0.1639** (−0.1687) | **−1.24** (46.0%; −0.60) | −492 | −0.3290 (−2.49; −1.21) | **Kill 2 fires → REJECT** |

**Concentration lines (desk net, yield bp/day):**

| Headline | Median | 5% winsorised mean (NW t) | Largest \|day\| (date) | Mean without it (NW t) | Leave-one-out t range |
|---|---:|---:|---|---:|---|
| H1 Dev | −0.0717 | −0.0503 (−1.32) | +26.202 (2016-06-24) | −0.0240 (−0.52) | [−0.52, −0.14] |
| H1 Val | −0.2613 | −0.2222 (−3.89) | +12.075 (2022-02-24) | −0.2394 (−3.62) | [−3.62, −3.12] |
| H2 Dev | −0.0543 | +0.0420 (+0.57) | +22.026 (2011-08-09) | +0.0565 (+0.64) | [+0.64, +0.87] |
| H2 Val | −0.0543 | −0.2452 (−2.46) | −25.591 (2022-11-10) | −0.1382 (−1.06) | [−1.43, −1.06] |

**H1 selected hours on their own (5 hours passed development `|t| >= 2.0`; 1 round trip each):**

| Hour (NY) | Sign | Dev n | Dev gross bp (t) | Dev desk net bp (t) | Dev stress bp | Val n | Val gross bp (t) | Val desk net bp (t) | Val stress bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `18:00-19:00` | +1 | 1,606 | +0.0451 (+2.36) | −0.0092 (−0.48) | −0.1815 | 991 | **+0.0936 (+3.24)** | +0.0393 (+1.36) | −0.1306 |
| `21:00-22:00` | +1 | 1,926 | +0.0502 (+3.42) | −0.0042 (−0.28) | −0.1775 | 991 | +0.0234 (+0.61) | −0.0310 (−0.81) | −0.2008 |
| `22:00-23:00` | +1 | 1,926 | +0.0434 (+2.50) | −0.0109 (−0.63) | −0.1843 | 991 | −0.0078 (−0.31) | −0.0622 (−2.43) | −0.2320 |
| `02:00-03:00` | −1 | 1,926 | +0.0442 (+2.13) | −0.0102 (−0.49) | −0.1835 | 991 | −0.0168 (−0.54) | −0.0711 (−2.27) | −0.2410 |
| `11:00-12:00` | +1 | 1,926 | +0.0768 (+2.50) | +0.0225 (+0.73) | −0.1509 | 991 | −0.0477 (−1.03) | −0.1020 (−2.21) | −0.2718 |

- **Why H1 fails**: Even in development, where H1 earned a gross annual Sharpe of `+1.99` (`+0.2523 bp/day`, `+0.0522 bp/trade`), paying a separate round trip for each 1-hour slice left net P&L negative (`-0.0104 bp/day`, `t = -0.21`) — only `11:00-12:00` exceeded the desk round trip on its own. Out of sample in validation, four of the five hours collapsed or flipped sign (only `18:00-19:00` persisted and strengthened), leaving H1 deeply negative at desk cost (`-0.2270 bp/day`, `t = -3.30`) and catastrophic at one-tick stress (`-1.0761 bp/day`).
- **By year (H1 desk net, bp/day)**: `2010 -0.296`, `2011 +0.187`, `2012 -0.129`, `2013 -0.217`, `2014 -0.129`, `2015 +0.177`, `2016 +0.201`, `2017 +0.082`, `2018 -0.155`; validation: **`2019 -0.259`, `2020 -0.009`, `2021 -0.111`, `2022 -0.524`** (all four validation years negative). H2 validation by year: `2019 -0.315`, `2020 -0.062`, `2021 -0.268`, `2022 -0.010` (all four validation years negative).
- **Sensitivities**: Removing the SEAS-1 overlap hours (`11:00-12:00` and `14:00-15:00`, leaving 4 hours) yields H1 desk net `-0.0329 bp/day (t = -0.87)` in development and `-0.1250 bp/day (t = -2.01)` in validation (gross `+0.0923 bp/day, t = +1.49`). Restricting H1 to exact-minute bars drops `18:00-19:00` from selection (`4` hours kept) and worsens validation to `-0.2583 bp/day (t = -4.25)`.

---

## (c) Comparison with the evidence

The pre-registration anchored SEAS-2 on two bodies of evidence: equity-index overnight drift concentrated around the European open (Boyarchenko, Larsen and Whelan, *Review of Financial Studies* 2023) and overnight-to-intraday gap reversal (`GM-018`).

1. **The 2010–2018 Treasury diurnal profile did NOT persist in 2019–2022**: In development, Treasury futures showed a clean, curve-wide diurnal cycle — Asian rally (`18:00-23:00`), European sell-off (`00:00-08:00`, sharpest at `02:00-03:00` and `07:00-08:00`), US morning rally (`08:00-12:00`, peaking at the `11:00-12:00` London close), and `12:00-13:00` pre-auction dip. Out of sample in 2019–2022, however, the cross-hour correlation between development and validation 23-hour mean returns is essentially zero across all six contracts: `ZT r = -0.025 (13/23 sign match)`, `ZF +0.114 (14/23)`, `ZN +0.092 (13/23)`, `TN -0.022 (10/23)`, `ZB -0.048 (11/23)`, and `UB +0.041 (13/23)`.
2. **Only two specific flow windows persisted across regimes**: (i) **Globex reopen / early Asia (`18:00-19:00` LONG)** strengthened across the curve in validation (`ZN +0.094 bp, t = +3.24; TN +0.103, +2.8; ZB +0.093, +2.9; UB +0.098, +2.3; ZF +0.085, +2.7`), with the drift shifting earlier into `18:00-18:30` (`ZN +0.081 bp, t = +3.10` in validation vs `+0.004 bp` in development); and (ii) **the `12:00-13:00` pre-auction concession / `13:00-14:00` rebound** intensified in validation (`ZN -0.118 bp, t = -3.9` then `+0.077 bp, t = +2.2`, replicated across all six roots). Conversely, the `20:00-23:00` Tokyo midday rally, the `00:00-08:00` European open sell-off (`ZN` flipped from `+0.170 bp, t = +3.22` short to `-0.035 bp, t = -0.44`), and the `11:00-12:00` London-close rally all disappeared or reversed.
3. **Overnight reversal (`GM-018`) is absent in Treasury futures**: Consistent with the pre-registration's prior that overnight and US Treasury returns may be largely independent, H2 failed in development (`t = +0.77`) and turned negative in validation (`-0.164 bp/day`, `t = -1.24`). In the long end (`ZB`, `UB`), overnight moves actually showed weak *continuation* in 2010–2018 (`H2 ZB -> 10:00` net `-0.110 bp/day, t = -2.30`), though even flipping H2 to momentum (`E6`) failed to exceed `t = 1.1` in development or `0.5` in validation.

![ZN 23-hour profile and cumulative USD P&L across development and validation](diurnal_profile_dev_vs_val.png)

*Takeaway: Panel A shows the near-zero correlation (`r = +0.09`) between ZN's 23-hour mean return profile in 2010–2018 and 2019–2022 (only `18:00-19:00` and the `12:00-14:00` auction V-shape carry over); Panel B shows how both H1/H2 and our 9-for-9-years development exploratory leader stalled or broke down immediately after `2019-01-01`.*

---

## (d) Family, conditioners, and placebo

### 42-book secondary family (24 hour/half-hour books + 18 H2 variants)

- **Zero of 42 books survive Holm adjustment on validation daily net**: the lowest one-sided Holm-adjusted p-value across all 42 books is **`1.000`** (`best_val_deflated_sharpe = 0.026` using the cross-sectional variance of the 42 validation trial Sharpes).
- **Only 1 of 42 books is positive in both development and validation**: `ZF|30m|t>=3.0`, which selects a single 30-minute bucket (`12:30-13:00` SHORT — pre-auction concession before 13:00 Treasury auctions). Even that lone survivor is statistically indistinguishable from zero (`dev +0.0069 bp/day, t = +0.45, SR +0.16`; `val +0.0167 bp/day, t = +0.68, SR +0.35, holm_p = 1.000`; `val stress -0.1548 bp/day`).
- All 18 H2 variants lose money in validation (`-0.003` to `-0.278 bp/day` at desk cost). Every 60-minute book across all 6 contracts (`|t| >= 2.0` and `>= 3.0`) loses money in validation (`-0.023` to `-0.227 bp/day`).

| Top family books (by validation NW t) | Dev selected | Dev net bp/d (t; SR) | Val net bp/d (t; SR) | Val stress bp/d | Val Holm p |
|---|---:|---:|---:|---:|---:|
| `ZF\|30m\|t>=3.0` (`12:30-13:00` short) | 1 | +0.0069 (+0.45; +0.16) | +0.0167 (+0.68; +0.35) | −0.1548 | 1.000 |
| `H2\|UB\|10:00` | — | −0.0928 (−2.11; −0.74) | −0.0034 (−0.04; −0.02) | −0.0557 | 1.000 |
| `H2\|UB\|12:00` | — | −0.0766 (−1.32; −0.45) | −0.0612 (−0.51; −0.29) | −0.1135 | 1.000 |
| `H2\|ZF\|10:00` | — | +0.0542 (+0.99; +0.36) | −0.0660 (−0.72; −0.34) | −0.2316 | 1.000 |
| `ZF\|60m\|t>=3.0` (`21:00-22:00` long) | 1 | +0.0030 (+0.22; +0.08) | −0.0276 (−0.74; −0.46) | −0.1991 | 1.000 |
| `ZB\|60m\|t>=2.0` (`18,20,21,22` long) | 4 | +0.0392 (+1.44; +0.52) | −0.0472 (−0.84; −0.47) | −0.5720 | 1.000 |
| `TN\|60m\|t>=2.0` (`21,22` +1; `02,05` −1) | 4 | +0.1266 (+1.90; +1.23) | −0.1716 (−2.98; −1.45) | −0.7931 | 1.000 |

- **Decision-size summary (`ZF|30m|t>=3.0`, the only cell positive in both windows)**: at USD 3k DV01 per order it earns `+$21/day (SR +0.16)` in development and `+$50/day (SR +0.35)` in validation — far below desk relevance (multi-size sensitivity is stored only in `desk_view_private.json`).

### Conditioners on H1 (two-sided Welch contrasts, Holm-adjusted across 5 tests)

| Conditioner | Dev True (n) vs False (n) | Dev diff (Welch t; Holm p) | Val True (n) vs False (n) | Val diff (Welch t; Holm p) |
|---|---:|---:|---:|---:|
| FOMC days (realized) | +0.312 (65) vs −0.022 (1,861) | +0.333 (+1.10; 1.000) | +0.157 (37) vs −0.242 (954) | +0.399 (+1.20; 0.914) |
| 08:30 BLS release days | +0.185 (415) vs −0.064 (1,511) | +0.249 (+2.22; 0.132) | −0.349 (206) vs −0.195 (785) | −0.154 (−0.92; 1.000) |
| Month-end (last 3 days) | +0.052 (309) vs −0.022 (1,617) | +0.075 (+0.66; 1.000) | +0.072 (144) vs −0.278 (847) | +0.350 (+1.70; 0.445) |
| Mondays | −0.090 (351) vs +0.007 (1,575) | −0.097 (−0.82; 1.000) | −0.273 (187) vs −0.216 (804) | −0.057 (−0.31; 1.000) |
| High trailing vol | +0.044 (669) vs −0.010 (1,121) | +0.054 (+0.54; 1.000) | −0.221 (669) vs −0.239 (322) | +0.018 (+0.14; 1.000) |

None of the five conditioners survives Holm correction in either window, and the only nominal development contrast (`08:30` release days, `t = +2.22`) flips sign in validation (`t = -0.92`).

### Placebos

1. **Deterministic `+6h` shifted-clock placebo** (`00:00, 03:00, 04:00, 08:00, 18:00` with H1's signs, identical trade count): in development, gross P&L is `+0.0003 bp/day (t = +0.01)` and desk net is `-0.2623 bp/day (t = -4.94)`, confirming H1's in-sample selection did capture real 2010–2018 clock structure. In validation, however, the `+6h` shifted placebo **outperformed H1** (`gross +0.1936 bp/day, t = +1.92; desk net -0.0781 bp/day, t = -0.77` vs H1's `gross +0.0447, desk net -0.2270`), because shifting `11:00` (+1) and `02:00` (-1) by `+6h` landed on validation's `18:00-19:00` rally and `08:00-09:00` sell-off.
2. **1,000-draw random-hour permutation placebo (validation, 5 random hours & signs)**: permutation mean is `+0.0054 bp/day` gross (`-0.2663 bp/day` net), 95th percentile is `+0.2277 bp/day` gross (`-0.0440 bp/day` net). H1's validation performance (`+0.0447` gross, `-0.2270` net) sits squarely inside the null (**empirical p = `0.383`**).

---

## (e) Data problems

Direct queries against the SEAS-2 extract established six hygiene facts (details in `results.json["data_hygiene"]`):

1. **Multi-contract `n_bars` in `sessions.parquet` and 22 pre-holiday early closes**: `sessions.parquet` counts bars across *all* ZN maturities (up to `4,118` rows/session, whereas a 23-hour single contract has at most `1,380` minutes; `514` of the `2,917` full sessions have `< 1,200` single-contract ZN bars). Because `has_last_hour` checks `hour == 16`, `22` pre-holiday sessions in `2010-07-02..2015-05-22` that closed early at `16:14–16:24` ET pass the session filter. Excluding those `22` days plus `13` sessions flagged `degraded` in `dataset_condition.parquet` leaves H1 unchanged (`dev -0.0185 bp/day, t = -0.38; val -0.2215 bp/day, t = -3.22`).
2. **Pre-`2011-10-03` Globex `18:30` ET open**: `318` sessions through `2011-09-30` (plus `4` isolated late opens: `2013-08-21`, `2014-06-13`, `2015-05-13`, `2018-04-30`) have no `18:00` bar. Strict `open[18:00]` avoids crossing the halt and yields `1,606` dev observations for `18:00-19:00`; no H1 conclusion changes if the session's first bar is used instead.
3. **Stray `17:00:00` bars inside the halt boundary**: `236` ZN bars (`2010-06-10..2018-08-03`, volume `3–31`) and `105` ZF bars carry `17:00:00` timestamps; our `18:00..16:59` grid excludes them cleanly.
4. **Vendor gap and phantom Sunday session**: `2014-10-03` (payrolls day; zero Databento records) is absent from `sessions.parquet`; `2018-08-05` (Sunday, single bar at `17:59` ET) is excluded by the session filter.
5. **Recycled `instrument_id`s and retroactive ZT tick in `instruments.parquet`**: CME recycles `instrument_id` across futures and options (`12–23` collided IDs per root), and `ZTH9` (`instrument_id = 75896`) lists `min_price_increment = 1/256` from `2018-06-17` even though actual `1/256` ZT prints are `0` in December 2018 and first appear on **`2019-01-14`**. Stress cost uses the verified `2019-01-14` switch date.
6. **Overnight thinness**: Exact-minute bars at overnight hour marks are sparse in `ZT` and `UB` (e.g., `ZT` has an exact `00:00` bar on `730/2,917` sessions; `UB` has an exact `18:00` bar on `2,218/2,917` sessions). Trade bars do not observe overnight bid-ask spreads, which makes the one-tick stress especially binding overnight.

---

## (f) Exploratory search: how far the signal can be pushed and what we would change

### Counted exploratory search (`105` variants; `154` total trials)

Recognizing that H1's primary defect in development was paying `4.83` separate round trips per day to harvest a smooth low-frequency diurnal wave (`gross SR +1.99` -> `net SR -0.08`), we searched `105` structured variants **strictly on development (`2010-2018`)** across six groups:

- **E1 (`12` variants)**: Merging adjacent same-sign selected hours (`6` roots × `|t| >= 2.0, 3.0`) so contiguous legs pay one round trip. On development this lifted `ZB` from `SR +0.52` to `+1.31 (t +3.59)` and `UB` to `+0.89 (t +2.38)`, though all failed one-tick stress.
- **E2 (`32` variants)**: Coarser bucket widths (`120, 180, 240, 360` minutes) × offsets (`0m, +30m`) across `ZF, ZN, ZB, UB`. Longer 6-hour blocks cut turnover dramatically (`ZB 360m off0` dev `SR +1.47, t +4.03`; `UB 360m off0` dev `SR +1.33, t +3.50`, positive at stress `+0.045 bp/day`).
- **E3 (`12` variants)**: Alternative selection rules — selecting 60m hours with positive development net mean (`netpos`), and causal monthly-refit adaptive merged-hour books (`expanding`, `rolling504`). Adaptive 1-hour selection earned zero in development (`SR -0.45` to `+0.04`): 2-year hourly t-stats are too noisy.
- **E4 (`16` variants)**: Unconditional macro session waves (`Asia 18:30->00:00` LONG, `Europe 00:00->08:00` SHORT, 2-wave and 3-wave books across `ZF, ZN, ZB, UB`, equal-DV01 4-contract basket, and tenor-matched long-end Asia + belly Europe). Unconditional tenor-matched 2-wave (`ZB` Asia + `ZF` Europe) reached dev `SR +1.75 (t +4.67)`.
- **E5 (`24` variants)**: Conditioning the two overnight waves on strictly causal prior moves (Asian long scaled up after a prior-session US selloff, consistent with Asian real-money dip-buying; European short filtered to days following a positive 5-minute-gapped `18:30->23:55` Asia move, ruling out `23:59` bid-ask bounce — verified invariant across `+5m` to `+120m` entry delays to `02:00` London open), across single contracts, `ZB+UB / ZF+ZN` baskets, z-score scaling, causal 60-day volatility-parity leg weights, day-of-week/FOMC filters, and a 3rd US-morning leg.
- **E6 (`9` variants)**: Reversed H2 (overnight momentum `08:20 -> 10:00/12:00/15:00` on `ZB`, `UB`, `ZB+UB`). Weak (`dev SR <= 0.40`).

### Frozen exploratory best (chosen strictly on development, confirmed on validation)

**Selection rule (frozen before viewing validation)**: Highest development annual net Sharpe among variants passing development one-tick stress (`net > 0, NW t >= 2.0`) and internal development stability (both `2010–2014` and `2015–2018` positive, `>= 8/9` positive dev years).

**Selected specification (`E5_2W_ZBUB_volpar_soft_ZFZN_hard`)**:
- **Wave 1 (Asia Long, `18:30 -> 00:00` NY)**: Equal-DV01 `ZB+UB` (100% `ZB` if `UB` has no bar at/before `18:30`), base weight `1.5x` when equal-weighted `CORE4` (`ZF, ZN, ZB, UB`) prior-session `15:00->15:00` return is negative and `0.5x` otherwise, multiplied by causal 60-day volatility-parity leg weight (clipped `[0.5, 1.5]`).
- **Wave 2 (Europe Short, `00:00 -> 08:00` NY)**: Equal-DV01 `ZF+ZN`, base weight `-1.0x` when the 5-minute-gapped `CORE4` Asia return (`18:30->23:55`) is positive and flat otherwise, multiplied by causal 60-day volatility-parity leg weight.

| Exploratory best (`E5_2W_ZBUB_volpar_soft_ZFZN_hard`) | Days | Leg-trades/d | Gross bp/d (t; SR) | Desk net bp/d (t; SR) | Desk USD/d (3k) | Stress bp/d (t; SR) | DSR (105 trials) |
|---|---:|---:|---|---|---:|---|---:|
| **Development** (2010–2018) | 1,926 | 2.93 | +0.4245 (+7.93; +2.85) | **+0.3663 (+6.87; +2.47)** | **+1,099** | **+0.1493 (+2.84; +1.02)** | **0.970** |
| **Validation** (2019–2022) | 991 | 3.02 | +0.0883 (+1.12; +0.53) | **+0.0320 (+0.41; +0.19)** | **+96** | **−0.1600 (−2.05; −0.98)** | **0.006** |

- **Concentration**: Development is genuinely broad (`9/9` positive years `2010..2018`; 5% winsorised mean `+0.3127 bp/day, t = +8.22`; excluding Brexit `2016-06-24` `+44.99 bp` yields `+0.3431 bp/day, t = +7.14`, LOO t `[6.74, 7.14]`). Validation collapses completely without a single COVID panic day (`2020-03-16`, `+23.30 bp`): mean without it is `+0.0085 bp/day (t = +0.11)`, 5% winsorised mean is **`-0.0055 bp/day (t = -0.10)`**, median `-0.2242 bp/day`, LOO t `[0.11, 0.75]`.
- **Validation by year (desk net)**: `2019 -0.048 (SR -0.40)`, `2020 +0.377 (SR +1.97)`, `2021 -0.003 (SR -0.03)`, `2022 -0.191 (SR -0.92)`.
- **Leg attribution**: Both legs decayed sharply out of sample — Asia (`ZB+UB`) fell from `+0.2457 bp/day (t +6.01, SR +2.15)` in development to `+0.0414 (t +0.62, SR +0.29; stress -0.0742)` in validation; Europe (`ZF+ZN`) fell from `+0.1206 bp/day (t +4.14, SR +1.51)` to **`-0.0095 bp/day (t -0.21, SR -0.11; stress -0.0858)`**.
- **Exact-minute sensitivity**: Validation desk net `+0.0675 bp/day (t = +1.03, SR +0.49)`, stress `-0.0651 (t = -1.01)`.
- **Decision-size USD P&L (USD 3k DV01 per order)**: `+$1,099/day (SR +2.47)` in development and `+$96/day (SR +0.19)` in validation (multi-size sensitivity is stored only in `desk_view_private.json`).
- **Broader top-15 fragility**: Every one of the top 15 development variants (`SR +2.02` to `+2.47`) dropped to validation `SR <= +0.19` and turned negative at one-tick stress (`-0.11` to `-0.43 bp/day`).

### Diagnosis and what we would change

This study is a textbook demonstration of macro-regime non-stationarity in calendar/diurnal flows. A two-wave overnight strategy that passed every conceivable development hygiene test — 9 consecutive positive years (`2010–2018`), identical Sharpe across both halves (`2010–14` vs `2015–18`), positive one-tick stress (`t = +2.84`), immunity to `+5m..+120m` entry delays, and `DSR = 0.970` across 105 variants — collapsed to `SR +0.19` (`-$480/day` at stress) in `2019–2022`. Two structural breaks drove the failure:
1. **Regime inversion of institutional overnight flows**: During the 2010–2018 ZIRP/QE era, Asian real-money duration buyers systematically bought dips after US selloffs and European desks faded Asian rallies. That regime broke in `2019` (before COVID) and reversed in `2021–2022` as global central banks hiked aggressively and FX-hedged US Treasury yields turned deeply negative for Japanese lifers.
2. **Clock migration within early Asia**: In 2019–2022, positive Asian drift moved forward into the `18:00-18:30` Globex reopen (`ZN +0.081 bp, t = +3.10`), which our `18:30`-start design skipped. As a purely **ex-post diagnostic** (not a pre-selected finding), the coarse 6-hour `18:00->00:00` `UB` bucket (`E2_bkt_UB_360m_off0`) was the single most resilient variant in the 105-trial grid (`dev +0.0878 bp/d, SR +1.33, stress +0.0453` -> `val +0.1185 bp/d, t = +1.70, SR +0.90, stress +0.0659`), yet even that earns only `+$356/day` at USD 3k DV01 — roughly one-tenth of the desk's USD 3k/day goal and still vulnerable to overnight spread widening.

**What we would change**: Do not pursue fixed clock-hour drift or overnight reversal as a standalone alpha book. If any piece of the 23-hour profile is revisited, isolate two specific microstructure mechanisms separately rather than fitting a 23-hour clock table: (1) quote- and depth-verified liquidity provision at the **`18:00-18:30` Globex reopen** (where wide opening spreads cannot be judged from trade bars alone), and (2) separating **Treasury auction days from non-auction days** inside `12:00-14:00` (already scoped under `AUC-1`).

---

## (g) Plain-language summary

We tested whether US Treasury futures reliably drift in predictable directions during specific hours of the 23-hour trading day, or whether overnight moves reverse during US trading hours. From 2010 to 2018 there appeared to be a clear daily rhythm — prices tended to rise during Asian hours, fall around the European open, and recover into the London close — but trading individual one-hour windows paid too much in execution costs to make money even back then, and overnight reversal never showed a reliable edge. Worse, when we tested both the pre-registered rules and a much cleaner two-wave overnight strategy (which made money in every single year from 2010 through 2018 at a Sharpe near 2.5) on 2019–2022 data, the pattern broke down almost completely: the European sell-off vanished, the Asian rally shrank and shifted right onto the 6 p.m. open, and the 2022 rate-hiking cycle turned the strategy negative. Both pre-registered hypotheses are rejected, and fixed time-of-day drift is not a reliable standalone source of returns for the desk.
