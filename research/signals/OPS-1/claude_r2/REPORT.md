# OPS-1 round 2 (Claude): eight declared variants R1-R8

Run `claude-r2-20261206`, code `round2.py` (sha256 `8863fd7aae7b5200b9fd7cd5c4037b80e7d6459c4ddd9698a1a2a2d1a92a9f4d`), frozen extract `data/studies/ops1`. Definitions: README Amendment 4 and `review_l2.md` ("Round 2 under Amendment 3"). Development 2010-08-01..2018-12-31 chooses; validation 2019-01-01..2022-12-31 can only veto (desk net per pair <= 0). Holdout not read. Reproduce from the worktree root:

```
USTALPHA_DATA_DIR=<extract> uv run --locked python research/signals/OPS-1/claude_r2/round2.py
uv run --locked pytest research/signals/OPS-1/claude_r2/test_round2.py   # 14 tests
```

Units: yield bp per unit (USD 3k DV01 per leg). `desk-v1` = four orders a pair (eight with a reversal). `tick-v1` = one tick + USD 2.50 per contract per round trip, both legs. The t is the Newey-West t of the daily desk net on every eligible operation day, flat days zero (Amendment 2: 764 development days, 405 validation days, lag 6 and 5).

## Result

**Chosen variant: R1, the long end (H1 restricted to days when UB is the purchased future; the hedge is ZB on 272 of 278 development pairs).** It has the highest development t (6.39) of the variants whose development `tick-v1` net is above zero, and validation does not veto it (+0.271 bp a pair, t 2.96). It only just clears the tick stress: +0.030 bp a pair in development (daily t 0.77).

| variant | dev pairs | dev gross | dev net (desk) | dev t | dev net (tick) | val pairs | val net (desk) | val t | val net (tick) | outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 (reconciliation) | 532 | 0.268 | 0.185 | 3.65 | -0.104 | 452 | 0.115 | 1.67 | -0.150 | registered rule, unchanged |
| R1 long end | 278 | 0.332 | 0.254 | **6.39** | +0.030 | 129 | 0.271 | 2.96 | +0.107 | **chosen** |
| R2 long end, par durations | 278 | 0.341 | 0.264 | 6.03 | +0.009 | 129 | 0.215 | 3.02 | +0.059 | eligible, second |
| R3 long end + give-back | 278 | 0.479 | 0.324 | 5.53 | -0.124 | 129 | 0.338 | 2.47 | +0.010 | fails dev tick |
| R4 risk-weighted H1 | 532 | 0.367 | 0.253 | 4.86 | -0.114 | 452 | 0.079 | 1.47 | -0.144 | fails dev tick |
| R5 risk-weighted + give-back | 532 | 0.545 | 0.319 | 4.50 | -0.416 | 452 | -0.001 | -0.02 | -0.448 | vetoed (val net <= 0) |
| R6 no ZT leg | 505 | 0.282 | 0.198 | 3.99 | -0.077 | 379 | 0.113 | 1.47 | -0.133 | fails dev tick |
| R7 entry conventions repaired | 521 | 0.249 | 0.166 | 3.25 | -0.123 | 438 | 0.133 | 2.01 | -0.132 | fails dev tick |
| R8 clean hedge | 532 | 0.389 | 0.299 | 4.81 | +0.006 | 452 | 0.233 | 3.26 | -0.012 | eligible, third |

R4 and R5 numbers are per weighted pair (mean size 1.38 units). Operation days with a pair, mean size, USD per day, Sharpe and hit rates are in `results.json`.

## Diagnostics (Amendment 4; development; not gates)

| variant | t without 5 best days | LOYO t min (year dropped) | max (year) | overnight gross | intraday gross | intraday net, full cost (t) |
|---|---|---|---|---|---|---|
| H1 | 2.72 | 3.07 (2010) | 3.66 (2016) | 0.141 | 0.128 | +0.044 (1.55) |
| **R1** | **5.86** | **4.88 (2012)** | **6.45 (2010)** | 0.226 | 0.106 | +0.029 (1.14) |
| R2 | 5.48 | 4.64 (2013) | 6.08 (2010) | 0.234 | 0.107 | +0.029 (1.05) |
| R3 | 4.92 | 4.09 (2012) | 5.66 (2010) | 0.226 | 0.253 | +0.098 (2.30) |
| R4 | 4.25 | 4.00 (2013) | 4.87 (2016) | 0.222 | 0.145 | +0.032 (1.04) |
| R5 | 3.96 | 3.39 (2012) | 4.54 (2016) | 0.222 | 0.323 | +0.097 (1.83) |
| R6 | 3.44 | 3.44 (2011) | 4.00 (2016) | 0.160 | 0.122 | +0.038 (1.40) |
| R7 | 2.37 | 2.77 (2011) | 3.26 (2016) | 0.129 | 0.121 | +0.037 (1.29) |
| R8 | 4.06 | 4.13 (2013) | 4.80 (2016) | 0.256 | 0.133 | +0.043 (1.29) |

Overnight = entry (15:00 the session before) to the 08:59 bar close; intraday = 08:59 to the end of the hold (the operation close; 15:00 for R3 and R5). Gross per pair, bp.

**R1 in detail.** Without its five best development days: t 5.86, +0.078 bp a day, +0.216 a pair; the five days carry 16% of development net. Leave-one-year-out t: 4.88 (without 2012) to 6.45 (without 2010). Two thirds of the gross accrues overnight (0.226 of 0.332, t 7.2); the operation-window slice alone is +0.106 gross and +0.029 after the full pair cost (t 1.14). Validation, reported only: t 2.96, 2.04 without its five best days (they carry 43% of validation net), leave-one-year-out 1.91 (without 2021) to 2.93. Deflated Sharpe of R1 in development against 15 trials (round 1's seven rules and R1-R8): 0.9997 (approximate: the round-1 secondaries' Sharpe comes from their own day series).

Per purchased future (H1 development desk net per pair, `tick-v1` in brackets): UB +0.254 [+0.030], ZB +0.033 [-0.285], ZN +0.126 [-0.213], ZF +0.217 [-0.131], ZT -0.056 [-0.622]. Every variant's split, both windows, is in `results.json`. Tick net is omitted for groups under 5 pairs, for privacy.

## Readings where the text left a choice

- **R2.** Duration of a semi-annual par bond, (1/y)(1 - (1 + y/2)^-2T), with T = S_F(d) minus the entry session. The GSW par yield is interpolated linearly from the last complete GSW row before the entry session (holiday rows are empty and skipped). Mean par/fixed: UB 0.98, ZB 0.93. The tick stress uses the same durations.
- **R3/R5.** Reversal leg: short the pair from the exit bar to day d's 15:00 mark, with four more desk orders and a second tick round trip. One pair (window closing at 15:00) has no reversal and keeps four orders.
- **R4/R5.** Pair 15:00-to-15:00 returns (front of each session, never across a roll or an unmarked session) over the 60 sessions ending at the entry mark, at least 40 returns (else one unit; 1 pair). The normaliser is the expanding median inverse volatility of all H1 pairs dated on or before the pair, then clipped to [0.25, 2]. 12% of pairs sit at 2 (mostly UB) and 2% at 0.25.
- **R7.** The session before is the previous exchange session: the extract's weekday sessions plus the 2014-10-03 vendor gap, with scheduled early closes skipped as in C1. An early close is a session whose last bar is at 11:14, 11:59, 12:59 or 13:14 New York. Sector map and traded contracts are that session's fronts. No C1 mark on it means no entry (5 pairs: 2020-03-02 x2, 2020-07-01 x2, and 2020-02-28, which H1 also lists). On front-switch days the entry session's front has no bars on day d in the extract, so 21 pairs have no exit bar and are listed (definition 6). R7 is therefore close to "H1 without the roll and gap pairs".
- **R8.** The basket is [minimum term, basket end] months after the first delivery day (red team's table), of the front contract on the H1 entry session, so it is known at entry. The share is the days of the basket inside the union of the day's eligible operation ranges. Replaced 137 development and 277 validation hedges; 10 validation pairs had no clean future and kept H1's hedge; 3 replacements are futures that definition 2 counts as covered.

## Reconciliation

- **H1 matches round 1 exactly.** The same 532 / 452 pairs; gross, desk net and `tick-v1` net per pair equal round 1 to 1e-15 bp (asserted inside the run). Only the t differs: round 1 reported 3.61 / 1.76 on days with a pair (515 / 368). Amendment 2 counts every eligible day (764 / 405), giving 3.65 / 1.67, as Codex, Grok and Antigravity reported. The leave-one-year-out range (3.07..3.66) also matches `review_l2.md`.
- **R8 against the red team.** With the red team's convention (baskets of day d's fronts) this code reproduces +0.295 / +0.252. The registered "known at entry" reading differs on two roll-day pairs. On 2013-06-03, UB keeps ZB instead of ZN. On 2021-11-30, UB keeps ZB instead of ZF; that ZF-hedged pair alone is +10.1 bp and explains most of the validation gap (+0.252 against +0.233).
- **The red team's five-best-days t is a computation error.** `grok_redteam/checks.py` (`concentration`, `without_five = series[order[:-5]]`) sorts the daily series by value before the Newey-West t, which creates false autocorrelation. The means agree (+0.094 a day development, +0.039 validation). In time order the t is 2.72 in development (red team 1.08) and 0.58 in validation (red team 0.24). The "without the best day" numbers (3.45, 1.44) are correct.

## Causality

- **Inside the run, on real data.** Deleting every roll row on or after each operation day leaves R7's pairs and contracts and R8's basket shares unchanged (1,169 days, 984 pairs). Removing every daily return after each entry session leaves R4's volatility unchanged (984 pairs).
- **`test_round2.py`, synthetic markets with known answers.**
  - R7 trades Monday's front at Monday's 14:59 close when Tuesday's front differs.
  - Changing every price after Monday 15:00 and Tuesday's roll row leaves R7's contracts and entry prices unchanged.
  - There is no entry when Monday has no mark.
  - R8's shares use the entry session's baskets.
  - R4's weights and volatilities ignore later data.
  - Known answers hold for par duration, basket share, the clean-hedge rule, the reversal leg, costs and signs.
- **Not repaired.** H1, R1-R6 and R8 keep H1's convention of day d's front. The extract chooses it from the previous session's full volume, which is known only after the 15:00 entry. R7 shows the cost of removing it (development t 3.65 to 3.25), mostly by dropping switch-day pairs. For R1 the effect is small: R7's UB sub-book is 274 pairs, +0.250 net, t 6.32.

## Caveats

- **R1's choice is not blind.** The UB split was reported on both windows (round 1, Fable, the L2 studies) before Amendment 3 named the long end. Its validation (+0.271, t 2.96) is therefore validation-seen, like R8's; only the buyback holdout is fresh.
- **R1 is narrow.** It is one pair on one sector, about 33 trades a year in purchase years. It clears `tick-v1` by only +0.030 bp in development (t 0.77), and most of the edge accrues overnight, before the operation opens.
- **Nothing beats R1 on the selection rule.** R2, R3 and R8 add to desk net but none clears both the stress and the t ranking. R3's extra four orders fail `tick-v1`, and R8's whole book is only +0.006 at a tick.
- **Noted, not a variant.** Inside R8, UB with a clean hedge (mostly ZN) earns +0.472 desk and +0.239 tick per pair in development. Testing it needs its own registration.
- **R5's veto is by a hair.** It is vetoed by -0.001 bp a pair; the rule is applied as written.
- **Trials.** Every variant is logged in `trials.jsonl` (180 rows: H1 and R1-R8 by sample by metric) and counts with the seven round-1 rules in the deflated Sharpe (15 trials).
