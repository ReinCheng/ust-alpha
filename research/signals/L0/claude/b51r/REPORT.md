# L0 batch 51 screen R (Claude): MPS-1, fade the predictable FOMC surprise

Binding: `research/signals/L0/batch_2026-12-10_b51_ruleflows.md` (card MPS-1 and "Common rules for
MPS-1"), its binding rule `research/ideas/round51_2026-12-10/SCOUT_LITERATURE.md` section 3 ("Exact
rule"), and the "Common rules" of `research/signals/L0/batch_2026-12-08_b31_clocks.md`. Run id
`claude-r1-20261210`; trial ids `MPS-1/<arm>/b51r`. Code `run_b51r.py`, tests `test_run_b51r.py`.
Built independently of screen Q (its folder was not opened). Windows: development
2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, read in one run and reported apart.
Nothing dated 2025-01-01 or later is read.

## Rulings (written before any return was computed)

The files are silent on these points. Each ruling was fixed before the first run.

### Data, clock, seal

1. **Seal.** The default run reads session dates up to 2024-12-31 only: every 1-minute read filters
   the partition year and `session_date` before loading, the STIR strip read ends 2024-12-31, the
   GSW curve rows after 2024-12-31 are dropped on load, the FOMC calendar is cut at 2024-12-31, and
   a guard raises on any later row and records the latest date loaded per input (`results.json`,
   "seal"; a test asserts it is before 2025-01-01). `--post-pass-read` (the card's single read
   after a pass) loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only, in a separate file;
   it is refused unless `results.json` records an H1 pass. It was not run.
2. **Session calendar.** Sessions = dates on which the ZT front contract (ruling 4) has a 15:00
   mark. "The session after", "the session before" and "three sessions later" count sessions of
   this calendar.
3. **Marks and prices.** Bars are 1-minute bars labelled by start (`ts_event`), converted to New
   York time. The 15:00 mark of a contract on session d = the close of its last bar starting
   14:00-14:59 New York on the New York date d (the library convention). A price "at T" = the
   close of the contract's last bar starting in [T - 15 min, T) (the last trade before T); none =
   missing. So the entry ("close of the bar 10 minutes before the statement") is the last trade
   before T - 10 min (normally the bar starting T - 11 min, closing at T - 10 min), and the exit
   is the last trade before T + 20 min (normally the bar starting T + 19 min); no bar starting at
   or after T + 20 min is read for the exit.
4. **Contracts.** Each root's contract on session d is `front_id` of `ref/v1/rolls_volume.parquet`
   for d (chosen on the previous session's volume). The ZT trade uses the front of the statement
   session from entry to exit (S2 included), so no return spans two contracts.

### News window and signal

5. **Events.** `configs/calendars/fomc_events.csv` rows with `scheduled = 1`; statement time T =
   `statement_et` (New York) on `date`. Unscheduled statements are neither traded nor window
   boundaries. An event needs its date to be a session.
6. **News window.** For scheduled statement k with previous scheduled statement k-1: from the 15:00
   mark of the first session after statement k-1's date to the 15:00 mark of the last session
   before statement k's date (the session before the statement day; the mark is at least 21 hours
   before T).
7. **Window change across rolls (amended once, see below).** A root's log change over the
   window = the sum of chained links over that root's own marked sessions (sessions on which its
   front has a 15:00 mark) inside [window start, window end], so its first mark is at or after the
   window start and its last at or before the window end. Each link (d', d] is log(mark of C on d /
   mark of C on d') with C = that root's front on d (ruling 4), or, if C is unmarked on d', the
   front of d' (the contract held into d): a chained front series that never differences two
   contracts. A link neither contract prices, or a span under two sessions, makes that root's
   window change missing (counted).

   *Amendment (disclosed).* As first written, the chain ran over the ZT calendar and required
   every root to be marked on every ZT session. The first run showed that this drops windows for
   data reasons alone: early closes (for example ES on July 3, with no bar starting 14:00-14:59)
   and gaps in the roll table and bars in 2014-06 and 2014-09 removed 12 ES and 2-4 commodity
   windows, and because each z needs 16 valid earlier windows, one missing window blanks the next
   16 events: only 18 H1 events were traded (development 4, validation 10, recent 4). The rule was
   changed to the text above before any further run; that first run's per-window numbers were
   seen (all arms negative in development and validation, positive in recent on 4 events) and are
   recorded in `results.json` ("first_run_disclosure"). The amendment changes only which marks
   enter the news windows, not the signal, the trade or any gate.
8. **z-scores.** z_ES = ES window log change / sd; COM = the equal-weight mean of the CL, HG and GC
   window log changes (all three required) and z_COM = COM / sd. Each sd = the sample sd (ddof 1)
   of the same quantity over the 16 previous scheduled windows k-16..k-1 (strictly earlier; all 16
   must be valid, else the event is not traded). The 1-minute data start 2010-06-07, so the first
   valid window ends before the 2010-08-10 statement and the first tradable event is the
   seventeenth valid window (burn-in, counted).
9. **Position.** c = (z_ES + z_COM) / 2; s = -clip(c, -1, 1) (s > 0 = long futures), held at
   |s| x USD 3k DV01. Every tradable event is a trade (c = 0 is not traded).

### Arms

10. **H1.** Front ZT, entry and exit by ruling 3. Gross (bp of yield per USD 3k DV01) = s x
    (exit - entry price, points) x 100 / dv01_bp, dv01_bp from
    `ustalpha.risk.dv01.futures_dv01_bp_series` for the statement session (GSW curve dated
    before it). Missing entry or exit price: not traded (counted).
11. **S1 (red pack).** The quarterly contracts at forward positions 5-8
    (`ustalpha.screen.marks.pack_legs`, first 5, last 8) on the strip of the last trade date
    before the statement date (calendar facts only), GE through 2022-06-06 and SR3 after (the
    library's `STIR_SWITCH`). Gross = s x the equal-weight mean of the legs' price changes in rate
    bp (price points x 100), same times as H1; all four legs need both prices.
12. **S2.** As H1 with the exit at the 15:00 mark of the third session after the statement
    session, the same contract; marked to market at each 15:00 mark in between (a missing mark of
    that contract on any of those sessions drops the trade, counted).
13. **S3.** H1 on statements dated 2016-01-01 or later.
14. **D1 (diagnostic, never decides, not in Holm).** H1 with the desk-v1 cost taken at the actual
    order size |s| x 3k instead of the 3k rate scaled by |s|.

### Costs and statistics

15. **Costs.** Treasury: desk-v1 at USD 3k DV01 per order (`ustalpha.eval.desk_cost`, never
    printed), two orders, scaled by |s| (the 3k rate per bp of DV01 traded). STIR (S1): tick-v1 =
    one tick (the legs' mean `tick_px` in rate bp) plus USD 2.50 per contract per round trip (0.1
    bp at USD 25 per bp), scaled by |s|. Stress: Treasury one tick per side
    (`ustalpha.units` ZT tick) plus USD 1.25 per contract per side, converted at the entry
    dv01_bp; STIR one tick per side plus USD 2.50 per contract per round trip. "Gross >= 3x the
    round trip" = mean gross per event >= 3 x the mean round trip of the same events.
16. **Daily series.** Net P&L booked on the session it accrues (H1, S1, S3: the statement
    session; S2: marked at each 15:00 mark, entry cost on the statement session, exit cost on the
    exit session); every other calendar session of the window is 0. An event belongs to the
    window of its statement date; a trade that would end after the run's last session is not
    taken.
17. **Statistics.** Floored daily t = mean / max(iid, Newey-West Bartlett lag 10, lag 21 SE) of
    the window's daily net series. Sharpe = daily mean / sd x sqrt(252). IC = Spearman (and
    Pearson) correlation of c with the ZT window yield change (bp, H1 times; positive expected)
    over the events with a valid c and ZT move, per window.
18. **L0 gates (development).** Floored t >= 2; mean net per event > 0 in at least 2 of 2010-12,
    2013-15, 2016-18 (by event year; a sub-period without events is not positive); gross >= 3x
    round trip; validation MDE = 2 x sd(development net per event) / sqrt(scheduled statements in
    2019-2022 = 31) <= development mean net. Fewer than 100 development events = underpowered: it
    cannot pass L0 (reported).
19. **Batch 16 admission + recent.** Net > 0 in development and validation; development floored t
    >= 1; daily mean without the five best days > 0 in development and validation; no event year
    above 40% of development net or 60% of validation net; daily correlation with CLOCKWF-1's
    2019-2024 book below 0.3; recent net > 0.
20. **CLOCKWF-1 book.** `b42_recon/clockwf1_frozen.py` (sha256 asserted) imported unchanged,
    `make_config` with test years 2019-2024, `load_inputs`, `run_machine` at its primary
    (automatic) training lag, the full book. Correlation = Pearson of its daily net with the arm's
    daily net (statements 2019-2024, flat = 0) on its 2019-2024 sessions.
21. **Holm.** Within the card over H1, S1, S2, S3, per window: two-sided normal p of the floored
    daily t, Holm-adjusted. H1 alone decides; D1 is reported only.
22. **H1 pass** (the condition for `--post-pass-read`): L0 pass, batch 16 admission, recent net > 0
    and CLOCKWF-1 correlation < 0.3 (both builds agreeing is checked outside this screen).

## Results

Net and gross in bp of yield per USD 3k DV01 per event (the position is |s| x 3k, mean |s| about
0.6, so per-event figures are already scaled by |s|); desk-v1 (S1: tick-v1); t = floored daily t;
stress = one tick per side plus fees. Calendar: 3,640 sessions (2010-06-08..2024-12-31). Seal
record: every input's latest date loaded is on or before 2024-12-31 (`results.json`, "seal").

Events: 119 scheduled statements 2010-01..2024-12 in the calendar file; 116 valid news windows (no
window missing after the ruling 7 amendment); the 16-window burn-in puts the first trade at
2012-08-01; 100 events traded (development 53, validation 31, recent 16); no event lost to a
missing ZT, pack or S2 price.

| arm | window | events | gross | net | t | gross/RT | stress net | stress t | Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 53 | 0.62 | 0.59 | 1.45 | 29 | 0.33 | 0.82 | 0.50 |
| H1 | validation | 31 | -0.65 | -0.67 | -1.16 | <0 | -0.93 | -1.55 | -0.58 |
| H1 | recent | 16 | 0.41 | 0.39 | 0.52 | 25 | 0.16 | 0.22 | 0.37 |
| S1 (red pack) | development | 53 | 0.73 | 0.38 | 0.75 | 2.1 | 0.08 | 0.16 | 0.26 |
| S1 | validation | 31 | -0.64 | -0.98 | -1.70 | <0 | -1.26 | -2.08 | -0.85 |
| S1 | recent | 16 | 0.56 | 0.29 | 0.40 | 2.0 | 0.06 | 0.08 | 0.28 |
| S2 (exit 3 sessions) | development | 53 | 0.97 | 0.95 | 1.42 | 45 | 0.68 | 1.03 | 0.50 |
| S2 | validation | 31 | -0.46 | -0.48 | -0.28 | <0 | -0.74 | -0.43 | -0.17 |
| S2 | recent | 16 | 4.30 | 4.29 | 1.41 | 260 | 4.06 | 1.33 | 1.00 |
| S3 (from 2016) | development | 24 | 0.33 | 0.31 | 0.49 | 15 | 0.04 | 0.06 | 0.17 |
| S3 | validation | 31 | -0.65 | -0.67 | -1.16 | <0 | -0.93 | -1.55 | -0.58 |
| S3 | recent | 16 | 0.41 | 0.39 | 0.52 | 25 | 0.16 | 0.22 | 0.37 |
| D1 (cost at actual size) | development | 53 | 0.62 | 0.59 | 1.45 | 28 | 0.33 | 0.82 | 0.50 |
| D1 | validation | 31 | -0.65 | -0.67 | -1.16 | <0 | -0.93 | -1.55 | -0.58 |
| D1 | recent | 16 | 0.41 | 0.39 | 0.52 | 23 | 0.16 | 0.22 | 0.37 |

Sub-periods (development, mean net per event; events): H1 2010-12 +0.55 (5), 2013-15 +0.89 (24),
2016-18 +0.31 (24): 3 of 3. S1 +0.46, +0.80, -0.06 (2 of 3). S2 +0.72, +1.23, +0.71 (3 of 3). S3
has only 2016-18 (+0.31), so 1 of 3 by construction. H1 by year (sum of net): development 2014
holds 41% of the total (13.0 of 31.5 bp); validation is negative in all four years (2019 and 2022
carry most of the loss); recent: 2023 +15.1, 2024 -8.8. H1 long and short both positive in
development (+0.72, +0.51) and both negative in validation (-1.05, -0.46).

**Gates.**

| arm | L0 (dev): t >= 2 / sub-periods / gross >= 3x RT / MDE <= net / >= 100 events | L0 | batch 16 admission | recent net > 0 | CLOCKWF-1 r |
|---|---|---|---|---|---:|
| H1 | 1.45 no / 3 of 3 yes / 29x yes / MDE 1.06 > 0.59 no / 53 no | fail | fail (validation net < 0; ex-top-5 mean <= 0 in both; 2014 = 41% > 40%) | yes | 0.004 |
| S1 | 0.75 no / 2 of 3 yes / 2.1x no / 1.31 > 0.38 no / 53 no | fail | fail (dev t < 1; validation net < 0) | yes | -0.007 |
| S2 | 1.42 no / 3 of 3 yes / 45x yes / 1.75 > 0.95 no / 53 no | fail | fail (validation net < 0; ex-top-5 <= 0 in validation; 2015 = 69% of dev net) | yes | 0.011 |
| S3 | 0.49 no / 1 of 3 no / 15x yes / 1.11 > 0.31 no / 24 no | fail | fail (dev t < 1; validation net < 0) | yes | 0.004 |

CLOCKWF-1's 2019-2024 book recomputed with the frozen functions: 1,498 sessions, Sharpe 1.05.

**Holm** (H1, S1, S2, S3; adjusted two-sided p of the floored daily t): development H1 0.58, S1
0.90, S2 0.58, S3 0.90; validation H1 0.74, S1 0.36, S2 0.78, S3 0.74; recent H1 1.00, S1 1.00, S2
0.64, S3 1.00. Nothing is significant in any window.

**IC of c with the ZT window yield change** (H1 times, positive = the predicted direction of the
surprise): development n 53, Spearman +0.31 (Pearson +0.26); validation n 31, Spearman -0.32
(Pearson -0.11); recent n 16, Spearman +0.10 (Pearson +0.11). Mean absolute ZT move in the window:
2.8, 3.3 and 5.4 bp. The development sign agrees with Bauer and Swanson (a pre-meeting rally
predicts a hawkish surprise); validation reverses it.

## Verdict

**MPS-1 fails L0** in every arm: H1 floored t 1.45 < 2, the validation MDE (1.06 bp) is above the
development mean net (0.59 bp), and 53 development events (after the 16-window burn-in) make it
underpowered. Gross is far above the desk round trip for the Treasury arms (29x), so cost is not
the problem; the red-pack arm (S1) is only 2.1x under tick-v1. **Batch 16 admission fails** for
every arm (validation net negative everywhere). Recent net is positive for all arms (S2 +4.29 bp on
16 events, t 1.41), but recent cannot rescue a validation loss. All arms are uncorrelated with
CLOCKWF-1 (|r| <= 0.011). No arm survives Holm. The card does not reach the post-pass read;
`--post-pass-read` exists, is refused by `results.json` (h1_pass false), and was not run.
