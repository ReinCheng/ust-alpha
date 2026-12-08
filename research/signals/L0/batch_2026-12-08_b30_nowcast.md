# L0 batch 30: two new inputs, the inflation nowcast and CFTC legacy positions (pre-registration)

Written 2026-12-08 (pushed 14:09 New York; an earlier header gave 14:10 by mistake) by Claude, before any return of these cards was computed. The owner
approved two free downloads on 2026-12-08: the Cleveland Fed inflation-nowcast history and the CFTC
legacy Commitments of Traders files. Both close data gaps named in `research/STRATEGY_2026-12-08.md`
section 8: we hold no consensus forecasts, so no study could measure a CPI surprise, and CTACRD-1
(batch 26) was not run because the local COT table held open interest only.

## Inputs (local, never committed)

- `data/macro/clevelandfed_nowcast_releases.csv`, built by `scripts/extract_clevelandfed_nowcast.py`
  from the Cleveland Fed chart file: one row per target month and measure (CPI, core CPI, PCE, core
  PCE) with `release_date`, the actual month-over-month print `actual_pct` and the last nowcast
  vintage strictly before the release, `nowcast_pct`. The actual values equal the BLS first prints
  (five months checked by hand). Every CPI release date from 2013-09 to 2022-12 equals the BLS
  calendar `us_bls_0830.csv`; 2023-2024 dates come from the nowcast file alone (one per month).
  CPI releases with a nowcast: 64 in development (2013-09..2018-12), 48 in validation, 24 in recent.
- `data/cftc/cot_legacy_positions.csv`, built by `scripts/fetch_cftc_cot.py --from` the downloaded
  zips: legacy futures-only report, non-commercial, commercial and non-reportable long and short by
  market and report Tuesday. A report is used only from its release (Friday 15:30 New York, or the
  delayed date in `ustalpha.data.positioning.cot_release_date`).
- Extract `data/studies/l0b30/` (1-minute bars of ZT, ZF, ZN and ZB front contracts 2010-06-07 to
  2024-12-31, rolls, desk-v1 at USD 3k DV01, both tables above cut at 2024-12-31, the BLS and FOMC
  calendars). Nothing dated 2025-01-01 or later is in it (the shared seal).

## Common rules

- Windows (futures lane): development 2010-06-07..2018-12-31 (the nowcast cards start 2013-09),
  validation 2019-2022, recent 2023-2024, all read in one run and reported apart. L0 gates (PROCESS
  section 1) on development; book admission (batch 16) on development and validation; recent is
  reported as a third out-of-sample check.
- Clock: a "08:44 close" is the close of the 1-minute bar that starts 08:43 New York; the "15:00
  close" is the close of the bar that starts 14:59. Fill at the named close; no bar after the exit is
  read. Excluded release days: FOMC statement days, early closes (last bar before 15:00), roll days of
  the traded root, and days with a missing bar at entry or exit (counted and reported).
- P&L as in REL-1 (batch evt): price return of the front contract per USD 3k DV01, in bp of yield,
  minus desk-v1 for two orders a round trip. A card under 100 development trades is marked
  underpowered and cannot pass L0 on t alone (batch 23 rule); it can still be a book candidate.
- Surprise: `s_core = actual_pct - nowcast_pct` for core CPI, `s_head` the same for headline CPI
  (percentage points). A trade needs `|s_core| >= 0.05`.

## Cards

**N0 NOWCPI-0, is the nowcast surprise a usable stand-in for the consensus surprise? (diagnostic,
not a trade).** Regress ZN's 08:29-to-08:44 close-to-close return (bp of yield) on `s_core` and
`s_head` over CPI release days, per window, with HC1 errors. The stand-in is usable if, in
development, the `s_core` coefficient has the expected sign (yields up when core is hot) with
|t| >= 2, or the two together give R^2 >= 0.10. If it fails, N1 and N2 are still run and reported,
but a pass of either is flagged "proxy failed" and goes to review, not to admission.

**N1 NOWCPI-1, post-CPI drift in the direction of the core surprise.** Mechanism: investors who
trade off model forecasts rather than the headline reaction act over hours (a slow-diffusion
reading of post-announcement drift; no published result for this exact rule). H1 (`NOWCPI-1/H1/zn`):
on each CPI day with `|s_core| >= 0.05`, at the 08:44 close go short ZN if `s_core > 0` (hot core),
long if `s_core < 0`; exit at the 15:00 close. S1 (`NOWCPI-1/S1/next`): the same entry, exit at the
next session's 15:00 close. S2 (`NOWCPI-1/S2/zt`): H1 in ZT. Diagnostics: the headline surprise in
place of core; long and short sides apart; days on which ZN's 08:29-08:44 move agreed with the core
surprise versus disagreed; by year.

**N2 NOWCPI-2, the model disagrees with the first reaction.** Mechanism: the first 15 minutes price
the surprise against the consensus and the headline; when the nowcast says the core news ran the
other way, the move is partly noise and fades as the components are read. H1
(`NOWCPI-2/H1/fade`): CPI days with `|s_core| >= 0.05` on which ZN's 08:29-08:44 return has the
opposite sign to the yield move the core surprise implies (and is nonzero); at the 08:44 close trade
in the direction the core surprise implies, exit at the 15:00 close. S1 (`NOWCPI-2/S1/agree`): the
agreeing days, same direction rule (the complement). Expected 25-35 development trades:
underpowered by construction; a valid answer is "too few events".

**N3 NOWCPI-3, the nowcast predicts the direction of the surprise before the release.** Mechanism:
the Cleveland Fed nowcasts of headline CPI beat professional forecasts (Knotek and Zaman 2017,
Journal of Money, Credit and Banking), so when the nowcast is far above the recent trend the print
is more likely to come in hot. H1 (`NOWCPI-3/H1/pre`): at the 15:00 close of the session before each
CPI release, `g = nowcast_pct(head) - mean(actual_pct(head) of the three previous releases)`; if
`g >= 0.10` go short ZN, if `g <= -0.10` long; exit at the 15:00 close of the release day. S1
(`NOWCPI-3/S1/core`): the same with core CPI and threshold 0.05. Diagnostic: the correlation of `g`
with `s_head` (does the nowcast-minus-trend gap predict the surprise sign at all?).

**C1 CTACRD-1 H1, as pre-registered in batch 26 (`batch_2026-12-08_b26_scout.md`, card L3).** That
text is the binding rule, unchanged; this batch only supplies its input (non-commercial net position
as a share of open interest for "10-YEAR U.S. TREASURY NOTES - CHICAGO BOARD OF TRADE", CFTC code
043602, the same code across its name changes). No secondaries.

## Who screens what

Claude (background agent, `research/signals/L0/claude/b30/`, run id `claude-r0-20261208`) and Codex
(`research/signals/L0/codex/b30/`, run id `codex-r0-20261208`) screen every card independently from
this file and the extract. Each writes a run script, `results.json`, `trials.jsonl` and `REPORT.md`
(aggregates only, no prices or desk-cost parameters), with tests for the clock, the release-time rule
of both inputs and the trade direction. Where the file is silent, numbered rulings in REPORT.md
before any return is computed. Claude compares the two and writes the decision below.

## Results

Screeners: Claude (background agent, `claude/b30/`) and Antigravity (Gemini 4 Neon High, `agy/b30/`).
Codex was out of quota (until 2026-12-14), so Antigravity took its place. Antigravity's quota also
ran out after it had written its rulings and its complete run script but before running it; Claude
ran that script unchanged (recorded code hash `9bac51cf...`). The committed copy differs only in a
line-1 lint exemption and the default extract path (a local path removed). Its trial rows carry the
project's name for Antigravity runs, `gemini-r0-20261208`.

Each cell: trades, net bp/trade (t). Development t from Claude (iid per trade; C1 floored daily t);
the two implementations agree on every sign and on trade counts within 3, except N1 S1 (21 against 26: Claude also applies the exclusions to the exit session).

| card | development | validation | recent | Antigravity development |
|---|---|---|---|---|
| N1 H1 follow core surprise, ZN to 15:00 | 26, -1.12 (-2.01) | 35, +1.05 (1.09) | 11, +1.47 (0.84) | 26, -1.12 (-1.93) |
| N1 S1 hold to next session | 21, -0.15 (-0.18) | 33, +1.70 (1.07) | 11, -2.26 (-0.78) | 26, -0.73 (-0.84) |
| N1 S2 in ZT | 25, -0.23 (-0.65) | 35, +1.32 (1.59) | 11, +0.94 (0.59) | 25, -0.23 (-0.70) |
| N2 H1 model disagrees, fade | 5, -2.79 (-1.49) | 11, +2.26 (1.15) | 4, -1.43 (-0.37) | 5, -2.79 |
| N2 S1 model agrees | 20, -0.64 (-1.19) | 24, +0.49 (0.45) | 7, +3.12 (1.96) | 20, -0.64 (-1.70) |
| N3 H1 nowcast vs trend, pre-release | 32, -0.95 (-1.66) | 36, -2.54 (-1.97) | 14, +2.95 (1.17) | 35, -1.03 (-2.01) |
| N3 S1 core | 11, -1.23 (-1.20) | 23, -2.13 (-1.20) | 13, +0.13 (0.05) | 12, -1.42 (-1.66) |
| C1 CTACRD-1 H1 | 13, +2.69 (0.70) | 3, -56.34 (-1.77) | 2, +3.96 (0.15) | 11, +3.62 (1.48) |

**N0 (is the nowcast surprise a usable stand-in?): yes in development.** ZN's 08:29-08:44 yield move
on CPI days loads on the core surprise at +14.8 bp per percentage point (HC1 t 2.43), R^2 0.36 over
56 days (both implementations). It weakens after 2019 (validation core t -0.56 with headline t 1.94,
R^2 0.23; recent R^2 0.22): the two surprises correlate 0.87 and the headline carries the fit.

**Decision (Claude, 2026-12-08): every card is rejected at L0; none is a book candidate.** Every card
has fewer than 100 development trades (underpowered by construction, as the file expected).
- N1: the nowcast surprise moves the market in the first 15 minutes, but there is no drift after
  08:44 in its direction. Development is significantly the wrong way (t -2.0); the positive
  validation and recent means turn negative without their five best trades.
- N2: only 5 development days on which the model and the first reaction disagree. Too few events.
- N3: the premise fails. The nowcast-minus-trend gap does not predict the sign of the surprise
  (correlation -0.11 in development and validation, -0.38 in recent; sign hit rate 41-46%).
- C1 (CTACRD-1): 17 signals in 402 development Mondays; 98% of development net is 2016; the three
  validation trades (all 2022 longs) lose 169 bp together. Rejected.
- Daily correlation with EOM-1 below 0.07 for every card (irrelevant, nothing passes).

What the batch leaves: a free, real-time CPI-surprise series that explains a third of the first
15-minute ZN move in 2013-2018. It is an input for event sizing or for an intraday reaction model,
not a sleeve by itself. The legacy COT positions table is now held for any later card.
