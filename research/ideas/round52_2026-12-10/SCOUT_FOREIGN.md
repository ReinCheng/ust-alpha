# Scout: clocks set outside the US Treasury calendar (round 52)

Claude (idea scout), 2026-12-10. Lens: dates set abroad or by other markets that force flows into
Treasuries. We trade only UST futures, SOFR and ZQ; foreign data are inputs only. **No return or P&L
was computed.** Only event dates were counted, cut at 2024-12-31, on the ZN sessions in
`data/ref/v1/rolls_volume.parquet` (3,754 sessions, 2010-06-08 to 2024-12-31). This is close to,
but not the same as, the machine's master calendar (days with a ZN 15:00 mark). For example, the
file has one Sunday-dated row (2018-08-05). The CLOCKWF-1 event days came from the frozen script's
own calendar functions (`raw_calendars`, `month_end_sessions`, `coupon15_sessions`).

**Bottom line.** This lens adds almost nothing. Three findings:

1. **The machine's calendar is already dense.** 65.5% of all sessions are a CLOCKWF-1 event day.
   98.7% have one within D-1..D+2. So a new *untimed* daily clock reuses existing W1, W2 or W4 spans.
   A new clock can add independent spans only if it is *timed* at a minute of its own (W2/W3).
2. **No foreign calendars are on disk.** There is nothing for central banks or auctions (ECB, BoJ,
   BoE, JGB, Bund, Gilt), for MBS class dates, for TIC, or for IG issuance. The only foreign dates we
   can rebuild are foreign holidays, from gaps in `data/intl/{jgb10,gilt10,bund10}.csv`. Those have
   no forced flow, and the arithmetic below rules them out.
3. **The rest is covered or already rejected.** Japanese fiscal-year and half-year ends, the
   foreign-reserve fiscal years (Mar/Jun/Dec), the MSCI and global bond index rebalances and pension
   rebalancing all fall on dates the machine already holds (quarter-end, month-end, first session).
   Equity expiries are entangled with FOMC.

I recommend **one** card, ECBCLK-1. It needs an owner-approved download, and its prior is low. No card
that can be built from disk survives the arithmetic.

## 1. What is already tested on this lens

| idea | card(s) | outcome |
|---|---|---|
| Foreign 10y yields as a signal (Bund/Gilt/JGB spread) | INTL-1 | rejected round 1 (dev t -0.27 / -0.23) |
| Foreign official selling (Fed custody, H.4.1) | CUST-1 (twice) | rejected (dev t -0.63) |
| Cross-asset leaders (ES, GC, 6J into ZN/ZF/UB) | XA-1 H1 + round 2 | rejected (gross is ZN's own reversal) |
| Equity drawdown / month into Treasuries | EQS-1 (watch, forward), EMR-1, EQDD-1, FPUT-1, SBREG-1 | EMR-1 rejected by its holdout; EQDD-1, FPUT-1 and SBREG-1 rejected |
| Pension / 60-40 rebalancing | REB-1, REBALTH-1, REBALDR-1 | all rejected (power) |
| Bond index month-end (Agg, Global Agg, WGBI) | EOM-1, IDXDUR-1, IDXOUT-1, EOMSEAS-1 | month-end is in CLOCKWF-1; the sizing variants were not adopted |
| Japanese FY/half-year, bank/G-SIB quarter-end | QTRBILL-1; round 42/51 scouts | quarter-end is in CLOCKWF-1; QTRBILL-1 rejected; JP FY start = first session (CLOCKWF-2 `first_session` rejected) |
| London 16:00 fix (11:00/12:00 ET, incl. DST gap) | LDNFIX-1 | rejected (val/recent <= 0) |
| Tokyo / London / Globex open volume | OPENVOL-1 | rejected |
| Asian-evening drift (UB 18:00-00:00) | SEAS-2, SEAS-2c | rejected; the drift is gone after 2022 (holdout t -1.08) |
| US holidays, weekends, closure eves | HOL-1, HOLI-1, WKD-1, WKD-2, GAP-1 | rejected |
| IG corporate rate-locks (EDGAR FWP heavy days) | ISSLOCK-1 | rejected (no footprint; S1 wrong sign) |
| Mortgage convexity / MBS | MBS-1, CVX-1, CONVX-1 | rejected / closed |
| Treasury and equity option expiry | OPX-1, EXLIQ-1, PIN-1, GAMMA-2 | rejected |
| Wider clock menus (bills, FRN, claims, COT, FND, first session, ...) | CLOCKWF-2 | rejected (2019-24 0.81-0.85 < 1.04) |
| ECB information shock -> US front end (Jarocinski) | ECB-1 (round 51 literature scout) | untested; not testable without EA surprise and intraday euro data |
| Quad witching, IMM, Eurex/JGB LTD, MBS 25th, JP lifer plans, gotobi | round 51 SCOUT_CLOCKS | untested; not recommended (entangled or too few) |

## 2. Recommended card

### ECBCLK-1: ECB policy decision as a timed clock (adds one clock to the machine; forward-only)

- **Data (needs owner approval).** The ECB's published monetary-policy decision dates and release
  times, from its public press-release archive. Nothing on disk has them. Bund10 gaps cannot recover
  them, and a calendar must not be inferred from yield moves.
- **Clock.**
  - Scheduled monetary-policy meetings only. Unscheduled ones are excluded (for example the
    2020-03-18 evening PEPP meeting and the 2022-06-15 ad-hoc meeting).
  - Timed at the decision release. That was 13:45 CET for most of the sample; the ECB later moved it
    to 14:15 CET. The build takes each time from the press release and converts it to New York time
    with tz rules. That is 07:45 or 08:15 ET normally, one hour later in the US-EU DST-gap weeks.
  - One event per session.
- **Events (approximate, from the schedule pattern: monthly to 2014, 8 a year from 2015; exact counts
  after the download).** Dev (2010-06 to 2018) about 87, val about 32, recent about 16. There are
  about 31 training events by January 2013, so the clock is eligible from the first test year.
  ECB days are Thursdays. 76% of Thursday sessions are already CLOCKWF-1 event days, so expect about
  three quarters of ECB days to share a date with a held clock. Only the minute differs.
- **Windows.** W2 (mark D-1 to release - 1 min) and W3 (release + 1 min to mark D) only, giving 24
  cells. W1 and W4 are excluded ex ante: they reuse spans the machine already holds. W3 includes the
  press conference (08:30/08:45 ET) and Thursday's 08:30 US claims. That is noise the build must
  report, not filter.
- **Instruments and direction.** The 12 CLOCKWF-1 instruments. The direction is learned by the
  machine's split-half sign gate. No sign is assumed a priori.
- **Machine.** The frozen `clockwf1_frozen.py` with only the clock list extended (22 clocks) and the
  ECB minute added to the slots.
- **Mechanism (weak; not forced flow).** Global duration repricing and risk-premium resolution when
  the second-largest duration central bank speaks. The ECB's 2011-2019 easing bias could give a
  signed W3 drift in UST, which would flip in 2022-2023. Nobody is *forced* to trade Treasuries.
  This is information, which past lessons rate below forced flow. We know of no documented
  pre-ECB drift in Treasuries.
- **Closest tested.** FOMC-1 (FOMC clock, validated thin). ECB-1 (untested, not testable). INTL-1
  (rejected). CLOCKWF-2 (menu widening, rejected).
- **Expected gross vs desk-v1 round trip.**
  - Gross: a signed mean of perhaps 0.3-0.5 bp an event in W3, about 0 in W2.
  - Cost is not the constraint. For ZN/ZF outrights that gross is roughly 5-8x round trip, which
    clears the 3x L0 gate. This is consistent with the capacity report: CLOCKWF-1 is noise-limited,
    not cost-limited.
  - Noise is the constraint. The machine needs training NW t >= 2.5. With n of 30-85 and a per-event
    sd of 4-6 bp, that takes about 1.4-2.5 bp an event, 3-5 times the plausible edge.
- **Pass rule (2019-2024 decision; 2013-2018 reported).** All of these must hold:
  1. the 22-clock book's Sharpe is at least CLOCKWF-1's 1.04;
  2. the ECB-held-cells sub-book is net positive and above the 90th percentile of two placebos:
     - the frozen placebo;
     - a shifted-Thursday placebo: the same weekday one and two weeks later, off ECB weeks, at the
       same minute;
  3. the two builds agree.

  2025-2026 is not read: as a clock-machine addition it belongs to the spent CLOCKWF family. If
  round 51 cards A and B run, run this card in the same batch with one joint decision. Do not stack
  it with any other menu widening.
- **Honest prior P(pass).** About 4%. The case for the slot is that it is the only foreign clock with
  a distinct minute, a scheduled calendar and about 8 events a year. That is weak.

## 3. Dropped (one line each)

- **Tokyo-shut sessions (JPHOL).** Rebuildable from jgb10 gaps: 221 weekday sessions (dev 124 / val
  68 / recent 29), 103 off CLOCKWF-1 event days, but only 5 with no event day in D-1..D+2. There is
  no forced flow: the most a missing Japanese bid could remove is the Asian-evening drift (SEAS-2c,
  about 0.09 bp a day, gone after 2022), about 20x below the gate. The SEAS-2c "natural
  experiment" has an MDE about 0.6 bp, so it is powerless as a diagnostic too.
- **Golden Week / Japanese multi-day closures (catch-up buying after).** 27 runs of 2+ sessions,
  14 in dev. Too few events.
- **London-shut sessions (UK bank holidays, from gilt10 gaps).** 85 (dev 48 / val 25 / recent 12),
  of which 40 are off event days and 28 are within 2 sessions of month-end. Liquidity, not flow.
  HOL-1, HOLI-1 and WKD-2 rejected the US analogue.
- **TARGET/German holidays (bund10 gaps).** 67, mostly Christmas, year-end and May 1, which are on
  or next to month-end.
- **UK and Tokyo both shut.** 11 events.
- **JGB, Bund and Gilt auction days.**
  - Their calendars need downloads.
  - Bund and Gilt auctions come almost weekly, which dilutes the menu (the CLOCKWF-2 lesson).
  - JGB spillover was suppressed by YCC for most of 2016-2024.
  - JGB results at 23:35/22:35 ET fall in the prior evening, which the frozen slot model cannot
    represent.
- **BoJ / BoE decision days.** BoJ has no fixed release minute, and its UST effect is a 2022-24
  regime. BoE is second in line only if ECBCLK-1 passes. Both need downloads.
- **GPIF / NBIM / sovereign-fund rebalancing.** There are no public dates: NBIM rebalances on drift
  thresholds, and GPIF reallocates at the FY start (first April session, already in the machine).
- **Japanese lifer semiannual plans (late Apr/Oct).** Not on disk, about 30 events, and they are
  information.
- **JGB 20th coupon/redemption cash day.** The BoJ held about half of JGBs, so the cash mostly
  recycles domestically. It sits 3-5 sessions from coupon15 and in FOMC weeks.
- **Quad witching / S&P quarterly rebalance.** 59 sessions (dev 35 / val 16 / recent 8), 53 of them
  within 3 sessions of an FOMC statement. Equity flow (round 42 drop stands).
- **Russell reconstitution.** About 15 events.
- **Equity monthly opex.** Cross-asset forecast lane, closed.
- **MBS TBA Class A-D notification/settlement, paydown days.** The SIFMA calendar needs a download.
  The hedge flow is in TBAs, the 25th is entangled with month-end, and MBS-1 was rejected.
- **IG issuance calendar and earnings blackout.** No issuance data on disk. ISSLOCK-1 found no
  rate-lock footprint. Post-Labor-Day is 15 events.
- **TIC release (16:00).** Information with a two-month lag, after the mark. The calendar needs a
  download, and CUST-1 rejected the official-flow angle.
- **Foreign fiscal year-ends (Mar/Jun/Dec), MSCI semiannual, FTSE WGBI.** All on month-end or
  quarter-end, so covered.
- **US-EU DST-gap weeks.** These only shift foreign minutes, and LDNFIX-1 already covered both
  timings.
- **China holidays (Lunar New Year, Golden Week).** About 30 episodes, liquidity only, and the dates
  are not on disk.

## 4. Search record

- Rules read: `AGENTS.md`, `research/signals/PROCESS.md` section 4 (seal 2025-01-01; windows dev
  2010-06 to 2018, val 2019-2022, recent 2023-2024).
- Read in full: `research/ideas/round51_2026-12-10/SCOUT_CLOCKS.md`.
- Grepped for foreign-lens terms: `research/trials.csv` (315 rows); `research/signals/L0/batch_*.md`;
  `round51_2026-12-10/SCOUT_RULEFLOWS.md` and `SCOUT_LITERATURE.md`; `round42_2026-12-09/SCOUT_FLOWS.md`
  (dropped list); `round46_2026-12-09/SCOUT_DATA.md`; `round49_2026-12-10/FROM_ADVISERS.md`;
  `unconventional_2026-12-08/`; `research/ideas/catalog.csv` (JGB, Bund and Eurex basis cards, all
  basis or cash, none tested as clocks); `in_study.toml` and `pending_studies.toml`.
- Frozen machine: `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (the 21 clocks; windows
  W1-W4, where W4 runs from mark D to mark D+2); batches 44 (CLOCKWF-2) and 47 (CLOCKMIN-1).
  Capacity: `research/book/clockwf1_capacity/REPORT.md` (noise-limited, gross 0.73 bp per held
  event, sd 6.2).
- Data checked:
  - `data/intl` (bund10 7,446 rows, gilt10 7,055, jgb10 9,988, all to late 2026);
  - `configs/calendars` (FOMC, auctions, refunding only) and `configs/events` (US only);
  - `data/speeches`, which mentions the ECB and BoJ in Fed speeches only.
  - No foreign central-bank, foreign auction, SIFMA, TIC or issuance calendar is on disk.
- Counts: a throwaway script (not committed) that imports the frozen script's calendar functions
  and counts dates only.
