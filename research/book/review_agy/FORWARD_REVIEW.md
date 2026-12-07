# Hostile Referee Review: `BOOK-1` Forward Paper-Ledger Pre-Registration (`FORWARD_BOOK-1.md`)

**Reviewer:** Antigravity (Gemini) · **Date:** 2026-12-07
**Target:** `research/book/FORWARD_BOOK-1.md` (pre-registered 2026-12-07; first entry 2026-12-28)
**Cross-checked against:** `research/BOOK_2026-12-07.md` (sections 2, 3, 7b), `research/book/ledger.md` and `ledger.json`, `research/signals/EOM-1/{README,FINAL,HOLDOUT}.md`, `research/signals/EOM-1/{claude/study.py,holdout_eom1.py,desk_view_eom1.json,claude/events_zn.csv,holdout_eom1_months_ZN.csv}`, `research/audit/fable_review_2026-12-05/EOM-1.md`, `research/signals/COMBO-1/{FORWARD.md,codex/FORWARD_draft.md}`, `research/signals/PROCESS.md`, `research/lit/gemini_app/book_construction_2026-12-07.md`, `configs/holdouts.toml`, `src/ustalpha/{book/ledger.py,book/build.py,combo/panel.py,combo/replay.py,eval/desk_cost.py,risk/dv01.py}`, `scripts/{build_book_ledger.py,build_combo1_panel.py,build_combo1_replay.py}`.

---

## Executive Verdict

**Verdict: DO NOT ACTIVATE AS WRITTEN.**
`FORWARD_BOOK-1.md` is not implementable without silent coder discretion, contains **three direct self-contradictions** (a P&L-driven drawdown stop that halves a "constant-size" deciding book; a `CTD DV01` spec paired with a fixed-`6.3` reproduction gate; and section 6 rules that are mutually unsatisfiable with section 2's calendar, Book B's 60-session vol window, and EOM-1's retirement window), **double-counts 100% of 2027's EOM-1 trades** with `COMBO-1/FORWARD.md`, **overstates statistical power** (contradicting `EOM-1/FINAL.md`), and leaves **wide-open backdoors in section 5** that let unvalidated weak sleeves enter without a holdout.

| Severity | Count | Findings |
|---|---:|---|
| **High** | 11 | F1, F2, F3, F4, F5, F6, F7, F8, F9, F10, F11 |
| **Medium** | 4 | F12, F13, F14, F15 |
| **Low** | 1 | F16 |

### Finding Index

| ID | Severity | Location (`FORWARD_BOOK-1.md`) | Failure class | One-line summary |
|---|---|---|---|---|
| **F1** | high | L32, L36, L61–62 | Self-contradiction / coding ambiguity / gate contamination | Book Stop (`3 × val daily sd = 5.85 bp = 0.66σ` of one trade) contradicts constant-size Book A and no-P&L-size-revision rule; traps 49–75% of trades at half-size |
| **F2** | high | L28, L43–45 | Coding ambiguity / conflict with EOM-1 | "regular close" excludes early-close month-ends (`2013-11`, `2014-11`, `2019-11`, `2024-11`, `2025-11`), splits `2027-11` entry (`11-23` vs `11-24`), and has no pinned 2027 CME calendar |
| **F3** | high | L29, L59–61 | Forking path / conflict with EOM-1 | Strict `14:59` bar conflicts with EOM-1 (`last bar < 15:00`); missing exit mark left to "Claude reconciles" is a post-hoc exit forking path |
| **F4** | high | L30 | Self-contradiction / coding ambiguity | "DV01 from the CTD as in the EOM-1 studies" contradicts EOM-1 (fixed `D = 6.3`, never CTD) vs `src/ustalpha/risk/dv01.py` (dynamic GSW CTD); contract rounding unstated |
| **F5** | high | L33 | Non-causal / underspecified vol scaling | Book B `ŝ` uses the `15:00` entry mark to size the `15:00` entry (zero-latency lookahead) and leaves roll splicing, yield formula, early closes, `ddof`/count, and `s*` sampling undefined |
| **F6** | high | L43–55 | Conflict with COMBO-1 / double counting | All 12 trades of 2027 duplicate `COMBO-1/FORWARD.md` with zero disclosure, different FOMC-overlap sizing (Jan/Apr/Jul 2027), and no `configs/holdouts.toml` registration |
| **F7** | high | L15–20 | Power overstatement / conflict with EOM-1 | Anchors on selection-biased validation Sharpe `0.99` instead of holdout `0.41–0.49`; `mean > 0` gate has 50% Type I error; contradicts `EOM-1/FINAL.md:69–71` |
| **F8** | high | L66–69 | Weak-sleeve backdoor (section 5) | `or it was pre-registered before any of its forward data existed` admits L1/unheld-out sleeves with `val t ≈ 0`; `"rules in force at the time"` allows loosening; flat-day-diluted correlation < 0.3 |
| **F9** | high | L69–73 | Forking path / multi-sleeve conflicts (section 5) | `"scored separately and pooled"` leaves gate series unpinned; `"development sd"` conflicts with `BOOK`/`ledger.md` (`dev+val`) and repeats DR#33 duty-cycle trap; netting/Book B/C/stop undefined for `N ≥ 2` |
| **F10** | high | L77–84 | Mutually unsatisfiable specs (section 6) | `2020-06` calendar paradox breaks 6(a); `< 2026-12-08` lock breaks Book B and retirement; entry/exit-only data purchase cannot pick `E−4` volume leader or compute 60-day vol |
| **F11** | high | L31, L35, L54 | Conflict with EOM-1 retirement & cost | Missing orphan month `2026-11` in 60-month window; `2025-11` mis-dating, skipped months, halted units, empty-book fate, and `desk-v1` vs `tick-v1` decision split all unresolved |
| **F12** | medium | L45–54 | Optional stopping / metric & privacy ambiguities | Undefined post-2027 decision reads; per-trade vs per-session summary (`21×` scale gap); Q4 2026 1-trade summary leaks per-trade P&L and yields `NaN` for `NW t` every quarter |
| **F13** | medium | L27 | Coding ambiguity (contract selection) | "previous session's volume leader", "second contract", and FND calendar source are ambiguous during roll-week volume crossings |
| **F14** | medium | L33, L54–55 | Governance leak / overstated Book B evidence | Presents Book B "for the owner's sizing decision" with no firewall if Book A fails; cites DR#33 despite Grok rejecting vol-of-vol halving and EOM-1 `H-E3` null |
| **F15** | medium | L34 | Coding ambiguity (Book C) | `39k` exceeds `desk-v1` fitted max (`20.5k`, raises `ValueError` unless `extrapolate=True`) vs `ledger.md` flat `3k` rate; Book Stop interaction undefined; `13 units` hides holdout `31 units` |
| **F16** | low | L5–6, L14–16, L83–84 | Governance hygiene | Lumps external CME schedule notices into rule amendments; missing freeze pins (`s*`, commit SHA, pre-entry lock for `pending data`); cites `desk-v1` holdout `t 1.03` without distinguishing from `tick-v1` `t 0.88` |

---

## Detailed Findings

### F1 — Book Stop contradicts Book A's "constant size" and no-P&L-revision rules, trips on a `0.66σ` single-trade loss, and is ambiguous to code

- **Severity:** `high`
- **Exact sentences (`FORWARD_BOOK-1.md:32, 36, 61–62`):**
  - Line 32: `Constant size: one unit per EOM-1 trade`
  - Line 36: `A drawdown of 3 × the book's validation daily sd (in bp per unit) halves Book A and B size until a new high (BOOK section 3 item 5)`
  - Lines 61–62: `Never revise a score, a size or a sample in response to P&L.`
- **Failure case:**
  1. **Direct self-contradiction:** Line 32 fixes Book A at a constant `1.0` unit per trade and line 61–62 forbids revising size in response to P&L, while line 36 revises Book A's and Book B's size to `0.5×` in response to P&L drawdown.
  2. **Severe duty-cycle mismatch (`0.66σ` stop):** In `research/book/ledger.md:20` and `ledger.json:123`, EOM-1's validation *daily* sd (diluted across 900 sessions, 81% of which are flat zeros) is `1.9499 bp`. Three times that is **`5.850 bp`**. Meanwhile, EOM-1's validation *per-trade* sd is **`8.853 bp`** (`55.77 price bps`; holdout `8.041 bp`). The stop therefore fires at **`0.66 ×` a single trade's standard deviation**! Replaying this exact rule on EOM-1's historical monthly `tick-v1` series (`events_zn.csv`, `holdout_eom1_months_ZN.csv`):
     - A *single* losing trade exceeds `-5.85 bp` in **12/103 (11.7%)** development months, **5/41 (12.2%)** validation months, and **12/52 (23.1%)** holdout months.
     - On realized equity (where recovering a `-12 bp` loss at half-size requires `+24 bp` of unscaled gain), the stop traps Book A at half-size on **62/103 (60.2%) development trades, 20/41 (48.8%) validation trades, and 39/52 (75.0%) holdout trades** (cutting cumulative holdout P&L from `+49.04 bp` to `+31.33 bp`). Note that `BOOK_2026-12-07.md:89–90` wrote `3 x the daily sd target` (a live dollar-risk budget), not `3 x` a flat-day-diluted single-sleeve validation daily sd.
  3. **Coding and gate ambiguities (two coders book different trades and can flip the gate):**
     - *Coder A* measures drawdown on **exit-booked** realized Book A equity (`sum(u_i * net_bp_i)`) and scores the gate on realized book bp (`mean(u_i * net_bp_i)`). After a `-6.5 bp` first trade in 2026-12, Coder A halves 2027-01 to `0.5` units, causing a path-dependent weighting of the 13 trades that can flip the sign of `Book A mean net`!
     - *Coder B* measures drawdown on **daily mark-to-market** equity (`E−2`, `E−1`, `E`) on an unscaled 1-unit hypothetical curve (or halves mid-hold on `E−1`), and scores the gate on unweighted per-unit bp (`mean(net_bp_i)`).
     - Neither coder knows whether Book B's stop triggers on Book A's drawdown or Book B's own equity curve, whether halving Book B yields `0.5 * clip(s*/ŝ, 0.5, 2.0)` (range `[0.25, 1.0]`) or `clip(0.5 * s*/ŝ, 0.5, 2.0)` (floored at `0.5`), or whether a "new high" requires strict `>` or `>=` (starting from high-water mark `0.0`).
- **Replacement sentence (for line 36, keeping Book A clean for statistical inference and separating live-risk halving):**
  > `None on Book A (the deciding statistical benchmark stays strictly at 1.0 unit per trade, never altered by P&L). Reported operational risk-control shadow (Book A-stop / Book B-stop, never deciding): halving applies only to new entries whenever realized exit-booked drawdown from the running peak (initialized at 0.0, strict `>` for a new high) reaches 3 × the book's validation per-trade sd (26.56 bp per unit for EOM-1 alone; recomputed by amendment when a sleeve joins); on Book B-stop the 0.5× multiplier is applied after the `[0.5, 2.0]` clip (effective range `[0.25, 1.0]`).`

---

### F2 — Calendar rule (`regular close`) contradicts EOM-1 Amendment 1, produces divergent 2027 trades, and lacks a pinned CME calendar

- **Severity:** `high`
- **Exact sentence (`FORWARD_BOOK-1.md:28`):**
  > `CME holiday and early-close calendar in force at each decision; E = the month's last CME session with a regular close; never a calendar built from bar counts (EOM-1 FINAL.md item 4). On an early close the mark is the last trade of the session`
- **Failure case:**
  1. **Internal contradiction and conflict with EOM-1 Amendment 1:** CME Treasury futures have two distinct shortened sessions: (a) US federal holiday Globex half-sessions (Memorial Day, Thanksgiving, MLK, Presidents, Good Friday, etc.), which close by `13:00 ET` (`12:00 CT`) with no CME settlement and are **not** bond-market trading days; and (b) bond-market early closes with CME settlement (day after Thanksgiving, Christmas Eve, and any SIFMA/CME early-close day closing at `13:15 ET` or `14:00 ET`), which **are** eligible trading days and **can be E** under EOM-1 Amendment 1 (`EOM-1/README.md:126–127`, `EOM-1/claude/study.py:76–86`: *"Early closes at 13:15 (Christmas Eve, the day after Thanksgiving) stay in"*). In EOM-1's own history, **`2013-11-29`, `2014-11-28`, `2019-11-29`, `2024-11-29`** (and **`2025-11-28`**, per `EOM-1/FINAL.md:113–114`) were all day-after-Thanksgiving early closes and all served as `E`. Requiring `"a regular close"` for `E` contradicts both EOM-1 and the very next sentence (`"On an early close the mark is the last trade of the session"`).
  2. **Exact coder-divergence cases in 2027:**
     - **November 2027:** Last weekdays are Tue `11-23`, Wed `11-24`, Thu `11-25` (Thanksgiving, Globex holiday half-session), Fri `11-26` (day after Thanksgiving, CME `13:15 ET` early close), Mon `11-29`, Tue `11-30` (`E`). *Coder A* (following EOM-1 Amendment 1) includes early-close `11-26` in the session list and enters on **`E−3 = 2027-11-24`**. *Coder B* (applying `"regular close"` to all trading days) excludes `11-26` and enters on **`E−3 = 2027-11-23`** — booking a completely different trade.
     - **May 2027 (`2027-05-31`, Memorial Day):** `cme_sessions()` in `src/ustalpha/combo/panel.py:42–63` (a) ends on `2026-12-31` and (b) *includes* holiday half-sessions like Memorial Day. A coder extending `cme_sessions()` to 2027 sets `E = 2027-05-31` (`E−3 = 2027-05-26`), whereas a coder using a bond-market settlement calendar sets `E = 2027-05-28` (`E−3 = 2027-05-25`).
     - **March 2027 (`2027-03-26`, Good Friday):** Sits between `2027-03-25` (`E−3`) and `2027-03-31` (`E`); any calendar that includes a Good Friday Globex session shifts entry from `2027-03-25` to `2027-03-26`.
     - **Early-close `E` months (e.g., future day-after-Thanksgiving month-ends, or New Year's Eve if CME schedules an early close):** Under `"regular close"`, `E` shifts one day earlier (e.g., `12-30`), pulling `E−3` onto Christmas Eve (`12-24`, itself an early close!).
     - **`"last trade of the session"` ambiguity:** On an early close, Coder A reads the close of the last 1-minute `ohlcv-1m` bar at or before scheduled close (e.g., `13:14` bar), Coder B reads the raw last tick (`trades` schema), and Coder C uses the CME settlement price.
  3. **No pinned calendar file exists:** `configs/calendars/` contains no CME holiday/early-close schedule for 2026–2027 (`ls configs/calendars` shows only FOMC, SEP, auctions, refunding).
- **Replacement sentence:**
  > `Published CME Interest Rate holiday and early-close schedule committed in configs/calendars/cme_rates_sessions.csv before 2026-12-28 (updated only by timestamped CME exchange notices in force before the entry decision; never built from realized bar counts). Eligible trading days are CME Treasury futures sessions scheduled to settle on their own date and close at or after 13:15 New York (excluding full closures, Good Friday, and US holiday Globex half-sessions ending at or before 13:00 New York without settlement; keeping bond-market early closes such as Christmas Eve and the day after Thanksgiving). E is the month's last eligible trading day and E−3 is the third eligible trading day before E. On an eligible early-close session whose scheduled close precedes 15:00 New York, the mark is the close of the last 1-minute bar starting strictly before the scheduled close (fallback: last 1-minute bar of the session within the 60 minutes preceding scheduled close).`

---

### F3 — Strict `14:59` mark conflicts with EOM-1's frozen rule, and "carried and flagged / Claude reconciles" is a post-hoc exit forking path

- **Severity:** `high`
- **Exact sentences (`FORWARD_BOOK-1.md:29, 59–61`):**
  - Line 29: `15:00 New York: the close of the 14:59 1-minute bar of the held contract (as COMBO-1 FORWARD.md); a missing mark is carried and flagged, never filled from another source without an amendment`
  - Lines 59–61: `Skip a new paper entry when the calendar or the contract choice cannot be confirmed, a mark is missing at entry, or the code does not reproduce the development stream (section 6). Carry and flag an open position whose exit mark is missing. Resume only after Claude reconciles.`
- **Failure case:**
  1. **Coder divergence on thin `14:59` minutes (conflicts with EOM-1 and `PROCESS.md` 2b):** EOM-1's frozen rule (`EOM-1/README.md:43`, `study.py:128`, `holdout_eom1.py:116`) defines the 15:00 mark as the **last 1-minute bar starting strictly before `15:00:00` New York** (`ts < 15:00`), and `PROCESS.md:131–132` defines a fallback to the last bar in `14:00–14:59`. In February, May, August, and November, EOM-1 holds the **second (deferred) contract** on `E−3`, where a quiet `14:59` bar can have zero prints even while `14:58` traded. *Coder A* (literal `FORWARD_BOOK-1.md:29`) marks `14:59` missing and **skips the entire month** at entry (or **carries the trade indefinitely** at exit). *Coder B* (matching EOM-1 `study.py:128` to satisfy section 6(a)) uses the `14:58` bar and **books the trade**.
  2. **Post-hoc forking path on missing exit marks:** Suppose a CME outage or vendor gap hits `E` at `15:00` (exactly like the 2025-11-28 CME data-centre outage documented in `EOM-1/FINAL.md:113–114`). Lines 29 and 60–61 say `"Carry and flag an open position whose exit mark is missing. Resume only after Claude reconciles"`, without defining **how or when the open trade closes**! After observing prices on `E` (say `14:40` before the halt, or `15:30` after resume) and `E+1` (the next session, which historically reverses about half the EOM-1 gain, `-9.1 pbps` in dev per `EOM-1/FINAL.md:42`), "reconciliation" faces five mutually exclusive choices with opposite P&L outcomes:
     - (a) close at the last pre-15:00 bar on `E`;
     - (b) close at the first post-15:00 bar on `E`;
     - (c) close at `E+1 15:00`;
     - (d) exclude the month as unpriced (per EOM-1 Amendment 3, `EOM-1/README.md:130`);
     - (e) keep carrying at the entry price (`0.0 bp`).
     Leaving exit closure to post-incident human/agent discretion after prices are visible is a textbook forking path.
- **Replacement sentence (for line 29 and lines 60–61):**
  > `15:00 New York (or scheduled close on an eligible early close): close of the last 1-minute bar of the held dated contract starting in [clock − 60 min, clock) New York (matching EOM-1 study.py and PROCESS.md section 2b, capped at 60 minutes so stale overnight prints are rejected). If no bar exists in that 60-minute window at entry, the trade is skipped and logged as missing_entry_mark. If no bar exists in that 60-minute window at exit: (i) if trading resumes on session E, close at the close of the first valid 1-minute bar after the clock on E; (ii) otherwise close at the next eligible session's 15:00 mark (E+1) and flag exit_delayed (never carried past E+1); if the vendor file itself is later repaired by Databento without a rule change, re-extract once from the repaired canonical feed and log both the delayed and repaired marks, with the pre-specified feed rule deciding.`

---

### F4 — Unit/DV01 rule ("DV01 from the CTD as in the EOM-1 studies") is internally contradictory and leaves contract rounding unstated

- **Severity:** `high`
- **Exact sentence (`FORWARD_BOOK-1.md:30`):**
  > `USD 3,000 DV01 per order, DV01 from the CTD as in the EOM-1 studies`
- **Failure case:**
  1. **Factual self-contradiction:** **No EOM-1 study computes DV01 from the CTD.** Every EOM-1 script and every downstream COMBO-1 / BOOK ledger script uses a **fixed constant duration proxy `D = 6.3`** (`yield_bp = 1e4 * (P_exit - P_entry) / P_entry / 6.3`):
     - `research/signals/EOM-1/README.md:50–51`: `yield-equivalent bp = r / D with D: ... ZN 6.3`
     - `research/signals/EOM-1/claude/study.py:38`: `DURATION = {..., "ZN": 6.3, ...}`
     - `research/signals/EOM-1/holdout_eom1.py:40`: `DURATION = {"ZN": 6.3, "ZF": 4.1}`
     - `scripts/build_combo1_panel.py:34`: `ZN_DURATION = 6.3  # Fixed CTD duration proxy`
     - `src/ustalpha/combo/replay.py:144–150`: `1e4 * (exit_points - entry_points) / entry_points / duration_years * signed_dv01_usd`
     Meanwhile, the repository *also* ships `src/ustalpha/risk/dv01.py` (`futures_dv01_bp_series`), which computes a **dynamic GSW-curve synthetic CTD DV01** (`modified_duration / conversion_factor`, quoted per 100 of futures par, NOT per entry price `P_entry`).
  2. **Exact coder-divergence case:**
     - *Coder A* reads `"DV01 from the CTD"` and imports `ustalpha.risk.dv01.futures_dv01_bp("ZN", entry_day)` (or queries actual CME CTD bond DV01 / CF). When ZN's dynamic par DV01 differs from `6.3 * P_entry / 100` (e.g., when ZN trades at `110` vs `125` or when the CTD coupon/maturity shifts), Coder A gets a **different yield-bp return on every trade** and **immediately fails section 6(a)'s `1e-6 bp` reproduction check** against `EOM-1/claude/events_zn.csv`.
     - *Coder B* reads `"as in the EOM-1 studies"` and hardcodes `D = 6.3` (`r_pbps / 6.3`) with fractional USD scaling (`USD = 3000 * net_bp`), never looking up any CTD.
  3. **Fractional vs integer CME contracts:** At ~USD 65–75 DV01 per ZN contract, USD 3,000 DV01 is ~40–46 contracts; Book B's `0.5–2.0` units vary continuously. Coder A uses continuous fractional DV01 (`USD = 3000 * units * net_bp`, matching `replay.py:149`), while Coder B rounds to integer ZN contracts (`round(3000 * units / contract_dv01)`), changing both USD P&L and `tick-v1` fee share (`USD 2.50 / contract`).
- **Replacement sentence:**
  > `USD 3,000 DV01 per unit, using EOM-1's frozen fixed duration proxy D_ZN = 6.3 (gross_bp = 1e4 * (P_exit - P_entry) / P_entry / 6.3; USD P&L = 3,000 * units * net_bp; continuous fractional DV01, no integer-contract rounding, matching EOM-1 and ustalpha.combo.replay). Dynamic CTD DV01 (ustalpha.risk.dv01) is not used in segment 1 and may enter only via a dated amendment opening a new segment.`

---

### F5 — Book B volatility-scaling rule is non-causal at entry and underspecified across rolls, early closes, yield formula, estimator, and `s*`

- **Severity:** `high`
- **Exact sentence (`FORWARD_BOOK-1.md:33`):**
  > `Volatility-scaled size, per the DR#33 evidence (research/lit/gemini_app/book_construction_2026-12-07.md): units = clip(s* / ŝ, 0.5, 2.0), where ŝ is the sd of ZN 15:00-to-15:00 yield-equivalent changes over the 60 sessions ending at the entry mark and s* is the median of ŝ over 2010-06-07..2018-12-31 (development only, computed once before the first entry and written into the ledger); the active-day gross DV01 cap is USD 6,000`
- **Failure case:** Seven distinct causality and specification defects allow two coders to produce substantially different Book B sizes and P&L:
  1. **Zero-latency lookahead (violates `AGENTS.md` Hard Rule 1 & `CONTRIBUTING.md` section 3):** `"ending at the entry mark"` uses the `14:59` bar close (`15:00:00.000` New York) on `E−3` to compute `ŝ`, size the order, *and* fill the entry at that exact same `15:00:00.000` timestamp. Causality requires decision latency: `ŝ` must end strictly before entry (cleanest: the `15:00` mark of **`E−4`**, known 24 hours before entry).
  2. **Roll splicing completely undefined:** Any 60-session window (~3 calendar months) **always crosses at least one quarterly ZN roll** (Mar/Jun/Sep/Dec). On the roll switch date, *Coder A* differences a continuous front-contract series (`P_t(front_t) / P_{t-1}(front_{t-1}) - 1`), injecting a `50–150 pbps` (`8–24 bp`) price roll gap that inflates `ŝ` by 15–40% for the next 60 sessions! *Coder B* computes same-contract returns using `front_{t-1}` (the prior day's contract, per `PROCESS.md` 2b), while *Coder C* computes same-contract returns using `front_t` (the new contract on `t−1 -> t`).
  3. **Yield-equivalent change formula undefined:** Between 2010–2018 (ZN ~`120–135`) and 2026–2027 (ZN ~`108–112`), three plausible formulas diverge systematically between `s*` (2010–2018) and `ŝ` (2027):
     - `1e4 * (P_t - P_{t-1}) / P_{t-1} / 6.3` (EOM-1 percentage return / `6.3`);
     - `100 * (P_t - P_{t-1}) / 6.3` (par-point change / `6.3`, ~15–20% higher relative to 2010–2018 when ZN price is lower);
     - `-100 * (P_t - P_{t-1}) / futures_dv01_bp("ZN", t-1)` (`src/ustalpha/risk/dv01.py`).
     Switching between the first two shifts `s* / ŝ` by ~15–20% on every forward trade!
  4. **Early closes, holiday half-sessions, and missing marks inside the 60-session window:** Does "sessions" mean eligible bond-market days (excluding Memorial Day / Thanksgiving / Good Friday) or all Globex sessions (`cme_sessions()`)? On early closes (`13:15 ET`, e.g., `2026-12-24` inside the first trade's 60-session window, and `2027-11-26` inside `2027-11`'s window), do you include unequal-length returns (`15:00 -> 13:15` and `13:15 -> 15:00`), or skip the early close (`PROCESS.md` 2b)? If a session inside the window has a missing 15:00 mark, carrying the price inserts a synthetic `0.0 bp` return followed by a 2-day jump, whereas skipping keeps fewer returns or extends the lookback further back.
  5. **Count and estimator (`60` returns vs `59`, `ddof`, demeaning):** `"over the 60 sessions"` can mean **60 daily returns** (61 marks, `t−60..t`) or **60 marks** (59 returns); sample `std(ddof=1)` vs `std(ddof=0)` vs zero-mean RMS `sqrt(mean(r^2))`.
  6. **`s*` sampling over `2010-06-07..2018-12-31`:** *Coder A* takes the median of `ŝ` across **all ~2,150 development sessions** (after a 60-return burn-in); *Coder B* takes the median of `ŝ` across **only the 103 EOM-1 entry dates (`E−3`)** in development; *Coder C* starts from `min_periods=2` instead of `60`. And `s*` is not yet computed or written into `FORWARD_BOOK-1.md`.
  7. **Cost and metric scaling on Book B:** When `units = 1.8` (`USD 5,400 DV01`), is `desk-v1` charged at `order_cost_bp(5.4)` or `order_cost_bp(3.0)`? And in the quarterly summary, is Book B's `"mean net bp"` reported as `mean(units_i * net_bp_i)` (bp per USD 3k base unit) or `mean(net_bp_i)` (which erases volatility scaling)?
- **Replacement sentence:**
  > `Volatility-scaled size (reported, never deciding): units = clip(s* / ŝ, 0.5, 2.0), active-day gross DV01 cap USD 6,000. ŝ is the sample standard deviation (ddof=1) of the 60 trailing same-contract eligible-session daily yield-equivalent returns r_k = 1e4 * (P_k(c_{k-1}) - P_{k-1}(c_{k-1})) / P_{k-1}(c_{k-1}) / 6.3 ending at the 15:00 mark of session E−4 (one full session before entry, strictly causal), where c_{k-1} is the ZN contract selected by the EOM-1 contract rule for the 1-day hold (k−1 -> k) so no return ever spans two contracts; early-close eligible sessions use their scheduled-close mark as in Calendar, and any session lacking a valid mark is dropped and the lookback extends to collect 60 valid single-session returns (skipping the trade only if fewer than 40 valid returns exist in the prior 75 eligible sessions). s* is the median of ŝ over all eligible development sessions in 2010-06-07..2018-12-31 with a full 60-return window, computed once before 2026-12-28 and written verbatim here as a frozen constant. Book B desk-v1 cost is charged at each order's actual DV01 (3.0 * units k, inside the fitted range); Book B summary bp metrics are reported per USD 3k base unit (units_i * net_bp_i).`

---

### F6 — Unacknowledged 100% overlap with `COMBO-1/FORWARD.md` double-counts all 12 EOM-1 trades in 2027 and creates conflicting verdicts

- **Severity:** `high`
- **Exact sentences (`FORWARD_BOOK-1.md:43–55`):**
  > `- **Start:** the December 2026 month end (entry mark on E−3 = 2026-12-28, exit on E = 2026-12-31, both regular CME sessions on the calendar as published today; the calendar in force on the day decides). No end date.`
  > `- **Reads:** a summary after each quarter; the first decision read on 2027-12-31 (13 trades).`
  > `- **Gate (frozen):** Book A mean net > 0 at the decision read → the book stays forward watch; ≤ 0 → it stays in the ledger but is marked forward fail, and the owner is told before any size is discussed.`
- **Failure case:**
  1. **Double counting identical trades as "two" forward confirmations:** `research/signals/COMBO-1/FORWARD.md` (frozen 2026-12-04) runs from **`2027-01-04 .. 2027-12-31`** with EOM-1 (ZN, `E−3 -> E`, 15:00) as a sleeve and evaluates the same `Book A mean net > 0 -> forward watch` gate on **`2027-12-31`**. Every single one of BOOK-1's 12 trades in calendar year 2027 (`2027-01 .. 2027-12`) is the **exact same trade** as COMBO-1's EOM-1 sleeve, yet `FORWARD_BOOK-1.md` has **no "Prior exposure and overlap" section** (unlike `COMBO-1/FORWARD.md` section 4) and never declares that BOOK-1 and COMBO-1 are **non-independent** reads of the same 2027 EOM-1 realizations.
  2. **Conflicting sizing creates a cherry-picking forking path:** Using the Federal Reserve's revised 2027 FOMC schedule (`COMBO-1/FORWARD.md:22`), **three of the 12 EOM-1 trades in 2027 overlap FOMC-1 H1** (`2027-01`: FOMC `01-25..01-28` vs EOM `01-26..01-29`; `2027-04`: FOMC `04-26..04-29` vs EOM `04-27..04-30`; `2027-07`: FOMC `07-26..07-29` vs EOM `07-27..07-30`). COMBO-1 scales EOM-1 down to `USD 1,500` on those 3 months (while BOOK-1 keeps `USD 3,000`, and includes `2026-12`). Thus on `2027-12-31`, BOOK-1 and COMBO-1 can produce **opposite pass/fail verdicts on the same 2027 EOM-1 stream**, letting an analyst cite whichever ledger passed `forward watch`.
  3. **Missing `configs/holdouts.toml` registration:** Violates `PROCESS.md` section 4 (`PROCESS.md:203–216`), which requires every study/combination window, footprint, and prior exposure to be declared in `configs/holdouts.toml`.
- **Replacement sentence (add as a new mandatory item in Section 3 before Gate):**
  > `- **Prior exposure, overlap and registry:** Registered in configs/holdouts.toml under [book1] before 2026-12-28. All twelve 2027 EOM-1 trades (2027-01..2027-12) overlap 100% with the EOM-1 sleeve of COMBO-1/FORWARD.md (where Jan, Apr and Jul 2027 are half-sized for FOMC-1 overlap); BOOK-1 and COMBO-1 are **not** independent forward confirmations and must never be counted as two separate forward passes. If BOOK-1 supersedes COMBO-1 as the desk's single forward ledger, COMBO-1/FORWARD.md is marked superseded before 2027-01-04; otherwise both reports cross-reference their shared EOM-1 P&L and neither may override a fail in the other.`

---

### F7 — Power arithmetic overstates what the ledger can show and contradicts `EOM-1/FINAL.md`

- **Severity:** `high`
- **Exact sentences (`FORWARD_BOOK-1.md:15–20`):**
  - Lines 15–16: `so **the book has no unspent historical holdout; this ledger is its only test.**`
  - Lines 18–20: `Power, stated now: one sleeve trading once a month. If the validation mean and sd hold, a year gives t ≈ 0.99 × √1 ≈ 1.0 and five years t ≈ 2.2. The ledger can confirm the sign within a year or two and the Sharpe only over several years.`
- **Failure case:**
  1. **Anchoring on selection-optimistic validation Sharpe (`0.99`) instead of post-publication / holdout Sharpe (`0.41–0.49`):** `ledger.md:5` admits validation was used to select and judge sleeves so its Sharpe is optimistic. On EOM-1's spent holdout (`2022-07..2026-10`, 52 months), realized Sharpe dropped **51–59%** to **`0.488`** (`desk-v1`, daily) and **`0.406`** (`tick-v1`, monthly) — right in line with DR#33's McLean-Pontiff decay (58%) and Grok's working rule (*"budget to keep at most about half of a thin backtest Sharpe"*, `book_construction_2026-12-07.md:77`). At `SR = 0.488`, 1 year gives **`E[t] ≈ 0.49`** (13 trades: `0.51`) and 5 years gives **`E[t] ≈ 1.09`** (not `2.2`).
  2. **"Confirm the sign within a year or two" is statistically false even at `SR = 0.995`:** Exact non-central `t` calculations (`scipy.stats.nct`, full table in Appendix A):
     - **Gate Type I error is 50.0%:** Under the null (`SR = 0`), a dead strategy passes `Book A mean net > 0` **50.0%** of the time! At `n = 13`, observing `mean > 0` yields a likelihood ratio of only **`1.70`** even at `SR = 0.995` (`P = 85.0%` vs `50.0%`) and **`1.39`** at holdout `SR = 0.488` (`P = 69.4%` vs `50.0%`) — moving a 50/50 prior to only **58–63%**. Meanwhile, a real signal at holdout `SR = 0.488` **fails the gate (`forward fail`) 30.6% of the time** (and 15.0% even at `SR = 0.995`).
     - **Standard statistical confirmation of the sign (one-sided `α = 0.05`, `t_crit = 1.782` at `n = 13`, `1.714` at `n = 24`):**
       - At `n = 13` (1 year): power is only **25.2%** at `SR = 0.995` and **12.2%** at `SR = 0.488`.
       - At `n = 24` (2 years): power is only **39.0%** at `SR = 0.995` and **16.5%** at `SR = 0.488`.
       - Reaching **80% power** to confirm `mean > 0` at one-sided `α = 0.05` takes **`77 months (6.4 years)`** at `SR = 0.995`, **`314 months (26.2 years)`** at holdout `desk-v1` `SR = 0.488`, and **`451 months (37.6 years)`** at holdout `tick-v1` `SR = 0.406`!
  3. **Direct contradiction with `EOM-1/FINAL.md:69–71`:** EOM-1's own Fable-reviewed closure explicitly states: *"Monthly tracking is not a test: with about 50 price bps of monthly noise, twelve months give an expected t of 0.4-1.0, so the 2027 record will not move the status either way."* Rebranding the exact same 13 monthly trades as `"its only test"` that `"can confirm the sign within a year or two"` contradicts that settled conclusion.
- **Replacement sentence (for lines 18–21):**
  > `Power, stated now (one sleeve, 12 trades/year; 13 trades at the 2027-12-31 read): validation Sharpe 0.99 is selection-optimistic; the spent holdout realised 0.49 (desk-v1) / 0.41 (tick-v1). At the 13-trade read, the mean > 0 gate has a 50% false-positive rate under zero edge, a 15% (SR 0.99) to 31% (SR 0.49) false-negative rate under positive edge, and only 25% (SR 0.99) or 12% (SR 0.49) power for one-sided α = 0.05 (80% power requires 6.4 years at SR 0.99 and 26.2 years at SR 0.49). Consistent with EOM-1 FINAL.md, a one-sleeve 2027 ledger is an operational and sanity check, not a statistical test of the sign or Sharpe; the ledger becomes a statistically informative test only once section 5 adds uncorrelated sleeves.`

---

### F8 — Section 5 joining rule lets unvalidated weak sleeves enter without a holdout, allows loosening admission rules, and uses flat-day-diluted correlation

- **Severity:** `high`
- **Exact sentence (`FORWARD_BOOK-1.md:66–69`):**
  > `A sleeve joins only after it is admitted by the ledger under the rules in force at the time (pre-registered rule, development and validation checks, correlation < 0.3) **and** its own historical holdout has been run once and passed, or it was pre-registered before any of its forward data existed.`
- **Failure case:** Five backdoors allow weak, overfit, or level-correlated sleeves into BOOK-1:
  1. **The `or it was pre-registered before any of its forward data existed` bypass:** Almost every study registered in December 2026 (`AUC-2`, `SEAS-3`, `PFD-1`, `EQS-1`, `SEP-1`, `ROLL-2`, `EMR-1`, `INTRA-1`, `INTRA-2` in `configs/holdouts.toml`) declares a `forward` window before forward data exist. Under the `or` clause, **any L1 study whose historical holdout was NEVER run** — and whose forward window has **0 trades** — satisfies the condition and enters BOOK-1 on development+validation alone! Worse, `src/ustalpha/book/ledger.py:469–482` only requires `dev NW t >= 1.0` and `val mean > 0` (with **no `val t` floor**: a sleeve with `dev t = 1.01` and `val t = 0.05` passes if `val ex-best-5 > 0` and year shares pass!).
  2. **`under the rules in force at the time` allows post-hoc bar lowering:** Ledger rules changed materially between v1 and v1.1 on 2026-12-07. Leaving admission tied to whatever rules are `"in force at the time"` rather than frozen ledger v1.1 rules allows relaxing `val ex-best-5 > 0`, year-share caps, or `preregistered` so previously excluded sleeves (`FOMC-1 H1`, `OPS-1 H1`, `EOM-1 ZF`, `OFI-1b`, `SUP-1 H1`) can be admitted later without restarting BOOK-1.
  3. **`correlation < 0.3` is flat-day-diluted full-sample correlation:** `src/ustalpha/book/ledger.py:379–384` computes Pearson correlation over all shared sessions including flat zeros. `PROCESS.md:315–317` explicitly warns: *"a full-sample correlation diluted by empty days is not evidence of diversification: FOMC-1 and EOM-1 are 0.03 in full but +0.34 on their 151 joint days."* A second sparse long-duration calendar sleeve on ZN/ZB/UB trading non-overlapping dates (or overlapping 10% of sessions) will clear full-sample `corr < 0.3` even with `~0.95` beta to the same Treasury level factor!
  4. **`passed` is undefined:** Under `PROCESS.md:221–222`, new studies (from 2026-12-07) get `validated` only at `holdout NW t >= 2.0`, while `1.0 <= t < 2.0` gives `watch`. Does `"passed"` require `validated` (`t >= 2.0`), or does `watch` (`t >= 1.0`, or legacy `mean > 0`) qualify?
  5. **Discretionary admission timing enables forward peeking:** Because joining requires a manual amendment `"after its admission"` while a sleeve's pre-join forward trades are already accruing (`line 73`), a researcher can observe H1 2027 forward trades of five candidate sleeves and only propose amendments for the two whose H1 2027 forward trades were positive — creating forward selection bias even though H1 trades are excluded from BOOK-1's pooled P&L.
- **Replacement sentence:**
  > `A sleeve joins automatically at the next calendar quarter start (no discretion to delay or withhold an eligible sleeve) only if ALL of the following hold under frozen ledger v1.1 rules (src/ustalpha/book/ledger.py at commit <PIN_SHA>; tightening allowed, loosening requires closing BOOK-1 and opening BOOK-2): (1) it passes every ledger v1.1 standalone check; (2) its correlation with every admitted sleeve is < 0.30 on all shared sessions, < 0.40 on shared both-active sessions (when >= 20), and < 0.40 on the top 5% volatility sessions (PROCESS.md section 9); and (3) either (a) its own historical holdout was run once and achieved verdict validated under its frozen pre-registered gate (holdout NW t >= 2.0 for studies registered from 2026-12-07, PROCESS.md section 4), or (b) it has no runnable historical holdout (declared in configs/holdouts.toml before data) AND its own pre-registered forward window has already reached its frozen minimum sample with mean net > 0 before the joining quarter.`

---

### F9 — Section 5 segment scoring, weighting, and multi-sleeve mechanics create gate forking paths and conflict with `BOOK` and `ledger.md`

- **Severity:** `high`
- **Exact sentences (`FORWARD_BOOK-1.md:69–73`):**
  > `It joins at the first calendar quarter start after its admission, by a dated amendment here that names the sleeve, its implementation commit and the new weights (equal risk on development sd, Schäfer-Strimmer correlation on development, 20% risk cap once five or more sleeves are in). Each amendment opens segment k+1; segments are scored separately and pooled, and a sleeve's own forward trades before it joined are reported, never counted.`
- **Failure case:**
  1. **Gate forking path (`scored separately and pooled`):** Suppose segment 1 (2026-12..2027-06, EOM-1 alone) loses `-5 bp`, a second sleeve joins on 2027-07-01 opening segment 2, and segment 2 earns `+6 bp` (pooled `+1 bp`, segment 1 `-5 bp`, segment 2 `+6 bp`) — or vice versa (pooled `-1 bp`, segment 2 `+3 bp`). The document never states whether the `Book A mean net > 0` gate is judged on the **pooled** stream or the **latest segment**.
  2. **Weighting span conflicts with `BOOK_2026-12-07.md` & `ledger.md` and fails for post-2018 instruments:** `BOOK_2026-12-07.md:81` and `ledger.md:15` specify **development-plus-validation** sd and correlation for forward book weights (`"forward: weights from development+validation sd and correlation (the weights a forward book would start with)"`), whereas line 70–71 specifies **development only** (`2010–2018`). Furthermore, newer sleeves (`SR1`/`SR3` starting 2018/2022, `TN` starting 2016) have fewer than 30 shared sessions with EOM-1 inside `2010–2018`, causing `shrunk_correlation` (`src/ustalpha/book/build.py:99`) to raise `ValueError`.
  3. **Locks in DR#33's sparse-event duty-cycle trap:** Using daily P&L sd (with flat zero days) gives sparse monthly sleeves ~4.6× smaller daily sd than daily sleeves of equal per-trade risk (`book_construction_2026-12-07.md:37–40`), overloading the sparse sleeve on its active days (just as ledger v1 put 86% weight on one sparse sleeve).
  4. **Four multi-sleeve coding gaps when `N ≥ 2`:**
     - *Per-trade vs per-session pooling:* If a daily sleeve (250 trades/year) joins monthly EOM-1 (12 trades/year), pooling per-trade averages weights the daily sleeve 21:1 over EOM-1; pooling daily session streams weights sessions equally.
     - *Netting:* Line 38 says `"no netting (one sleeve)"`, while `BOOK_2026-12-07.md:87–88` mandates minute-level netting per contract before costs. Which applies in segment 2?
     - *Unit allocation & `desk-v1` size:* When weights sum to 1 (`w_1 = 0.4, w_2 = 0.6`), is each sleeve's order size `w_i * USD 3,000` (e.g., `USD 1,200`, altering `desk-v1` per-order cost) or `USD 3,000` per sleeve?
     - *Book B & Book C undefined for `N ≥ 2`:* Line 33 defines `ŝ` for `ZN` only and caps gross DV01 at `USD 6,000`; line 34 fixes Book C at `13 units`. Neither has a defined rule once a second sleeve (potentially on `ZF`, `ZB`, `UB`, `SR3`, or a spread) joins.
- **Replacement sentence:**
  > `It joins at the first calendar quarter start after its admission, by a dated amendment naming the sleeve, its implementation commit, its daily-return volatility-normalised weight (weights from development+validation daily P&L sd and Schäfer-Strimmer correlation on shared development+validation sessions per ledger.md, capped at 20% risk share once five or more sleeves are in, and capped at USD 3,000 active-day DV01 per sleeve in Book A), and the resulting Book C unit count. Multi-sleeve segments net simultaneous same-contract fills before desk-v1 costing (per BOOK section 3 item 4) and charge desk-v1 at actual order DV01 (w_i * USD 3,000). Each amendment opens segment k+1; the deciding gate (Book A mean daily session net bp > 0) is evaluated on the **pooled** daily session stream across all segments since 2026-12-28 (individual segments are reported for diagnostics only, never deciding). Book B applies per-sleeve instrument-volatility scaling (each sleeve's own root 60-session causal yield-equivalent sd relative to its development median, clipped to [0.5, 2.0]) with active-day gross DV01 cap 2 × Book A's peak scheduled gross DV01. A sleeve's own forward trades before it joined are reported, never counted.`

---

### F10 — Section 6 implementation and data specifications are mutually unsatisfiable

- **Severity:** `high`
- **Exact sentences (`FORWARD_BOOK-1.md:77–84`):**
  > `Before 2026-12-28 it is written (Codex), reviewed and committed, and must (a) reproduce EOM-1's development and validation per-trade net from the committed study within 1e-6 bp, (b) refuse to read any session before 2026-12-08, and (c) write only the local records and the quarterly summary. **Data:** the current Databento extract ends on 2026-11-20, so forward marks need a ZN 1-minute update for the entry and exit sessions of each month; that update is a data purchase for the owner to approve (a few sessions of one contract a month). Until approved, the ledger records the entries as pending data and fills them when the data arrive; the rule does not change.`
- **Failure case:** Three hard contradictions make it **impossible** to implement section 6 as written:
  1. **Requirement 6(a) contradicts Section 2 Calendar on `2020-06`:** `EOM-1/claude/events_zn.csv:122` records validation month `2020-06` with **`month_end = 2020-06-29`** (not `2020-06-30`) because the EOM-1 extract built its calendar from bar counts and a truncated vendor file dropped `2020-06-30` (`EOM-1/FINAL.md:117`, `Fable review:79–80`). A forward ledger obeying Section 2 (`"never a calendar built from bar counts"`) selects `E = 2020-06-30` and `E−3 = 2020-06-25`, so it **cannot reproduce `2020-06` within `1e-6 bp`**! Additionally, 6(a) does not say whether it reconciles against `tick-v1` (`events_zn.csv`) or `desk-v1` (`daily_pnl.parquet`), nor how it handles `2020-02` (`NaN` in `events_zn.csv:118`).
  2. **Requirement 6(b) (`refuse to read any session before 2026-12-08`) makes Book B and the Retirement rule impossible:**
     - On `2026-12-28` (first entry), only ~14 CME sessions exist after `2026-12-08`; on `2027-01-26` only ~33; on `2027-02-23` only ~52. Code that refuses to read sessions before `2026-12-08` **cannot compute Book B's 60-session `ŝ` for the first three months of the ledger** (nor can it run test 6(a) on 2010–2022 inside the same runner!).
     - The retirement rule (line 35) requires trailing 60-month history before the ledger (including resolving the orphan `2026-11` month, F11).
  3. **Data purchase plan (`entry and exit sessions of one contract a month`) cannot execute Section 2:**
     - **Contract selection** (line 27) requires **`E−4`** (the session *before* entry) volume across **all ZN outright contracts** to determine `front` (volume leader) and `second` — impossible from `"entry and exit sessions"` of `"one contract"`.
     - **Book B** (line 33) requires **every CME session continuously** (60 trailing daily 15:00 marks across quarterly rolls, including all sessions from `2026-11-21` onward that are missing from the current extract!).
- **Replacement sentence:**
  > `Before 2026-12-28 the paper ledger code is written (Codex), reviewed, committed, and its commit SHA is recorded in an amendment here. (a) A separate regression test suite (run against the EOM-1 study extract) reproduces every non-missing development and validation per-trade net of EOM-1/claude/events_zn.csv (tick-v1) and data/combo1/daily_pnl.parquet (desk-v1) within 1e-6 bp, with the single documented calendar-defect month 2020-06 explicitly tested against both the legacy bar-count calendar (exact match) and the exchange holiday calendar (logged diff). (b) The forward ledger runner refuses to score or book any trade whose entry session is before 2026-12-08, while allowing read-only historical lookback strictly for (i) computing Book B's causal 60-session ŝ (from 2026-09-01 onward) and (ii) reading the frozen pre-ledger monthly net CSV for the 60-month retirement rule. (c) Data: forward execution requires continuous daily ZN outright ohlcv-1m bars (all active quarterly expiries, 12:00–15:05 New York plus daily session volume, from 2026-11-21 onward) to supply E−4 volume rolls, entry/exit marks, and Book B's 60-session vol window. Before each entry session's 15:00 mark, the runner writes a timestamped pre-entry intent record (entry/exit dates, contract, pending_data flag); pending_data rows must be filled within 15 business days of quarter-end before the quarterly summary is published.`

---

### F11 — Retirement rule has an orphan month (`2026-11`), leaves `2025-11` / skipped months / halted units / empty-book state undefined, and splits cost basis (`tick-v1` vs `desk-v1`)

- **Severity:** `high`
- **Exact sentences (`FORWARD_BOOK-1.md:31, 35, 54`):**
  - Line 31: `desk-v1 at USD 3k per order (primary) and tick-v1 (reported); gross shown beside both`
  - Line 35: `EOM-1's own rule: at each December review, retire if the trailing 60-month mean net (ZN, tick-v1) is at or below zero (history before the ledger counts)`
  - Line 54: `Retirement acts only through the retirement rule.`
- **Failure case:**
  1. **Orphan month `2026-11` is missing from both history and the ledger:** EOM-1's holdout ends **`2026-10-31`** (`holdout_eom1_months_ZN.csv:53` ends at `2026-10`; 46 months in `2023-01..2026-10`, sum `+217.44 pbps`, mean `+4.73 pbps`). BOOK-1 starts at **`2026-12`**. Month **`2026-11`** (`2026-11-24 -> 2026-11-30`) falls in the gap after the current extract (`2026-11-20`) and before BOOK-1 (`2026-12-28`). Every December retirement review from **2027 through 2031** spans `2026-11` and has only **59 months** unless `2026-11` is explicitly filled or skipped (changing the 60-month mean by `±1–2 pbps` right near the zero threshold if 2027 loses ~`-15.5 pbps/month`). Also unclear whether `2026-12-31` (after 1 forward trade!) counts as the first `"December review"`.
  2. **Mis-dated `2025-11` holdout row:** `holdout_eom1_months_ZN.csv:42` contains the CME-outage mis-dated month `2025-11` (`2025-11-21 -> 2025-11-26`, **`+31.53 pbps`**) instead of true `2025-11-24 -> 2025-11-28` (`EOM-1/FINAL.md:112–116`). Two coders disagree on whether the retirement calculation freezes the published `+31.53 pbps` row or re-computes `2025-11` on the true calendar — a `~0.8–1.0 pbps` swing on the 60-month mean through December 2030.
  3. **Calendar-month window vs trade count & Book-Stop units:** If a future month is skipped by an operational stop (Section 4), does `"trailing 60-month"` average the trades inside the last **60 calendar months** (e.g., 58 or 59 trades) or look back further to **60 completed trades**? And if Book A was halved by the Book Stop, does retirement average unscaled 1-unit `tick-v1` monthly net (`EOM-1/FINAL.md:102–103`) or halted Book A returns?
  4. **Split cost basis (`desk-v1` vs `tick-v1`) conflicts with EOM-1's frozen cost:** Per `EOM-1/desk_view_eom1.json` (public), `desk-v1` at `3k` is **`1.05–1.29 pbps` (`0.166–0.204 bp`) cheaper per month** than `tick-v1` (holdout: `+1.147 bp` vs `+0.943 bp`, pushing holdout `t` from `0.88` to `1.07`). Using `desk-v1` for the BOOK-1 gate (`line 31`) while using `tick-v1` for EOM-1's retirement (`line 35`) allows a contradictory state on `2027-12-31` where BOOK-1 stays `forward watch` on `desk-v1` even though EOM-1's `tick-v1` net is negative (and potentially retired!).
  5. **Empty-book fate undefined:** If EOM-1 retires while BOOK-1 still holds only EOM-1, does BOOK-1 close as `retired`, sit flat waiting for a section-5 sleeve, or terminate?
- **Replacement sentence (for line 35):**
  > `EOM-1's own rule (first evaluated on 2027-12-31, then every 31 December thereafter): retire EOM-1 if the unweighted mean of unscaled 1-unit monthly tick-v1 net (in price bps) over all completed EOM-1 trades in the trailing 60 calendar months ending that December is <= 0. Pre-ledger history uses the frozen committed series (events_zn.csv + holdout_eom1_months_ZN.csv, keeping 2025-11 as recorded; 2026-11 is backfilled once from the canonical 2026-11 Databento feed under the frozen EOM-1 calendar rule and logged as a pre-ledger bridge row, never counted in BOOK-1 forward P&L). If retirement leaves BOOK-1 with zero active sleeves, BOOK-1 is marked closed_retired and cannot reopen without a new book ID.`

---

### F12 — Unspecified post-2027 decision reads, per-trade vs per-session summary ambiguity, and Q4 2026 privacy leak

- **Severity:** `medium`
- **Exact sentences (`FORWARD_BOOK-1.md:45–54`):**
  - Line 45: `No end date.`
  - Lines 46–50: `committed: a quarterly summary only (trades, mean net bp, sd, NW t, hit rate, worst trade, per book), as research/book/forward_summary.md. No daily or per-trade P&L series and no price level is committed or published.`
  - Line 51: `a summary after each quarter; the first decision read on 2027-12-31 (13 trades).`
  - Lines 52–54: `Book A mean net > 0 at the decision read → the book stays forward watch; ≤ 0 → it stays in the ledger but is marked forward fail, and the owner is told before any size is discussed.`
- **Failure case:**
  1. **Open-ended optional stopping:** Calling `2027-12-31` `"the first decision read"` with `"No end date"` leaves all later decision dates, any re-promotion rule out of `forward fail`, and any graduation rule from `forward watch` to `validated` completely unspecified. If Book A hits `forward fail` on `2027-12-31`, nothing stops re-reading on `2028-03-31` after one good quarter and restoring `forward watch`.
  2. **Per-trade vs per-session scale ambiguity (`21×` difference + different `NW t`):** Section 1 (line 13–14) quotes EOM-1's *per-session* mean (`+0.12–0.14 bp/session`) and *daily* `NW t` (`3.79 / 1.90`), while Section 3 (line 48) lists `(trades, mean net bp, sd, NW t, hit rate, worst trade)` without stating whether `mean net bp`, `sd`, and `NW t` are computed **per trade** (`~2.5 bp/trade`, `n = 13`, NW lag `2`) or **per CME session** (`~0.12 bp/session`, `n ≈ 260`, NW lag `4`, with ~247 flat zeros). On EOM-1 development data, per-trade `NW t` (`4.43` at `desk-v1` 3k) and daily-session `NW t` (`3.79`) differ materially.
  3. **Q4 2026 1-trade privacy violation & `NaN` quarterly `NW t`:** If `"quarterly summary"` reports each quarter separately:
     - **Q4 2026 has exactly 1 trade (`2026-12`)**: committing `trades = 1, mean net bp = X, worst trade = X` **publishes a single per-trade P&L**, directly violating line 49 (`"No daily or per-trade P&L series ... is committed or published"`)!
     - **Every 2027 quarter has 3 trades**: `ustalpha.book.ledger.nw_t` (`ledger.py:296`) returns `NaN` whenever `n < 10`, so single-quarter `NW t` is `NaN` forever (and cumulative-to-date `NW t` is `NaN` through Q2 2027!).
- **Replacement sentence (for lines 46–54):**
  > `- **Records:** local per-trade and daily-session rows in $USTALPHA_DATA_DIR/book/forward/; committed: a cumulative-to-date summary updated at each quarter-end starting 2027-03-31 (Q4 2026's single trade is never committed alone, so no single-trade P&L is ever published), reporting both per-session (all eligible CME sessions since 2026-12-28, flat days = 0: sessions, mean net bp/session, daily sd, annualised sqrt(252) Sharpe, daily NW t) and per-trade (trades, mean net bp/trade, per-trade sd, per-trade NW t when trades >= 10 else "n<10", hit rate, worst trade) per book in research/book/forward_summary.md. No daily or per-trade P&L series and no price level is committed or published.`
  > `- **Reads and Gate (frozen):** Annual decision reads only, on 31 December of each year starting 2027-12-31 (cumulative Book A mean daily session net bp > 0 → forward watch; <= 0 → forward fail, and the owner is told before any size is discussed; a forward fail book may return to forward watch only at a subsequent 31 December read with cumulative mean > 0). Promotion from forward watch to forward validated requires cumulative Book A daily NW t >= 2.0 over at least 36 forward months (per PROCESS.md section 4's t >= 2.0 bar).`

---

### F13 — Contract-selection rule is ambiguous across volume sources, roll-week ties, and FND calendar definitions

- **Severity:** `medium`
- **Exact sentence (`FORWARD_BOOK-1.md:27`):**
  > `EOM-1 H1 exactly as research/signals/EOM-1/README.md section 1 (ZN; entry clock on E−3, exit clock on E; front contract of the entry session by the previous session's volume leader, switched to the second contract when its first notice day is on or before the exit; never switched inside a hold)`
- **Failure case:**
  1. **Roll-week volume-source ambiguity:** In February, May, August, and November, ZN volume crosses from the expiring quarterly to the next quarterly right around `E−5` to `E−3`. Two coders computing `"previous session's volume leader"` from (a) Databento `ohlcv-1m` sum over full Globex hours (`18:00–17:00 ET`), (b) RTH hours only (`08:20–15:00 ET`), or (c) CME published daily settlement volume can disagree on `front` vs `second` on `E−4`. Worse, `"second contract"` by volume is not guaranteed to be the next quarterly delivery month if a volume anomaly occurs or if only one contract was downloaded (see F10).
  2. **FND definition mismatch:** `EOM-1/claude/study.py:173` and `holdout_eom1.py:127` do NOT check CME's actual First Notice Day date — they use the shortcut `d_out.month == code - 1`. Meanwhile, CME Treasury futures FND is the last *business* day of the month preceding delivery, which can differ from the last CME session when a bank/bond holiday occurs. Note that across all **196 historical EOM-1 months** (`events_zn.csv` + `holdout_eom1_months_ZN.csv`), the chosen contract had **0/196 mismatches** with the purely deterministic rule: *"nearest quarterly ZN contract (`H/M/U/Z`) whose CME First Notice Day is strictly after `E`"* (`Jan→H, Feb–Apr→M, May–Jul→U, Aug–Oct→Z, Nov–Dec→H`)!
- **Replacement sentence:**
  > `EOM-1 H1 (ZN; long from the 15:00 mark on E−3 to the 15:00 mark on E; contract = the nearest quarterly ZN delivery month (H/M/U/Z) whose official CME First Notice Day is strictly after E — equivalently, the previous full-Globex-session (18:00–17:00 ET on E−4) volume leader among ZN outrights switched to the next quarterly delivery month when the leader's CME First Notice Day is on or before E, which matches 196/196 historical EOM-1 trades identically; never switched inside a hold).`

---

### F14 — Book B governance leak and overstated DR#33 evidence

- **Severity:** `medium`
- **Exact sentences (`FORWARD_BOOK-1.md:33, 54–55`):**
  - Line 33: `Volatility-scaled size, per the DR#33 evidence (research/lit/gemini_app/book_construction_2026-12-07.md)`
  - Lines 54–55: `Book B and Book C are reported beside Book A for the owner's sizing decision; they never pass or fail anything.`
- **Failure case:**
  1. **Governance leak into decisions:** Suppose on `2027-12-31` Book A is `-0.5 bp` (`forward fail`), while Book B happens to be `+2.0 bp` (because low-vol months happened to win at `2.0×` while high-vol months lost at `0.5×`). Line 54–55 explicitly delivers Book B `"for the owner's sizing decision"` alongside Book A without a binding rule barring the desk from adopting Book B's positive forward record as justification to trade, or from switching Book B into the deciding role in segment 2 after observing Book B beat Book A.
  2. **Overstated evidence (`per the DR#33 evidence`):** Reading `research/lit/gemini_app/book_construction_2026-12-07.md` directly shows:
     - DR#33 itself states (line 41): *"Volatility targeting does not raise Sharpe in bonds or rate futures (Harvey et al. 2018)"*;
     - Grok's audit of DR#33 (lines 73–76) explicitly rejected DR#33's `"halves vol-of-vol"` claim (*"Do not survive: ... the 'halves vol-of-vol' factor"*);
     - EOM-1's own pre-registered volatility conditioner `H-E3` (`EOM-1/FINAL.md:49–50`) found volatility adds nothing on EOM-1; and Book B's exact `clip(s*/ŝ, 0.5, 2.0)` rule has **never been backtested on EOM-1 development or validation** (and `book_construction_2026-12-07.md:65` notes `"Nothing is pre-registered from this report"`).
- **Replacement sentence (for lines 54–55):**
  > `Book B and Book C are diagnostic sizing views reported beside Book A only while Book A is not forward fail; they never pass, fail, rescue, or substitute for Book A. Book B is an untested risk-control overlay (DR#33 notes vol targeting does not raise bond Sharpe, Grok's audit did not confirm its vol-of-vol factor, and EOM-1 H-E3 was null); adopting Book B as the deciding rule requires a new pre-registration and a fresh forward window.`

---

### F15 — Book C (`13 units = USD 39k DV01`) costing raises `ValueError` in `desk_cost.py`, has ambiguous stop interaction, and hides holdout size requirements

- **Severity:** `medium`
- **Exact sentence (`FORWARD_BOOK-1.md:34`):**
  > `Book A at 13 units (USD 39k DV01 per order, the USD 5k-a-day size of the ledger), costed with desk-v1 and flagged outside the fitted size range`
- **Failure case:**
  1. **Direct coding divergence (`extrapolate=True` vs flat `3k` rate):** `EOM-1/FINAL.md:85` records that ZN's `desk-v1` table is fitted only up to **`20.5k DV01`**. In `src/ustalpha/eval/desk_cost.py:49–51`, calling `order_cost_bp(39.0)` raises **`ValueError: 39.0k DV01 is above the fitted range (20.5k)`** unless `extrapolate=True` is explicitly passed! Meanwhile, `ledger.md:42` costed its USD 5k-a-day arithmetic at the **flat `3k` rate** (`13 × cost(3k)`). *Coder A* passes `extrapolate=True` (linearly extrapolating `c1 + c2 * 39.0` nearly `2×` past the fitted domain — where `desk_cost.py:39` notes `c2` may even be negative!). *Coder B* applies `ledger.md`'s flat `3k` per-unit cost × 13. They book different Book C net P&L on every trade.
  2. **Book Stop ambiguity:** Line 34 defines Book C as `"Book A at 13 units"`, while line 36 says the Book Stop `"halves Book A and B size"` (omitting Book C). If Book A halves to `0.5` units, Coder A sets Book C to `6.5` units while Coder B keeps Book C at `13` units.
  3. **Misleading `USD 5k-a-day` label:** `13 units` comes from EOM-1's selection-optimistic dev/val mean (`12.2 / 13.6` units in `ledger.md:46–47`). At EOM-1's spent-holdout mean (`+0.0532 bp/session`), USD 5k/day requires **`31.3 units` (`USD 94k DV01`)**, as acknowledged in `research/book/review_agy/RESPONSE.md:155`.
- **Replacement sentence:**
  > `Book A at 13 units (USD 39k DV01 per order, arithmetic size for USD 5k/day at the selection-optimistic validation mean; 31 units / USD 94k DV01 at the spent-holdout mean), costed with desk-v1 using linear extrapolation (order_cost_bp(39.0, extrapolate=True)) and flagged OUTSIDE_FITTED_RANGE (> 20.5k ZN max; flat 3k-rate scaled net reported beside it, never extrapolated as a capacity claim); never halved by any drawdown stop.`

---

### F16 — Preamble conflates CME schedule updates with rule amendments, omits freeze-pinning artifacts, and mixes `desk-v1` / `tick-v1` holdout statistics

- **Severity:** `low`
- **Exact sentences (`FORWARD_BOOK-1.md:5–6, 14–16, 83–84`):**
  - Lines 5–6: `A change to a rule, size, cost, mark or calendar after today is an amendment with a date and a reason, and starts a new segment (section 5).`
  - Lines 14–16: `Its historical holdout is already spent (2022-07..2026-10: +0.053 bp a session, t 1.03, negative without its five best months, 53% of net in 2025)`
  - Lines 83–84: `Until approved, the ledger records the entries as pending data and fills them when the data arrive; the rule does not change.`
- **Failure case:**
  1. **External calendar notice vs rule amendment:** If CME announces an unexpected National Day of Mourning closure (like `2018-12-05`, `panel.py:50`) or updates 2028 holiday hours, line 5–6 literally forces opening a new segment `k+1`, contradicting line 28 (`"CME holiday and early-close calendar in force at each decision"`). Conversely, a genuine *rule/mark/cost* change after seeing forward data should **restart the evaluation window** (as `COMBO-1/FORWARD.md:7` requires), not quietly pool into the same segment stream.
  2. **Unpinned freeze state & `pending data` audit gap:** Unlike `COMBO-1/FORWARD.md:13–14` (which pins exact commit hashes `e8c8517`, `59f1f29`, `08d35c6`, `ba5c1dd`), `FORWARD_BOOK-1.md` pins no code commit, no calendar file, and no numeric `s*` value. If data approval is delayed past `2026-12-28`, `pending data` entries have no committed pre-entry lock proving the decision preceded market moves, and no deadline before which `pending data` becomes a skipped/failed entry.
  3. **Unlabelled cost basis on spent holdout:** Line 15 quotes `t 1.03` (the `desk-v1` daily NW t from `ledger.json:137`) without labelling it as `desk-v1`, whereas EOM-1's published holdout result of record is `t 0.88` (`tick-v1`, monthly, `EOM-1/FINAL.md:32`).
- **Replacement sentences:**
  - Lines 5–6: `A change to a rule, size, cost, mark or calendar-eligibility rule after 2026-12-28 requires a dated amendment; sleeve additions under section 5 open segment k+1, while any change to an existing sleeve's rule, mark or cost restarts the forward evaluation window (routine CME exchange holiday/closure notices applied causally before entry are logged in configs/calendars/cme_rates_sessions.csv without opening a segment).`
  - Lines 14–15: `Its historical holdout is already spent (2022-07..2026-10: +0.053 bp a session, desk-v1 daily NW t 1.03; published tick-v1 monthly NW t 0.88, verdict watch; negative without its five best months, 53% of net in 2025)`

---

## Appendix: Verified Quantitative Checks

All numbers below were computed directly via `uv run --locked python` from committed repository files (`research/book/ledger.json`, `research/signals/EOM-1/{claude/events_zn.csv,holdout_eom1_months_ZN.csv,desk_view_eom1.json}`, `research/signals/COMBO-1/FORWARD.md`).

### A. Power Arithmetic for 1-Sleeve EOM-1 Forward Ledger (Exact Non-Central `t`)

| True Annual Sharpe | Trades `n` (Years) | Approx. `E[t]` | `P(mean > 0)` (Gate Pass) | `P(t >= 1.0)` | `P(p < 0.05, 1-sided)` | `P(t >= 2.0)` |
|---|---:|---:|---:|---:|---:|---:|
| Validation daily `0.995` | 12 (1.00y) | 0.99 | 84.0% | 50.7% | 23.9% | 18.8% |
| Validation daily `0.995` | **13 (1.08y)** | **1.04** | **85.0%** | **52.2%** | **25.2%** | **19.6%** |
| Validation daily `0.995` | 24 (2.00y) | 1.41 | 92.0% | 66.0% | 39.0% | 29.2% |
| Validation daily `0.995` | 60 (5.00y) | 2.22 | 98.7% | 88.9% | 71.0% | 59.1% |
| Holdout `desk-v1` `0.488` | **13 (1.08y)** | **0.51** | **69.4%** | **32.2%** | **12.2%** | **8.9%** |
| Holdout `desk-v1` `0.488` | 24 (2.00y) | 0.69 | 75.5% | 38.3% | 16.5% | 10.8% |
| Holdout `desk-v1` `0.488` | 60 (5.00y) | 1.09 | 86.2% | 53.8% | 28.5% | 18.8% |
| Holdout `tick-v1` `0.406` | **13 (1.08y)** | **0.42** | **66.4%** | **29.3%** | **10.7%** | **7.7%** |
| Holdout `tick-v1` `0.406` | 60 (5.00y) | 0.91 | 81.8% | 46.5% | 22.8% | 14.3% |
| Pure noise `0.000` | **13 (1.08y)** | **0.00** | **50.0%** | **16.9%** | **5.0%** | **3.4%** |

**Sample size required for 80% power (one-sided `α = 0.05` `t`-test):**
- At validation `SR = 0.995`: **`77` months (`6.42` years)**
- At 196-month pooled `SR = 0.970`: **`81` months (`6.75` years)**
- At holdout `desk-v1` `SR = 0.488`: **`314` months (`26.17` years)**
- At holdout `tick-v1` `SR = 0.406`: **`451` months (`37.58` years)**

### B. Historical Replay of the `3 × Validation Daily SD` Book Stop (`5.850 bp`) on EOM-1 (`tick-v1`)

| Window | Trades | Per-trade SD (bp) | Single trades `< −5.85 bp` | Trades with unhalved DD `>= 5.85 bp` | Trades stuck at `0.5×` (realized equity) | Unhalved cum. bp | Halved cum. bp |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development (`2010-06..2018-12`) | 103 | 7.510 | 12 (11.7%) | 34 (33.0%) | **62 (60.2%)** | +283.70 | +188.53 |
| Validation (`2019-01..2022-06`) | 41 | 8.853 | 5 (12.2%) | 17 (41.5%) | **20 (48.8%)** | +103.17 | +79.70 |
| Holdout (`2022-07..2026-10`) | 52 | 8.041 | 12 (23.1%) | 32 (61.5%) | **39 (75.0%)** | +49.04 | +31.33 |

### C. 2027 Overlap Between `BOOK-1` and `COMBO-1/FORWARD.md`

- Shared EOM-1 trades in 2027: **12 / 12** (`2027-01` through `2027-12`; BOOK-1 adds `2026-12` for 13 trades).
- FOMC-1 H1 overlaps in 2027 (where `COMBO-1` cuts EOM-1 to `0.5×` = `USD 1,500`, while `BOOK-1` holds `1.0×` = `USD 3,000`):
  - **`2027-01`**: FOMC `2027-01-25..2027-01-28` vs EOM `2027-01-26..2027-01-29`
  - **`2027-04`**: FOMC `2027-04-26..2027-04-29` vs EOM `2027-04-27..2027-04-30`
  - **`2027-07`**: FOMC `2027-07-26..2027-07-29` vs EOM `2027-07-27..2027-07-30`

### D. Public `desk-v1` (3k) vs `tick-v1` Cost Gap on EOM-1 (`desk_view_eom1.json`)

| Window | `desk-v1` @ 3k (pbps / bp) | `tick-v1` (pbps / bp) | Gap (`desk − tick`) |
|---|---:|---:|---:|
| Development | +18.446 / +2.928 | +17.352 / +2.754 | +1.094 pbps (+0.174 bp) |
| Validation | +16.900 / +2.683 | +15.853 / +2.516 | +1.047 pbps (+0.166 bp) |
| Holdout | +7.229 / +1.147 | +5.942 / +0.943 | +1.287 pbps (+0.204 bp) |
