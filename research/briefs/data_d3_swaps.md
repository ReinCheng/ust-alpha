# Brief D3: a swap curve and swap spreads from futures we already hold (Codex)

Context: `research/data/DATA_WISHLIST_2026-12-06.md` (swap spreads are a top gap; no Bloomberg).
We hold Databento 1-minute and daily bars for SR3 (3-month SOFR futures, 2018+), GE (Eurodollar,
2010-2023), Eris SOFR swap futures and the listed Treasury-Eris spread roots (ETU, EWV, EBN, EYT
and related; thin, 2018+). Read `AGENTS.md`, `CONTRIBUTING.md` 2a, `docs/DATA_LAYOUT.md`,
`docs/DATA_PLAN_STANDARD.md` (Eris rows), `src/ustalpha/data/store.py`, `src/ustalpha/data/gsw.py`
and `research/data_reports/gsw_curve.md` first. Also read `research/briefs/data_free_build.md`,
"Common rules" (they apply here, except that no fetching is needed).

Paths: `src/ustalpha/data/swaps.py`, `scripts/build_swap_curve.py`, `tests/data/test_swaps*.py`,
`research/data_reports/swap_curve.md`, `data/swaps/` (output, never committed).

1. **Inventory.** For every Eris, Treasury-Eris and SR3/GE root on disk: which contracts, dates,
   bars per day, open interest where `statistics` has it. Find the instrument definitions (CME
   contract specs; cite URLs) and state what each Eris and spread price means in rate terms.
2. **SOFR (and pre-2018 Eurodollar/LIBOR) par swap curve, daily at the 15:00 New York mark and
   at the settlement where available:** strip the quarterly futures (rate = 100 - price), chain the
   forwards into discount factors, and compute par swap rates at 2, 3, 5, 7, 10 years where the
   strip is liquid enough (state the cutoff by open interest or volume). State how the convexity
   adjustment is handled (a documented simple model or none, with the size of the bias shown).
   Keep LIBOR-based (GE) and SOFR-based (SR3) curves separate and flag the switch.
3. **Swap spreads.** Swap rate minus the Treasury yield at the same tenor from GSW
   (`ustalpha.data.gsw`) and, separately, from the CME futures implied yields where we have them.
   Compare the result with the Eris-implied and the listed Treasury-Eris spread prices on days both
   trade; report the gap distribution. Say which version a study should use and why.
4. **Checks:** compare a few dates with public reference levels (cite them: e.g. the NY Fed or ISDA
   public pages, news, or academic papers on swap spreads turning negative in 2015 and 2020);
   plausibility of the 10-year spread sign through 2015-2020.
5. Reader `ustalpha.data.swaps` with typed functions (for example `par_swap(tenors, start, end)`,
   `swap_spread(tenors, ...)`), each value with the time it was first knowable.

Never place orders, never touch credentials or `data/private/`. Do not commit; run
`make format && make check` before finishing. Report: what was built, caveats, how good the
approximation is.
