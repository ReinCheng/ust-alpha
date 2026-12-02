# SEAS-2 Round-1 Audit (Gemini, Verifier)

All desk-cost figures below are at USD 3k DV01 per order (`audit.py` reproduces every number).

## Findings

1. **Re-run of Grok's `study.py` unchanged vs `results.json` — 1 structural mismatch, 0 numeric diffs.**
   Re-running `research/signals/SEAS-2/grok/study.py` unchanged matches every headline number in `grok/results.json` to `1e-12`:
   - H1 dev: `-0.01138 bp/day`, NW t `-0.235`, `4.792` trades/session (`9,229` trades / `1,926` days).
   - H1 val: `-0.22755 bp/day`, NW t `-3.306`, `4.990` trades/session (`4,945` trades / `991` days).
   - **Mismatch**: `grok/study.py:1999` writes `"desk_view_positive_validation"` (`11` rows, `+6,161` bytes), which is absent from committed `grok/results.json:15977-15978` (only `"n_validation_positive": 11` remains).

2. **Lookahead audit of Grok's code — H1/H2 primary clean; 3 violations in secondary/exploratory paths.**
   - **Full-development medians inside development**: `grok/study.py:2041` (`prev_med`), `grok/study.py:1259` (`med` on `|r_on[dev]|`), and `grok/study.py:2043` (`vol_med`) compute full `2010-2018` medians and apply them to `2010-2018` rows (`apply_prev` lines `1149-1152`, `h2_..._large` line `1260`, `rv_high` conditioner line `2046`). Causal across the dev/val split, non-causal within development.
   - **H2 entry fallback reads `<= 08:19` close**: `grok/study.py:1025, 559-566` calls `price_at(..., 8*60+20)`, falling back to `last_close_before(..., 08:20)` (the signal bar itself, timestamped before the `08:20` decision). Zero hits on `ZN`/`ZF`/`ZB` (H2 primary unaffected), but hits `ZT` (`8` sessions), `TN` (`10`), and `UB` (`2`) in the 42-book family.
   - **Ex-post session calendars**: `month_end3` (`grok/study.py:934-939`, used by `skip_me` line `965` and conditioner line `1718`) picks the last 3 *eligible full sessions* (`n_bars >= 1200`), shifting `56` dates earlier than scheduled business-day month-ends (e.g. `2011-12-19, 20, 22`). `last_business_map` (`grok/study.py:219-234, 896-897`) infers month-ends from observed `rolls.parquet` dates (`0` contract-selection diffs vs `BMonthEnd(0)` across all 6 roots). `fomc_realised` (`grok/study.py:928-930, 1716`) includes unscheduled meetings in the conditioner (labelled honestly; `skip_fomc` line `963` uses `fomc_scheduled`).
   - **H1/H2 primary causality**: H1 signs are fit strictly on `dev` (`grok/study.py:1290-1294`); H2 signal stops at `08:19` close (`grok/study.py:1028`) with `0` missing ZN `08:20` opens.

3. **Convention audit vs `research/signals/SEAS-2/README.md`.**
   - Windows (`2010-06-07..2018-12-31`, `2019-01-01..2022-12-31`; `1,926`/`991` full sessions), contract rolls (`0` diffs vs Claude), desk cost at USD 3k DV01 on H1/H2/family, stress formula (`1 tick + USD 2.50`), and Bartlett NW lags (`floor(4*(T/100)^(2/9))`) all match.
   - **Deviations**: (i) `STALE_MIN = 5` lookback cap (`grok/study.py:36, 530-566`) vs pre-registered unbounded `"last close before it"` (declared in `grok/REPORT.md:18-24`); (ii) `SESSION_CLOSE = 17*60` (`grok/study.py:61, 591`) reads `236` stray ZN `17:00:00` bars inside the `17:00-18:00` halt (`claude/study.py:139` uses `16:59` close); (iii) exploratory `t_clip`/`zclip` (`grok/study.py:684, 1179, 1253`) vary order size and divide USD by `3,000` (`grok/REPORT.md:56-57`); (iv) `tick_on` (`grok/study.py:334-347`) reads `ZT` `1/256` from `instruments.parquet` starting `2018-11-30` (`26` sessions before CME's `2019-01-14` change); (v) trial count is `42` family + `176` exploratory = `218` (`trials.csv` untouched per brief), with `12` duplicate realized-book groups (conservative in DSR).

4. **Grok vs Claude H1 comparison (and H2 note).**
   - H1 desk net & NW t agree within `0.001 bp/day` and `0.01` in t: dev `-0.01179` (`t -0.227`, Claude) vs `-0.01138` (`t -0.235`, Grok); val `-0.22701` (`t -3.300`) vs `-0.22755` (`t -3.306`).
   - H1 dev gross (`-0.01090 bp`: `+0.2599` vs `+0.2490`), stress (`+0.03211 bp`: `-0.8734` vs `-0.8413`), and day/trade counts (`1,606` d × `5.00` vs `1,926` d × `4.79`) decompose cleanly in `audit.py`:
     - `claude/study.py:191` (`ok = np.isfinite(gross).all(axis=1)`) drops all `320` pre-`2011-10-03` dev days missing `18:00`, whereas `grok/study.py:692-714` sums available legs (`-0.0076 bp` gross, `+0.0258 bp` stress).
     - Grok's `5m` stale cap vs Claude's unbounded `ffill` (`claude/study.py:125`) explains the rest (`-0.0033 bp` gross, `+0.0063 bp` stress, `10` fewer val trades).
   - Note on H2 dev gap (`+0.0348 bp`, `t +0.38`): `claude/study.py:205-209` splices `p15[i-1]` across `31` ZN roll days and bridges `2014-10-03`, while `grok/study.py:403-432, 1032-1038` matches same-contract `15:00` and breaks the gap.

5. **Independent re-derivation of every variant positive in both windows — NONE survives.**
   Re-derived from raw `seas2.bars_1m` (`audit.py`) under both pre-registered unbounded `ffill` and Grok's `cap5m` for all `9` distinct dual-positive books in Grok/Claude plus Claude's `ZN 18:00` lead:
   - **All 9 fail the one-tick stress kill criterion in both windows** (`val stress -0.020` to `-0.861 bp/day`) and have weak validation significance (`max val t = +1.16`):
     - `UB 180m |t|>=2,3` (`18:00, 21:00` long): `cap5m` dev `+0.0929 (t +2.59)` / val `+0.0845 (t +1.16, exMax t +0.97, stress -0.020)`; `ffill` val `+0.0713 (t +1.02, stress -0.034)`.
     - `ZB 180m |t|>=3` (`18:00, 21:00` long): `cap5m` val `+0.0685 (t +1.06, stress -0.192)`; `ffill` val `+0.0699 (t +1.09, stress -0.193)`.
     - `UB 120m |t|>=3` & `ZB 120m |t|>=3`: positive in val ONLY under Grok's `cap5m` (`+0.060`/`+0.041`); both **flip negative** under pre-registered `ffill` (`-0.055, t -1.15` and `-0.067, t -1.47`) as `18:00` drops out.
     - Remaining 5 (`TN 120m t2`, `ZF 30m t3`, `ZB 60m merge`, `ZF+ZN+TN 30m t3`, `ZT 180m t2`): `val t <= +0.77`, all `val stress <= -0.148 bp/day`; lone family cell `ZF 30m t3` (`12:30` short) has `val +0.0167 (t +0.68, Holm p 1.0, stress -0.155)`.
   - **Claude's `ZN 18:00-19:00` long lead**: dev gross `+0.0451 (t +2.36)` is **negative at desk cost** (`dev net -0.0092, t -0.48`); val net `+0.0393 (t +1.36, exMax t +1.07)` fails stress (`-0.1306 bp/day`).

## Verdict

**Verdict stands (`reject` H1, `reject` H2, do not spend holdout)** because every pre-registered headline reproduces cleanly, H1/H2 primary code has no cross-window or intraday lookahead, the small lookahead/convention defects affect only secondary/exploratory variants that already fail validation or one-tick stress, and none of the dual-window positive variants survives independent re-derivation under pre-registered rules and stress costs.
