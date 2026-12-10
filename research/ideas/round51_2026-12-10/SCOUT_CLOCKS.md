# Scout: missing forced-flow clocks for the CLOCKWF family (round 51)

Claude (idea scout), 2026-12-10. Lens: public, pre-scheduled dates that force Treasury flows and are
not in CLOCKWF-1. **No return or P&L was computed.** Only event dates were counted, from calendars on
disk cut at 2024-12-31. Session list for counting: ZN sessions in `data/ref/v1/rolls_volume.parquet`
(2010-06-08 to 2024-12-31). This is close to, but not the same as, the machine's master calendar
(days with a ZN 15:00 mark).

**Bottom line.** The forced-flow calendar is almost used up at the date level. Nearly every strong
forced flow falls on a date the machine already holds: month-end (index extension, 2/5/7 settlement,
coupon and principal cash, FND, ZT/ZF last trading day, final delivery), the 15th (coupon cash,
corporate and individual tax dates, SOMA redemptions), quarter-end (balance sheets, Japanese
half-years), the first session of the month (= ISM manufacturing day), or the auction and refunding
days. The flows that remain on other dates are either weak, or were tested in CLOCKWF-2 (rejected,
batch 44) or in standalone L0 screens. Two one-clock additions and one diagnostic are worth a slot.
All have low priors.

## 1. The clocks CLOCKWF-1 uses (from `clockwf1_frozen.py`, `CLOCKS`)

There are **21** clocks. The card says 20; the script's ruling 1 calls that a miscount.

| # | clock | source / rule |
|---|---|---|
| 1 | `month_end` | last session of each month (untimed) |
| 2 | `quarter_end` | month-end of Mar/Jun/Sep/Dec (untimed) |
| 3 | `coupon15` | first session on or after the 15th (untimed) |
| 4 | `fomc_statement` | `fomc_dates.csv` statements with a meeting time |
| 5 | `fomc_minutes` | minutes, 14:00 |
| 6 | `nfp` | BLS 08:30 file, empsit |
| 7 | `cpi` | BLS cpi |
| 8 | `ppi` | BLS ppi |
| 9 | `eci_import` | BLS eci + ximpim (one clock) |
| 10 | `ism_mfg` | 10:00 file |
| 11 | `ism_svc` | 10:00 file |
| 12 | `cb_conf` | 10:00 file |
| 13-19 | `auc_2y`, `auc_3y`, `auc_5y`, `auc_7y`, `auc_10y`, `auc_20y`, `auc_30y` | nominal auctions by original term, closing_time_comp |
| 20 | `auc_tips` | all TIPS auctions (one clock) |
| 21 | `refunding` | refunding statement time ("NOT STATED" = 09:00) |

Windows W1-W4. W3 is not defined for the three untimed clocks. There are 12 instruments and 972 cells.

## 2-3. Inventory: forced-flow dates outside the 21 clocks, and what is already known

"Same day" = share of events on a CLOCKWF-1 clock's event day. "ME/15 zone" = share of events
within [D-3, D+2] of a month-end or 15th session. Counts are for 2010-06 to 2024 / 2013-2024.

| candidate | n | same day / ME-15 zone | status (registry) |
|---|---|---|---|
| Coupon/principal cash, mid-month and month-end; 2/5/7 settlement | 354 settle days | 0.51 / 0.99 | **covered** by `month_end`, `coupon15`. COUPON15-1 rejected |
| Month-end cash day when the month ends on a weekend or holiday (cash and 2/5/7 settlement move to the next month's first session) | 50 / 42 months | n/a | **untested split**: 57 of 181 2/5/7 settlements are not on a month-end session. Diagnostic card C |
| Bill auctions and settlement (Tue/Thu) | weekly | - | CLOCKWF-2 rejected (bill clocks); BILLREOP-1 and CMB-1 rejected |
| Quarterly corporate tax dates; Apr 15; Sep 15 pension contribution deadline | 59; 15; 15 | inside `coupon15` | TAXDAY-1 rejected. The Sep 15 pension date has too few events for its own clock |
| Refunding statement / financing estimates (Monday) / size changes | 59 | - | statement in. REF-1 rejected (26 of 34 events at month-end). QRASIZE-1 rejected |
| **Coupon auction announcement days** (11:00 ET) | 524 / 438 | 0.79 / 0.46 | **untested as a clock**. 269 of 524 fall on an auction day. Related: AUCMID-1 rejected, OTRPRE-1 lead failed by rule, REOPENPRE-1 rejected. Card B |
| SOMA redemptions/add-ons under QT | on 15th/ME | - | covered by date. A size conditioner would be a sleeve (overfit lesson) |
| Fed QE purchase schedule releases / operations | 119 purchase months | - | QE regimes only, with no Treasury QE going forward. QEEDGE-1, QEPOST-1, OPCOVER-1 rejected |
| Treasury buybacks (2024-05 on) | - | - | OPS-1 validated (thin), its own sleeve. Schedule announced with the refunding |
| Futures FND / first position day | 53 | = ME Feb/May/Aug/Nov | CLOCKWF-2 `fnd` rejected. ROLL-2, ROLLPRES-1, ROLLFV-1 rejected |
| Futures LTD ZT/ZF, last delivery day | = quarter-end | - | covered. DLVSTAT-1 rejected |
| **Futures LTD ZN/TN/ZB/UB** (7th session before the last session of Mar/Jun/Sep/Dec) | 59 / 48 | 0.47 / 0.19 | **untested**. Not recommended: no outright forced flow (the front has rolled), and 48 events cannot clear the machine's t >= 2.5 gate without about 3 bp an event |
| **CME Treasury options monthly expiry** (last Friday at least 2 business days before the last business day) | 175 / 144 | 0.02 / 0.29 | **untested as a daily clock**. OPX-1 (intraday pin) rejected t -0.14; GAMMA-2 and PCR-1 rejected. Card A |
| Weekly Treasury options (Fri, later Mon/Wed) | weekly | - | not recommended (weekly clocks break the placebo, CLOCKWF-2 lesson) |
| SR3/ED and swap IMM (3rd Wed of quarter months) | 59 / 48 | **0.85** / 0.68 | untested. Not recommended: mostly the same days as FOMC, minutes, CPI or auctions. FOMCSTIR-1 and STIR-1 rejected |
| Equity quad witching / S&P quarterly rebalance (3rd Fri) | 59 / 48 | 0.15 / 0.47 | untested. Not recommended: equity flow, falls 2 sessions after IMM and in FOMC W4. REB-1, REBALTH-1, REBALDR-1 rejected |
| Russell reconstitution; Fed stress tests; Jackson Hole | ~15 each | - | too few events |
| Other bond benchmarks (Agg, Global Agg, FTSE WGBI, JPM) | month-end | - | covered. IDXDUR-1, IDXIN-1, IDXOUT-1, EOMSEAS-1 closed |
| Bank quarter-end, G-SIB year-end, Japanese half-year/year end | quarter-end | - | covered. QTRBILL-1 rejected |
| Japanese fiscal-year/half-year start (1st session Apr/Oct) | 29 / 24 | **1.00** / 1.00 | covered (= ISM manufacturing day; CLOCKWF-2 `first_session` rejected) |
| Japanese lifer plans (late Apr/Oct); gotobi days; JGB futures LTD | - | - | not on disk, or near-weekly FX flow. Not recommended |
| Eurex Bund/Bobl/Schatz LTD (~8th of quarter months) | 59 / 48 | 0.51 / 0.00 | untested. No Eurex data on disk; cross-market roll flow into UST is weak; quarterly, so underpowered |
| MBS: UMBS P&I 25th, Ginnie 15th/20th, SIFMA class 48-hour/settle days | 175 (25th) | 0.63 / 0.42 | untested. The 25th falls 1-4 sessions before month-end (entangled); the SIFMA calendar is not on disk; MBS-1 rejected |
| GSE factor/prepay releases; TIC (16:00); H.4.1 (16:30); MTS (14:00) | monthly/weekly | - | information, not forced flow, mostly after the 15:00 mark. DTSPAY-1 rejected |
| Claims; COT; FOMC blackout; SEP split; first session; TIPS by tenor | - | - | CLOCKWF-2 rejected (new-only cells Sharpe 0.36-0.42) |
| Holidays, early closes, weekends; intraday fixed times (settle, London 16:00, NY 16:00) | - | - | HOL-1, HOLI-1, WKD-1, WKD-2, GAP-1, SETREV-1, SETMOM-1, LDNFIX-1, CLOSE16-1 and CLOCKMIN-1 rejected |
| Other releases (GDP, PCE, retail sales, JOLTS, Beige Book, ECB/BoJ/BoE) | - | - | information, not forced flow; most calendars not on disk before 2025. Out of lens; CLOCKWF-2 says wider release menus dilute the book |
| Fed reserve-management bill purchases (2025-12 on) | 2025-26 only | - | bills, forward-only, no 2013-2024 judgement possible. Not recommended |

### Power arithmetic

This applies to every new clock. The machine holds a cell only if training NW t >= 2.5. Per-event sd
is about 4 bp (one session) to 6 bp (three sessions); the capacity report gives 6.2 bp. With n
training events, a real cell needs a mean of about 2.5 x sd / sqrt(n):

- monthly clock, n about 100: about 1.0-1.5 bp an event;
- announcement-type clock, n about 60-90: about 1.3-2 bp;
- quarterly clock, n 30-45: about 2.5-3 bp.

Below that, a new clock adds only noise cells. With 24 cells per clock, at least one noise cell clears
the gate in roughly one year in six or seven. This is the CLOCKWF-2 failure mode, so every card below
adds one clock and restricts its windows.

## 4. Recommended cards (at most three; all low prior)

### Card A: OPXCLK-1, Treasury options expiry clock (addition to the clock machine, forward-only)

- **Clock.** CME Treasury futures options standard expiry (serial and quarterly in one clock).
  - The expiry is the last Friday that precedes the last business day of the month by at least two
    business days. If that Friday is not a session, use the session before.
  - One event per month, built by rule on the machine's master calendar. It is untimed, because the
    expiring options settle on the 15:00 ET futures settlement, which is the mark.
- **Events.** 175 (2010-06 to 2024), 144 in 2013-2024. Of these, 171 fall on no CLOCKWF-1 clock's
  day. Position before month-end (sessions): 2: 27, 3: 24, 4: 37, 5: 65, 6: 22.
- **Windows.** W1 (mark D-3 to D-1) and W2 (mark D-1 to D) only. W4 is excluded ex ante: for expiries
  2-4 sessions before month-end (88 of 175) it overlaps month-end W1.
  - Also drop any OPX window that ends after the mark at month-end minus 3 (this is W2 when D = ME-2).
  - This gives 24 cells: 2 windows x 12 instruments.
- **Machine.** Frozen `clockwf1_frozen.py`, with only the clock list extended (22 clocks).
- **Mechanism.** Who is forced: dealers delta-hedging the expiring Treasury options.
  - Into expiry, out-of-the-money deltas decay to zero and the hedges are unwound.
  - In-the-money exercise hands holders futures positions that many close at once.
  - The direction depends on the dealers' net option position, which is unknown (Gemini DR #18) and
    may flip. The machine's split-half sign gate is the guard.
- **Closest tested.** OPX-1 (intraday pin on expiry day, rejected); GAMMA-2 and PCR-1 (rejected).
- **Gross per event (reasoning, no backtest).** Delta-decay flows are a small share of ZN daily
  volume, so the impact is perhaps 0.1-0.5 bp. That is at or below a 0.3-1 bp round trip and below the
  about 1.0-1.5 bp the gate needs.
- **Pass rule (2019-2024 decision; 2013-2018 reported).** All of these must hold:
  1. the 22-clock book's Sharpe is at least CLOCKWF-1's 1.04;
  2. the OPX-held-cells sub-book is net positive and above the 90th percentile of two placebos:
     - the frozen placebo;
     - a shifted-Friday placebo: the same rule, one and two weeks earlier, which controls for
       weekday and position in the month;
  3. the ex-month-end-overlap book is not below 0.80;
  4. two independent builds agree.

  No 2025-2026 read (that window is spent). A pass means a forward ledger beside BOOK-3 from the next
  January.
- **Honest prior.** About 10% to pass; about 5% that the clock carries real information.

### Card B: ANNCLK-1, coupon-auction announcement clock (addition to the clock machine, forward-only)

- **Clock.** Treasury's announcement of a nominal or TIPS coupon auction (`announcement_date` in
  `data/cash/securities/auctions.parquet`; FRN excluded). One event per session, timed 11:00 ET.
  - 11:00 is Treasury's usual release time. The build must confirm it from press releases or treat
    the clock as untimed.
  - Keep only "quiet" announcement sessions: not a refunding statement day and not any CLOCKWF-1
    clock's event day. Otherwise the clock re-buys auction, CPI or PPI cells.
- **Events.** Quiet sessions: 111 (2010-06 to 2024), 89 in 2013-2024 (about 7-8 a year; 30 training
  events by early 2014). All announcement sessions: 524 / 438. 269 of the 524 fall on an auction day.
  Announcement to auction: median 6 calendar days, 3-5 sessions.
- **Windows.** W2 (mark D-1 to 10:59) and W3 (11:01 to mark D) only. W4 is excluded ex ante because it
  overlaps the announced auction's W1. This gives 24 cells.
- **Mechanism.** Who is forced: dealers who must take down the announced supply.
  - They pre-position, and hedgers lock rates once size and CUSIP are fixed. This is the anticipated
    supply concession of Lou, Yan and Zhang (2013), which builds between announcement and auction.
  - When-issued trading starts, and current on-the-run holders roll (OTRPRE-1 found this positive in
    every year 2018-2024 in cash, but it failed power).
  - Since 2010 sizes are mostly predictable, so the 11:00 surprise is small.
- **Closest tested.** AUCMID-1 (no pre-auction concession in 2/5/7, rejected); AUC-1, AUC-2, AUC-3;
  OTRPRE-1; REOPENPRE-1.
- **Gross per event.** About 0.2-0.5 bp at the release, and a futures-level supply drift of perhaps
  0.5 bp over W2. Both are below the gate's 1.3-2 bp.
- **Pass rule.** The same as card A, with a shifted-day placebo: the same weekday, one week later,
  quiet days only.
- **Honest prior.** About 5%.

### Card C: CASHDAY-1, month-end mechanism split (diagnostic on the frozen machine; no new cells)

- **Definition.** "Split months" are months whose last calendar day is not a session: 50 months
  (2010-06 to 2024), 42 in 2013-2024. In these months the index rebalancing stays on the last session
  of the month, but the coupon and principal cash and the 2/5/7 settlement land on the first session
  of the next month (57 of 181 2/5/7 settlements are off a month-end session).
- **Test.**
  - Take the frozen CLOCKWF-1 run for 2013-2024 as it stands (no reselection).
  - Report the per-event net of the held `month_end` cells in split months against normal months.
  - Report the W2 and W4 path around the cash day in split months, with a NW t on the difference.
- **Use.** Only descriptive, to answer the red-team's month-end question (major 2): is the month-end
  edge an index-extension flow or a cash-reinvestment flow? Any change to the month-end clock it
  suggests would be forward-only and pre-registered separately.
- **Power.** The minimum detectable effect is about 2.8 x 6.2 / sqrt(42), or about 2.7 bp: only a
  large split would show.
- **Honest prior.** About 15% of a clear answer. It costs no new menu breadth.

## 5. Not recommended (short reasons)

- ZN/ZB LTD, IMM, quad witching, Eurex: quarterly (gate needs about 3 bp) and/or the same days as FOMC
  or auctions.
- MBS 25th and Japanese starts: entangled with month-end or ISM day.
- Weekly options, gotobi, bills, claims, COT: weekly; CLOCKWF-2 showed they dilute and break the
  placebo.
- Information releases (GDP, PCE, TIC, Beige Book, central banks): not forced flow; wider release
  menus already failed.
- QE schedules and RMP bills: regime-bound, with no 2013-2024 judgement or no futures footprint.

If cards A and B are run, run them as one batch with one joint decision and both builds. Do not stack
them with any other menu widening.
