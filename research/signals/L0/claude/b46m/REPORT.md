# L0 batch 46, screen M (Claude): SPTONE-1 and FAILS-1

Binding: `research/signals/L0/batch_2026-12-09_b46_data.md` (pre-registration and pass rules), the
"Common rules" of `research/signals/L0/batch_2026-12-08_b31_clocks.md`, and the "Card 2 · SPTONE-1"
and "Card 3 · FAILS-1" sections of `research/ideas/round46_2026-12-09/SCOUT_DATA.md`. Run id
`claude-r0-20261209`; cost `desk-v1` at USD 3k DV01 per order (`tick-v1` for the SR3/ED pack arm),
never printed. Code `run_b46m.py`, tests `test_run_b46m.py`. This build was written without reading
any other batch 46 build. Reproduce from the repository root:

    uv run --locked python research/signals/L0/claude/b46m/run_b46m.py
    uv run --locked pytest research/signals/L0/claude/b46m/test_run_b46m.py

Everything below is an aggregate: no price level and no cost parameter.

## 1. Rulings and public-time assumptions (written before any return was computed)

Sections 1 and 2 were written after the signal-only pass (`run_b46m.py --signals`, which reads the
speech texts and the FR 2004 series but no price) and before the first full run. The same text is
the `RULINGS` block of `run_b46m.py`, copied into `results.json`.

### common

- C1 Seal. Nothing dated 2025-01-01 or later is read. Parquet inputs are filtered on their date (and hive year) at read time; the speech CSV, the GSW curve CSV and the release calendars are streamed row by row and rows dated 2025 or later are discarded before they enter any frame; no speech text of 2025 or later is opened. Every input passes guard(); results.json records the latest date loaded per input and a test asserts it is before 2025-01-01.

- C2 Windows (batch 46 table). SPTONE-1: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024 (by speech date). FAILS-1: development 2011-07-01..2018-12-31 (FedInvest history starts 2011-07-01), validation 2019-2022, recent 2023-2024. Each window is simulated on its own from flat to flat and all three are reported apart.

- C3 Costs. desk-v1 at USD 3k DV01 per order through ustalpha.eval.desk_cost (futures at the root, cash at the remaining-maturity bucket UST2YR..UST30YR), tick-v1 for the SR3/ED pack (ustalpha.screen.marks.stir_order_cost_bp), never written. Stress: futures arms one tick per side plus USD 1.25 per contract per side instead of desk-v1 (ZF tick 1/128 point; packs: one extra tick per side on top of tick-v1); cash arms 2x every order cost (same holdings; the SOMA fee is carry and is not doubled).

- C4 Statistics. Daily net series on the window's sessions (zero when flat). Floored t = mean / max(iid SE, Newey-West lag 10 SE, Newey-West lag 21 SE) of the daily net. Trades: SPTONE-1 = one per traded item; FAILS-1 = a maximal run of sessions with a nonzero position of one sign (a rebalance or an on-the-run switch stays in the trade). Gross per trade excludes all costs; net = gross - order costs - SOMA fee. G/RT = mean gross per trade / mean order cost per trade (all orders of the trade: entry, exit, rebalances, switches, rolls); for a one-order-in one-order-out trade it is gross over round trip.

- C5 L0 gates (development; PROCESS section 1 as batch 31): floored t >= 2.0; net > 0 in 2 of 3 sub-periods (2010-06-07..2012 (cash: 2011-07-01..2012), 2013-15, 2016-18); G/RT >= 3; validation MDE per trade = 2.0 x sd(net per trade) / sqrt(4 x development trades a year) <= development mean net per trade; under 100 development trades the arm is underpowered and cannot pass (batch 31).

- C6 Book admission (batch 16 + batch 31): mean daily net > 0 in development and in validation; development floored t >= 1.0; mean daily net without the five best days > 0 in each of the two windows; the largest calendar year <= 40% of development net and <= 60% of validation net (ustalpha.book.ledger.year_share); daily correlation with the EOM-1 proxy < 0.3 on the pooled development and validation sessions both series hold; and recent mean daily net > 0. Only H1 can be admitted; secondaries are reported.

- C7 EOM-1 proxy. Long ZN from the 15:00 mark of E-3 to the 15:00 mark of E (E = last ZN marked session of the calendar month), booked as daily 15:00-to-15:00 held-contract returns on E-2, E-1 and E; zero elsewhere; no cost.

- C8 Holm. Within each card over H1 and its secondaries (SPTONE-1: H1, S1-S5; FAILS-1: H1, S0-S4), per window, two-sided normal p of the floored t. Information only.

- C9 CLOCKWF-1. Its 2019-2024 daily book is recomputed with the frozen script research/signals/L0/claude/b42_recon/clockwf1_frozen.py (sha256 asserted; load_inputs, run_machine; test years 2019-2024, primary lag, OPS-1 footprint). Correlation = Pearson of the two daily nets on 2019-2024 sessions both calendars hold.

- C10 Public times. FR 2004: the file's available_at (Thursday 16:15 New York of the following week, 8.8-9.9 days after the Wednesday as-of date; Friday after a holiday). Speech text: public at S, the release time on the item's cover (time_source = pdf). Futures minute bars: a bar is known at its close. FedInvest eod: about 15:30 New York (cash library mark check). GSW curve for futures DV01: the last row strictly before the session (library). SOMA lending fees: operations published by 13:00 New York.

### SPTONE-1

- T1 Items scored. Every Board item (speech or testimony) dated before 2025 by the Chair, a Vice Chair, a Governor or the Vice Chair for Supervision with a text page on disk (staff excluded, as the card). They are ordered by release time (ts_utc, then url).

- T2 Text. The article body of the item's page (div col-xs-12 col-sm-8 col-md-8 inside id=article): its <p> paragraphs in order, stopping at a paragraph or heading reading References, Footnotes or Notes, skipping footnote paragraphs (those containing 'Return to text'). No PDF fallback is needed: every 2010-2024 item has a page; an item whose body has under 200 characters is listed and not scored.

- T3 Lexicon (frozen; LEXICON in the code and REPORT.md; sha256 asserted). Neither candidate list named by the card (Gardner-Scotti-Vega 2022; Apel and Blix Grimaldi 2012) is on disk and there is no network for this screen, so the list is this build's own, written in the Apel-Blix Grimaldi noun-modifier style before any price was loaded: (a) policy phrases (hawk / dove) counted directly, longest match first, non-overlapping; (b) after removing (a), a direction modifier (up / down) within 4 tokens of an economic noun (rise is hawkish: inflation, prices, wages, growth, activity, employment, labor market, ...; rise is dovish: unemployment, slack, ...) counts once per noun occurrence with the nearest modifier (ties: the preceding one). Hawk = up x hawkish noun or down x dovish noun; dove = the reverse. Negation is not handled.

- T4 Tone. Sentences are split at . ! ? followed by space and an upper-case letter, digit, quote or bracket, and at paragraph ends. Only sentences containing an anchor word (inflation, rate, rates, policy, accommodation, tightening, labor market, employment; whole words, case-insensitive, hyphens read as spaces) are counted. T = (H - D) / (H + D + 1); an item with no anchor sentence has T = 0.

- T5 Novelty. History = scored items released strictly before S. sd = sample sd (ddof 1) of T over the last 50 history items (all speakers); reference mean = mean T of the speaker's last 10 history items when the speaker (last name) has at least 5 history items, else the mean of the last 50 all-speaker items. z = (T - reference) / sd; at least 20 history items are required (the first items of 2010 have fewer), else no z.

- T6 Trade filter (card rule 1 + SPK-1). Roles as T1; not in_blackout; time_source = pdf (time_usable is True on every row of the file, so it filters nothing; the cover time is SPK-1's definition of a usable time; feed-only clocks often record the posting time); 08:00 <= S <= 14:45 New York; no 08:30 BLS release (us_bls_0830_2009_2026.csv) or 10:00 release (us_1000_rule_releases.csv, any status) with its time inside [S-5m, S+16m]; not pre-recorded; the date is a ZF session with the prices below. |z| >= 1 trades.

- T7 Prices. ZF front contract of the session of S (rates_1m panel v2). P(t) = close of the last one-minute bar of that contract starting strictly before t and at or after t-5m on the same New York date; missing -> the item is listed, not traded. Entry P(S+16m) (the bar starting at S+15m, one bar of latency after the S+15 decision; SPK-1). The contract entered is held to the exit (never rolled): its 15:00 mark on a session = close of its last bar starting 14:00-14:59 New York (norm ohlcv-1m, same contract). H1 exit = that mark on the next ZF marked session after the session of S. A missing exit mark: listed, not traded.

- T8 P&L. Position -sign(z) units of USD 3k DV01 (short ZF when hawkish). Yield bp = position x price change x 100 / dv01_bp, dv01_bp = library synthetic-CTD DV01 (ustalpha.risk.dv01 via ustalpha.screen.marks, GSW curve cut at 2024-12-31) of the session at the start of each interval. Booked daily at the 15:00 marks: entry -> mark of the session of S, then mark to mark (a missing intermediate mark spans). Cost: two desk-v1 ZF orders (entry booked on the entry session, exit on the exit session). Reported beside the stress: SPK-1's event-time cost (entry order at 4x).

- T9 Secondaries. S1: exit at the 15:00 mark of the fifth ZF marked session after the session of S. S2: the red pack (quarterly forward positions 5-8, the strip's ranking on the session of S; GE before 2022-06-06, SR3 from it), entry at each leg's P(S+16m), exit at each leg's 15:00 mark (last 14:00-14:59 bar) on the next session, equal-weight rate bp per USD 3k DV01, tick-v1 cost (tick = strip tick of each leg), stress one more tick per side. S3: H1 trades where the ZF yield move from P(S) to P(S+15m) opposed the tone (yield fell after a hawkish item or rose after a dovish one) or its absolute size was below the median absolute move over all earlier H1-eligible items with prices (at least 20 earlier; strictly earlier). S4: role Chair only. S5: kind testimony only.

### FAILS-1

- F1 Series. Fails to deliver, Treasury: PDFASUFDA (level, as-of 2001-07-04..2013-03-27; PDFASUFDC on file equals its weekly change, checked) then PDFTD-USTET (Treasury excluding TIPS, 2013-04-03 on). S3 uses fails to receive (PDFASUFRA, PDFTR-USTET). The only definitional break used is 2013-04 (the keyid changes). The new series' SBN2015, SBN2022 and SBN2024 flags keep the same keyid and description and are treated as continuous, as the card's own counts do (405 new-series weeks 2013-04..2020 and 47 z >= 1.5 weeks 2014-04..2020).

- F2 Signal. z of as-of week k = (log fails_k - mean of the 52 previous weekly log values) / their sd (ddof 1), the current week excluded. Old-series weeks use old-series history. New-series week j (0-based) with j < 52 uses the level-spliced history (the last 52 - j old values followed by the j new ones); from j = 52 only new values. S0 ('drop those weeks'): the position is flat while the latest known week is one of those 52 spliced weeks.

- F3 Publication lag. At each decision the latest as-of week with available_at strictly before 15:00 New York of the decision session is used (a Thursday 16:15 release is known on Friday; a Friday release after a holiday is not known that Friday). A test checks the as-of week used is at least 8 days before the decision.

- F4 Decision sessions. Weekly: the last FedInvest master session of each calendar week (normally Friday; Thursday when Friday is not a session). w = -clip(z/2, -1, 1); the book trades to w at that session's eod only when |w - w_held| >= 0.5 (from flat at the start of each window).

- F5 Position. w units of the basket: for each tenor (H1: 2, 5, 10) long w x USD 3k DV01 of the on-the-run and short w x USD 3k DV01 of the first off-the-run (DV01-neutral; w < 0 shorts the on-the-run). Equal risk is read as equal DV01 per pair (the card fixes 3k per leg). On-the-run identity as of each date: the newest original issue of the term whose first FedInvest eod price is on or before the session (no when-issued prices on FedInvest; for every 2011-2024 issue that is its issue date); first off-the-run = the issue auctioned before it. When the identity changes the legs move at that eod (orders on every changed CUSIP). Orders are netted per CUSIP.

- F6 Marks and carry. Cash library marks (pnl._cash_marks: eod price checked against the 11:15-11:45 survey published by 15:30, within 10 bp). Long P&L of one unit between consecutive usable marks j -> i of a CUSIP, yield bp: (clean + accrued at T+1 + coupons paid between the settlement dates - dirty_j - dirty_j x GC financing) / DV01_j; GC = SOFR from 2018-04-02, EFFR before (cashrv.financing); short legs earn it. SOMA fee on short legs: the SOMA lending weighted-average fee above 5 bp on nights the CUSIP was lent in an operation published by 13:00 (cashrv.financing.soma_charges), via dirty_j / DV01_j. Holdings are constant in DV01 between marks. Specialness beyond the SOMA fee is not modelled.

- F7 Missing marks. An order is executed only on a session where every CUSIP it touches (held before or after) has a usable mark; otherwise it waits for the next such session (a later decision replaces it). The P&L of a held CUSIP without a usable mark is booked at its next usable mark. At the window's last session everything is closed.

- F8 Secondaries. S0: H1 flat during the 52 spliced weeks. S1 (event): at a decision with z >= 1.5 and no open position, w = -1 for 20 master sessions (exit at that eod), no stacking. S2: 10-year pair only. S3: fails to receive. S4: the 30-year bucket only (the 30-year on-the-run against its first off-the-run).

## 2. SPTONE-1 frozen lexicon

The list was written and its hash fixed before any price was loaded; `run_b46m.py` refuses to score
if the hash differs. sha256 of the canonical JSON (`json.dumps(sort_keys=True,
separators=(",", ":"))`): **`e3a130e1e0dd81c68f773dbb4ff2a9f3cf727854aa6dfe3ee9d826171c4d5887`**.

- `anchor` (8): inflation, rate, rates, policy, accommodation, tightening, labor market, employment.
- `hawk_phrases` (59): raise rates, raising rates, raise interest rates, raising interest rates, raise the federal funds rate, raising the federal funds rate, raise the target range, raising the target range, increase in the federal funds rate, increases in the federal funds rate, increase the federal funds rate, increasing the federal funds rate, rate increase, rate increases, rate hike, rate hikes, policy tightening, monetary tightening, tightening of policy, tightening of monetary policy, tighten policy, tighter policy, tighter monetary policy, firming of policy, remove accommodation, removing accommodation, removal of accommodation, removal of policy accommodation, withdraw accommodation, withdrawing accommodation, withdrawal of accommodation, withdrawal of policy accommodation, reduce accommodation, reducing accommodation, reduction in accommodation, less accommodative, normalization of policy, normalization of monetary policy, policy normalization, normalize policy, normalizing policy, reduce the balance sheet, reducing the balance sheet, shrink the balance sheet, shrinking the balance sheet, balance sheet runoff, taper, tapering, reduce the pace of purchases, reduce the pace of asset purchases, slow the pace of purchases, restrictive, sufficiently restrictive, overheating, overheat, inflation pressures, inflationary pressures, upside risks to inflation, de-anchoring.
- `dove_phrases` (46): accommodative, highly accommodative, accommodative policy, additional accommodation, further accommodation, continued accommodation, maintain accommodation, substantial accommodation, lower rates, lower interest rates, cut rates, cutting rates, rate cut, rate cuts, lower the federal funds rate, lowering the federal funds rate, reduce the federal funds rate, reductions in the federal funds rate, lower the target range, lowering the target range, easing, ease policy, policy easing, monetary easing, additional asset purchases, further asset purchases, expand asset purchases, expanding asset purchases, large-scale asset purchases, patient, patience, exceptionally low, extended period, lower for longer, low for long, stimulus, stimulate, support the recovery, headwinds, downside risks, disinflation, deflation, deflationary, considerable slack, shortfall, shortfalls.
- `nouns_rise_hawkish` (24): inflation, inflation expectations, core inflation, prices, price pressures, wages, wage growth, labor costs, growth, economic growth, economy, economic activity, activity, spending, consumer spending, demand, employment, job gains, payrolls, hiring, labor market, labor markets, resource utilization, output.
- `nouns_rise_dovish` (6): unemployment, unemployment rate, slack, underemployment, underutilization, layoffs.
- `modifiers_up` (32): higher, high, rising, rise, rises, rose, risen, increase, increases, increased, increasing, elevated, strong, stronger, strengthening, strengthened, robust, solid, faster, accelerating, accelerated, accelerate, firming, firmed, upward, upside, tight, tighter, above, pick, picked, picking.
- `modifiers_down` (35): lower, low, falling, fall, falls, fell, fallen, decline, declines, declined, declining, decrease, decreased, decreasing, weak, weaker, weakening, weakened, subdued, soft, softer, softening, slow, slower, slowing, slowed, sluggish, muted, modest, downward, downside, contained, below, fragile, disappointing.

Scoring rule: see ruling T3 (phrases first, longest match, non-overlapping; then each economic noun
paired with the nearest direction modifier within 4 tokens in the same anchor sentence).

### Signal-only checks (no price read)

- SPTONE-1: 997 items scored (1 Board item with under 200 characters of body text is not scored);
  977 have a z (the first 20 items of 2010 lack history). 9.6% of items have no anchor sentence
  (T = 0). Mean 5.1 hawk and 4.6 dove counts per item; T has mean +0.01 and sd 0.32; 28% of items
  have |z| >= 1.
- FAILS-1: the on-file check of the card's splice holds: PDFASUFDC equals the weekly change of
  PDFASUFDA on 99.5% of weeks. Weekly counts match the card exactly: 169 old-series weeks
  2010..2013-03 and 405 new-series weeks 2013-04..2020; 12 old-series weeks and 47 new-series weeks
  (2014-04..2020) with z >= 1.5. Publication lag on file 8.8-9.9 days. 52 spliced weeks.

## 3. Data checks (counts only)

- Seal: the latest date loaded by any input is 2024-12-31 (per-input dates in `results.json`
  `seal`). FR 2004 rows published in 2025 (the as-of week of 2024-12-25) are filtered out at read
  time.
- SPTONE-1: 956 scored items in 2010-06-07..2024-12-31. Removed in order: blackout 50, feed-only
  time 43, outside 08:00-14:45 234, a release in [S-5m, S+16m] 23, pre-recorded 16, not a ZF session
  23. That leaves 567 items with prices, 161 of them with |z| >= 1 (development 74, validation 53,
  recent 34). The card expected about 140 development trades because it counted before the clock
  filters. No item lacked an entry or exit price. The S2 pack lost 14 GE items to a missing leg
  price. The CLOCKWF-1 recomputation (test years 2019-2024) has 1,498 sessions and Sharpe 1.05, as
  the published 1.04-1.05.
- FAILS-1: 3,375 FedInvest sessions 2011-07-01..2024-12-31; on-the-run switches: 153 (2-year), 155
  (5-year), 54 (10-year), 54 (30-year); 706 weekly decisions; the as-of week used is always 9 days
  before the decision (minimum and median). H1 rebalances: 78 / 49 / 24 (development / validation /
  recent); one order per window waited for a usable mark.

## 4. Results

Net = desk-v1 at USD 3k DV01 per order (S2: tick-v1). All figures are bp of yield (S2: rate bp) per
USD 3k DV01 unit per trade. t = floored daily t (C4). G/RT = mean gross / mean order cost per trade.
Stress = one tick + fees per side (futures) or 2x cost (cash). Holm p = within-card adjusted p
(two-sided).

### SPTONE-1

| arm | window | trades | gross | net | t | G/RT | stress net | stress t | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 (ZF to next 15:00) | development | 74 | +0.60 | +0.56 | +0.84 | 15.2 | +0.23 | +0.34 | 1.00 |
| | validation | 53 | -0.01 | -0.05 | -0.06 | <0 | -0.39 | -0.43 | 1.00 |
| | recent | 34 | -0.86 | -0.90 | -0.65 | <0 | -1.31 | -0.95 | 1.00 |
| S1 (exit D+5) | development | 74 | -0.66 | -0.70 | -0.54 | <0 | -1.03 | -0.80 | 1.00 |
| | validation | 53 | -1.09 | -1.13 | -0.61 | <0 | -1.46 | -0.78 | 1.00 |
| | recent | 34 | -3.12 | -3.16 | -1.01 | <0 | -3.57 | -1.14 | 1.00 |
| S2 (red pack) | development | 70 | +0.80 | +0.20 | +0.32 | 1.3 | -0.80 | -1.25 | 1.00 |
| | validation | 43 | +0.35 | -0.25 | -0.23 | 0.6 | -1.25 | -1.06 | 1.00 |
| | recent | 34 | -0.88 | -1.48 | -0.85 | <0 | -2.48 | -1.42 | 1.00 |
| S3 (market missed the tone) | development | 50 | +0.03 | -0.01 | -0.01 | 0.9 | -0.34 | -0.39 | 1.00 |
| | validation | 39 | -0.78 | -0.82 | -0.84 | <0 | -1.16 | -1.15 | 1.00 |
| | recent | 23 | -0.13 | -0.17 | -0.11 | <0 | -0.58 | -0.36 | 1.00 |
| S4 (Chair only) | development | 26 | +1.57 | +1.53 | +1.12 | 39.6 | +1.19 | +0.88 | 1.00 |
| | validation | 13 | +0.16 | +0.12 | +0.07 | 4.0 | -0.21 | -0.12 | 1.00 |
| | recent | 0 | - | - | - | - | - | - | - |
| S5 (testimony only) | development | 6 | +2.47 | +2.43 | +1.11 | 62.2 | +2.08 | +0.98 | 1.00 |
| | validation | 3 | +2.62 | +2.58 | +0.63 | 66.1 | +2.25 | +0.55 | 1.00 |
| | recent | 0 | - | - | - | - | - | - | - |

| arm | dev sub-periods (2010-12/13-15/16-18) | validation years 19-22 | recent 23-24 | L0 | book admission | recent net > 0 | corr CLOCKWF-1 |
|---|---|---|---|---|---|---|---:|
| H1 | - + + | - + + + | - - | fail (t, MDE, < 100 trades) | no (val net, dev t, ex-best-5, year shares, recent) | no | -0.01 |
| S1 | - + - | - + - + | - - | fail | no | no | -0.07 |
| S2 | - + + | - - + + | + - | fail | no | no | -0.02 |
| S3 | - + + | - + - + | + - | fail | no | no | -0.01 |
| S4 | - + + | - + + + | none | fail | no | no trades | -0.00 |
| S5 | + + + | - + 0 + | none | fail | no | no trades | +0.01 |

- H1 at SPK-1's event-time cost (entry order at 4x): development net +0.50 bp per trade.
- H1 development: longs (dovish items) +1.01 bp per trade, shorts (hawkish items) +0.18.
- Daily correlation with the EOM-1 proxy: +0.10 (H1).

### FAILS-1

| arm | window | trades | gross | net | t | G/RT | stress net | stress t | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 (2/5/10 basket) | development | 52 | -0.02 | -0.43 | -0.87 | <0 | -0.59 | -1.20 | 1.00 |
| | validation | 26 | +0.94 | +0.30 | +0.22 | 4.5 | +0.09 | +0.07 | 1.00 |
| | recent | 19 | -0.11 | -0.29 | -0.26 | <0 | -0.46 | -0.41 | 1.00 |
| S0 (spliced weeks flat) | development | 46 | +0.06 | -0.39 | -0.68 | 0.3 | -0.58 | -1.00 | 1.00 |
| | validation | 26 | +0.94 | +0.30 | +0.22 | 4.5 | +0.09 | +0.07 | 1.00 |
| | recent | 19 | -0.11 | -0.29 | -0.26 | <0 | -0.46 | -0.41 | 1.00 |
| S1 (z >= 1.5, 20 sessions) | development | 20 | +0.56 | -0.59 | -0.37 | 1.9 | -0.89 | -0.56 | 1.00 |
| | validation | 15 | +1.80 | +0.87 | +0.40 | 6.0 | +0.57 | +0.26 | 1.00 |
| | recent | 4 | +2.28 | +1.38 | +0.56 | 7.2 | +1.07 | +0.43 | 1.00 |
| S2 (10-year only) | development | 52 | +0.04 | -0.06 | -0.72 | 1.2 | -0.10 | -1.19 | 1.00 |
| | validation | 26 | +0.28 | +0.21 | +1.13 | 6.3 | +0.16 | +0.89 | 1.00 |
| | recent | 19 | -0.00 | -0.05 | -0.28 | <0 | -0.08 | -0.52 | 1.00 |
| S3 (fails to receive) | development | 46 | -0.13 | -0.61 | -0.93 | <0 | -0.81 | -1.23 | 1.00 |
| | validation | 28 | +0.48 | -0.34 | -0.30 | 2.3 | -0.55 | -0.48 | 1.00 |
| | recent | 17 | -0.28 | -0.50 | -0.37 | <0 | -0.70 | -0.53 | 1.00 |
| S4 (30-year only) | development | 52 | +0.02 | -0.04 | -1.10 | 0.3 | -0.09 | -2.40 | 1.00 |
| | validation | 26 | +0.16 | +0.10 | +0.27 | 2.7 | +0.04 | +0.11 | 1.00 |
| | recent | 19 | +0.07 | +0.01 | +0.15 | 1.3 | -0.04 | -0.40 | 1.00 |

| arm | dev sub-periods (2011-12/13-15/16-18) | validation years 19-22 | recent 23-24 | L0 | book admission | recent net > 0 | corr CLOCKWF-1 |
|---|---|---|---|---|---|---|---:|
| H1 | + - - | + + - - | - - | fail (all gates) | no (dev net, dev t, ex-best-5, year shares, recent) | no | -0.06 |
| S0 | + - - | + + - - | - - | fail | no | no | -0.06 |
| S1 | - - - | + + - + | - + | fail | no | yes | -0.03 |
| S2 | + - - | + + - + | - - | fail | no | no | -0.02 |
| S3 | + - - | - + - - | - - | fail | no | no | -0.02 |
| S4 | - - - | - + - - | - + | fail | no | yes | -0.00 |

- In H1 the SOMA fee on the short on-the-run legs (0.24 bp per development trade) is larger than
  the order costs (0.16 bp). Development gross is about zero.
- Daily correlation with the EOM-1 proxy: +0.02 (H1).

## 5. Verdict (screen M)

**SPTONE-1: rejected at L0.**

- H1 has the predicted sign in development (+0.56 bp net per trade, gross 15x the round trip), but
  the floored t is 0.84, there are only 74 trades (underpowered under batch 31), and the validation
  MDE (1.9 bp) is far above the effect.
- It is zero in validation (-0.05) and negative in recent (-0.90). Holding to D+5 (S1) loses in
  every window.
- The Chair and testimony arms (S4, S5) are positive in development but have 26 and 6 trades. They
  have no trades in recent and fail the t gate. No arm passes L0 or book admission.

**FAILS-1: rejected at L0.**

- H1 development gross is zero (-0.02 bp per trade). Net is -0.43 (t -0.87) after order costs and
  the SOMA fee on the short on-the-run legs.
- Validation is weakly positive (+0.30, t 0.22). Recent is negative.
- Only the event arm S1 and the 30-year arm S4 are positive in recent. S1 has 4 recent trades;
  S4's recent net is +0.01. No arm passes any development gate.

**CLOCKWF-1 correlation.** Both H1 are uncorrelated with CLOCKWF-1's 2019-2024 book (SPTONE-1
-0.01, FAILS-1 -0.06). Neither has an edge to add.

Batch rule: a card passes only if this build and build N agree. This report gives build M's side
only.

## 6. Caveats

- The lexicon is this build's own (ruling T3), not either published list. A different frozen list
  could score items differently. Negation is not handled.
- FedInvest eod is a valuation price, so fills at it are an assumption. Repo specialness beyond
  the SOMA fee is not modelled; it would make short on-the-run legs dearer still.
- The FR 2004 breaks of 2015, 2022 and 2024 are treated as continuous (ruling F1). A
  break-restarted z would leave 2015, 2022 and the second half of 2024 without a signal.

Files: `results.json` (every statistic by window, sub-period, year and side; censuses; rulings;
lexicon) and `trials.jsonl` (candidate ids `SPTONE-1/{H1,S1..S5}/b46m` and
`FAILS-1/{H1,S0..S4}/b46m`).
