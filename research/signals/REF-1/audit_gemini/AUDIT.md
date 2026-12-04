# REF-1 Round-1 Audit (Gemini)

All desk-cost figures are at USD 3k DV01 per order (split equally across basket legs); REF-1 is a quarterly event study (plain `t` per event, `README.md:53`, not daily NW `t`).

## Findings

1. **Re-run of Grok's `study.py` unchanged**: reproduces `grok/REPORT.md` byte-for-byte and every headline figure in `grok/results.json` to `1e-12`: H1 development `n=34`, mean net `+2.181 bp` (gross `+2.210`, stress `+2.036`), `t=2.65`, hit `79.4%`; validation `n=16`, mean net `-0.418 bp` (gross `-0.388`, stress `-0.549`), `t=-0.58`, hit `56.3%`.
   - **Artifact mismatch**: committed `grok/results.json:3528,4109-4110` has empty lists for `family` (30→0), `top_by_development_t` (12→0), and `variants` (204→0), contradicting `grok/REPORT.md:146` ("Each cell's Holm p-value is in `results.json`").
   - **Policy violation in `study.py`**: `grok/study.py:651-652,1123-1125` computes and writes desk-cost results for 3 non-3k order sizes (`k=1, 1.5, 6`) into `variants` (and counts them in DSR `N=204`, `grok/study.py:1073`), likely why `variants` was stripped prior to commit.

2. **Lookahead audit of Grok's code**:
   - **Realized month-end lookahead** (`grok/study.py:206-214,429`): `month_ends(days, 3)` uses realized sessions rather than the scheduled calendar. Hurricane Sandy's unscheduled closure of Mon `2012-10-29` retroactively tags Fri `2012-10-26` (`+6.44 bp`, 4th-to-last scheduled weekday) as `month_end=True`. Using scheduled month-end moves dev `only_me` from `n=26, +3.157 bp (t=3.68)` to `n=25, +3.026 bp (t=3.43)` and dev `ex_me` from `n=8, -0.993 bp` to `n=9, -0.167 bp` (still negative; EOM-1 absorption holds).
   - **Contract selection on `exit_`** (`grok/study.py:397`): `pick_contract(root, exit_, rolls)` reads future `exit_` rolls at entry. Impact: `0/50` REF-1 events roll across entry→exit (0 bp impact on H1/family), but `97` placebo pairs change contract across entry→exit, including 1 `ZB|settle` validation placebo (`2021-05-27→28`: causal `ZBM1` has no 14:59 exit bar vs lookahead `ZBU1` `+1.304 bp`).
   - **No other lookahead found**: `_coupon_sign` (`grok/study.py:251-252`: 43 auctions on `entry_settle` close at 13:00 ET < 15:00 entry, 0 on `d_date`), `DEBT` (`grok/study.py:66-73,458`: 0 entry-vs-D diffs), `fomc_prior5` (`grok/study.py:444-445,459`: 0 statements on entry or D), `c1500` vs `o1500` (`grok/study.py:56-63,79-86`: calendar-only trigger; executable 15:00 open sensitivity reported).

3. **Convention audit vs pre-registration (`README.md`, `configs/holdouts.toml`)**:
   - Holdout physically absent from SEAS-2 extract (`max session_date = 2022-12-30`). Windows, ZB duration (`13.5`), 3k desk cost (0.75k/leg basket inside fitted range), stress (`1 tick + $2.50`), plain `t`, and 30-cell Holm match `README.md:27-63`.
   - **Strict-minute mark bug** (`grok/study.py:307-337`): `load_marks` requires a print in exact minute `07:29` with no forward-fill, dropping events in `ny`/`morning` (`TN|ny`: 2/12 dev, 3/16 val; `ZB|ny`: 2/34 dev; `UB|ny`: 6/34 dev; `ZN|ny`: 1/16 val). With strict all-leg `mean` (`grok/study.py:511-513`), `BASKET|ny` shrinks to `n=9` dev / `12` val (whereas `claude/study.py:166` uses `nanmean` over 3 legs pre-2016 while subtracting 4-leg cost).
   - **Minor divergences**: placebo includes US holiday Mondays (`grok/study.py:743-768`, `128/59` vs Claude `97/52`); `largest_bp` drops max positive (`grok/study.py:538`) vs Claude's max abs (`claude/study.py:88`); REF-1 is not yet logged in `research/trials.csv`.

4. **Grok vs Claude H1 comparison**:
   - **Validation** (`-0.418 bp, t=-0.58, n=16` vs `-0.411 bp, t=-0.56, n=16`; gap `-0.007 bp`, `Δt=-0.015`): 100% explained by clock (`14:59` close per `README.md:31` vs Claude's `15:00` open in `claude/study.py:100-103` → `SEAS-2/claude/study.py:137-142`; Grok's `h1_executable_open` matches Claude identically).
   - **Development** (`+2.181 bp, t=2.65, n=34` vs `+2.268 bp, t=2.49, n=29`; gap `-0.087 bp`, `Δt=+0.16`): exact decomposition:
     1. Clock (`14:59` close → `15:00` open): `-0.033 bp` (`+2.181 → +2.147`).
     2. Claude's `n_bars >= 1200` and `t in days` filter (`claude/study.py:57,66`) drops 5 dev TRAs (`2012-04-30`, `2012-10-29`, `2013-07-29`, `2013-11-04`, `2014-04-28`; 4 are full regular sessions through 16:59 and H1 does not trade on TRA Monday): `+0.073 bp` (`+2.147 → +2.220`).
     3. Same `n_bars >= 1200` filter shifts D on `2011-05-02` (`2011-04-29`, 1082 bars → `2011-04-28`, `+1.677→+4.165`) and D-1 on `2013-04-29` (`2013-04-25`, 1147 bars → `2013-04-24`, `+4.821→+3.720`): `+0.048 bp` (`+2.220 → +2.268`).

5. **Independent causal re-derivation (`audit.py`) of variants positive in both windows**:
   - **None survives.** Fixing Grok's no-ffill `07:29` bug drops its top Holm survivor `TN|ny|all` from dev `n=10, +3.100 bp (t=4.49)` to `n=12, +2.401 bp (t=3.22; next_open +2.425, t=3.30)` — matching Claude's Holm `p=0.088` (fails 5% Holm) — with val `n=16, +0.448 bp (t=0.53)`. The same bug inflated `BASKET|ny|all` (`t=4.00→2.95`, val `+0.317, t=0.41`), `TN|morning|all` (`t=3.79→2.68`, val `+0.522, t=0.65`), and `LONG|ny|debt` (`n=4 t=3.45 → n=7 t=1.48`, val `n=3, +2.458, t=1.20`).
   - Grok's selected `ZB|settle|only_me` (causal scheduled ME): dev `n=25, +3.026 bp (t=3.43)`, val `n=12, +0.046 bp (t=0.05; next_open +0.009; stress -0.086 bp)`, DSR `0.057`. `ZN|ny|all`: val `n=16, +0.180 bp (t=0.24; next_open +0.112, stress -0.058)`. `ZB|ny|only_me`: val `n=12, +1.040 bp (t=1.19)`.
   - Excluding scheduled month-end (`ex_me`), every `ny` cell fails in dev (`ZN +0.32 t=0.24`, `ZB -0.51 t=-0.51`, `TN -0.45 t=-0.31`) and loses sharply in val (`ZN -2.68 t=-4.89`, `ZB -2.05 t=-4.41`, `TN -2.70 t=-4.76`): all positive cells are EOM-1 overlap plus noise.

## Verdict

**Verdict stands (`reject`, reported as EOM-1)**: both studies' H1 validation means are negative (`-0.42` / `-0.41 bp`, kill criterion 2 fires), development gains sit entirely in month-end days even after fixing the `2012-10-26` Sandy lookahead, and no family or exploratory variant survives independent causal re-derivation.
