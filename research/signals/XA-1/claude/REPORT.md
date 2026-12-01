# XA-1 study: Claude

## Round 1

Script `study.py` (reads only the extract and the public calendars), results `results.json`.

## (a) What I did

The pre-registration as written: dense day × minute grids of the rates targets (traded contract)
and leaders (the previous day's most traded outright); L-minute returns; β from the previous 20
days' non-overlapping L-minute clocks (OLS); gap g = β r_X − r_T; z over the gap's trailing 20-day
standard deviation; position sign(g) when |z| ≥ 2, entry at the next minute's open, one position at
a time, 13:59-14:30 skipped on FOMC days; desk cost on the rates future. No deviations.

**Data repair before the result.** The first run had no cross-asset bars for 2011 and 2013: those
raw files had been downloaded but never normalised (302 one-minute files in all, mostly options).
They were normalised, the extract rebuilt and every number below comes from the complete data. The
rates bars were unchanged (no duplicates). The same check found 4,760 unbuilt raw files of other
schemas (options statistics and definitions); their normalisation runs in the background.

## (b) Results (H1: ES → ZN, L 5, h 5, |z| ≥ 2; desk cost, USD 3k DV01 per order)

| | days | trades a day | gross per trade (t) | net per trade | daily net, t | USD a day |
|---|---|---|---|---|---|---|
| development 2010-06..2018 | 2,142 | 7.6 | +0.026 (5.5) | −0.029 | −0.218, t −5.87 | −653 |
| validation 2019..2022 | 1,001 | 8.5 | +0.011 (1.4) | −0.044 | −0.373, t −5.63 | −1,119 |

Kill criterion 1 fires: **H1 is rejected.** There is a gross edge (development t 5.5), but it is
half the desk round trip.

## (c) Versus the literature

Equity futures lead Treasuries by milliseconds (Dobrev and Schaumburg); at one to fifteen minutes
almost nothing is left. The **β = 0 contrast** (trading only against ZN's own 5-minute move) loses
almost the same (−0.032 per trade): the gross edge is mostly ZN's own short-term reversal, which
OFI-1 also found; the equity leader adds about 0.003 bp a trade.

## (d) Family, conditioners, placebo

- **Family** (ES, NQ, CL, GC, 6E, 6J × ZF, ZN, UB × L 1, 5, 15 × h 1, 5, 15 × |z| 1.5, 2.5 = 324
  cells): **none is positive in both development and validation.** Best development cell 6J → ZF,
  L 15, h 15, |z| 2.5 (t 1.33), validation t −1.62; Holm p 1.0, deflated Sharpe 0.0.
- **Placebo** (leader move of a random earlier day): −0.036 / −0.041 per trade, close to the cost.
- **By year**: negative in every year after 2010.
- **Conditioners** (two-sided, per trade): stocks and bonds moving together (positive β, 946
  trades) −0.002 vs −0.031 (t 1.48); releases, FOMC days, time of day and leader volatility no
  different.

## (e) Data problems

The missing 2011 and 2013 cross-asset files (fixed above). The leader's contract is chosen by the
previous day's volume, so the roll day itself uses the old contract for one day.

## (f) How far it can be pushed

Not with aggressive execution: the best leader-driven edges are a few thousandths of a bp a trade
after costs. The only robust piece is the rates futures' own 5-minute reversal (gross about
+0.02-0.03 bp a trade), which is half the round trip. It might pay as a passive-execution overlay
(posting against a sharp 5-minute move rather than crossing the spread), a design for the desk's
algo, not a stand-alone signal.

## (g) Plain-language explanation

We asked whether moves in stock, oil, gold and currency futures tell us where Treasury futures go
in the next minutes. They do not, beyond a trace: by the end of a minute, Treasury futures have
already absorbed the news. What is left is that a sharp 5-minute move in Treasury futures tends to
give back a little, about a quarter of a tick, while the round trip costs half a tick.
