# XA-1 Round-1 Audit (Gemini, verifier)

All desk-cost figures are at USD 3k DV01 per order (`research/signals/XA-1/audit_gemini/audit.py`).

## Findings

1. **Re-run unchanged (`grok/study.py`):** Exact numeric reproduction (`max_abs_diff = 0.0`) across
   H1 and all 920 variants: dev `-0.2380 bp/day`, `NW t -6.43`, `8.02/day` (17,173 trades); val
   `-0.3796 bp/day`, `NW t -5.74`, `8.75/day` (8,758 trades). **Schema/privacy mismatch:**
   `grok/study.py:1014` writes `"desk_view": {}`, absent from committed `grok/results.json`; a fresh
   in-place run fails `scripts/check_desk_privacy.py:43,112`.
2. **1-bar existence lookahead (low severity):** `grok/study.py:84-85` (`pos0 = np.where(np.isfinite(open_) & np.isfinite(desired), desired, 0.0); pos = core.simulate(pos0, h)`) and `grok/study.py:521-523` (`basket_open`) inspect bar `k`'s trade existence (`open[k]`, known at `k+1`) before `simulate()` blocks `k+1..k+h-1`. Impact on H1: 1 dev trade (`-0.238023` vs causal `-0.237998 bp/day`, `t -6.427` vs `-6.427`), 0 val trades; on sparser `ZT` (`ES -> ZT, L5, h15, |z| >= 2`), 600 differing trades (dev `+0.0529` vs causal `+0.0536`, val `-0.0970` vs `-0.0981`).
3. **Core signal causality passes:** `grok/core.py:60-144` (returns, `rolling_beta`, `rolling_sd`,
   `gap_z`), entries/exits (`grok/core.py:147-160`), `leader_vol` (`grok/study.py:654-662`),
   calendars (`grok/core.py:399-406`, scheduled FOMC `scheduled == 1`, BLS 08:30), and rolls
   (`grok/core.py:234-261`; `rolls.parquet` from prior-session volume; `xbars_1m` day 1 `2010-06-07`
   precedes `days[0] = 2010-06-08`) pass multi-point perturbation checks. `grok/core.py:229-230`
   (`last_hm_own_date >= "14:59"`, shared with `README.md` and Claude) drops 1 unscheduled truncated
   session (`2020-06-30`, last bar `10:10`) alongside scheduled holiday early closes and `2018-08-05`.
4. **Conventions vs `README.md`:** Windows (`grok/study.py:36-37`, dev 2,142 / val 1,001, holdout
   absent), rolls/TN 2016-01-12 (`grok/core.py:22,234-261`), durations (`grok/core.py:31`), desk cost
   at USD 3k DV01 (`grok/study.py:141-146`), 1-tick + USD 2.50 stress (`grok/core.py:163-168,287-317`),
   NW lag (`grok/stats.py:11,32`, lag 7 dev / 6 val), and daily sum (`grok/core.py:196`) match.
   (Claude omits stress cost and excludes conditioners from Holm at `claude/study.py:330`.) Minor issues:
   - Trial counts: Holm runs 331 tests (`324 + 7`, `grok/study.py:805-815`) vs `README.md:80` "330
     tests" (disclosed); `n_variants_evaluated = 920` (`grok/study.py:874,1019`) omits H1, `beta0`,
     `placebo`, and the 7 conditioners.
   - Exploratory sizing: `basket` (`grok/study.py:145`) splits USD 3k risk equally across 4 legs
     (within fitted range); `sized` (`grok/study.py:637-650`) scales up to 2x at flat unit cost
     (disclosed, `grok/REPORT.md:48-49`).
   - Diagnostics: `grok/study.py:182-193` divides `fade_share_of_fires` by all fires (`0.9874`), not
     non-zero `y` fires (`0.9953`, 434 zero-`y` fires) as stated in `grok/REPORT.md:98`;
     `grok/study.py:226` lumps 434 `~known` warm-up trades into low-vol (`~vol`), unlike `study.py:613-614`.
5. **Grok vs Claude H1 gap (`0.00e+00` residual):** Validation gap (`-0.0067 bp/day`, `dt -0.11`) is
   below thresholds (`0.01 bp/day`, `0.5` in `t`). Development gap (`Grok -0.2380 bp/day, t -6.43, 8.02/day` vs `Claude -0.2176 bp/day, t -5.87, 7.59/day`; **`-0.02041 bp/day`, `dt -0.553`, `+921` trades**) decomposes sequentially from Claude to Grok:
   - Exclude FOMC `13:59-14:30` from trailing 20-day `sd` (`grok/core.py:131,140-141` vs
     `claude/study.py:160,220,224`): **`-0.01892 bp/day`, `dt -0.374`, `+1,026` trades** (dominant;
     Grok follows Def 4-5 literally, whereas FOMC spikes inflate Claude's 20-day `sd`).
   - Exclude FOMC `13:59-14:30` from `beta` (`grok/core.py:389-393` vs `claude/study.py:147-155`):
     **`+0.00315 bp/day`, `dt +0.011`, `-11` trades** (Grok follows Def 3 literally).
   - Inclusive `14:30` FOMC skip (`grok/core.py:27,131` `419..450` vs `claude/study.py:293` `419:450`):
     **`-0.00487 bp/day`, `dt -0.167`, `-4` trades**.
   - `open_` pre-filter (`grok/study.py:84-85` vs `claude/study.py:225-227`): `-0.00003 bp/day`, `dt -0.0005`, `+1` trade.
   - `sd` warm-up (`grok/core.py:115` `>=10` days vs `claude/study.py:165` `>50` obs): `-0.00071 bp/day`, `dt -0.030`, `-88` trades.
   - `sd` `ddof=1` vs `0` (`grok/core.py:116` vs `claude/study.py:166`): `+0.00097 bp/day`, `dt +0.008`, `-3` trades.
6. **Variants positive in both windows:** **Zero** (`0/324` Grok family, `0/596` Grok exploratory,
   `0/324` Claude family). Independent causal-sim re-derivation confirms `0/324` family cells positive
   in both windows and confirms both top dev candidates fail validation: best family `6J -> ZF (L15, h15, |z| >= 2.5)` dev `+0.0350 bp/day` (`t +1.15`) / val `-0.0781` (`t -1.39`); top exploratory
   `ES -> ZT (L5, h15, |z| >= 2)` dev `+0.0536 bp/day` (`t +2.11`) / val `-0.0981` (`t -1.40`).

## Verdict

**Verdict stands (`reject`).** Kill rules 1 and 2 fire under Grok's code, Claude's code, and strictly
causal execution (`-0.22` to `-0.24 bp/day`, `t <= -5.87` in dev; `-0.37` to `-0.38 bp/day`, `t <= -5.63`
in val at USD 3k DV01); zero family or exploratory variants are positive in both windows, and neither
the minor 1-bar `open_` pre-filter lookahead nor the schema/diagnostic defects alter the rejection.
Holdout remains unspent.
