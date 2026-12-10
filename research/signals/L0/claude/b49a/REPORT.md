# CLOCKEB-1 screen A (Claude, `claude-r0-20261210`)

Binding text: card CLOCKEB-1 of `research/signals/L0/batch_2026-12-10_b49_advisers.md`. Machine:
the frozen CLOCKWF-1 build `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (sha256
`8a0b623d...`, checked at run time), imported unchanged. Built independently of screen B (b49b not
read). Run: `uv run --locked python research/signals/L0/claude/b49a/run_b49a.py` (about a minute).
Aggregates only: no price level, no cost parameter, no trade ledger.

## Rulings (written before any result was computed)

1. **Machine reused unchanged.** Calendars, the 21 clocks, windows W1-W4, the 12 instruments,
   cells (972), per-event gross and unnetted cost, the walk-forward split (training for test year
   Y = valid events whose exit session is before 1 January Y; an event trades in the year of its
   entry session), the OPS-1 footprint, the netted book ledger (orders of one contract at one
   minute netted before cost), and the book statistics (`period_stats`: Sharpe x sqrt(252), NW t
   of the daily net at lag 10, a year positive when its summed net > 0) all come from the frozen
   module. CLOCKWF-1 is first recomputed with the frozen `run_machine` (primary lag) and must
   reproduce 0.5792 (2013-2018) and 1.0405 (2019-2024) exactly, or the run stops.
2. **Cells of a clock (K).** For clock c and test year Y, K_c = the cells of c with at least 30
   training events and a finite training t (s_k > 0).
3. **Training mean and its error.** Direction d_k = sign of the training mean gross (long when
   >= 0, the frozen ruling 5); directional net x = d_k x gross - cost per event; m_k = mean(x);
   s_k = Newey-West standard error of the mean with the automatic lag floor(4 (n/100)^(2/9))
   (the `desk_cost.nw_t` estimator, so t_k = m_k / s_k equals the frozen training t).
4. **James-Stein factor.** B_c = max(0, 1 - (K - 2) / sum_k t_k^2) over all K cells of the clock
   (cells with m_k <= 0 and cells failing the halves rule included in the sum). The estimator is
   defined for K >= 3; a clock with K = 1 or 2 holds nothing (the formula would give B_c >= 1,
   no shrinkage). The count of such clock-years is reported.
5. **Which cells get weight, and the sign.** A cell gets a weight only when B_c > 0, the shrunk
   mean B_c m_k > 0, and the directional-net means of the two training halves (first floor(n/2)
   events, rest; the frozen split) have the same sign (with m_k > 0 this means both > 0). The
   position's sign is the direction d_k ("sign included"). A cell with m_k < 0 is not traded
   short: reversing the direction gives a training mean net of -(|mean gross| + cost) < 0, never
   better than zero. Raw weight u_k = B_c m_k / s_k^2.
6. **One unit of training risk per clock.** The clock's training per-event net is
   sum_k u_k x_k,e over the clock's events on which at least one weighted cell has a training
   event (a cell without one contributes 0 on that event); u is divided by its sample sd (ddof 1),
   so the clock's book has a training sd of one per event. With a single weighted cell this is
   the frozen weight 1 / sd.
7. **Equal risk across clocks, one scale a year.** In the test year, clock c's exposure at a time
   = sum over its weighted cells of |w_k| x the number of that cell's test events open then
   (summed absolute DV01; each cell's legs sum to one unit, pairs 0.5 + 0.5). r_Y = min over
   clocks of 1 / (maximum exposure); every weight is multiplied by r_Y, so every clock has the
   same training risk and none holds more than one USD 3k unit of summed absolute DV01. With one
   cell per clock this is exactly the frozen `size_year` (sd / conc rule; tested).
8. **Pass (batch rule).** Sharpe >= 0.68 on 2013-2018 (CLOCKWF-1 0.58 + 0.10) and >= 1.19 on
   2019-2024 (1.04 + 0.15), NW t (lag 10, daily net) >= 2.5 on 2019-2024. "Both builds agree" is
   judged at reconciliation with screen B. No placebo (the card does not ask for one).
9. **Reported beside it:** for both books, Sharpe, NW t and years positive per period; the
   average number of weighted cells per clock (over clock-years that hold something, and over all
   21 clocks x years); clock-years holding something; mean B_c; daily correlation of the two
   books.
10. **Seal.** Test years 2013-2024 only. Inputs are loaded through the frozen `load_inputs` with
    its default configuration (public readers, sample `recent`, every input cut and guarded at
    2024-12-31). Any test year after 2024 is refused before anything is read, and there is no
    post-pass read: the clock family's 2025-2026 is spent.

## Results (computed after the rulings above)

CLOCKWF-1 reproduced exactly by the frozen `run_machine`: 0.5792 (2013-2018), 1.0405 (2019-2024).
Every input's latest loaded date is 2024-12-31 or earlier (`seal` in `results.json`).

| book | period | Sharpe | NW t (lag 10) | years > 0 | weighted cells per holding clock | per clock, all 21 | clock-years holding |
|---|---|---:|---:|---:|---:|---:|---:|
| CLOCKEB-1 | 2013-2018 | 0.45 | 1.13 | 5/6 | 20.9 | 12.6 | 76/126 |
| CLOCKEB-1 | 2019-2024 | 0.72 | 1.88 | 5/6 | 19.5 | 14.7 | 95/126 |
| CLOCKWF-1 | 2013-2018 | 0.58 | 1.59 | 5/6 | 1 | 0.51 | 64/126 |
| CLOCKWF-1 | 2019-2024 | 1.04 | 2.75 | 6/6 | 1 | 0.61 | 77/126 |

Daily correlation of the two books: 0.70 (2013-2018), 0.76 (2019-2024). Clocks with K >= 3: on
average 43-46 cells each; no clock-year had K = 1 or 2. Mean B_c 0.30 in both periods; B_c = 0 in
28 (2013-2018) and 27 (2019-2024) clock-years.

By year, Sharpe CLOCKEB-1 / CLOCKWF-1: 2013 0.22 / -0.02, 2014 2.98 / 0.80, 2015 0.24 / 0.15,
2016 0.55 / 1.36, 2017 -0.24 / 0.41, 2018 0.46 / 0.93, 2019 0.88 / 1.46, 2020 3.04 / 2.62,
2021 0.16 / 0.83, 2022 -0.26 / 0.69, 2023 0.52 / 0.26, 2024 1.82 / 0.78.

**Verdict (this build): fail.** All three gates fail: 2013-2018 Sharpe 0.45 < 0.68; 2019-2024
Sharpe 0.72 < 1.19; NW t 1.88 < 2.5. The empirical-Bayes book is worse than the argmax book it was
meant to improve in both periods. Agreement with screen B is judged at reconciliation.

## Reading

- Within one clock B_c multiplies every weight by the same number, and the clock is then scaled to
  one unit of training risk, so the shrinkage changes nothing inside a clock. It acts only as an
  on/off switch per clock (B_c = 0 or not). The weights inside a clock are inverse-variance
  weights over every cell with a positive training mean and agreeing halves: about 20 of about 45
  cells.
- Those 20 cells largely overlap (one window on ZT, ZF, ZN, TN, ZB, UB, and pairs and
  pack on the same events), so the book spreads one clock's risk over correlated, weaker cells
  instead of concentrating it on the cell with the highest training t. On these data that costs
  about 0.1 Sharpe on 2013-2018 and 0.3 on 2019-2024.
- The JS gate opens more clocks than the t >= 2.5 gate (95 against 77 clock-years in 2019-2024);
  the extra clocks did not add return.
