# L0 batch 50 screen J (Claude, run `claude-r1-20261210`): FEDALIGN-1

Second independent build of FEDALIGN-1 (card 1 of `research/signals/L0/batch_2026-12-10_b50_advisers2.md`,
with that file's "Common rules" and those of `batch_2026-12-08_b31_clocks.md`). Screen I's folder
was not read. Text extraction follows the batch 46 rule as written in `claude/b46n/REPORT.md`; the
STIR pack and FOMC timing conventions follow the rulings of `claude/b49f/REPORT.md`; all code here
is new. Script `run_b50j.py`, tests `test_run_b50j.py`, aggregates in `results.json`, trial rows in
`trials.jsonl`. Aggregates only: no price level, no trade ledger, no cost parameter.

## Part 1. Rulings (written 2026-12-10 before any return was computed)

The card and the common rules are silent on the points below. Each ruling was fixed and saved
before the script loaded any price.

### Common

- **C1. Seal.** The default run reads nothing dated 2025-01-01 or later. Speech table: lines whose
  date field is after 2024-12-31 are dropped before the CSV is parsed (the `# source` first line is
  skipped) and only the kept rows' pages are opened. 1-minute bars: partitions of years up to 2024
  only, filtered on `session_date`; STIR strip read with an exclusive end of 2025-01-01; GSW curve,
  `rolls_volume`, FOMC and release calendars cut at 2024-12-31. Every input passes a guard that
  raises on a later row and records the latest date loaded; a test asserts it is before 2025-01-01.
  `--post-pass-read` (the batch's single frozen read after a pass) is refused unless `results.json`
  records `h1_pass: true` (H1 passes L0, batch 16 admission with the CLOCKWF-1 correlation, and
  recent net > 0) and no post-pass file exists; it would load to 2026-11-30 and report
  2025-01-01..2026-11-30 only, in `results_postpass.json`. It was not run.
- **C2. Windows.** By the New York date of t0 (the item's session): development 2010-06-07..2018-12-31,
  validation 2019-2022, recent 2023-2024; one run, reported apart.
- **C3. Clock and prices.** Sessions = dates with a 15:00 mark of the ZN front. The 15:00 mark of a
  contract on session d = close of its last 1-minute bar starting 14:00-14:59 New York on d (the
  library convention). A price "at T" = close of the contract's last bar starting in [T - 15 min, T)
  (bars are labelled by start; the last trade before T); none → missing.
- **C4. Contracts.** ZT and ZN legs use `front_id` of `ref/v1/rolls_volume.parquet` for the item's
  session; entry, marks and exit use that one contract (no return across a roll). A leg without its
  exit mark drops the trade (counted); a trade whose exit session lies after the last session of
  the run is not taken (counted).
- **C5. Units.** P&L in bp of yield per USD 3k DV01 per leg: side x (price change, points) x 100 /
  `dv01_bp` (`ustalpha.risk.dv01.futures_dv01_bp_series`, GSW curve strictly before the session) of
  the item's session. A 2s10s trade is two legs of 3k DV01 each (DV01-neutral); the trade's P&L is
  the sum of its legs.
- **C6. Costs.** Net = gross minus the desk-v1 round trip at 3k for each leg (`ustalpha.eval.desk_cost`;
  never printed). Stress = gross minus one tick per side per leg plus USD 1.25 per contract per side
  (exchange fees), at the entry `dv01_bp` and contract face. Gross / round trip = mean gross per trade
  over the mean round trip (both legs) of the same trades.
- **C7. Daily ledger.** Each leg is marked to market at every 15:00 mark of its contract from the
  first marked session (the item's session when the entry time is at or before 15:00 New York, else
  the next) to the exit session; a missing intermediate mark rolls into the next. The entry orders'
  cost is booked on the first marked session, the exit orders' cost on the exit session. A trade
  belongs to the window of its item's session. A window's daily series covers every session from the
  window's first to its last session or the last exit of its trades, whichever is later; flat = 0.
  Overlapping trades are all kept (each with its own ledger).
- **C8. Statistics.** Floored daily t = mean / max(iid, Newey-West lag 10, lag 21 SE) of the daily
  net series (batch 31 ruling 20). Sharpe = daily mean / sd x sqrt(252).
- **C9. L0 gates (development).** Floored t >= 2; mean net per trade > 0 in at least 2 of the
  sub-periods 2010-12, 2013-15, 2016-18 (by item year; a sub-period without trades is not positive);
  gross >= 3x the round trip; validation MDE = 2 x sd(net per trade, development) / sqrt(4 x
  development trades per year) <= the development mean net; fewer than 100 development trades =
  underpowered (cannot pass).
- **C10. Batch 16 admission and recent.** Net > 0 in development and validation; development floored
  t >= 1; daily mean without the five best days > 0 in development and validation; no item year above
  40% of development net or 60% of validation net; daily correlation with CLOCKWF-1's 2019-2024 book
  below 0.3; plus recent net > 0.
- **C11. CLOCKWF-1 book.** The frozen module `b42_recon/clockwf1_frozen.py` (sha256 checked) is
  imported unchanged and run with test years 2019-2024, primary training lag, full book. Correlation
  = Pearson of its daily net with the arm's daily net (trades of items 2019-2024, flat = 0) on the
  frozen machine's 2019-2024 sessions (an arm P&L on a date outside that calendar is dropped).
- **C12. Holm.** Within the card over H1, S1, S2, S3, two-sided normal p of the floored daily t, per
  window. H1 decides. Diagnostics D1 and X1 are reported and logged, never in Holm.

### FEDALIGN-1

- **F1. Items.** Rows of `fed_board_speeches.csv` with kind speech or testimony, role Governor, Vice
  Chair or Vice Chair for Supervision (not Chair, not Staff), `time_usable` True, `prerecorded`
  False, `in_blackout` False; t0 = `ts_utc`; New York time of t0 in 08:00..14:30 inclusive; the New
  York date a session (C3).
- **F2. Release filter.** An item is dropped when 08:30, 10:00 or 14:00 New York of its date, or an
  FOMC statement (every row of `configs/calendars/fomc_events.csv`, scheduled or not, at
  `statement_et`), lies in [t0 - 10 min, t0 + 35 min] inclusive. The three clock minutes are treated
  as release minutes on every session because the release calendars on disk do not cover every
  08:30 and 10:00 release (jobless claims, GDP, retail sales, housing, sentiment) nor every 14:00
  release (FOMC minutes, Beige Book, Treasury statement); this drops t0 in 08:00-08:40, 09:25-10:10
  and 13:25-14:10. Diagnostic **X1** (reported, never decides) instead uses only the dated releases
  on disk: the BLS 08:30 file, the 10:00 file, FOMC minutes at 14:00 (`fomc_dates.csv`) and the FOMC
  statements.
- **F3. Text.** As batch 46 rule T2 (b46n ruling S3): the HTML page of the item's url
  (`raw/pages/<kind>/<file>`); the body is the article column (`div#article`, the first
  `col-xs-12 col-sm-8 col-md-8` block that is not the heading block); footnote paragraphs (containing
  "Return to text") and superscript footnote markers are removed; the text stops at a short line
  starting "Reference" or "Related Content". If the body has under 500 characters the item's PDF
  (`raw/pdf/<kind>/<file>.pdf`) is read with pypdf instead. Whitespace is collapsed; no other
  cleaning. A row without a url or any text has no text.
- **F4. Chair reference.** The latest row with role Chair (speech or testimony; any time of day,
  blackout and prerecorded included, since the text was public) by the sitting Chair at t0, with
  text and `ts_utc` strictly before t0. The sitting Chair is taken from the public terms (Bernanke to
  2014-01-31, Yellen 2014-02-03..2018-02-03, Powell from 2018-02-05; Powell's 2022 pro tempore
  period counts as Powell). Without such a row the item is not scored (this drops the first weeks
  of each new Chair, until the new Chair's first Board speech or testimony).
- **F5. TF-IDF.** `sklearn` `TfidfVectorizer(ngram_range=(1, 2), stop_words="english",
  sublinear_tf=True)`, other settings default (lower case, tokens of two or more word characters,
  smoothed idf, l2 norm, min_df 1). One fit per calendar year Y on the corpus of every Board speech
  and testimony on file (all roles, Chair and staff included, any time of day) with text and `ts_utc`
  before 1 January Y 00:00 New York; reading "items" as the document population, since idf is a
  property of the documents and the time and release filters are trading filters. a = cosine
  similarity of the item's and the reference's vectors under the year-Y fit (dot product of the
  l2-normalised vectors). The table starts 2010-01-03, so no 2010 item can be scored (no earlier
  year): the first scored items are from 2011. Diagnostic **D1** (reported, never decides): the same
  with the corpus restricted to the card's items (F1 and F2) released before the year.
- **F6. Aligned.** a strictly above the median a of the previous 40 scored items (items with an a,
  t0 strictly earlier, traded or not); fewer than 40 → not traded.
- **F7. Move.** The front-year pack = quarterly forward positions 1-4 (`ustalpha.screen.marks.pack_legs`)
  of the latest strip trade date strictly before the session, Eurodollar (GE) through 2022-06-06 and
  SR3 after (`STIR_SWITCH`). dR = the mean over the four legs of the rate change -(p(t0 + 30m) -
  p(t0 - 5m)) x 100, in bp, prices by C3: only bars starting before t0 + 30 min are used. All four
  legs are required.
- **F8. Size.** Trade only if |dR| >= the median |dR| of the previous 40 items with a finite dR (t0
  strictly earlier, scored or not); fewer than 40 → not traded; dR = 0 is not traded.
- **F9. Trade.** Direction = sign(dR) if aligned, -sign(dR) if not. Direction +1 = flattener (short
  ZT, long ZN), -1 = steepener (long ZT, short ZN), USD 3k DV01 per leg. Entry at p(t0 + 31 min) (C3:
  at the latest the close of the bar starting at t0 + 30 min, after the move window). Exit at the
  15:00 mark of the third session after the item's session. S3: exit at the same session's 15:00
  mark; S3 takes only items with t0 + 31 min at or before 14:59 (others not taken, counted).
- **F10. Arms.** H1; S1 aligned items only; S2 not-aligned items only (S1 and S2 split H1's trades);
  S3 same-day exit; D1 and X1 diagnostics (F5, F2). Side for long/short reporting: +1 = flattener.

Public-time summary: a text is public at its `ts_utc` (the cover embargo time); the Chair reference
is released strictly before t0; the TF-IDF fit uses only documents of earlier calendar years; the
alignment and size thresholds use only strictly earlier items; dR ends at t0 + 30 min and the entry
is at t0 + 31 min; the pack's contracts come from the strip of the previous trade date (calendar
facts); `dv01_bp` uses the GSW curve before the session. The CLOCKWF-1 book is the frozen machine's
own 2019-2024 output.

## Part 2. Results (run after Part 1 was saved)

One sealed run (code sha256 in `results.json`); nothing in the code or rulings changed after it.
Seal record: latest date loaded 2024-12-31 for every input (speech table 2024-12-03); CLOCKWF-1's
2019-2024 book recomputed with the frozen functions: Sharpe 1.05 on 1,498 sessions. Sessions:
3,640 (2010-06-08..2024-12-31).

Cells: bp of yield per trade, both legs summed (USD 3k DV01 per leg); net at desk-v1 3k per leg;
t = floored daily t; stress = one tick per side per leg plus USD 1.25 per contract per side;
"aligned n (net)" = traded items classed aligned, with their mean net; mean a = mean alignment of
the traded items.

| arm | window | trades | gross | net | t | stress net | stress t | gross/RT | aligned n (net) | not aligned n (net) | mean a |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|
| H1 | development | 32 | 0.29 | 0.20 | 0.30 | -0.64 | -0.94 | 3.24 | 12 (0.36) | 20 (0.11) | 0.068 |
| H1 | validation | 51 | 0.24 | 0.14 | 0.14 | -0.71 | -0.68 | 2.61 | 26 (0.01) | 25 (0.28) | 0.069 |
| H1 | recent | 41 | 0.16 | 0.07 | 0.05 | -0.92 | -0.73 | 1.75 | 22 (0.32) | 19 (-0.22) | 0.064 |
| S1 | development | 12 | 0.45 | 0.36 | 0.38 | -0.49 | -0.50 | 5.02 | 12 (0.36) | 0 (n/a) | 0.108 |
| S1 | validation | 26 | 0.11 | 0.01 | 0.01 | -0.82 | -0.77 | 1.17 | 26 (0.01) | 0 (n/a) | 0.098 |
| S1 | recent | 22 | 0.41 | 0.32 | 0.18 | -0.67 | -0.39 | 4.51 | 22 (0.32) | 0 (n/a) | 0.097 |
| S2 | development | 20 | 0.20 | 0.11 | 0.12 | -0.74 | -0.80 | 2.18 | 0 (n/a) | 20 (0.11) | 0.044 |
| S2 | validation | 25 | 0.37 | 0.28 | 0.17 | -0.59 | -0.35 | 4.10 | 0 (n/a) | 25 (0.28) | 0.038 |
| S2 | recent | 19 | -0.13 | -0.22 | -0.13 | -1.21 | -0.69 | -1.45 | 0 (n/a) | 19 (-0.22) | 0.027 |
| S3 | development | 30 | 0.07 | -0.02 | -0.11 | -0.87 | -3.17 | 0.77 | 12 (-0.30) | 18 (0.17) | 0.069 |
| S3 | validation | 51 | -0.05 | -0.14 | -0.60 | -0.99 | -3.50 | -0.54 | 26 (0.18) | 25 (-0.48) | 0.069 |
| S3 | recent | 40 | 0.16 | 0.07 | 0.23 | -0.91 | -2.52 | 1.82 | 22 (-0.29) | 18 (0.52) | 0.065 |
| D1 | development | 32 | 0.29 | 0.20 | 0.30 | -0.64 | -0.94 | 3.24 | 12 (0.36) | 20 (0.11) | 0.118 |
| D1 | validation | 51 | -0.09 | -0.18 | -0.17 | -1.04 | -0.97 | -1.04 | 26 (-0.31) | 25 (-0.06) | 0.104 |
| D1 | recent | 41 | 0.40 | 0.31 | 0.25 | -0.67 | -0.53 | 4.47 | 22 (0.55) | 19 (0.04) | 0.092 |
| X1 | development | 68 | 0.57 | 0.48 | 0.91 | -0.36 | -0.68 | 6.28 | 28 (1.16) | 40 (-0.00) | 0.074 |
| X1 | validation | 76 | 0.15 | 0.06 | 0.07 | -0.78 | -0.95 | 1.66 | 40 (-0.41) | 36 (0.58) | 0.067 |
| X1 | recent | 55 | 1.27 | 1.18 | 0.92 | 0.19 | 0.15 | 14.10 | 36 (0.21) | 19 (3.02) | 0.062 |

| arm | dev sub-periods 2010-12 / 2013-15 / 2016-18 | val MDE | L0 | batch 16 | recent net > 0 | Holm p (dev) | corr CLOCKWF-1 |
|---|---|---:|---|---|---|---:|---:|
| H1 | n/a / -0.19 / 0.33 | 2.04 | fail | fail | yes | 1.00 | 0.06 |
| S1 | n/a / n/a / 0.36 | 2.86 | fail | fail | yes | 1.00 | 0.07 |
| S2 | n/a / -0.19 / 0.30 | 2.83 | fail | fail | no | 1.00 | 0.02 |
| S3 | n/a / -0.18 / 0.03 | 0.59 | fail | fail | yes | 1.00 | 0.09 |
| D1 | n/a / -0.19 / 0.33 | 2.04 | fail | fail | yes | not in family | 0.05 |
| X1 | n/a / 0.37 / 0.55 | 1.59 | fail | fail | yes | not in family | 0.05 |

Batch 16 admission fails for every arm on the same checks: development t < 1, the daily mean
without the five best days is negative in development and validation, and single years carry more
than 40% / 60% of the window net. Holm p is 1.00 for every arm in every window.

### Items (H1 rule; development / validation / recent)

| step | development | validation | recent |
|---|---:|---:|---:|
| Governor, Vice Chair, VCS speech or testimony | 316 | 218 | 192 |
| not prerecorded, outside blackout | 294 | 209 | 179 |
| t0 08:00-14:30, on a session | 196 | 154 | 115 |
| release filter (clock + FOMC statements) | 120 | 97 | 84 |
| scored (text, sitting-Chair reference, earlier-year fit) | 115 | 97 | 84 |
| past the 40-item alignment burn-in | 75 | 97 | 84 |
| of which aligned | 28 | 48 | 41 |
| valid dR, past the 40-item size burn-in | 73 | 89 | 84 |
| signals (scored, past burn-in, size passed) | 32 | 51 | 41 |
| signals aligned / not aligned | 12 / 20 | 26 / 25 | 22 / 19 |
| traded (H1) | 32 | 51 | 41 |

- Mean alignment a of scored items: 0.076 / 0.077 / 0.056 (median 0.066 / 0.058 / 0.035); of
  traded items 0.068 / 0.069 / 0.064. Median age of the Chair reference: 14 / 10 / 22 days.
  Median |dR|: 0.25 / 0.38 / 0.63 bp (the pre-2022 Eurodollar pack moves in quarter-bp steps, so
  many 35-minute windows show zero or one tick).
- Text: 1,053 of 1,056 rows from the HTML body, one from the PDF, two without a url (no text). Every
  item had a sitting-Chair reference; the five unscored development items are from 2010, which
  cannot be scored (no earlier year to fit on; ruling F5).
- D1 (items-only corpus) classes 97.7% of H1 items the same way; its development trades are
  identical to H1's, validation turns negative (-0.18 bp).
- X1 (dated releases only) keeps 189 / 145 / 112 items and trades 68 / 76 / 55: development +0.48 bp
  net (t 0.91), validation +0.06, recent +1.18 (t 0.92); still far below the gates and not in Holm.

## Verdict

**FEDALIGN-1 fails at L0 in this build; no arm is a book candidate; `h1_pass` is false, so the
post-pass read is refused.** H1 has 32 development trades (underpowered: the 2010 items cannot be
scored, the 40-item burn-ins consume 2011-2013, and the release clock removes about 40% of the
items), net +0.20 bp a trade with t 0.30; the sign is negative in 2013-15 and there are no trades in
2010-12; the validation MDE (2.0 bp) is ten times the development mean. Gross is 3.2x the desk
round trip in development but 2.6x and 1.8x later, and every arm loses under the one-tick stress
(the 2s10s trade crosses two spreads). The alignment split carries no stable sign: aligned items
beat not-aligned items in development and recent but lose to them in validation (S1 +0.01 vs S2
+0.28 bp). Correlation with CLOCKWF-1's 2019-2024 book is 0.02-0.09 for every arm.

Process notes: (1) While inspecting the data layout before writing the code, a per-year row count of
the speech table's date column and the fetch log's list of file names were printed; they include
2025-2026 rows as counts and names only. No text, time, price or return dated 2025 or later was read,
and the script drops those lines before parsing. (2) Screen I's folder (`claude/b50i/`) was not read.
(3) mypy strict is not run on research scripts (`make check` scopes it to `src/`); ruff format, ruff
check and the folder's pytest are clean.
