# SCOUT_SECLEND: security-level scarcity and supply data (round 56, 2026-12-10)

Claude scout subagent; saved by Claude from the agent's final message. No returns or P&L were computed;
only events were counted. Editor's note (Claude): OTRPRE-1R was decided in batch 55 (both builds; stays
closed), so the "build D still decides" line in section 3 is out of date.

## 0. Verdict

**No card.** These data are not barely used. They have fed at least 14 trials, and every one failed. The
three candidates in the brief:

- **Lending demand or specials into the roll or a futures pair:** already tested as SOMA-1, SQZ-1 S1/S2
  and SECLEND-1.
- **SOMA share of a deliverable basket:** already tested as SQZ-1 S1 and DLVSTAT-1.
- **STRIPS surges into UB vs ZN:** this is LDISTRIP-1. Round 3 already set it aside for low power, and the
  event count below confirms that.

## 1. Lessons respected

- Forced flows on public clocks hold. CLOCKWF-1 is the only held sleeve, with an honest Sharpe of about
  0.9-1.2.
- Hand-designed sleeves overfit. A machine that picks walk-forward with strict eligibility and a placebo
  is the honest design.
- Widening a menu adds noise.
- Cash relative value is bound by cost (CRES-1 and batches 18-23 were rejected).
- OPS-1's buyback holdout from 2024-05-01 is protected.
- The seal is 2025-01-01. Futures windows: development 2010-06..2018, validation 2019-22, recent 2023-24.
  Cash windows: development 2018-20, validation 2021-22.
- New finding: ROLL-2's holdout (2023-01-01..2026-11-30, front-minus-next calendar spreads,
  `configs/holdouts.toml [roll2]`) is declared and not run. Any CTD-into-calendar-roll card can read
  development and validation only. It cannot become a book candidate before the forward window, which is
  the rolls from February 2027.

## 2. Inventory

| file | grain | span and frequency | public time | notes |
|---|---|---|---|---|
| `nyfed_seclending/details` | CUSIP x operation, 582k rows. Columns: par submitted/accepted, `wavg_rate_pct`, `wavg_fee_bp`, `soma_holdings_usd`, theoretical and actual available to borrow, outstanding loans, `available_at` | 1999-04..2026-12-04, daily, about 250 days a year. Covers 105-616 CUSIPs a year; SOMA holdings filled from 2006 | `available_at` is 12:20 New York (DST handled) | **The fee sits at the floor.** From 2009, the median fee is 5 bp and fees above 10 bp appear in only 0.1-2.5% of rows a year. In SQZ-1, the CTD fee gave a defined z for only 15 of 93 development rolls. |
| `nyfed_seclending/operations` | operation, 9,590 rows | 1999..2026-12-04 | the same | totals only |
| `ofr_repo` (+ metadata, 164 series) | **aggregate only, no CUSIP, no specials series** | TRI/TRIV1 from 2014-08 (collateral including T, tenor buckets); DVP and GCF rate and volume from 2018-05-07; B27/B830 buckets only from 2025-08; LE30 ends 2025-08 | preliminary about 1.8-5.8 days after the date; final 182-275 days later (revised) | The only specialness proxy is DVP minus GCF. It starts in 2018-05, so it has no futures development window; round 46 dropped it for that reason. Use only the preliminary vintage. |
| `mspd_strips.csv` | CUSIP (column `security_class2_desc`; `cusip` is the STRIPS CUSIP): outstanding, unstripped, stripped, reconstituted (USD thousands) | 2001-01..2026-11, 311 months with no gaps | about the 4th business day of m+1 (fetch docstring). No release calendar or vintages are on disk; screens assumed the 6th business day | Stripped share of bonds with 15 years or more to maturity: 27% (2001), 10% (2021-12), 13% (2026-11) |
| `soma_tsy.csv` | CUSIP par | 2003-07..2026-12-02, monthly as-of dates | not stated in the fetch docstrings; check before any use | |
| `soma_tsy_weekly.csv` | CUSIP par plus `percentOutstanding` | 2003-07..2026-12-02, Wednesdays | the following Thursday (assumed 16:30) | |
| `mspd_market.csv` | CUSIP outstanding (USD millions) plus class totals | 2001-01..2026-11, monthly | about the 4th business day of m+1 | |

CTD and deliverables: `src/ustalpha/data/basis.py` and `data/derived/basis` (survey CTD from 2018, used
by SQZ-1 and STRIPNET-1).

## 3. Prior use (`trials.csv` and `research/signals`)

None of these files is named in `trials.csv` (0 hits by file name). The trials file logs cards, not files,
and the cards are all there.

| card | data | result |
|---|---|---|
| SOMA-1 (b15) | lending specialness, ZN vs ZF futures pair | gross -0.27 bp a trade, t -1.25; rejected |
| SECLEND-1 (b20) | lending demand surge per CUSIP | gross about 0 (-0.0004 bp); rejected |
| SQZ-1 H1/S1/S2 (b33) | front open interest over CTD par, float net of SOMA, CTD fee into the calendar spread | -0.53 / -0.37 bp an event (t -5.3 / -3.9); every arm loses |
| DLVSTAT-1 (b34) | notes entering a futures basket | rejected, underpowered |
| STRIPNET-1, STRIPNET-1 S1 (b35, b40) | MSPD stripping by CUSIP | net negative in every window; rejected |
| CASHPANEL-WF-1, CASHPANEL-GP (b43, b49) | lending and STRIPS as panel features | fail the Sharpe and t gates |
| OPCOVER-1, RESDRAIN-1, DLEV-1, FAILS-1 (b46) | OFR repo and related | rejected |
| SUP-1 | ex-SOMA supply | rejected as a static curve bet |
| OTRPRE-1 / -1R | uses the SOMA fee as its short cost | closed (batch 55, both builds) |

Round 46 `SCOUT_DATA.md` already lists "SOMA share of CTD float", "SOMA lending in CTD/OTR" and "DVP-GCF"
as dropped.

## 4. The candidates

**A. SOMA lending demand or specials into the CTD calendar roll or a futures pair. No card.**
- The fee is floor-bound, and too few rolls have a usable signal: in SQZ-1, 15 of 93 development rolls.
- Lending volume as a signal is SECLEND-1, and its gross was zero.
- Any roll version sits inside ROLL-2's family and so cannot reach the book.
- There is no CUSIP-level OFR specials data, and the aggregate DVP-GCF spread starts in 2018-05.
- Prior: 2% or less.

**B. STRIPS surge into UB/ZB vs ZN (LDISTRIP-1, never screened). No card, for power.**
- Exact rule as in `CARDS_round3.md` Rank 8 (signal from bonds with 15 years or more left):
  - z of the monthly change in stripped share against the previous 36 months.
  - Position: long UB, short ZN, DV01-neutral, sized at clip(z, -2, 2)/2 units of USD 3k DV01 a leg.
  - Hold from the 15:00 mark of the 6th business day of m+1 to the same mark in m+2. Close and reopen at
    rolls.
- Counts of months:

  | window | months | \|z\| >= 1 | z >= 1 | z <= -1 |
  |---|---|---|---|---|
  | development | 103 | 27 | 12 | 15 |
  | validation | 48 | 6 | 2 | 4 |
  | recent | 24 | 4 | 3 | 1 |

- The monthly flow persists (lag-1 autocorrelation 0.38 in development, 0.51 in validation). In recent,
  79% of months have z above 0, so the rule turns into a static flattener, which is SUP-1's failure.
- Power: a monthly UB-ZN standard deviation of about 10 bp gives a minimum detectable effect of about
  2 bp. A plausible effect is 0.5-2 bp.
- Cost: one tick per leg is roughly 0.3-0.6 bp per round trip (public tick figures, order of magnitude
  only). The gross is fine against that; power is the binding problem.
- Look-ahead: there are no release vintages, and the release day is assumed, not verified. Delaying entry
  to the 6th business day handles the lag, but an MSPD revision cannot be ruled out.
- Overlap: every hold spans a month-end, so it would correlate with CLOCKWF-1's month-end and
  index-extension long-end clocks. There is no overlap with OPS-1's buyback footprint.
- Prior: about 4%.

**C. SOMA share of a deliverable basket into a futures pair. No card.**
- The share moves only with QE operations (the QEEDGE, QEPOST, OPCOVER and OPS-1 family) and with
  rollover add-ons, so it is a slow state level. That is the SUP-1 static-curve trap, and 2025-26 is
  spent for state families.
- The float version already failed as SQZ-1 S1.
- Prior: 2% or less.

## 5. What would change this

- **CUSIP-level repo specials:** for example DTCC GCF by CUSIP, or vendor repo data. The batch-33 decision
  already asks for this to settle OTRPRE-1's short-leg special risk. It is a data purchase, not a new card
  from data on disk.
- **A vintaged MSPD release calendar:** needed only if LDISTRIP-1 is ever run. Even then it should be a
  feature for the CLOCKWF-style walk-forward machine, not a hand-built sleeve.
