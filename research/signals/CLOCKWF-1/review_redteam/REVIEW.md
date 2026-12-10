# CLOCKWF-1 red-team code review (hostile audit)

Claude (red team), 2026-12-10. Target: `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`,
sha256 `8a0b623d...` (verified), not modified. Record read: `research/signals/CLOCKWF-1/FINAL.md`,
`research/signals/L0/batch_2026-12-09_b42_breadth.md`, `research/signals/L0/claude/b42_recon/RECON.md`.
Method: the `quant-code-review` scanner (46 leads, 0 parse errors; every lead traced), a line-by-line
read of the data path from the readers to the daily ledger, and recomputations. Aggregates only; no
price level and no cost parameter.

Files in this folder (nothing committed, nothing written next to the frozen script):
- `redteam.py` imports the frozen module unchanged, redirects its output folder here and reruns the
  book with one change at a time. Outputs: `redteam_2013_2024.json` and `redteam_postpass.json`.
- `reconcile_cells.py` recomputes two held cells per event, independently of the frozen code.
- `test_redteam.py` holds two synthetic tests that pin the calendar findings (both pass, which
  confirms the behaviour described).

**2025-2026 data was read again**, only to re-verify and decompose the post-pass numbers that had
already been read (`redteam.py --post-pass`, no placebo). Nothing else after 2024 was read.

## Verdict

**No blocker.** I found no future price in any window, no test-year data in training, selection or
sign, no free fill, and no cost-accounting error. The machine reproduces both recorded results
exactly: my ledger differs from the frozen ledger by 0 at most, with 2019-2024 Sharpe 1.0405 and
2025-2026 Sharpe 1.2527.

Two majors lower the 2019-2024 number, and a third weakens the claim that the book adds breadth
beyond month-end. The 2025-2026 read holds up under every check here: the range is 1.06-1.60, and
1.16-1.27 excluding the stress case of one tick of slippage per release-minute order.

| # | severity | finding | 2019-2024 Sharpe (1.04) | 2025-2026 Sharpe (1.25) |
|---|---|---|---|---|
| M1 | major | Vendor data holes in 2020 date seven held events with hindsight | 0.91 if those events are dropped (2020: 2.62 -> 1.92) | none (no holes) |
| M2 | major | The "ex-month-end" book still carries month-end exposure | strict ex-month-end 0.80 (t 2.18, 5/6 years) vs 1.09 reported | strict 1.60: not month-end driven |
| M3 | major | 2019-2024 is not an unseen-years test: forks and the menu were chosen with knowledge of 2013-2024 | fork envelope 0.37-1.04, all four forks resolved upward | unaffected (lag-10 variant 1.30) |
| M4 | major (assumption) | Release-minute orders are charged the flat desk rate | 0.92 at +0.5 tick, 0.79 at +1 tick | 1.16 at +0.5 tick, 1.06 at +1 tick |
| m1 | minor | The last loaded session is always flagged as a month-end | none (2024-12-31 is a real one) | +0.002: fixing it gives 1.255 |
| m2 | minor | The designer had seen 2025-2026 sleeve results before writing the card | - | not quantifiable; see M2 |
| m3 | minor | The post-pass training used OPS-1's protected 2024 buyback footprint | none for CLOCKWF | none for CLOCKWF; OPS-1 hygiene |
| m4 | minor (conservative) | Costs are charged at the 3k rate, not at each order's actual size | 1.054 at actual size | 1.272 at actual size |
| m5 | minor | Calendar provenance: realised BLS dates, rule-based ISM and Conference Board dates | not material for held cells | not material for held cells |

A rough combined 2019-2024 figure under M1 and M4 at half a tick is about 0.8. That is still at or
above the 0.7 gate but below the headline 1.04. 2025-2026 stays at about 1.15-1.25.

## Majors

### M1. Vendor data holes date 2020 windows with hindsight

Where: `clockwf1_frozen.py:1253` (sessions are days with a ZN 15:00 mark), `:326-328` (month-end is
the last session of the month) and `:544-555` (windows counted in sessions).

The `rates_1m` panel has no bars in the 14:00 hour on 2020-02-27, 2020-02-28 (no bars 09:00-14:59)
or 2020-06-30 (bars stop at 10:10). The same holes are in `norm/v1/ohlcv-1m`, so they are vendor
gaps, not exchange closures. 2014-10-03 is the only other unexplained gap from 2010-07 on.

Effects:
- The master calendar skips these days, so February 2020's "month-end" is 02-26 and June 2020's is
  06-29. A trader on those dates would not have known.
- Session-counted windows (D-3, D-1, D+2) that cross the gap are shifted. One W4 window
  (5-year auction, 02-26) spans a three-day gap during the COVID rally.
- `test_redteam.py::test_vendor_hole_moves_month_end_and_session_counted_windows` pins the
  behaviour: month-end W1 becomes mark 02-21 to 02-25 instead of 02-25 to 02-27.

Held events affected (all in 2020): month_end/W1/ZF 2, quarter_end/W1/ZT 1,
fomc_minutes/W1/ZT/ZN 1, ism_mfg/W1/ZF 2, auc_5y/W4/ZT 1.

Effect of dropping these 7 events (`redteam_2013_2024.json` `drop_misdated_by_holes`):
- 2020: Sharpe 2.62 -> 1.92.
- 2019-2024: 1.04 -> 0.91 (NW t 2.75 -> 2.43; still 6/6 years).
- 2025-2026: no holes, no effect.

The true counterfactual cannot be priced, because the real 15:00 marks are missing. The real
windows fell in the same rally, so 0.91 is a bound, not an estimate.

Fix: build sessions from an exchange calendar, not from data presence. An event whose entry or exit
mark is missing should be untradable, not re-dated.

### M2. "Without the month-end cells" still holds month-end exposure

Where: the books at `:124-128` drop only the `month_end` clock.

- **ISM manufacturing W1:** the release is the first business day of the month, so W1 (mark D-3 to
  mark D-1) is mark ME-2 to mark ME in 100% of events (`ism_mfg_D_minus_1_is_month_end` = 1.0).
  ism_mfg/W1 (ZF or ZT) is held in every year from 2015 to 2026.
- **Late-month auctions:** the 2-, 5- and 7-year auctions fall in the last week. Their W3/W4 cells
  overlap the month's last three returns in 58-95% of events.
- **quarter_end:** these cells are month-end events by definition, and the reported ex-month-end
  book keeps them.

Strict check: drop every traded event whose holding interval overlaps mark ME-3 to mark ME, with
sizes unchanged.

| period | reported ex-month-end | strict ex-month-end | NW t | years > 0 |
|---|---:|---:|---:|---:|
| 2019-2024 | 1.09 | 0.80 | 2.18 | 5/6 (2022 -0.14) |
| 2013-2018 | 0.45 | 0.25 | 0.69 | 3/6 |
| 2025-2026 | 1.20 | **1.60** | 2.27 | 2/2 |

The headline Sharpe is unchanged. Only the "new breadth" claim is affected:
- In 2019-2024, about a quarter of the book's Sharpe is month-end flow under other clock names.
- In 2025-2026 the book did better without month-end, which strengthens the post-pass result.

### M3. 2019-2024 is not an unseen-years test

FINAL's evidence table says that in 2019-2024 the machine had seen "earlier years only". That is true
of the walk-forward machine, but not of the choices that built it.

**Forks.** RECON resolved four forks after both builds' 2013-2024 results were known, and each one
went in the direction that raised the 2019-2024 Sharpe:
- training lag: automatic instead of 10 (A 0.37 -> 0.99);
- sizing: A's rule instead of B's cap (0.87 -> 1.04);
- W2 end: B's (+0.04 to +0.09);
- OPS rule: B's (+0.02).

The envelope is 0.37-1.04, and the lag sweep spans 0.37-1.19. RECON discloses each fork.

**Menu.** The clocks, windows and instruments were drawn up by people who had already studied
2013-2024 for EOM-1, FOMC-1, AUC-1, PRE-1 and others.

**Consequence.** The placebo percentile (100) is conditional on the chosen rulings, so it does not
correct for this. The clean evidence is 2025-2026 (t 1.76-1.79), plus the fact that the lag-10
variant also passes there (1.30). This is already partly said in FINAL ("carries some selection").
The table should say "rulings and menu chosen on these years".

### M4. Release-minute orders are charged the flat desk rate (sensitivity; not proven wrong)

Where: costs are charged at `:850-858`; W2 exits at T-1 (`:834`) and W3 entries at T+1 (`:839`).

The bar labels are verified (`ts` = bar start). On 2013-2024 NFP and CPI days, the ZN bar starting at
T moves about 17 times the bar at T-2 (FOMC: about 12 times). So W2 really exits before the release
and W3 enters after it.

The desk table is one per-order cost for all times of day. Books are thinnest in the minute before
and the minute after a release. Extra slippage per order not at a 15:00 mark, in ticks converted to
yield bp with the GSW DV01:

| extra slippage | 2013-2018 | 2019-2024 | 2025-2026 |
|---|---:|---:|---:|
| none | 0.58 | 1.04 | 1.25 |
| 0.25 tick | 0.48 | 0.98 | 1.21 |
| 0.5 tick | 0.38 | 0.92 | 1.16 |
| 1 tick | 0.17 | 0.79 | 1.06 |

Whether the desk table already covers release-minute fills is an open question for the desk. The
forward ledger should record fills at T-1 and T+1 separately.

## Minors

- **m1. The last loaded session is always a month-end** (`:328`, `np.r_[..., True]`).
  - In the post-pass the last session is 2026-11-25. The data ends with the early close of 11-27,
    which has no mark, so 11-25 is treated as November's month-end; the real one is Monday 11-30.
  - `test_redteam.py::test_last_loaded_session_is_always_a_month_end` pins it.
  - Fixing it changes 2025-2026 from 1.253 to 1.255 (the dropped event lost money).
  - It also matters for the forward ledger: any run on data that ends mid-month invents a month-end.
- **m2. The designer had seen 2025-2026 sleeve results.** AGG-WF-1 had read 2025-2026 for the
  hand-built sleeves before the card was written: month-end holds and the settlement family decayed
  (SCOUT_BREADTH cites this). The read is unseen by the machine, but not entirely by whoever wrote
  the menu. The broad menu and the strict ex-month-end 1.60 limit the damage. Not quantifiable.
- **m3. OPS-1 footprint in the post-pass training.** `select_year` (`:706`) excludes the OPS-1
  footprint from test events only. Training for 2025 therefore includes 2024-05..2024-12 events on
  buyback days, OPS-1's protected footprint, in aggregate t statistics. This is no bias for
  CLOCKWF; flag it to the OPS-1 holdout owner. The first post-pass launch also loaded 2025-2026
  marks before it stopped on the calendar (Amendment 2), but no return was computed.
- **m4. Costs at the 3k rate are conservative.**
  - Charging each netted order at its actual size (3k x weight, same desk model) gives 0.875 times
    the charged cost in 2013-2024 and 0.831 times in 2025-2026.
  - With those costs the Sharpe is 1.054 (2019-2024) and 1.272 (2025-2026).
  - Costs are 13% of gross in 2013-2024 and 8.5% in 2025-2026, so the book is noise-bound, not
    cost-bound.
- **m5. Calendar provenance.**
  - **BLS:** the file holds archive (realised) release dates, including shutdown reschedules
    (2013-10-22 NFP; 2025-11-20 NFP; 2025-11-25 PPI; 2025-12-16 NFP). I did not check when each new
    date was announced. Among held cells, only ppi/W2/ZB (entry at D-1) could touch one, and that is
    at most one or two events.
  - **ISM and Conference Board:** dates come from rules, with 34 January rows marked uncertain. That
    adds noise, not look-ahead.
  - **FOMC:** unscheduled statements are excluded by the `kind == "statement"` filter (`:379`),
    which is correct. The scheduled 2020-03-18 meeting that was cancelled is absent (a trader would
    have held W1 into it), but fomc_statement was not held in 2020.
  - **Statement and minutes times:** 14:00 throughout 2013-2026; auction close times come from
    `closing_time_comp`.
- **Sizing note.** One scale per year, r_Y (`:746`), uses test-year concurrency and validity. That
  is calendar information, known in advance. A constant scale of 1/sd gives 0.87 (2019-2024) and 1.22
  (2025-2026). This is a disclosed ruling, not a leak.

## Checked and clean

**Training and selection**
- Training for year Y uses only events whose exit session is before 1 January Y (`:705-706`).
  - W4 events that start in December are traded in their entry year and never train that year.
  - W2 and W3 exits are D itself.
- Sign, eligibility (n >= 30, t >= 2.5, halves) and sd come from training only.
- Within a clock, a tie on t keeps the first cell found (`:714`).

**Window prices**
- W2 ends at the close of the bar starting at T-2, which is the price at T-1 (`:994`).
- W3 starts at the close of the first bar starting at or after T, which is the price at T+1
  (`:995`).
- W1 and W4 run between 15:00 marks, the close of the bar starting at 14:59 (`marks.py`).
- No window reads a price after its exit.

**Independent recomputation** (`reconcile_cells.py`, 2013-2024)
- ppi/W2/UB: the entry mark and the panel's T-1 close, recomputed with pandas, match on 175 events
  with a largest difference of 0.0 bp.
- month_end/W1/ZF: summed `long_ret_bp` matches on 175 events with a largest difference of
  6e-14 bp.

**Placebo**
- It runs through the identical `run_machine`: same bases, lag, footprints, sizing and costs.
- Only the clock dates and the books dropped differ (`:1333-1337`).

**Costs and rolls**
- Both orders of every round trip are charged.
- Each pair leg is charged on its own root at its own size, in training (`:627`) and in the ledger.
- Netting happens only on an identical (root, contract, minute) key (`:850`).
- Rolls inside a window cost two orders (`:577`, `:822-826`; the two orders net to zero when no
  roll occurs).
- Entries use the post-roll contract and exits the pre-roll contract, so there is no free fill.
- The red pack's re-forming cost follows `reform_fraction`.

**Returns**
- Missing marks give NaN, so the event is invalid rather than a zero return (`:518-519`, `:579`).
- A session where a root has no mark contributes 0 only because the next return spans it.
- DV01 comes from the GSW curve dated before entry.
- Pairs are 0.5/0.5 DV01 units.
- Daily marking is mark to mark; the release windows are booked on D.
- Sharpe uses sqrt(252) over every session, with flat days as 0. NW t uses lag 10 on daily net.

**Post-pass integrity**
- The script hash matches the post-pass output.
- No data, calendar or private cost file has been modified since the run (file times checked; the
  only newer private file is the capacity output).
- Rerunning now reproduces 1.2527 exactly.
- Amendment 2 is inert before 2025: the current script reproduces the 173e9015 build's 2013-2024
  output exactly.

**Bar labels**
- `ts` is the bar start: the release jump sits in the bar starting at T (see M4).
