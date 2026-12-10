# RULEWF-1 screen O (Claude, `claude-r0-20261210`)

Card: RULEWF-1, `research/signals/L0/batch_2026-12-10_b51_ruleflows.md`; binding rule
`research/ideas/round51_2026-12-10/SCOUT_RULEFLOWS.md`, section "RULEWF-1". Build O of two
independent builds (P is `claude/b51p/`, not read). Script `run_b51o.py`, tests
`test_run_b51o.py`, numbers `results.json`, trial rows `trials.jsonl` (candidate
`RULEWF-1/H1/b51o`). Aggregates only: no price level, no trade ledger, no cost parameter.

Reuse: the frozen CLOCKWF-1 machine (`b42_recon/clockwf1_frozen.py`, sha256 `8a0b623d...`, checked
at run time) is imported unchanged for the master calendar (sessions with a ZN 15:00 mark), the six
Treasury roots and the red pack (marks, DV01 units, rolls), desk-v1 at USD 3k DV01 and tick-v1, the
event validity rule (`leg_stats`), the OPS-1 footprint, equal-risk sizing (`size_year`), the netted
book ledger (`ledger`, fed with `LegEvents`), the statistics (`period_stats`, `sharpe`,
`newey_west_t`) and the seal guard. New here: the 12 triggers, the three windows, the averaged cell
position and the cell's daily training P&L.

## Rulings (written before any return was computed)

Only the event counts below were looked at before these rulings were fixed; they contain no return.

1. **Marks.** ZN, ZB, ZF: the harness 15:00 New York marks (close of the last 1-minute bar starting
   14:00-14:59 of the panel front, via the frozen `load_treasury_marks`); daily return = the
   same-contract log return log(mark / previous mark of the contract held into the session). ES:
   close of the last 1-minute bar starting 14:00-14:59 New York of the `rolls_volume` front, with the
   same-contract log return over the previous master session. All series live on the master
   sessions. (Building ZN/ZB/ZF from the `rolls_volume` front instead gives identical returns, corr
   1.000, and identical counts.)
2. **Back-adjusted level and RV.** L = cumulative sum of same-contract log returns (an unknown return
   adds 0); r_k(D) = L(D) - L(D-k). RV20(D) = sd (ddof 1) of the last 20 known returns up to D
   (unknown returns skipped). ES has 2-10 unknown 15:00 pairs a year; requiring 20 known returns
   would have removed ES RV crossings for whole years (11 dev events instead of the scout's 39).
3. **Flips (1-4).** S = mean(sign r21, sign r63, sign r252). Event when sign(S(D)) differs from
   sign(S(D-1)) (both known); d = sign(S(D)), or sign(S(D) - S(D-1)) when S(D) = 0. **Trigger 5**:
   S4 over 20/60/120/250; event when sign(S4(D)) is non-zero and differs from sign(S4(D-1)); d =
   that sign. No debounce on flips.
4. **Donchian (6-9).** L(D) >= max of L over the N previous sessions (D excluded): d = +1; L(D) <=
   the min: d = -1. "First in 10 sessions" is read **per side**: the same-side condition did not hold
   on D-9..D-1. This reading reproduces the scout's binding count table (ZN-20 87 dev / 65 val vs the
   scout's 89 / 61; ES-20 83 / 57 vs 78 / 54); the either-side reading gives 61 / 47 and 47 / 38.
5. **Vol-scaling (10).** Per root (ZN, ZB, ZF): S(D-5) = ... = S(D) != 0 (the blend value unchanged
   over the 5 sessions) and RV20(D) / RV20(D-5) >= 1.25 (d = -sign S, de-gross) or <= 0.8 (d =
   +sign S, re-lever). Pooled: a date with opposite d across roots is skipped; otherwise one event.
   "First in 10 across the three roots": no pooled condition (any root, any side, skipped dates
   included) on D-9..D-1.
6. **RV crossings (11-12).** p80(D), p20(D) = linear percentiles of RV20 over D-250..D-1 (D
   excluded; at least 225 known). Up: RV20(D) > p80(D) and RV20(D-1) <= p80(D-1), d = -1. Down:
   RV20(D) < p20(D) and RV20(D-1) >= p20(D-1), d = +1. "First in 20 each": no same-side crossing on
   D-19..D-1.
7. **Event dates.** Only events dated on or after 2011-06-01 (the card's training start). Triggers
   use marks up to and including the 15:00 mark of D; W1 enters at that same mark (the card's "D to
   D+1": zero latency, the same convention as CLOCKWF-1's W4).
8. **Windows.** W1 mark D to mark D+1; W2 mark D+1 to D+3; W3 mark D+3 to D+10 (master sessions).
   An event is valid in an instrument when the frozen `leg_stats` rule holds for every leg (marks at
   both ends, no unknown return inside) and the exit is inside the data.
9. **Cell position.** After each mark the cell holds the mean of d over its valid events open then
   (entry mark <= mark < exit mark), times the training sign. So |position| <= 1 unit, and opposite
   overlapping events net toward 0.
10. **Training (card: NW t on the cell's daily P&L).** The cell's daily mark-to-market P&L of that
    position, on every master session from 2011-06-01 to the last session before 1 January Y (flat
    sessions count as 0; open positions are marked to that session). Cost = the cell's own netted
    orders (desk-v1 / tick-v1 from the frozen bases; a roll trades both contracts). Direction = sign
    of the training gross; net = direction x gross - cost. Eligible: >= 30 valid events whose exit
    is before 1 January Y; NW t of the net >= 2.5 with the automatic lag floor(4 (n/100)^(2/9));
    net mean > 0 in both halves (by session count). One cell per trigger: the highest training t
    over 3 windows x 12 instruments (at most 12 cells a year; 432 cells).
11. **Size.** The frozen `size_year`: weight = r_Y / sd, sd = sd of the directional daily net on the
    training sessions holding a position, r_Y = min over held cells of sd / c, with c = 1 because the
    averaged position never exceeds one unit. Equal risk, one scale per test year.
12. **Book.** Test year Y trades the cell's valid events whose entry session is in Y; Treasury legs
    skip events overlapping the OPS-1 buyback footprint (frozen ruling 9). The averaged path is fed to
    the frozen ledger as one-session pieces, so orders of one contract at one minute net across all
    cells before cost, and rolls are charged. Daily net on every session (flat = 0), Sharpe x
    sqrt(252), NW t at lag 10, a year is positive when its summed net > 0.
13. **Placebo.** 200 runs, seed 20261251 + k. In each, every trigger's (date, d) sequence over the
    master sessions 2011-06-01..2024-12-31 is shifted circularly by its own offset drawn uniformly
    from [250, span - 250] sessions; the same machine runs. Percentile = share of placebo Sharpes
    below the real one (ties half).
14. **Comparison books.** CLOCKWF-1 = the frozen `run_machine` (primary automatic lag, full book).
    STATEWF-1 = build T (`b48t/run_b48t.py`, the committed post-pass script, sha256 `5aee986e...`
    checked) `run_machine` on the same frozen inputs. Both recomputed in this process. Daily
    correlation over 2019-2024 sessions; equal-risk sum = each daily book divided by its own sd over
    the period.
15. **Declared report rows (no gate).** (i) CTAREV: events of triggers 1-3 pooled into one cell,
    held against d from mark D+1 to mark D+10 (W2 + W3), averaged overlap, one unit, the cell's own
    costs, fixed (no selection), in ZN and in ZB separately. (ii) Trigger 10 alone, W3, ZN, position
    = +d (with the modeled flow; the fade is its negative). (iii) Cells held per year and the share
    of held cells that are W3 "fade" cells (training sign negative, i.e. position = -d).
16. **Seal.** The default run reads through 2024-12-31 only (the frozen guard on every input; the
    STATEWF-1 state files go through build T's own guard). `--post-pass-read` is refused unless
    `results.json` records a pass of this exact file (sha256); it then loads to 2026-11-30, tests
    2025-2026 and writes `results_postpass.json`. Not run.

## Event counts (2011-06..2018 | 2019-2024), against the scout's table

| trigger | this build | scout |
|---|---|---|
| 1 ZN CTA flip | 136 / 89 | 122 / 99 |
| 2 ZB CTA flip | 134 / 105 | 106 / 99 |
| 3 ZF CTA flip | 138 / 79 | 124 / 103 |
| 4 ES CTA flip | 104 / 69 | 104 / 64 |
| 5 ZN 4-lookback flip | 111 / 73 | 97 / 71 |
| 6 ZN Donchian-20 | 87 / 65 | 89 / 61 |
| 7 ZN Donchian-55 | 48 / 41 | 53 / 39 |
| 8 ES Donchian-20 | 83 / 57 | 78 / 54 |
| 9 ES Donchian-55 | 56 / 37 | 49 / 36 |
| 10 bond vol-scaling | 53 / 45 | 56 / 48 |
| 11 ZN RV crossing (up + down) | 42 / 32 (16+26 dev) | 44 / 34 |
| 12 ES RV crossing (up + down) | 40 / 35 (15+25 dev) | 39 / 35 |

The bond flip counts differ from the scout's by 10-25% in either direction. The returns do not
explain it (the panel front and the `rolls_volume` front give the same series). The scout counted on
its own session set (it reports about 2.8% of sessions per root without a 15:00 pair; this build's
master sessions have none), so its 21/63/252-session lookbacks span different days. Every trigger
keeps >= 5 events a year in development, so the menu is unchanged.

## Event counts per year (from `results.json`, `event_counts`; 2011 = from 2011-06-01)

| trigger | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `t01_zn_cta_flip` | 2 | 13 | 16 | 25 | 21 | 18 | 24 | 17 | 9 | 18 | 16 | 8 | 23 | 15 |
| `t02_zb_cta_flip` | 2 | 31 | 16 | 11 | 17 | 12 | 21 | 24 | 11 | 24 | 22 | 12 | 17 | 19 |
| `t03_zf_cta_flip` | 0 | 13 | 16 | 37 | 17 | 18 | 26 | 11 | 9 | 11 | 21 | 6 | 23 | 9 |
| `t04_es_cta_flip` | 27 | 10 | 4 | 10 | 14 | 22 | 0 | 17 | 23 | 6 | 6 | 13 | 17 | 4 |
| `t05_zn_blend4_flip` | 2 | 11 | 20 | 19 | 19 | 12 | 15 | 13 | 6 | 15 | 13 | 4 | 17 | 18 |
| `t06_zn_donchian20` | 7 | 12 | 10 | 12 | 12 | 10 | 13 | 11 | 9 | 9 | 14 | 12 | 9 | 12 |
| `t07_zn_donchian55` | 4 | 7 | 8 | 5 | 5 | 5 | 8 | 6 | 5 | 5 | 7 | 8 | 9 | 7 |
| `t08_es_donchian20` | 7 | 6 | 11 | 12 | 15 | 10 | 11 | 11 | 7 | 10 | 11 | 9 | 9 | 11 |
| `t09_es_donchian55` | 4 | 5 | 6 | 9 | 8 | 8 | 7 | 9 | 4 | 5 | 6 | 7 | 7 | 8 |
| `t10_bond_volscale` | 5 | 6 | 8 | 7 | 8 | 6 | 4 | 9 | 4 | 8 | 9 | 9 | 5 | 10 |
| `t11_zn_rv_cross` | 3 | 4 | 5 | 5 | 4 | 7 | 6 | 8 | 4 | 5 | 5 | 5 | 7 | 6 |
| `t12_es_rv_cross` | 2 | 4 | 7 | 8 | 5 | 5 | 5 | 4 | 4 | 5 | 7 | 4 | 5 | 10 |

About 160 events a year across the 12 triggers. ES flips are uneven (none in 2017, a steady trend).

## Results (default run, 200 placebos, test years 2014-2024)

| period | Sharpe | NW t (lag 10) | years > 0 | placebo percentile (p95) |
|---|---:|---:|---:|---:|
| 2014-2018 (development, information) | 0.59 | 1.24 | 4/5 | 93.0 (0.68) |
| **2019-2024 (validation, decision)** | **-0.03** | **-0.07** | **2/6** | **54.5 (0.58)** |

By year (Sharpe; cells held): 2014 0.00 (0), 2015 0.11 (2), 2016 0.42 (1), 2017 1.38 (2), 2018 0.19
(3), 2019 0.10 (2), 2020 0.30 (2), 2021 -0.61 (1), 2022 -0.08 (1), 2023 -0.25 (1), 2024 0.00 (0).
The machine holds very few cells: 0-3 a year (15 trigger-years over 2014-2024, 7 over 2019-2024),
far below the scout's expected 3-6, and no cell is eligible in 2014 or 2024. In 2019-2024 the
gross is about zero (mean 0.0002 bp a session) and costs are about 4x the gross.

Cells held (trigger-years, 2014-2024; follow = position d, fade = -d): `t07_zn_donchian55/W1/ZF`
fade 4, `t09_es_donchian55/W3/ZN/ZB` follow 3, `t04_es_cta_flip/W1/ZB` follow 2,
`t07_zn_donchian55/W2/ZB/UB` follow 2, and one each of `t04_es_cta_flip/W1/ZF/ZN` fade,
`t04_es_cta_flip/W1/ZT/ZN` fade, `t08_es_donchian20/W1/ZF/ZN` fade, `t09_es_donchian55/W2/ZT/ZN` fade.
Windows held: W1 9, W2 3, W3 3. Only Donchian-55 and ES triggers ever qualify; no bond flip, no
vol-scaling and no RV-crossing cell reaches training t 2.5.

| comparison | 2019-2024 | 2014-2018 |
|---|---:|---:|
| daily correlation with CLOCKWF-1 | -0.10 | -0.10 |
| daily correlation with STATEWF-1 (build T) | 0.09 | -0.04 |
| equal-risk sum with CLOCKWF-1, Sharpe (NW t) | 0.75 (1.75) | 0.92 (2.02) |
| CLOCKWF-1 alone (recomputed) | 1.04 (2.75) | 0.65 (1.64) |
| STATEWF-1 build T alone (recomputed) | 1.06 | 0.28 |

The recomputed comparison books reproduce their records (CLOCKWF-1 frozen 1.04; STATEWF-1 build T
1.06 in 2019-2024).

## Declared report rows (no gate; 1 unit, the cell's own costs, fixed cells)

| row | 2019-2024 Sharpe (NW t), years > 0 | 2014-2018 Sharpe (NW t), years > 0 |
|---|---:|---:|
| (i) CTAREV: triggers 1-3 pooled, against d, D+1..D+10, ZN | -0.25 (-0.61), 3/6 | 0.76 (1.61), 5/5 |
| (i) CTAREV: same, ZB | -0.20 (-0.46), 2/6 | 0.41 (0.92), 4/5 |
| (ii) trigger 10 alone, W3, ZN, with d | 0.17 (0.40), 4/6 | 0.11 (0.27), 3/5 |
| (iii) W3 fade cells among held cells | 0 of 7 (0%) | 0 of 8 (0%) |

The CTA-1 S1 overshoot fade (CTAREV) is positive in 2014-2018, as CTA-1 S1 found on development, and
negative in 2019-2024: the S1 lead does not confirm. The scout's expectation that W3 fade cells
would dominate does not hold: none is ever held.

## Verdict (build O)

| gate (card pass rule) | value | pass |
|---|---|---|
| 2019-2024 Sharpe >= 0.7 | -0.03 | no |
| NW t >= 2.0 | -0.07 | no |
| >= 4 of 6 years positive | 2/6 | no |
| above the placebo's 95th percentile | 54.5th (p95 0.58) | no |
| daily correlation < 0.3 with CLOCKWF-1 and STATEWF-1 | -0.10 / 0.09 | yes |
| equal-risk sum above CLOCKWF-1 alone | 0.75 < 1.04 | no |
| both builds agree | pending reconciliation with build P | - |

**Build O fails RULEWF-1 (gates 1 and 2).** The book is thin: the 2.5 training-t bar on a cell's
daily P&L admits 0-3 cells a year. It is flat in 2019-2024 and at the placebo median. The
2014-2018 information period is better (0.59, 93rd percentile) but also below the bar. The
post-pass read (`--post-pass-read`) is refused by the code, because `results.json` records no pass.
It was not run.

Seal: latest date loaded over every input is 2024-12-31 (`results.json`, `seal`). Checks:
`ruff format`, `ruff check` and `pytest research/signals/L0/claude/b51o` pass.
