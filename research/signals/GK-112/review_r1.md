# GK-112 · Round 1 review (Claude)

Four independent studies of the same pre-registration on the same extract (holdout absent):
`codex/`, `grok/`, `gemini/`, `claude/`. All four reach the same verdict: **reject the pre-registered
first-minute reversal.** The numbers agree to within the differences in conventions listed below.

## 1. Headline agreement (ZN, s = -z1, h = 30 min, 1 s delay, price bps per eligible event)

| study | dev n | dev gross | dev net | dev NW t | val net | val t | seen n | seen net |
|---|---|---|---|---|---|---|---|---|
| Codex | 465 | -3.18 | -5.39 | -3.83 | -3.22 | -1.07 | 39 | +6.73 |
| Gemini | 465 | -3.22 | -5.43 | -3.86 | -3.09 | -1.03 | 63 | +1.80 |
| Grok | 465 | -3.22 | -5.77 | -4.08 | -3.41 | -1.13 | 39 | +7.01 |
| Claude | 465 (420 non-zero) | -3.57* | -6.02* | -3.85 | -3.37* | -1.03 | 58 | +1.96 |

\* Claude averaged over the 420 mornings with a non-zero signal; per eligible event (-6.02 x 420/465)
it is -5.4, the same as the others. Differences in seen: Codex and Grok restart the 24-event scale
after the holdout gap (39 events), Gemini and Claude bridge across it (58-63 events). Grok's higher
cost comes from converting the tick cost at one 2025-26 reference price for every year.

All four: every root, every release type, both data eras, all volatility terciles have the wrong
sign for a reversal; the 08:30 placebo on non-release days is flat (gross +0.1 to +0.25 bps); no cell
of the 216-variant grid is positive after Holm; deflated Sharpe of the best cell 0.002-0.05.

## 2. What each study did well and badly

**Codex** (best overall; reference implementation)
- Well: exact pre-registration; HAC intervals; permutation tests; G0-G4 table with evidence; USD and
  yield units; displayed-depth capacity check; byte-for-byte reproducible outputs; trial ledger.
- Fix: exit includes the 1-second bar that *starts at* the deadline, i.e. trades up to 1 s after the
  exit time (small look-ahead; use bars starting strictly before). Kill criterion 4 is not
  "triggered" when the baseline is negative: it is not applicable. Report both per-event and
  per-trade means.

**Gemini** (very good; best data hygiene)
- Well: found the 2014-10-03 vendor gap (confirmed: Databento has 0 Treasury/STIR futures records
  that day while marking it available), the ZT tick change in 2019, the phantom Sunday session in
  the 1-minute panel, and unsorted panel rows; a causal zero-scale floor for ZT; development-fixed
  tercile cut points; extra sub-minute check.
- Fix: the claim that the 2015-03-06 payrolls "printed 1 minute late" is not established (I find
  the first 3-tick move at -2 s and the main move at +60 s; across all payroll/CPI mornings there is
  no clock offset in either data era). Kill criterion 4: not applicable, not triggered. Bridging the
  scale across the holdout gap uses 2023 moves for 2025 events: restart instead. "UB continuation
  merits study" is a post-hoc observation; treat it only under the protocol in section 4.

**Grok** (good analysis; did not finish cleanly)
- Well: separate entry per horizon (a late fill cannot leak into a shorter hold); synthetic boundary
  fixture; spot re-computation of the worst events from raw bars; clear deviation list.
- Fix: the run ended on a `/tmp` write and `make check` failed on lint in scratch files: delete or
  clean `_inspect.py`, `_probe2.py`, `_spot*.py`, `_summary.py`. Convert costs at each event's own
  price, not one 2025-26 reference price. Volatility terciles by `qcut` inside each window use that
  window's future distribution: use development-fixed cut points.

**Claude** (my own study)
- Fix: I bridged the scale across the holdout gap; I averaged over non-zero signals only; I applied
  the 2025-26 one-tick spread to ZT before 2019 although its tick was twice as large then; I did not
  drop the old TN code before 2016.

## 3. Conventions fixed for round 2 (all studies use them)

1. Data: `configs/data_quality.csv` now excludes 2014-10-03 (vendor gap) and treats TN before
   2016-01-12 as a different contract (the extract was rebuilt with it).
2. Exit = close of the last 1-second bar that starts strictly before the deadline; entry per horizon
   must fall before that horizon's exit.
3. Scale restarts after the holdout gap (no 2023 moves in 2025 scales); causal zero-scale floor of
   half a tick when the trailing median is zero.
4. Costs: one full quoted spread in ticks plus USD 2.50, converted at each event's own price, with the
   contract's tick size on that date (`instruments.parquet`, `min_price_increment`).
5. Means per eligible event (flats included) as the headline; per-trade means alongside.
6. Volatility terciles with cut points fixed on development.
7. Kill criterion 4 is "not applicable" when the delay-1 s mean is not positive.

## 4. Round 2 task (same for everyone)

The reversal is dead. The price paths show what the data does instead: the first-minute move
continues for 1-3 minutes and then stops. Round 2 has two parts:

A. Re-run the primary and secondary grid with the conventions above; confirm or overturn the
   rejection; fix the issues listed for you in section 2; `make check` must pass.

B. Propose ONE continuation design, fully specified (signal, entry, exit, sizing, cost, filters),
   chosen on the development window only. Report development and validation, but note that
   validation was already seen by all four researchers in round 1, so it is not clean evidence.
   Give your design a falsifiable kill list. Claude will merge the four proposals into a single new
   pre-registration (GK-112C) whose only confirmation is the untouched holdout
   (2024-01-01..2025-07-31) plus releases after 2026-11-20, run once by Claude. Do not search more
   than 50 continuation variants and count every one.
