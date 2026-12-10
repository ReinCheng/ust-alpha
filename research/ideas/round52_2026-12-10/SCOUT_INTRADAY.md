# Scout: intraday forced-flow clocks (round 52)

Claude (idea scout), 2026-12-10. Lens: fixed times of day when someone is forced to trade, and
whether they carry flow that CLOCKWF-1's daily 15:00 marks miss. **No return, P&L, volatility or
cost figure was computed.** Only sessions, events and minute-bar coverage were counted (ZN
`rates_1m` v2 panel and `norm/v1/ohlcv-1m`, cut at 2024-12-31). Desk-v1 is quoted only as a
ratio ("gross / round trip").

**Bottom line.** The intraday clock lens is almost fully mined. Every single-time-of-day card in
the record failed (London fix, settlement push, 16:00 close, last-30-minute LETF, Globex/Tokyo/London
opens, the 23-hour hour book, options pin). CLOCKMIN-1 put the clock machine on minute windows
around the **timed** clocks and found nothing beyond fake calendars. The one structural gap left is
the intraday path of the **untimed** forced-flow days (month-end, quarter-end). These are the
book's strongest clocks, and the month-end flow has known intraday loci: the London 16:00 fix, the
15:00 settlement and index close, and the post-close hour. CLOCKMIN-1 excluded them by
construction. One card is recommended (SLOTWF-1). A second (MEOVL-1) is listed but fails the
power gate on its priors. Both have low priors.

## 1. What is already tested on this lens

| clock | cards (outcome) | what it showed |
|---|---|---|
| London 16:00 WM/R fix (11:00 ET; 12:00 in US/UK DST-mismatch weeks) | LDNFIX-1 (b31, rejected) | 51-55 dev trades, about zero in every window. **Month-end fix days were excluded** (last two sessions and the first session of each month), and the falsification had 0-7 trades |
| CME settlement window (14:59:30-15:00 ET) | SEAS-1 / 1b / 1c (rejected; 1b holdout t -1.76), SETREV-1 (b31), SETMOM-1 (b34), FLIPTAS-1 (round 51, not run: cost-bound), TAS-1 (queue 12-06, held) | the push into 15:00 continues a little and does not pay. The 2011-15 continuation is gone in validation |
| 15:00-16:00 cash/equity close | CLOSE16-1 (b31), LETF-1 (b5), SETMOM-1 to 16:00 | no reversal after 16:00, even gross. LETF gross < 1x round trip |
| month-end index close | EOM-1 (15:00 clock; 16:00 secondary), EOMREV-1 (b22), EOMC-1 (b16), IDXDUR/IDXIN/IDXOUT-1, CASHDAY-1 (b51 report) | daily only: **no card split the month-end day into intraday slots** |
| 13:00 auction minute, post-auction hours | AUC-1, AUC-1b (13:05-16:05), AUCRES-1, AUCRV-1, AUCMID-1, CLOCKMIN-1 (M1-M5 around auction minutes) | covered. Rejected |
| 08:30 / 10:00 release minutes | GK-112/112C, PRE-1, ZQZT-1, EVCRV-1, INTRA-2, CLOCKMIN-1 | the minute edge is used up within about a minute. Rejected |
| Globex 18:00, Tokyo, London 03:00, US 08:20 opens | OPENVOL-1 (b36; Tokyo clock mis-set, corrected clock no better), SEAS-2 / 2c (hour book; 18:00 hour holdout -0.51 Sharpe), GK-097 and GK-127 (graded E), cx057, gk116 | no fixed hour pays net |
| options expiry, intraday | OPX-1, PIN-1, GAMMA-2, OPXCLK-1 (b51, never eligible) | rejected |
| Fed operations (POMO, buybacks) | OPS-1 (H1 validated thin; buyback holdout footprint from 2024-05-01 protected), OPCOVER-1, QEEDGE-1, QEPOST-1/1R, LDNFIX-1 exclusions | the only live intraday-clock sleeve. QE regimes are not forward-testable |
| vol-target / leveraged ETF close | LETF-1, RPV-1, VMDUR-1, CLOCKVOL-1, round-51 DEGROSS-1 | rejected or folded into RULEWF-1 (rejected) |
| closures, early closes | GAP-1, HOL-1, WKD-1/2 | rejected |
| intraday periodicity | SEAS-2, PER-1 (round 51, closure only) | rejected |
| ML on minute features | INTRA-1, INTRA-2, CHART-2, AGG-1, XFLOW-1, OFI-1b | no forecast layer. Gross per trade 0.1-0.5x round trip |
| clock machine on minutes | **CLOCKMIN-1** (b47, rejected) | timed clocks only. 2019-24 Sharpe 0.30, placebo pct 70, costs about 56% of gross (so gross about 1.8x round trip). "The clock information is at the session horizon" |

Reading. Intraday windows carry gross of about 1-2x the round trip. Only the daily, multi-session
month-end and event-day flows clear cost. So an intraday card can only add value in one way: it
must cut the noise of a flow that the daily book already earns. A new time of day is not enough.

## 2. Recommended cards

### Card A: SLOTWF-1, intraday slots of the month-end and quarter-end days (addition to the frozen clock machine)

- **Question.** Does the month-end/quarter-end flow sit in one intraday slot of day D, so that a
  slot cell has a better t than CLOCKWF-1's whole-day W2 at the same gross? Falsified if no slot
  cell is ever eligible, or if the book with slots is not better than CLOCKWF-1. Decision it changes:
  whether BOOK-3's forward ledger carries a slot variant.
- **Machine.** `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, unchanged except for the
  window menu of two clocks.
  - Eligibility stays: n >= 30, automatic-lag NW t >= 2.5, both training halves net > 0.
  - One argmax cell per clock, the same sizing, netting and OPS-1 exclusion.
  - 2013-2024 test years.
- **Clocks.** `month_end` and `quarter_end` only. `coupon15` is left out: coupon cash moves over
  Fedwire, with no intraday clock, and no 15th cell was ever held. The other 19 clocks are
  untouched.
- **Slots on session D** (ET; prices are the last close of 1-minute bars starting before the
  boundary; the 15:00 points are the harness marks):
  - S1: mark D-1 (15:00) to 08:20 D. Overnight, Tokyo and London. Japanese and foreign real money.
  - S2: 08:20 to L-1. L = London 16:00 in ET: 11:00, or 12:00 in DST-mismatch sessions. European
    real money before its valuation point and the WM/R fix.
  - S3: L+1 to 14:29.
  - S4: 14:30 to mark D. Index-extension buying into the settlement and bond-index close.
  - S5: mark D to 16:15 D. Post-settlement, equity close, overlay rebalancing (CME trades until
    17:00).
  - W1, W2 and W4 of these clocks stay in the menu, so slots must beat the daily cells.
- **Instruments.** The 12 of CLOCKWF-1. The red SR3/GE pack is not used in S1 (thin overnight
  prints). Added cells: 2 clocks x (11 + 4 x 12) = 118, so 1,090 cells in all. Early-close sessions:
  slots after the close are undefined.
- **Direction.** As in the machine: the sign of the training mean gross.
- **Placebos.** Both must hold for the slot-held sub-book:
  1. The frozen 200 fake calendars (weekday- and year-matched non-clock sessions), with the slot
     windows applied on the fake dates.
  2. A shift placebo: the same slot cells on the session five before month-end, when that session
     is no clock's date. This separates the month-end intraday flow from generic time-of-day
     patterns.
- **Pass (decision 2019-2024; 2013-2018 reported and must not fall).** All of these must hold:
  1. Book Sharpe >= CLOCKWF-1 + 0.10 on 2019-24 (>= 1.14), and >= 0.58 on 2013-18.
  2. NW t >= 2.5 on 2019-24.
  3. Slot cells held in at least 4 of the 12 test years.
  4. The slot-held sub-book is net > 0 on 2019-24 and above the 90th percentile of both placebos.
  5. Two independent builds agree.

  If no slot cell is ever eligible, the result is "no change", as with OPXCLK-1. There is **no
  2025-2026 read**: the windows lie inside the clock family's W2/W4 spans, which are spent.
- **Report items** (after the decision; descriptive):
  - the per-slot training t paths;
  - for the held month-end cells, the share of the W1+W2 gross that falls in each slot;
  - the London-clock check on the 12:00 fix month-ends.
- **Events** (ZN panel sessions with more than 300 bars; the machine drops the 2020 no-mark days):

  | clock | dev 2010-06..2018 | val 2019-22 | recent 2023-24 | London fix at 12:00 ET (dev/val/recent) |
  |---|---|---|---|---|
  | month_end | 103 | 48 | 24 | 9 / 4 / 3 |
  | quarter_end | 35 | 16 | 8 | 1 / 1 / 1 |

  - ZN has a 1-minute bar at every slot boundary on 94/103, 43/48 and 23/24 month-ends. The missing
    ones are minutes with no trade, and the last-close rule prices them.
  - The quarter-end clock reaches n >= 30 training events only for test years from about 2019. Its
    slots can enter only late, as in the frozen run (quarter_end/W1 held 2018-2024).
- **Closest tested.**
  - CLOCKMIN-1: the same machine on minute windows, but timed clocks only, with windows anchored on
    the release minute. Here the clocks are untimed and the windows are fixed clock slots.
  - EOM-1, EOMREV-1, CASHDAY-1: daily month-end only.
  - LDNFIX-1: the fix, but with month-end days excluded.
- **Expected gross vs desk-v1 round trip.** The best slot is perhaps 2-5x, most likely below the
  3x L0 line. Reasoning:
  - CLOCKMIN-1's minute cells grossed about 1.8x.
  - The month-end cells are the book's largest gross, and the capacity study says the book is bound
    by noise, not cost.
  - A slot pays only if at least a quarter of the held month-end cell's gross sits in one slot of
    one to three hours. That slot's sd is a fraction of the three-session W1 sd.
  - Power: with about 80-100 training events, the gate needs a slot mean of about 0.25-0.3 slot sd.
    That is plausible only under strong concentration.
- **Portfolio fit.** It replaces a month-end cell rather than adding one. Same direction family as
  EOM-1 and CLOCKWF-1 month_end, so correlation with the current month-end cell will be high. The
  gain, if any, is lower variance.
- **Honest prior.**
  - About 8% that it passes.
  - About 25% that some slot cell becomes eligible in some year (two clocks x 59 cells add noise:
    the CLOCKWF-2 failure mode, kept small here).

### Card B: MEOVL-1, month-end overlay rebalancing hour (standalone L0 card; stops at the power gate unless the prior is raised)

- **Rule.**
  - Month-end session D.
  - rel = ES return minus ZN return, both from the previous month-end's 15:00 mark to the 14:59 bar
    close on D. These are front contracts, chained without crossing a roll; a roll inside the month
    uses each contract's own marks.
  - Long ZN if rel > 0 (balanced funds and overlay managers sell equity futures and buy bond futures
    after equities outperform); short if rel < 0.
  - Entry: the first price after the 15:00 mark. Exit: the close of the 16:14 bar. USD 3k DV01,
    desk-v1.
  - S1: UB. S2: the same rule 15:00 D-1 to 15:00 D (overlap check with REB-1). No thresholds, no
    free parameter.
- **Events.** 103 dev / 48 val / 24 recent month-ends (ES `ohlcv-1m` covers 2010-2024 on disk).
- **Counterparty.** Pension and balanced-fund overlay managers who rebalance at the month-end close,
  mostly with futures, in the thin post-settlement hour.
- **Closest tested.**
  - REB-1: daily 15:00 to 15:00; its timing part was about 0 and the effect sat in equities.
  - REBALTH-1 and REBALDR-1 (b49): daily, threshold and continuous.
  - EQS-1: 3-month.
  - LETF-1 and CLOSE16-1: not month-end, not signed by relative performance.
  - This card differs only in the hour and the month-end restriction.
- **Expected gross.** About 1-3x round trip. The overlay share of Treasury futures volume is small,
  and REB-1 found no bond-side timing at the daily horizon.
- **Power gate.**
  - N_eff = 103 in dev.
  - The validation MDE needs a mean of about 0.2 x the slot's sd. The plausible effect is below
    that.
  - Under PROCESS section 1 it therefore stops at L0 without an extract.
  - It is listed so that it is not re-proposed. It can be run only as a labelled, exploratory report
    row inside SLOTWF-1's batch (signed S5, ZN).
  - As a new family (rebalancing, footprint ZN 15:00-16:15 on month-end days), it would keep one
    pre-registered 2025-26 read.
- **Honest prior.** About 3%.

No third card: every other clock on the lens is tested or fails on data or power (section 3).

## 3. Dropped ideas (one line each)

- **Daily London 16:00 fix**: LDNFIX-1 rejected. The month-end fix becomes the S2/S3 boundary in
  SLOTWF-1; 16 DST-mismatch month-ends are too few for a standalone falsification.
- **Settlement window / TAS**: SEAS-1 (1b holdout negative), SETREV-1, SETMOM-1, FLIPTAS-1 dead.
  TAS-1 also fails on data: Databento outright TAS 1-minute volume exists on only 1-35 days a year
  per root in 2021-2024 (UBT 95 days in 2023). No ZN TAS history before 2021-11.
- **15:00 cash close / 16:00 close**: CLOSE16-1, LETF-1 rejected. The month-end version is SLOTWF-1
  S4/S5.
- **Month-end index-rebalance close as a standalone timed card**: hand-designed sleeve; it goes
  inside the machine instead (lesson: hand-designed sleeves overfit).
- **13:00 auction result minute and post-auction hours**: AUC-1/1b, AUCRES-1, AUCRV-1, CLOCKMIN-1
  M3-M5 cover it.
- **Tokyo / London / Globex opens**: OPENVOL-1, SEAS-2/2c, GK-097, GK-127 rejected.
- **Equity-close LETF / vol-target rebalancing**: LETF-1, RPV-1, VMDUR-1, CLOCKVOL-1 rejected. LETF
  continuous is cost-bound by construction (round 51).
- **SOFR 08:00 / repo morning**: information, not forced flow. SR1-ZQ fixing convergence (CX-304) is
  a thin-print STIR arbitrage; ZQ-1 and STIR-1 rejected.
- **Fed POMO operation closes (10:00-11:00 / 13:40-14:00)**: QE-era only (no forward test). OPS-1 is
  the live sleeve, and its buyback holdout footprint from 2024-05-01 is protected. OPCOVER-1 and
  QE* rejected.
- **Options expiry intraday**: OPX-1, PIN-1, OPXCLK-1 rejected.
- **15th (coupon cash) intraday slots**: no intraday clock exists for Fedwire coupon cash; never
  held by CLOCKWF-1.
- **Coupon-auction announcement 11:00**: already round-51 card B (ANNCLK-1), not yet run; not
  duplicated here.
- **Delivery-month wildcard window (14:00-18:00 CT, GM-143)**: delivery-option flow. DLVSTAT-1 and
  the ROLL family were rejected, and there are few events.
- **Eurex close / Bund settlement**: no Eurex data on disk; indirect link.
- **Intraday periodicity (same slot at daily lags)**: PER-1 closure only (round 51); SEAS-2 dead.
- **Quarter-end G-SIB / balance-sheet window intraday**: inside SLOTWF-1's quarter_end clock.

## 4. Search record

- **Rules read.** `AGENTS.md`, `research/signals/PROCESS.md` (section 1 L0 gate and power gate,
  section 4 windows and seal), `docs/DATA_LAYOUT.md`.
- **Machine.** `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`: RULINGS 1-13, windows,
  placebo design. `clockwf1_frozen_results.json`: clock event counts and held cell names only (no
  statistic copied).
- **Batches read.**
  - b31 (`batch_2026-12-08_b31_clocks.md`), b34 (setmom), b36 (unconv_intraday), b47 (clockplus),
    b51 (ruleflows).
  - The 2026-12-07 intraday batch and b12 (clocks).
  - `research/ideas/gap_scan_2026-12-08/CARDS.md` (LDNFIX-1 text: month-end days excluded).
- **Study files read.** `research/signals/EOM-1/README.md` (clock and 16:00 secondary),
  `SEAS-2/FINAL.md`, `REB-1/FINAL.md` and README, `QUEUE_proposal_2026-12-06.md` (TAS-1).
- **Ideas files read.**
  - round51 `SCOUT_CLOCKS.md` in full; `SCOUT_RULEFLOWS.md` and `SCOUT_LITERATURE.md` grepped.
  - round46 `SCOUT_DATA.md` grepped.
  - `research/ideas/*` grepped for: fix, WM/R, LETF, vol target, Tokyo/London open, POMO, SOFR
    morning, settlement, 13:00, MOC, month-end close.
- **Trials.** `research/trials.csv`: all signal ids listed. Rows read for LDNFIX-1, CLOSE16-1,
  CLOCKMIN-1, SETREV-1, SETMOM-1, SETLVL-1, OPENVOL-1, SEAS-1/2/2c/3, INTRA-1/2, LETF-1, PIN-1,
  OPX-1, OPXCLK-1, OPS-1, OPCOVER-1, QE*, GAP-1, AUC*, CLOCKWF-2, CLOCKCASH-1, CLOCKEB-1,
  STATEWF-1, RULEWF-1, REB-1, REBALTH-1, REBALDR-1.
- **Counts run** (scratch script outside the repo; reads timestamps and volume only, no prices):
  - month-end, quarter-end and 15th sessions by window, from ZN `rates_1m` v2 sessions with more
    than 300 bars (3,753 sessions 2010-06-08..2024-12-31; the machine's master calendar has 3,640);
  - London 16:00 in ET per month-end (zoneinfo);
  - ZN minute-bar presence at the slot boundaries;
  - TAS roots (ZTT, ZFT, ZNS, TNT, ZBT, UBT) trading days per year in `ohlcv-1m` before 2025.
- **Data on disk confirmed.**
  - ZT/ZF/ZN/TN/ZB/UB 1-minute panel 2010-2026.
  - ES, 6E, 6J `ohlcv-1m` 2010-2026. SR3 2018+, GE 2010-2023.
  - Fed operation times in `data/ops/fed_tsy_ops.csv` (release and close times).
- **Note for the lead.** The round-51 scout files quote round-trip costs as bp ranges. This file uses
  ratios only, as the desk-cost rule asks.
