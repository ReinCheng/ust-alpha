# SCOUT_FEATURES: under-used feature data as inputs (round 56, 2026-12-10)

Claude scout subagent; saved by Claude from the agent's final message. No returns or P&L were computed;
only events were counted and coverage checked, with windows cut at 2024-12-31.

**Verdict: no card.** Every data set in this lens is already a state in STATEWF-1 (TFF, EPU), a rejected
stand-alone card (INTL-1, POL-1, SPK-1/2, SPTONE-1, FOMCSIGN-1, FEDALIGN-1, TFF-1, TFFAM-1, TFFSTIR-1), or a
rejected clock (COT release and blackout start in CLOCKWF-2). The one new angle (TFF extremes x FOMC) has
about 3 events a year and a minimum detectable effect above the plausible edge. Prior 2% or less.

## 1. Inventory

| data | content | range | frequency | lag / timestamp |
|---|---|---|---|---|
| `positioning/cftc_tff` | 87 columns: dealer / asset-manager / leveraged-fund long, short, spread, changes, % of OI, trader counts, top-4/8 concentration; ZT, ZF, ZN, ZB, UB, ZQ, TN, GE, SR1, SR3 and others | 2006-06-13..2026-12-01 | weekly (Tuesday as-of) | `available_at` Friday 15:30 ET; 300 rows `release_estimated` (shutdown backlogs 6-24 days late) |
| `intl/jgb10, bund10, gilt10` | official end-of-day 10-year yields | to 2026-11/12 | daily | INTL-1 rule: usable 15:00 NY next business day; only the JGB close precedes the US open |
| `intl/gdp_usd` | annual GDP of DEU, JPN, GBR | 1990-2025 | annual | year Y-2 used in Y |
| `speeches/fed_board_speeches` | 1,269 items (1,089 speeches, 180 testimonies), role, ET time, `time_usable`, `in_blackout`, FOMC flags | 2010-01..2026-12 | event | embargo time; Chair, usable, outside blackout: dev 159, val 54, recent 18 |
| `speeches/board_calendar` | the Board's forward calendar | 2017-03..2026-12-11 | event | snapshot of 2026-12-05 with no "first announced" stamp: not a point-in-time schedule |
| `epu` | daily news EPU; monthly categorical index | 1985..2026 | daily / monthly | next session / end of m+1 |
| `eqs1h` | DFF, DFEDTAR, S&P 500 1989-2009, FOMC HTML 1989-2009 | mostly pre-2010 | daily | pre-sample kit for EQS-1 |
| `panels/rates_1m` | 1-minute bars, 8 roots | 2010-06..2026-11 | 1-minute | the core price panel; not under-used |

## 2. What the record already did

| feature | cards | exhausted? |
|---|---|---|
| TFF | TFF-1, TFFAM-1, TFFSTIR-1, CTACRD-1 P1 (all rejected); b19 basis diagnostic; b25 STIR positioning; STATEWF-1 states (lev-fund and asset-manager ZN net z, primary-dealer z); XSROOTWF-1 (IC about 0); CLOCKWF-2 COT release clock (rejected menu) | yes; only trader-count and concentration columns untested, weekly, so they fail power |
| Bund / Gilt / JGB | INTL-1 weekly US-minus-foreign spread (rejected, dev t -0.27/-0.23); round-52 SCOUT_FOREIGN; ECBCLK-1 (no change). None of STATEWF-1, RULEWF-1 or XSROOTWF-1 used a foreign yield | level and spread: yes |
| Speeches | SPK-1 H1 (dev t 0.83), SPK-1 H2 pre-speech drift (dev t -0.52, val -0.05), SPK-2 governors, SPTONE-1, FOMCSIGN-1, FEDALIGN-1 (all rejected) | yes |
| EPU | POL-1 (rejected); STATEWF-1 state | yes |
| Blackout | start: CLOCKWF-2 clock (rejected); BLK-1 dropped at L0; end = CLOCKWF-1 FOMC W4 | yes |

## 3. Ideas checked

- **A. Fed speech calendar as a clock:** information, not forced flow; the exact rule is SPK-1 H2 (failed
  dev and val); pre-2017 pre-announcement cannot be proven (look-ahead risk on 64% of dev); feeding it to
  the clock machine repeats the CLOCKWF-2 widening lesson.
- **B. Blackout as a clock:** fully covered.
- **C. TFF release (Friday 15:30) as a clock:** already a CLOCKWF-2 clock; release after the 15:00 mark,
  positions 3 days stale.
- **D. Extreme TFF positioning before FOMC:** statements with ZN net/OI z156 beyond +-1.5 (high / low):
  leveraged funds dev 11/15 of 69, val 8/4 of 31, recent 0/9 of 16; asset managers 13/10, 3/8, 2/0;
  dealers 2/5, 3/4, 0/1. About 3 events a year a side; with per-event ZN sd 5-6 bp and n 26 the MDE at
  t = 2 is about 2 bp, larger than the whole FOMC-1 drift. Hand-designed state x clock on a thin sleeve.
- **E. Overnight JGB/Bund move as a US-open predictor:** Bund and Gilt prints come during or after the US
  morning; ZN trades through Tokyo, so the JGB move is already in ZN's overnight price and the question
  reduces to overnight continuation or reversal (SEAS-2 H2 rejected, SEAS-2c holdout t -1.08; XA-1 found
  cross-asset leads were ZN's own reversal). Yield-curve control muted JGB moves (days with |dJGB| >= 5 bp:
  dev 49, val 10, recent 23).
- **F. Foreign or TFF states added to a STATEWF-style machine:** menu widening; the STATEWF family's
  2025-26 window is spent.

## Data notes

- `board_calendar.csv` is an after-the-fact snapshot: do not use it as a point-in-time schedule.
- Shutdown-period TFF rows carry `release_estimated`; any TFF use must take `available_at` as given.
