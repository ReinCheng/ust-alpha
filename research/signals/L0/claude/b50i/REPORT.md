# L0 batch 50 screen I: FEDALIGN-1

Independent build I (run id `claude-r0-20261210`) of card FEDALIGN-1 in
`research/signals/L0/batch_2026-12-10_b50_advisers2.md`, under that file's common rules and the
"Common rules" of `batch_2026-12-08_b31_clocks.md`; text extraction as rule T2 of
`claude/b46m/REPORT.md`. Written without reading build J. Code `run_b50i.py`, tests
`test_run_b50i.py`. P&L in yield bp per USD 3k DV01 per leg (a trade = ZT leg + ZN leg); costs
desk-v1 via `ustalpha.eval.desk_cost` (parameters never shown). Everything below is an aggregate:
no price level and no cost parameter. Reproduce from the repository root:

    uv run --locked python research/signals/L0/claude/b50i/run_b50i.py --signals   # no price
    uv run --locked python research/signals/L0/claude/b50i/run_b50i.py
    uv run --locked pytest research/signals/L0/claude/b50i/test_run_b50i.py

`--post-pass-read` exists (refused unless `results.json` records an H1 pass) and was not run.

## 1. Rulings (written before any return was computed)

This section was written after the signal-only pass (`--signals`: speech texts, TF-IDF scores and
flags, no price) and before the first full run. The same text is `RULINGS` in `run_b50i.py`, copied
into `results.json`.

- **R1** Seal. Nothing dated 2025-01-01 or later is read. The speech CSV is streamed row by row and rows dated after the last readable date are dropped before any frame is built; a speech page is opened only through body_text(), which refuses an item dated after that date. Parquet and calendar inputs are cut on their dates at read time (the GSW curve before any DV01). Every input passes guard(); results.json records the latest date loaded per input and the run fails if any is 2025-01-01 or later.

- **R2** Corpus and text. Text = the article body of the item's page (b46m rule T2: the <p> paragraphs of div col-xs-12 col-sm-8 col-md-8 inside id=article, stopping at a References, Footnotes or Notes heading, skipping 'Return to text' paragraphs), joined by spaces. A page with under 200 characters of body (or a row without a url) has no text. The TF-IDF corpus is every Board item with text (every role: Chair, Vice Chairs, Governors, staff).

- **R3** TF-IDF. sklearn TfidfVectorizer(ngram_range=(1, 2), stop_words='english', sublinear_tf=True; defaults otherwise: lowercase, l2 norm, smoothed idf, min_df 1). For an item of calendar year Y the vectorizer is fitted on the corpus items dated before Y-01-01 only. The corpus starts in 2010, so 2010 items have no vectorizer and no score. a = cosine of the item's and the reference's l2-normalised vectors (the dot product).

- **R4** Chair reference. The latest corpus item with role Chair whose release time ts_utc is strictly before the item's ts_utc, whoever held the Chair then (after a change of Chair the outgoing Chair's last text stays the reference until the new Chair's first Chair item). No other filter applies to the reference (blackout, clock, prerecorded are item filters).

- **R5** Items. Board speech or testimony dated within the run, role Governor, Vice Chair or Vice Chair for Supervision; time usable = time_usable True and time_source = pdf (the cover time; feed-only clocks often record the posting time, as SPK-1 and b46m T6); not prerecorded; not in_blackout; t0 = time_et (New York) with 08:00 <= t0 <= 14:30; no release with its time in [t0 - 10m, t0 + 35m] among: BLS 08:30 releases (us_bls_0830_2009_2026.csv), the 10:00 releases (us_1000_rule_releases.csv, any rule status), FOMC minutes (fomc_dates.csv kind minutes, 14:00) and every FOMC statement (fomc_events.csv, scheduled or not, at statement_et). Other 14:00 releases (Beige Book, Treasury statement) and auctions are not held in the calendars and are not excluded.

- **R6** Aligned. Scored items = items (R5) with a score a (R3, R4). An item is aligned when a > the median a of the previous 40 scored items with ts_utc strictly before its own; with fewer than 40 such items it has no flag and does not trade. Equal times are not 'previous'.

- **R7** Move. Pack = the first four quarterly contracts by forward_position in the STIR strip (features stir_strip) of the latest trade date strictly before the item date, skipping a contract whose last_trade_date is on or before the item date; GE through 2022-06-06 (marks.STIR_SWITCH), SR3 after. Price at T = close of the last 1-minute bar (norm ohlcv-1m, labelled by start) ending at or before T (start <= T - 1m), same New York date as the session, starting at or after T - 60m; else missing. dR (bp) = mean over the four legs of -(P(t0+30m) - P(t0-5m)) x 100 (rate = 100 - price); all four legs required. No bar ending after t0 + 30m is read by the signal (asserted).

- **R8** Size. The item trades only if |dR| >= the median |dR| of the previous 40 items (R5) with a dR and ts_utc strictly before its own (fewer than 40: no trade) and dR != 0.

- **R9** Direction. d = sign(dR) if aligned else -sign(dR). d = +1: 2s10s flattener, short ZT and long ZN; d = -1: steepener, long ZT and short ZN; USD 3k DV01 per leg (DV01-neutral).

- **R10** Calendar and marks. Master sessions = sessions with a ZN 15:00 mark (harness marks.treasury_marks: close of the last 1-minute bar starting 14:00-14:59 New York of the panel front). The item date must be a master session with a ZT mark. Each leg trades the panel front of the item session (the contract of that session's 15:00 mark). Entry = close of the last rates_1m panel bar of that contract ending at or before t0 + 31m (the bar starting t0 + 30m), not older than 60 minutes; missing: listed, not traded.

- **R11** Exit. H1, S1, S2: the 15:00 mark of the third master session after the item session. S3: the 15:00 mark of the item session; S3 trades only items with t0 + 31m < 15:00 (t0 <= 14:28), so the entry precedes the mark. In H1 an entry at or after 15:00 is first marked on the next session.

- **R12** P&L. Leg P&L = side x (mark - previous price) x 100 / dv01_bp, dv01_bp = RISK-1 DV01 of the item session (harness column), price bp per yield bp; yield bp per USD 3k DV01 per leg, a trade's gross = the sum of its two legs (flattener gross = the fall of the ZT-ZN yield spread change in bp). Marked to market at every 15:00 mark. No trade across a roll: a leg whose contract rolls out (roll_out) before its exit mark, or lacks a mark, voids the trade (counted). A trade whose exit is after the data end is dropped (seal).

- **R13** Costs. desk-v1 round trip per leg at USD 3k DV01 (ustalpha.eval.desk_cost, never printed); a trade pays ZT + ZN. Stress (one tick): one tick plus USD 1.25 per contract per side on each leg instead of desk-v1, converted with the entry DV01; ticks ZT 1/128 point before 2019-01-14 and 1/256 from then (first 1/256-only ZT price in the panel), ZN 1/64.

- **R14** Daily series. MTM pieces on mark sessions; half the round trip at the first mark, half at the exit mark. A trade belongs to the window of its item session; a window's daily series covers its master sessions plus its trades' exit sessions; flat = 0. Floored t = mean / max(iid SE, Newey-West lag 10 SE, lag 21 SE) of the daily net.

- **R15** L0 (development): floored t >= 2.0; net per trade > 0 in 2 of the 3 sub-periods (2010-06-07..2012, 2013-15, 2016-18); gross >= 3x the round trip (mean gross / mean desk-v1 round trip per trade); validation MDE = 2.0 x sd(net per trade) / sqrt(4 x development trades a year) <= development mean net; at least 100 development trades (batch 31).

- **R16** Admission (batch 16 + batch 31): development and validation net per trade > 0; development floored t >= 1; daily mean without the five best days > 0 in both; the largest calendar year <= 40% of development net and <= 60% of validation net; daily correlation with the EOM-1 proxy (long ZN, harness 15:00-to-15:00 return, on the last three master sessions of each month) < 0.3 on pooled development + validation sessions; and recent net per trade > 0.

- **R17** CLOCKWF-1. Its 2019-2024 full-book daily net is rebuilt with the frozen b42_recon/clockwf1_frozen.py (sha256 asserted; make_config(test years 2019-2024), load_inputs, run_machine with the primary lag). Correlation = Pearson of the two daily nets on the CLOCKWF-1 sessions (this card 0 where flat). A pass needs < 0.3.

- **R18** Holm within the card over H1, S1, S2, S3 per window (two-sided normal p of the floored t). The card passes this build only if H1 passes L0, admission, recent net > 0 and the CLOCKWF-1 correlation; a secondary never passes the card.

- **R19** Post-pass read. --post-pass-read is refused unless results.json records an H1 pass. It loads every input through 2026-11-30 (the TF-IDF and the 40-item histories use all earlier items) and reports 2025-01-01..2026-11-30 only. Not run by this build.

### Signal-only pass (no price read)

- Speech rows loaded (dated to 2024-12-31): 1,056; latest date loaded 2024-12-03.
- Items (R5), removed in order: not Governor / Vice Chair / VCS 308, feed-only clock 31,
  prerecorded 14, blackout 30, outside 08:00-14:30 192, a held release
  in [t0-10m, t0+35m] 20. Items left: 461 (2010-01..2024-12).
- Scores: 23 items of 2010 have no vectorizer (no earlier year), 1 has no earlier Chair item; 438
  scored; 398 carry an aligned flag after the 40-item warm-up (flags start in 2011).
- By window (items / scored / flagged / aligned / mean a): development 189 / 179 / 139 / 54 /
  0.081; validation 144 / 144 / 144 / 71 / 0.072; recent 115 / 115 / 115 / 58 / 0.054. The mean
  alignment falls over time (and the Chair's reference ages: median lag 11, 13 and 28 days), consistent with a
  trailing median that flags fewer than half of development items as aligned (54 of 139).
- Mean a by role: Governor 0.071, Vice Chair 0.088, Vice Chair for Supervision 0.046.

## 2. Data checks (counts only; computed after section 1)

- Seal: latest date loaded by any input 2024-12-31 (per input in `results.json` `loaded`).
- Of 461 items: 448 have a front-year pack, 430 a move dR (41 of them exactly zero), 205 pass the
  size filter, 203 have a direction (aligned flag and nonzero dR); 428 fall on a master session.
  H1 lost 3 signals off-session and 12 to the one-contract rule (R12); none lacked an entry price.
- The two 40-item warm-ups (R6, R8) plus the 2010 items without a vectorizer (R3) mean that the
  first trade is in 2013: the 2010-12 development sub-period has no trade, so the 2-of-3 rule needs
  both 2013-15 and 2016-18 positive.
- Median |dR| of the items: 0.25 bp in development and validation, 0.63 bp in recent. The size
  filter is coarse: the pack moves in steps of a fraction of a tick over 35 minutes.
- CLOCKWF-1 rebuilt (frozen machine, sha256 checked): 1,498 sessions 2019-2024, Sharpe 1.05.
- 10 items share their release minute with another item (they trade independently).

## 3. Results

Per trade, yield bp per USD 3k DV01 per leg (ZT + ZN legs). t = floored daily t (R14). G/RT =
mean gross / mean desk-v1 round trip. Stress = one tick plus USD 1.25 per contract per side on each
leg instead of desk-v1. Holm p within the card over H1, S1-S3, per window.

| arm | window | trades | gross | net | t | G/RT | stress net | stress t | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 (exit D+3) | development | 66 | +0.64 | +0.55 | +1.01 | 7.1 | -0.71 | -1.27 | 0.69 |
| | validation | 70 | +0.99 | +0.90 | +1.24 | 10.9 | +0.06 | +0.08 | 0.87 |
| | recent | 52 | +0.16 | +0.07 | +0.05 | 1.8 | -0.91 | -0.66 | 1.00 |
| S1 (aligned only) | development | 24 | +1.10 | +1.01 | +1.20 | 12.2 | -0.26 | -0.31 | 0.69 |
| | validation | 32 | +0.97 | +0.88 | +0.96 | 10.8 | +0.04 | +0.05 | 0.87 |
| | recent | 27 | -1.06 | -1.15 | -0.95 | <0 | -2.13 | -1.68 | 1.00 |
| S2 (not aligned only) | development | 42 | +0.38 | +0.29 | +0.40 | 4.2 | -0.96 | -1.32 | 0.69 |
| | validation | 38 | +1.00 | +0.91 | +0.84 | 11.1 | +0.07 | +0.06 | 0.87 |
| | recent | 25 | +1.49 | +1.40 | +0.59 | 16.5 | +0.40 | +0.17 | 1.00 |
| S3 (exit same day 15:00) | development | 70 | -0.12 | -0.21 | -1.59 | <0 | -1.47 | -5.86 | 0.44 |
| | validation | 74 | -0.10 | -0.19 | -1.11 | <0 | -1.03 | -4.73 | 0.87 |
| | recent | 53 | +0.20 | +0.11 | +0.42 | 2.3 | -0.87 | -2.79 | 1.00 |

| arm | dev sub-periods (2010-12 / 13-15 / 16-18) | validation years 19-22 | recent 23 / 24 | L0 gates failed | batch 16 checks failed | recent net > 0 | corr EOM-1 proxy | corr CLOCKWF-1 |
|---|---|---|---|---|---|---|---:|---:|
| H1 | none / -0.06 / +0.97 | - - + + | + - | t, sub-periods, MDE (1.60 vs +0.55), < 100 trades | dev ex-best-5, dev year share (64%), val year share (77%) | yes | +0.03 | +0.01 |
| S1 | none / +3.17 / +0.12 | - + + + | + - | t, MDE (2.02 vs +1.01), < 100 trades | ex-best-5 (dev, val), year shares (dev, val) | no | +0.06 | +0.02 |
| S2 | none / -1.19 / +1.63 | + - + + | + - | t, sub-periods, MDE (2.24 vs +0.29), < 100 trades | dev t, ex-best-5 (dev, val), dev year share | yes | -0.01 | -0.01 |
| S3 | none / -0.35 / -0.13 | + - - - | + - | all five | dev and val net, dev t, ex-best-5, year shares | yes | +0.10 | +0.07 |

Aligned and not-aligned items traded (H1) and mean alignment a of the traded items:

| window | aligned traded | not aligned traded | mean a traded | net aligned | net not aligned |
|---|---:|---:|---:|---:|---:|
| development | 24 | 42 | 0.072 | +1.01 | +0.29 |
| validation | 32 | 38 | 0.061 | +0.88 | +0.91 |
| recent | 27 | 25 | 0.058 | -1.15 | +1.40 |

- H1 development by side: flatteners 30 trades +0.76 bp net, steepeners 36 trades +0.38.
- H1 development by year (net per trade): 2013 -1.12, 2014 -2.49, 2015 +2.12, 2016 +1.07, 2017
  +1.29, 2018 +0.72; 64% of development net comes from one year (2015).
- The desk-v1 round trip is small against the three-session gross, but the one-tick stress is
  about 1.3 bp per trade (two legs, ZT at 1/128 before 2019) and turns development negative.

## 4. Verdict (screen I)

**FEDALIGN-1: rejected at L0 by this build.** No arm passes.

- H1 has the predicted sign in development (+0.55 bp net, gross 7x the round trip), but the
  floored t is 1.01 on 66 trades (underpowered under batch 31). The first sub-period has no trade
  and 2013-15 is negative. The validation MDE (1.6 bp) is three times the effect. Validation is
  positive (+0.90, t 1.24); recent is flat (+0.07, t 0.05).
- The card's split does not show up. Aligned items (S1) beat not-aligned ones in development
  (+1.01 vs +0.29) but tie in validation (+0.88 vs +0.91) and reverse in recent (-1.15 vs +1.40).
  So the alignment score does not separate follow from fade out of sample: in validation following
  aligned items and fading the others earn about the same.
- The same-day exit (S3) loses in development and validation before costs.
- No arm is significant after Holm. Correlations with CLOCKWF-1 (0.01-0.07) and the EOM-1 proxy
  (below 0.11) are low, but there is no edge to add.

Batch rule: a card passes only if builds I and J agree. This report gives build I's side only.

## 5. Caveats

- Rulings R3 and R6 follow the card literally (vectorizer fitted on earlier calendar years; 40-item
  warm-ups). Together they remove 2010-2012 from development. A within-year fit or a shorter warm-up
  could add at most about 25 development trades (about half of the roughly 45 items of
  2010-06..2012 with a move) and would still leave H1 under 100.
- The Chair's reference is a Board speech or testimony, not the press conference (not on disk). In
  recent years it is on median 28 days old, so a is often a similarity to stale text.
- Release exclusion uses the calendars held (BLS 08:30, 10:00 releases, FOMC statements and
  minutes); weekly claims, the Beige Book and auctions are not excluded.
- A front-year pack move over 35 minutes is often zero or one tick, so the size filter (|dR| at
  least the trailing median) is coarse, and dR = 0 items never trade.

Files: `results.json` (every statistic by window, sub-period, year, side and flag; censuses;
rulings; seal record) and `trials.jsonl` (ids `FEDALIGN-1/{H1,S1,S2,S3}/b50i`, run
`claude-r0-20261210`, samples development / validation / recent).
