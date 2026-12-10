# L0 batch 46, screen N (Claude, run `claude-r1-20261209`): SPTONE-1 and FAILS-1

Second independent implementation of SPTONE-1 (Card 2) and FAILS-1 (Card 3) of `research/ideas/round46_2026-12-09/SCOUT_DATA.md`, under `research/signals/L0/batch_2026-12-09_b46_data.md` and the common rules of `batch_2026-12-08_b31_clocks.md`. Screen M's folder was not read. Script `run_b46n.py`, tests `test_run_b46n.py`, aggregates in `results.json`, trial rows in `trials.jsonl`. Aggregates only: no price level, no trade ledger, no cost parameter.

## Part 1. Frozen lexicon and rulings (written 2026-12-09 before any return was computed)

This part was written and saved before the script loaded any futures, STIR or cash price. The script asserts the lexicon hash below and refuses to run if a single word changes.

### SPTONE-1 frozen lexicon

sha256 of the canonical JSON (keys sorted, lists in the order below): `e036dc9738c45047a605a037b9f6b049e20c707151107c1f32afafbcb62acfef`. Modifier window: 3 tokens either side of the noun, same sentence.

Provenance: written for this screen in the spirit of the Apel and Blix Grimaldi (2012) modifier-noun combinations. Neither candidate list named by the card (Gardner, Scotti and Vega 2022; Apel and Blix Grimaldi 2012) is on disk and neither was read, so this is not a copy of either; the citations are unverified context. No LLM scored any text.

- **anchors** (8): `inflation`, `rate`, `rates`, `policy`, `accommodation`, `tightening`, `labor market`, `employment`
- **nouns_hawkish_when_up** (20): `inflation`, `inflationary`, `price`, `prices`, `wage`, `wages`, `growth`, `economy`, `demand`, `activity`, `spending`, `employment`, `hiring`, `payrolls`, `jobs`, `job gains`, `output`, `expansion`, `labor market`, `labor markets`
- **nouns_dovish_when_up** (5): `unemployment`, `unemployed`, `joblessness`, `slack`, `layoffs`
- **modifiers_up** (38): `rise`, `rises`, `rising`, `rose`, `risen`, `increase`, `increases`, `increased`, `increasing`, `higher`, `high`, `strong`, `stronger`, `strengthen`, `strengthened`, `strengthening`, `accelerate`, `accelerated`, `accelerating`, `acceleration`, `faster`, `robust`, `solid`, `elevated`, `firm`, `firmer`, `firming`, `upward`, `tight`, `tighter`, `pickup`, `overheating`, `boost`, `boosted`, `surge`, `surged`, `surging`, `above`
- **modifiers_down** (47): `fall`, `falls`, `falling`, `fell`, `fallen`, `decline`, `declines`, `declined`, `declining`, `decrease`, `decreases`, `decreased`, `decreasing`, `lower`, `low`, `weak`, `weaker`, `weaken`, `weakened`, `weakening`, `weakness`, `slow`, `slower`, `slowed`, `slowing`, `slowdown`, `subdued`, `soft`, `softer`, `softening`, `sluggish`, `downward`, `moderate`, `moderated`, `moderating`, `moderation`, `ease`, `eased`, `easing`, `deteriorate`, `deteriorated`, `deteriorating`, `deterioration`, `depressed`, `below`, `muted`, `modest`
- **phrases_hawkish** (24): `remove accommodation`, `removing accommodation`, `removal of accommodation`, `reduce accommodation`, `reducing accommodation`, `less accommodative`, `raise the federal funds rate`, `raising the federal funds rate`, `increase in the federal funds rate`, `increases in the federal funds rate`, `rate increases`, `rate hikes`, `policy firming`, `firming of policy`, `tighten policy`, `tightening of policy`, `tighter policy`, `tighter monetary policy`, `restrictive`, `normalization`, `normalize policy`, `inflationary pressures`, `inflation pressures`, `upside risks`
- **phrases_dovish** (15): `additional accommodation`, `further accommodation`, `more accommodative`, `highly accommodative`, `accommodative stance`, `remain accommodative`, `extended period`, `considerable period`, `exceptionally low`, `lower the federal funds rate`, `cut the federal funds rate`, `rate cuts`, `patient`, `downside risks`, `support the recovery`

### Rulings (data, public time, execution)

- **C1.** Seal: no row dated 2025-01-01 or later is read. Futures and STIR 1-minute partitions are read by year (<= 2024) with a session_date filter; the speech table, the FR 2004 table, auctions, FedInvest, rates and SOMA lending are cut at 2024-12-31 before use; every load is recorded and guard() raises on a later row; a test asserts the latest date loaded.
- **C2.** Windows: SPTONE-1 development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024 (by the NY date of S). FAILS-1 (cash) development 2011-07-01..2018-12-31, validation 2019-2022, recent 2023-2024 (by P&L session). One run, reported apart.
- **C3.** Gates: L0 on development = floored daily t >= 2 (SE = max(iid, NW10, NW21) of the daily net with zeros on flat sessions), >= 2 of 3 development sub-periods (2010-12, 2013-15, 2016-18) with net > 0, gross >= 3x the desk round trip, validation MDE <= development mean, and >= 100 development trades (FAILS-1 continuous arms: weeks held, ruling F11). Batch 16 admission on development and validation (net > 0 both, development t >= 1, ex-best-5 sessions > 0 both, top year share <= 40% / 60%) with the CLOCKWF-1 2019-2024 daily correlation < 0.3 in place of EOM-1 (batch 46 names CLOCKWF-1), plus recent net > 0. Holm over every arm of a card on the development two-sided p of the floored t.
- **C4.** CLOCKWF-1 book: frozen machine (b42_recon/clockwf1_frozen.py, sha256 8a0b623d...) run_machine on its own inputs, test years 2019-2024, primary lag, full book; Pearson correlation of daily nets on the machine's master sessions 2019-2024 (an arm's P&L on a date outside the master calendar is dropped; flat = 0).
- **S1.** Items: fed_board_speeches.csv rows, kind speech or testimony, role Chair, Vice Chair, Governor or Vice Chair for Supervision (Staff excluded), time_usable True (the card's flag; time_source is not filtered further), in_blackout False, prerecorded False, S (time_et on the NY date) in 08:00..14:45 inclusive, the NY date a ZF session.
- **S2.** Release filter: no 08:30 BLS release (configs/events/us_bls_0830_2009_2026.csv) or 10:00 release (configs/events/us_1000_rule_releases.csv) in [S-5m, S+16m] inclusive. The card names only 08:30 and 10:00 releases; SPK-1's extra 13:00 auction and 14:00 minutes exclusions are not applied (literal card).
- **S3.** Text: the HTML page of the item's url (raw/pages/<kind>/<file>); the body is the article column after the heading block; paragraphs containing 'Return to text' (footnotes) are dropped and the text stops at a heading starting 'Reference' or 'Related Content'. If the body has under 500 characters, the PDF (raw/pdf/<kind>/<file>.pdf) is read with pypdf instead. 'U.S.' is written 'US'; sentences split after . ! ? followed by space.
- **S4.** Lexicon: frozen two-list lexicon written for this screen (LEXICON, sha256 in REPORT.md), modelled on the Apel and Blix Grimaldi (2012) modifier-noun approach but NOT a copy of either candidate list (neither paper is on disk; citations unverified). In each sentence with an anchor word: every noun occurrence takes the direction of the nearest modifier within 3 tokens on either side (tie of up and down = none); up x hawkish-when-up noun or down x dovish-when-up noun = H; the reverse = D; each listed policy phrase adds 1 to H or D. No negation handling, no LLM. T = (H - D) / (H + D + 1).
- **S5.** Novelty: history = every scored item (all non-staff items with text, any time, blackout included) released strictly before S (items without a usable time are placed at 23:59 of their date). Speaker = last name. z = (T - mean of the speaker's previous 10 items) / sd (ddof 1) of the previous 50 items of all speakers; the speaker mean is replaced by the mean of those 50 when the speaker has fewer than 5 earlier items; at least 20 previous items are required (else no z).
- **S6.** Prices: P(t) = close of the last 1-minute bar with volume of the session's ZF front (ref/v1/rolls_volume, previous-session volume) starting strictly before t, at most 5 minutes back, same session. Entry P(S+16m); the 15:00 mark is P(15:00). Exit at the 15:00 mark of the next ZF session (S1: the fifth). A trade whose front changes between the entry and exit sessions is dropped (no trade across a roll); a missing entry or exit price drops the trade. Position -sign(z) (hawkish = short) when |z| >= 1.
- **S7.** P&L: bp of yield per USD 3k DV01 = pos x (P - P_entry) / P_entry x 1e4 / 4.5 (REL-1 ZF duration), marked to market at each intermediate session's 15:00 mark (a missing mark rolls into the next). Cost desk-v1 ZF one order at entry and one at exit (booked on those sessions); stress = one tick per side plus USD 1.25 per contract per side; SPK-1's 4x event-window entry cost is reported only.
- **S8.** S2 (red pack): GE until 2022-06-06, SR3 after; forward positions 5-8 on the entry session (contract identity from the strip, calendar-known); each leg 1/4 of the DV01; P&L rate bp = pos x mean over legs of (price change / 0.01); price rule as S6 but up to 30 minutes back; any leg missing drops the trade. tick-v1 cost per leg (one tick plus USD 2.50 per contract per round trip); stress two ticks.
- **S9.** S3: items whose ZF move P(S) to P(S+15m) opposed the tone (hawkish and price up, or dovish and price down) or whose absolute move is below the median absolute move of all earlier H1 items with a move (at least 20 earlier; else only the opposed condition).
- **S10.** S4 Chair only; S5 testimony only (both on the H1 trade list).
- **F1.** Fails: FR 2004 from data/funding/nyfed_primary_dealer.parquet. As-of before 2013-04-01: PDFASUFDA (level, USD mn; its weekly change PDFASUFDC is checked to equal the first difference); from 2013-04-03: PDFTD-USTET (fails to deliver, Treasury excl. TIPS). The old series' definition (TIPS in or out) could not be confirmed (the NY Fed pages fetched carry no definitions; local descriptions are missing): the definition is unverified.
- **F2.** Splice: the only break treated is 2013-04 (the card's); SBN2015, SBN2022 and SBN2024 keep the same key id and description and are continuous. 'Level-spliced' = the two level series concatenated without adjustment (no overlap week exists; a ratio from adjacent single weeks would add noise; a ratio from later new weeks would look ahead).
- **F3.** z: log fails minus the mean of the previous 52 weekly log values, over their sd (ddof 1); the current week excluded. S0 sets w = 0 in the first 52 new-series weeks.
- **F4.** Publication: a weekly value is usable from its available_at (Thursday 16:15 NY, 8-9 days after the Wednesday as-of; on file). Decision session = the last master session of each ISO week (normally Friday); it uses the latest value with available_at before 15:30 NY of that session; the trade fills at that session's FedInvest eod_px (~15:30 NY).
- **F5.** Weight w = -clip(z/2, -1, 1); rebalance only when |w - w_held| >= 0.5. Basket: 2-, 5- and 10-year on-the-run minus first off-the-run (b45j's schedule: latest new issue with issue date <= session; first off = the new issue before it), each spread +w x weight units of the on-the-run and -w x weight of the old issue, every unit USD 3k DV01 per leg.
- **F6.** Equal risk: weight_k proportional to 1 / sd of spread k's daily P&L over the previous 260 master sessions (session of the decision excluded, at least 60), normalised to mean 1; fixed while the position is held, reset at each rebalance.
- **F7.** Legs: at every decision session with a position the legs are re-pointed to the current on-the-run and first off-the-run if they changed (a roll trade, cost charged, counted apart). A trade waits a week if any leg to trade has no eod price that session.
- **F8.** Cash P&L (b45j leg_returns): clean + accrued + coupons, financed at EFFR before 2018-04-02 and SOFR after (GC proxies; the card's GC); short legs earn the financing and pay the SOMA securities-lending fee on nights the CUSIP is listed. Special repo of a short on-the-run is not in the data: the SOMA fee is the only specialness charge, so the short-on-the-run side (w < 0) is flattered exactly when fails are high.
- **F9.** Costs: desk-v1 cash bucket of each CUSIP's remaining maturity per order unit (b45j), on the traded change only; stress 2x cost. Never printed.
- **F10.** Arms: H1; S1 event (z >= 1.5 at a decision while flat: w = -1 for 20 sessions, no stacking); S2 10-year spread only; S3 fails to receive (PDFASUFRA / PDFTR-USTET); S4 the 30-year spread only; S0 H1 without the 52 spliced weeks.
- **F11.** Per-trade numbers for continuous arms: trades = rebalances (rolls apart); gross and net per trade = window sums / rebalances; gross / round trip = gross sum / desk cost sum; the L0 power count is the number of development weeks with a position; the validation MDE is 2 x the development floored SE of the daily mean x sqrt(dev sessions / validation sessions). Daily book P&L on master sessions with a cash price.

Public-time summary: a speech text is public at S, its embargo time on the cover (`time_et`); the ZF entry is P(S+16m), after the S..S+15m signal window. A FR 2004 week is public at its `available_at` (Thursday 16:15 New York, 8-9 days after the Wednesday as-of; the file's rule), and is used only at a decision session whose 15:30 fill is later. FedInvest `eod_px` is used only as the fill at about 15:30 New York of its own date (the batch-45 convention; the price is posted the next day at 13:00, so it is never a signal input); equal-risk weights use returns through the previous session only. The CLOCKWF-1 book is the frozen machine's own 2019-2024 test-year output.


## Part 2. Results (run after Part 1 was saved)

Cells: trades, gross and net bp per trade, floored daily t (net). FAILS-1 is continuous: trades = rebalances and per-trade = window sum / rebalances (ruling F11). Costs desk-v1 at USD 3k DV01 per order (S2: tick-v1); FAILS-1 net includes the SOMA fee. Stress = one tick per side plus fees (SPTONE-1 futures), two ticks (S2), 2x desk cost (FAILS-1).

### SPTONE-1

| arm | development | validation | recent | gross / RT (dev) | stress net (dev) | dev sub-periods + | L0 | batch 16 | recent net > 0 | Holm p | corr CLOCKWF-1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 | 70, +0.24 / +0.20 (+0.37) | 58, -0.18 / -0.22 (-0.31) | 38, -0.65 / -0.69 (-0.59) | +6.1x | -0.09 | 2/3 | fail | no | no | 1.00 | -0.035 |
| S1 | 60, -0.18 / -0.22 (-0.19) | 51, -1.33 / -1.37 (-0.82) | 36, -2.34 / -2.38 (-0.83) | -4.5x | -0.52 | 1/3 | fail | no | no | 1.00 | -0.016 |
| S2 | 75, +0.57 / -0.03 (-0.06) | 60, -0.28 / -0.88 (-1.02) | 39, -0.21 / -0.81 (-0.46) | +0.9x | -0.53 | 1/3 | fail | no | no | 1.00 | -0.028 |
| S3 | 47, -0.34 / -0.38 (-0.61) | 44, -0.88 / -0.92 (-1.37) | 23, +0.20 / +0.16 (+0.11) | -8.6x | -0.68 | 1/3 | fail | no | yes | 1.00 | -0.015 |
| S4 | 21, +1.61 / +1.57 (+1.57) | 12, -0.02 / -0.06 (-0.03) | 2, +3.74 / +3.70 (+1.10) | +40.6x | +1.27 | 2/3 | fail | no | yes | 0.70 | -0.005 |
| S5 | 6, +2.73 / +2.69 (+1.33) | 5, +1.21 / +1.17 (+0.44) | 0, n/a / n/a (n/a) | +68.9x | +2.40 | 2/3 | fail | no | no | 0.92 | +0.010 |

### FAILS-1

| arm | development | validation | recent | gross / RT (dev) | stress net (dev) | dev sub-periods + | L0 | batch 16 | recent net > 0 | Holm p | corr CLOCKWF-1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 | 71, +0.13 / -0.07 (-0.43) | 46, +0.51 / +0.26 (+0.74) | 23, -0.29 / -0.45 (-1.08) | +0.6x | -0.16 | 1/3 | fail | no | no | 1.00 | +0.013 |
| S1 | 34, +0.67 / +0.23 (+0.59) | 30, +0.72 / +0.37 (+0.78) | 8, +0.77 / +0.45 (+0.55) | +1.5x | +0.11 | 2/3 | fail | no | yes | 1.00 | -0.025 |
| S2 | 71, +0.03 / -0.03 (-0.53) | 46, +0.15 / +0.10 (+0.95) | 23, +0.01 / -0.03 (-0.24) | +0.5x | -0.05 | 1/3 | fail | no | no | 1.00 | +0.038 |
| S3 | 73, +0.13 / -0.07 (-0.41) | 42, +0.54 / +0.19 (+0.46) | 24, -0.34 / -0.51 (-1.16) | +0.6x | -0.16 | 1/3 | fail | no | no | 1.00 | -0.006 |
| S4 | 71, +0.01 / -0.03 (-1.13) | 46, +0.12 / +0.08 (+0.67) | 23, +0.05 / -0.00 (-0.03) | +0.3x | -0.06 | 1/3 | fail | no | no | 1.00 | +0.014 |
| S0 | 64, +0.09 / -0.13 (-0.67) | 46, +0.51 / +0.26 (+0.74) | 23, -0.29 / -0.45 (-1.08) | +0.4x | -0.23 | 1/3 | fail | no | no | 1.00 | +0.013 |

### Data audit

- SPTONE-1 items (non-staff, 2010-06..2024): 958; after blackout 908, prerecorded 888, 08:00-14:45 642, ZF session 622, release filter 599 (development 287, validation 185, recent 127). Signals |z| >= 1: 77 / 62 / 41 (30% of eligible items, as the card expected). The card's ~140 development trades counted items before the 08:00-14:45 and release filters.
- Text: {'html': 997, 'pdf': 1, 'none': 1} (one item has no url); median anchor sentences 12, median H + D 2; tone mean +0.046, sd 0.321.
- Trade drops (H1 / S1 / S2): {'H1': {'no_exit_session': 0, 'roll_inside': 9, 'no_entry_price': 0, 'no_exit_price': 5}, 'S1': {'no_exit_session': 0, 'roll_inside': 28, 'no_entry_price': 0, 'no_exit_price': 5}, 'S2': {'no_exit_session': 0, 'no_strip': 1, 'no_price': 5}}.
- FAILS-1 weeks: old series 2010..2013-03 169, new 2013-04..2018 300, 2019-2024 313; spliced weeks 52; publication lag 8-9 days; development weeks with z >= 1.5: 44 (>= 2: 28). PDFASUFDC equals the first difference of PDFASUFDA in 99.5% of old weeks (3 mismatches), which supports reading PDFASUFDA as the level.
- FAILS-1 H1 P&L parts, development: desk cost 6.2 bp, SOMA fee 8.1 bp, gross +9.1 bp over 1856 sessions; roll trades {'development': 92, 'validation': 49, 'recent': 27}.
- CLOCKWF-1 2019-2024 book recomputed with the frozen machine: Sharpe 1.05 on 1498 sessions (batch 45 found 1.05). Seal: latest date loaded 2024-12-31.

### Verdict (screen N)

**Both cards fail L0 on every arm; no arm meets batch 16 admission; no book candidate.** Every arm is uncorrelated with CLOCKWF-1 (|r| < 0.04), but there is nothing to add.

- SPTONE-1 H1: development 70 trades at +0.20 bp net (t +0.37), negative in validation and recent. Gross clears 3x the round trip in development only because ZF's round trip is small; the sign does not hold. The best development arm, S4 (Chair only, 21 trades, +1.57 bp, t 1.57), is under-powered and is flat in validation (12 trades, -0.06 bp). The 5-day exit (S1) and the red pack (S2) lose in every window. The 'market missed the tone' subset (S3) is the worst in development and validation.
- FAILS-1 H1: 71 rebalances, 357 development weeks held, net -5.1 bp in total over 7.5 years (t -0.43); gross is 0.64x the desk cost; positive only in 2011-12 and in validation (2019-2022, +11.9 bp, t +0.74), negative in recent. The event version S1 is positive in all three windows (dev +0.23, val +0.37, recent +0.45 bp per trade) but with 34 development trades, t below 0.8, gross 1.5x cost and the SOMA-fee-only financing of the short on-the-run (ruling F8), which flatters it. The on-the-run premium does not compress after published fails by more than the cash costs.

### Process notes

- After Part 1 was saved, the first full run exposed two code bugs, fixed before these numbers: an int64 overflow in the 1-minute price lookup key (large instrument ids from 2019 on) that silently dropped 30 development entries (fixed by a dense instrument code; H1 development moved from 61 to 70 trades), and an empty url in one 2024 item. A unit test then found that `signal_at` compared microsecond and nanosecond integers for non-nanosecond inputs; the FR 2004 file is nanosecond, so the run was not affected, and the function now converts both sides. No rule, window or lexicon word changed; the lexicon hash is the one in Part 1.
- Cash legs, carry, SOMA fee and desk cash buckets come from screen J's batch-45 code (`b45j/run_b45j.py`, sha256 pinned), and the CLOCKWF-1 book from the frozen machine it imports. Screen M's folder was not read.
- The scout's citations (Apel and Blix Grimaldi 2012, Gardner, Scotti and Vega 2022, Fleming and Garbade 2005, Duffie 1996, Neuhierl and Weber 2019) were not read or verified; nothing here rests on them.
