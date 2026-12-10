# L0 batch 51, screen P (Claude, run `claude-r1-20261210`): RULEWF-1

Independent build P of card RULEWF-1 (`research/signals/L0/batch_2026-12-10_b51_ruleflows.md`; binding
rule `research/ideas/round51_2026-12-10/SCOUT_RULEFLOWS.md`, section "RULEWF-1"). Screen O's folder
(`claude/b51o/`) was not read. Script `run_b51p.py`, tests `test_run_b51p.py`, aggregates in
`results.json`, trial rows in `trials.jsonl` (candidate `RULEWF-1/H1/b51p`).

Reused unchanged from the frozen CLOCKWF-1 machine (`../b42_recon/clockwf1_frozen.py`, sha256
`8a0b623d...`, pinned and checked at run time): the master calendar, the twelve instruments' 15:00
marks and DV01 units, desk-v1 / tick-v1 costs, roll flags, the per-event leg statistics
(`leg_stats`, entry + exit + roll cost and validity), the OPS-1 footprint, the training screen rules
(direction, halves, t >= 2.5, >= 30 events, one cell per trigger), the equal-risk sizing with one
scale a year, the book statistics, and its own 2019-2024 book for the comparison. STATEWF-1's book is
screen U's machine (`../b48u/run_b48u.py`, sha256 `aab279a2...`, pinned) run on the same frozen
inputs. Built here: the 12 triggers, the cells with averaged overlapping events, the daily cell P&L,
the netted book and the placebo. Aggregates only: no price level, no cost parameter.

## Part 1. Rulings (written 2026-12-10 before any return was computed)

Only event counts had been computed when this part was written. They were used to choose between
readings of "first in k" (below); no P&L of any kind had been computed.

1. **Price series.** ZN, ZB and ZF use the frozen machine's harness 15:00 New York marks (close of
   the last 1-minute bar starting 14:00-14:59 New York of the panel front; rolls at the same mark).
   The daily return is log(mark / previous mark of the same contract), never across two contracts.
   ES uses the front of `ref/v1/rolls_volume` (previous-session volume leader) and the close of its
   last 1-minute bar starting 14:00-14:59 New York (`norm/v1/ohlcv-1m`). The ES return of session t is
   log(px[t, c] / px[t', c]), where c is the front of t and t' the previous ES session. The
   back-adjusted level is the cumulative sum of these returns; a missing same-contract return counts
   as 0 (none occurred 2010-06..2024). Every trigger value on session D uses only marks on or before
   D (tests).
2. **Triggers** (each on its own root's sessions; d = +1 for a price-up flow, -1 otherwise).
   - CTA-1 flip (ZN, ZB, ZF, ES): S = mean(sign r21, sign r63, sign r252) of the back-adjusted level.
     An event fires when sign(S) differs from the previous session's sign(S). d = sign(S), or the
     sign of the change in S when S = 0.
   - ZN 4-lookback blend flip: S4 over 20/60/120/250. An event fires when sign(S4) is non-zero and
     differs from the previous session's sign(S4).
   - Donchian-n (ZN and ES, n = 20, 55): the level is at or above the maximum (d = +1) or at or below
     the minimum (d = -1) of the previous n sessions.
   - **"First in k"**: a raw hit counts as an event only when no raw hit of the same direction lies in
     the previous k-1 sessions, so a run of new highs gives one event. The card does not say which
     reading it means. The alternative, "no event in the previous k-1 sessions", gives 40-90% more
     Donchian events than the scout's pre-registered counts; the chosen reading reproduces them
     (table below). Counts are not returns, and the scout computed them before any return.
   - RV20 = sd (ddof 1) of the last 20 daily log returns.
   - RV crossing (ZN, ES): RV20 above the 80th percentile of the previous 250 RV20 values while the
     session before was not (d = -1), or below the 20th percentile while the session before was not
     (d = +1). First in 20 per direction.
   - Bond vol-scaling (pooled ZN/ZB/ZF): on one root, S is equal and non-zero on all of the last 6
     sessions ("unchanged over 5 sessions"), and RV20 / RV20 five sessions earlier is >= 1.25
     (de-gross, d = -sign S) or <= 0.8 (re-lever, d = +sign S). Dates are pooled across the roots, a
     date where roots fire with opposite d is skipped, then first in 10 master sessions (any
     direction).
3. **Events on the master calendar.** The master calendar is the frozen machine's: sessions with a
   ZN 15:00 mark. A trigger date that is not a master session is dropped and counted (one ES date).
   Events dated before 2011-06-01 are never used.
4. **Windows** (15:00 marks, master sessions): W1 mark D to mark D+1; W2 mark D+1 to mark D+3; W3
   mark D+3 to mark D+10. The scout's "lag fixed at 0" is read as no extra entry lag: W1 enters at
   the mark that fires the trigger. That fill is optimistic, since the trigger is known only at that
   mark. So the book without W1 cells (sizes unchanged) is reported beside the decision book, as
   information.
5. **Instruments and validity.** The frozen machine's twelve: ZT, ZF, ZN, TN (from 2016-01-11), ZB,
   UB; the DV01-neutral pairs ZT/ZF, ZF/ZN, ZN/ZB, ZB/UB, ZT/ZN (0.5 / 0.5); and the GE/SR3 reds
   pack (tick-v1). An event is valid in an instrument when every leg has a mark at entry and exit
   and no unknown return in between (frozen `leg_stats`). 12 triggers x 3 windows x 12 instruments
   = 432 cells.
6. **Cell position and P&L.**
   - On each session the cell holds the average of d x direction over its open events (open over
     session t when entry < t <= exit). So it holds at most one unit, and opposite overlapping events
     net toward zero (card).
   - Daily cell P&L = position x the instrument's mark-to-mark return, minus the cell's own netted
     order cost: |change of position| x the per-order cost at each mark (desk-v1 at USD 3k DV01 per
     Treasury leg, tick-v1 for the pack; never written), plus a roll (sell old + buy new) on the
     units carried across a roll mark.
7. **Training for test year Y.**
   - Events: dated on or after 2011-06-01, with an exit session before 1 January Y (frozen ruling 6).
   - Direction: the sign of the training mean of d x gross per event (>= 0 gives +1).
   - t: Newey-West t of the cell's **daily** net (card: "on the cell's daily P&L"), over every master
     session from 2011-06-01 to 31 December Y-1 (flat = 0), with the automatic lag
     floor(4 (m/100)^(2/9)) (`desk_cost.nw_t`). The batch file says "automatic lag"; the scout's "lag
     fixed at 0 (as CLOCKWF-1 Amendment 1)" cannot mean a NW lag of 0, because Amendment 1 fixed the
     automatic lag. It is read as the entry lag of ruling 4.
   - Eligible: >= 30 training events, t >= 2.5, and the per-event net mean (direction x d x gross
     minus the standalone entry + exit + roll cost) > 0 in both halves (first floor(k/2) events and
     the rest; frozen `train_screen`).
   - Per trigger, the eligible cell with the highest training t is held. At most 12 cells a year.
8. **Size** (frozen `size_year`): weight = r_Y / sd, where sd is the training sd of the per-event
   net. One scale per test year: r_Y = min over held cells of sd / c, with c = 1, because averaging
   caps every cell at one unit. So every held cell has equal per-event risk and none holds more than
   one USD 3k DV01 unit.
9. **Book.**
   - A year-Y cell trades the events whose entry session is in Y (frozen ruling 6). W3 events
     entered in late December run into January.
   - Treasury-futures events whose holding interval overlaps the OPS-1 buyback footprint (operations
     from 2024-05-01, frozen ruling 9) are not traded.
   - The positions of all held cells net per base instrument before cost (a roll = sell old + buy
     new on the carried units).
   - Daily ledger on every master session (flat = 0). Sharpe = mean / sd x sqrt(252). NW t of the
     daily net at lag 10 (frozen ruling 8; the automatic-lag t is also reported). A year is positive
     when its summed net > 0.
10. **Placebo.** 200 runs (seed 20261210 + k). In each run, every trigger's (date, d) sequence on the
    master sessions from 2011-06-01 to 2024-12-31 is shifted circularly by its own offset, drawn
    uniformly from [250, L - 250] sessions (L = the span's sessions). Then the same machine runs.
    Percentile = share of placebo 2019-2024 Sharpes below the real one (ties half).
11. **Comparison books (2019-2024 master sessions).** CLOCKWF-1 = the frozen machine (primary lag,
    full book). STATEWF-1 = screen U's machine on the same frozen inputs. Both run on their own
    default test years 2013-2024 (so positions opened by 2018 cells that run into January 2019 are
    kept) and are cut to 2019-2024; this reproduces their recorded 2019-2024 Sharpes. Correlation = Pearson
    correlation of the daily nets. The equal-risk sum divides each daily net by its own 2019-2024 sd.
12. **Pass (card).**
    - Gate 1: 2019-2024 Sharpe >= 0.7, NW t >= 2.0, >= 4 of 6 years positive, above the placebo's
      95th percentile.
    - Gate 2: daily correlation < 0.3 with both CLOCKWF-1 and STATEWF-1, and the equal-risk sum with
      CLOCKWF-1 above CLOCKWF-1 alone.
    - Gate 3: both builds agree (judged by the lead).
13. **Declared report rows (no gate).** All are fixed cells over every event from 2011-06, with no
    selection and no sizing. Position = direction x d, with overlapping events averaged; desk-v1
    costs.
    - (i) CTAREV: the events of triggers 1-3 pooled, mark D+1 to mark D+10 (W2 + W3), against d, in
      ZN and in ZB. Also each root's own flips in its own contract.
    - (ii) Trigger 10 alone, W3, ZN, with d.
    - (iii) Cells held per year, and the share of held cells that are W3 fade cells (W3 with
      direction -1, i.e. against d).
14. **Seal.**
    - Nothing dated 2025-01-01 or later is read by the default run. The 1-minute and parquet reads
      are cut inside the scan. `guard()` raises on a later row. Every source's latest loaded date is
      written to `results.json`, and a test asserts it.
    - The frozen machine's own inputs follow its documented seal.
    - `--post-pass-read` loads through 2026-11-30 and tests 2025 and 2026 with this code. It runs only
      after `results.json` records a pass of gates 1 and 2 with a clean seal, with
      `--confirm-builds-agree` (gate 3, the lead), and only once (`postpass.json` must not exist).
      It was not run.

### Event counts against the scout's (2011-06..2018 | 2019-2024), master sessions

| trigger | this build | scout |
|---|---|---|
| 1 ZN CTA-1 flip | 136 / 89 | 122 / 99 |
| 2 ZB CTA-1 flip | 134 / 105 | 106 / 99 |
| 3 ZF CTA-1 flip | 138 / 79 | 124 / 103 |
| 4 ES CTA-1 flip | 108 / 64 | 104 / 64 |
| 5 ZN 4-lookback blend flip | 111 / 73 | 97 / 71 |
| 6 ZN Donchian-20 | 87 / 65 | 89 / 61 |
| 7 ZN Donchian-55 | 48 / 41 | 53 / 39 |
| 8 ES Donchian-20 | 83 / 57 | 78 / 54 |
| 9 ES Donchian-55 | 56 / 37 | 49 / 36 |
| 10 bond vol-scaling (pooled) | 53 / 47 | 56 / 48 |
| 11 ZN RV20 crossings | 42 / 32 | 44 / 34 |
| 12 ES RV20 crossings | 40 / 34 | 39 / 35 |

The debounced triggers match within about 15%. The Treasury CTA-1 flips do not match: this build
has up to a quarter more (ZB) or fewer (ZF 2019-2024) flips. The rule has no free choice, and
these counts are the same from the panel front and from the `rolls_volume` front, and different
again from unadjusted front prices. So the scout's counting script (kept outside the repo) must
have used another price series or lookback convention. This build follows the card's literal rule
on back-adjusted harness marks. The lead should compare the flip dates with screen O's.

## Part 2. Results (computed after Part 1 was saved)

Run: `uv run --locked python research/signals/L0/claude/b51p/run_b51p.py` (about 50 s with 200
placebos). The master calendar has 3,640 sessions (2010-06-08..2024-12-31); training starts
2011-06-01. Price series: ZN, ZB and ZF have 3,640 sessions each and ES has 3,630, with no missing
same-contract return. Every source's latest loaded date is at or before 2024-12-31 (`seal` in
`results.json`; a test asserts it). Code sha256 `8a55669f...` (in `results.json`).

### Events per trigger and year (master sessions, from 2011-06-01)

| trigger | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| zn_cta_flip | 2 | 13 | 16 | 25 | 21 | 18 | 24 | 17 | 9 | 18 | 16 | 8 | 23 | 15 |
| zb_cta_flip | 2 | 31 | 16 | 11 | 17 | 12 | 21 | 24 | 11 | 24 | 22 | 12 | 17 | 19 |
| zf_cta_flip | 0 | 13 | 16 | 37 | 17 | 18 | 26 | 11 | 9 | 11 | 21 | 6 | 23 | 9 |
| es_cta_flip | 25 | 8 | 6 | 8 | 23 | 21 | 0 | 17 | 19 | 7 | 6 | 13 | 17 | 2 |
| zn_blend4_flip | 2 | 11 | 20 | 19 | 19 | 12 | 15 | 13 | 6 | 15 | 13 | 4 | 17 | 18 |
| zn_donchian20 | 7 | 12 | 10 | 12 | 12 | 10 | 13 | 11 | 9 | 9 | 14 | 12 | 9 | 12 |
| zn_donchian55 | 4 | 7 | 8 | 5 | 5 | 5 | 8 | 6 | 5 | 5 | 7 | 8 | 9 | 7 |
| es_donchian20 | 7 | 6 | 11 | 12 | 15 | 10 | 11 | 11 | 7 | 10 | 11 | 9 | 9 | 11 |
| es_donchian55 | 4 | 5 | 6 | 9 | 8 | 8 | 7 | 9 | 4 | 5 | 6 | 7 | 7 | 8 |
| bond_volscale | 5 | 6 | 8 | 7 | 8 | 6 | 4 | 9 | 4 | 8 | 10 | 9 | 5 | 11 |
| zn_rv_cross | 3 | 4 | 5 | 5 | 4 | 7 | 6 | 8 | 4 | 5 | 5 | 5 | 7 | 6 |
| es_rv_cross | 2 | 4 | 7 | 8 | 5 | 5 | 5 | 4 | 4 | 5 | 7 | 4 | 5 | 9 |

The two CTA flips that start in 2011-12 / 2012-03 are the first sign changes after the 252-session
warm-up (the 2011 bond rally kept the ZN, ZB and ZF blends positive until then). One ES date was
not a master session and was dropped.

### Book (daily net, desk-v1 / tick-v1 at USD 3k DV01, netted)

| period | Sharpe | NW t (lag 10) | NW t (auto) | years > 0 | placebo percentile (p95 of 200) |
|---|---:|---:|---:|---:|---:|
| 2014-2018 (development) | 0.68 | 1.48 | 1.48 | 3/5 | 95.0 (0.68) |
| **2019-2024 (decision)** | **-0.08** | **-0.19** | -0.18 | **1/6** | **45.0 (0.58)** |
| without W1 cells, 2014-2018 (information) | 0.57 | 1.34 | - | 2/5 | - |
| without W1 cells, 2019-2024 (information) | -0.08 | -0.19 | - | 1/6 | - |

Sharpe by year:
- 2014-2018: 2014 0 (no cell), 2015 0.25, 2016 0 (no cell), 2017 1.49, 2018 0.51.
- 2019-2024: 2019 0.31, 2020 -0.01, 2021 -1.41, 2022 -0.00, 2023 -0.25, 2024 0 (no cell).

The book traded on 216 of 1,498 sessions in 2019-2024. Its gross was already negative (gross Sharpe
-0.04), and costs were about the same size as the gross.

### Cells held (declared row iii)

Cells held per test year: 0, 1, 0, 2, 2 (2014-2018) and 2, 2, 2, 2, 1, 0 (2019-2024), at most 2 of a
possible 12. **W3 fade cells: 0% of held cells in every year.** The fade share in any window is
50-100% in 2015-2020 and 2023, and 0% in 2021-2022.

Only the two Donchian-55 triggers ever produced an eligible cell:
- `es_donchian55/W3/ZN/ZB (+1)`: held 2017-2021. Long ZN against ZB (DV01-neutral) for D+3..D+10,
  following the ES breakout direction.
- `zn_donchian55/W1/ZF (-1)`: held 2017-2020. Fades the ZN 55-day breakout in ZF on the next day.
- `zn_donchian55/W2/ZB/UB (+1)`: held 2021-2022.
- `es_donchian55/W2/UB (+1)`: held 2022.
- `es_donchian55/W2/ZT/ZN (-1)`: held 2023.
- One cell in 2015: `es_donchian20/W1/ZF/ZN (-1)`.

The CTA-flip, blend, Donchian-20 (except 2015), vol-scaling and RV-crossing triggers never had a
cell with a training daily NW t >= 2.5 that also passed the halves rule. Training t of the held
cells: 2.51-3.06.

### Comparisons (2019-2024, 1,498 sessions)

| | value |
|---|---:|
| CLOCKWF-1 Sharpe (frozen machine, 2013-2024 run cut to 2019-2024; RECON.md 1.04) | 1.04 |
| STATEWF-1 Sharpe (screen U's machine on the frozen inputs; b48u REPORT 0.90) | 0.90 |
| daily correlation RULEWF-1 vs CLOCKWF-1 | **-0.10** |
| daily correlation RULEWF-1 vs STATEWF-1 | **0.08** |
| equal-risk sum RULEWF-1 + CLOCKWF-1 | **0.72** (below CLOCKWF-1's 1.04) |
| equal-risk sum RULEWF-1 + STATEWF-1 | 0.56 |
| equal-risk sum of all three | 1.06 |
| CLOCKWF-1 vs STATEWF-1 (check) | 0.07 |

### Declared report rows (no gate; fixed cells, every event, no selection)

| row | instrument | 2014-2018 Sharpe (t) | 2019-2024 Sharpe (t) | 2019-2024 events | mean net / event 2019-2024 (bp) |
|---|---|---:|---:|---:|---:|
| (i) CTAREV: flips 1-3 pooled, D+1..D+10 against d | ZN | 0.76 (1.61) | -0.20 (-0.51) | 247 | -0.16 |
| (i) CTAREV: flips 1-3 pooled, D+1..D+10 against d | ZB | 0.41 (0.92) | -0.15 (-0.36) | 247 | 0.00 |
| (i) own-root flips, D+1..D+10 against d | ZN | 0.39 (0.89) | -0.40 (-1.10) | 83 | -0.68 |
| (i) own-root flips, D+1..D+10 against d | ZB | 0.65 (1.39) | -0.02 (-0.04) | 91 | 0.20 |
| (ii) trigger 10 (vol-scaling), W3, with d | ZN | 0.11 (0.27) | 0.21 (0.50) | 41 | 1.38 |

t = NW t of the daily net at lag 10. Row (i) is the CTA-1 S1 confirmation the scout asked for. The
2014-2018 fade is positive (in line with CTA-1 S1's development result), but it does not hold in
2019-2024 in either contract. Row (ii) is positive per event but noisy (t 0.5).

### Verdict (this build)

| gate | rule | result |
|---|---|---|
| 1 | Sharpe >= 0.7, NW t >= 2.0, >= 4/6 years, above placebo p95 | **fail** (-0.08, -0.19, 1/6, 45th percentile) |
| 2 | correlation < 0.3 with CLOCKWF-1 and STATEWF-1; equal-risk sum above CLOCKWF-1 | **fail** (correlations -0.10 and 0.08 pass; sum 0.72 < 1.04) |
| 3 | both builds agree | for the lead, against screen O |

**Screen P: RULEWF-1 fails.** It holds 0-2 cells a year, and the 2019-2024 book is flat to negative
and sits at the placebo median. The post-pass read is refused (no recorded pass) and was not run.

Reading:
- The machine is starved, not just unlucky. On the cell's daily P&L with flat days included (the
  card's statistic), few cells reach a training t of 2.5 that also holds in both halves. CLOCKWF-1
  kept 6-15 cells a year on per-event t; this menu yields 0-2.
- 2014-2018 looked mildly positive (0.68, at the placebo's 95th percentile), driven by 2017. The two
  Donchian-55 cells that carried it did not hold up after 2020.
- The CTA-flip fade (CTAREV) that motivated the card is positive in 2014-2018 and gone in 2019-2024.

Points for the reconciliation with screen O:
- The Treasury CTA-flip counts differ from the scout's (Part 1 table). No flip cell was ever
  eligible here, so the verdict does not depend on them.
- The "first in k" reading (Part 1, ruling 2) changes the Donchian events, and these are the only
  triggers that were ever held.
- The training t is computed on daily P&L with flat days included (card text). A per-event t, as
  in CLOCKWF-1, would admit different cells. This build did not run it, so as not to add an
  unregistered fork.
