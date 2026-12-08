# L0 batch 16 (2026-12-07): sleeve track, eighteen slow and uncorrelated ideas

Written before any return of these cards is computed. The owner (2026-12-07, evening): study many
different, uncorrelated signals and combine them; keep brainstorming and build whatever the data we
hold allows. The book design (`research/BOOK_2026-12-07.md`, sections 2 and 7b) already says how:
each sleeve is admitted on development and validation at a lower bar, and the hard test is the
pre-registered book's own holdout and forward ledger. This batch applies that rule to new ideas at
scale. The brainstorm that produced the cards, with the ideas set aside and why, is the appendix.

## The sleeve track (fixed now)

- **Windows.** Development 2010-06-07..2018-12-31 and validation 2019-01-01..2022-12-31 are both
  read, in one run per card. Nothing dated 2023-01-01 or later is read by any screen: the 2023+
  window stays sealed for the book test of whatever sleeves are admitted (the book holdout).
- **Engine.** The shared harness `src/ustalpha/screen/` (marks at 15:00 New York, execution at the
  first 15:00 mark strictly after the latest input is public, no return across a roll, every leg
  USD 3k DV01 per unit, Treasury legs `desk-v1` per order, STIR legs `tick-v1`). A card is a
  function from public inputs to target units; the harness does the rest. Where a card's rule says
  "hold N sessions", the target is set for N sessions and then returns to zero.
- **Two verdicts per card, both reported.** (1) L0 (PROCESS section 1, development only): NW t >=
  2.0, sub-period signs, gross >= 3x round trip, validation MDE <= development mean. (2) Book
  admission (BOOK sections 2 and 7b): net > 0 in development and in validation; development NW t >=
  1.0; mean without the five best days > 0 in each window; no calendar year above 40% of
  development net or 60% of validation net; daily correlation with EOM-1 H1 below 0.3. A card that
  passes (2) is a `book-candidate`, not validated: it needs an independent second implementation from
  this text alone and a written mechanism review before it joins a book pre-registration.
- **Multiple testing.** Eighteen cards at the admission bar will let some noise through (roughly one
  to two of eighteen if none is real). That is accepted by design: the book's sealed 2023+ holdout
  and forward ledger are the false-positive control, and a book pre-registration fixes its members
  before that holdout is read. H1 alone decides each card; at most two secondaries per card, reported
  with Holm inside the card, never admitted on their own.
- **Logging.** Every evaluated variant to `research/signals/L0/trials.jsonl` (sample development or
  validation, the card's cost id); one row per H1 to `research/trials.csv`. Report per card: gross,
  net, trades, NW t, Sharpe, by year, sub-periods, long/short apart, top-5 share, turnover, the
  EOM-1 correlation, and every admission check.

## Cards

Inputs are named by their local source; every input is used only from its `available_at` (or its
documented release time). "ZN long 5" means +1 unit for 5 sessions.

**Calendar and forced flows**

- **M1 EOMC-1, month-end curve flattener.** Index extension buys duration in proportion to DV01, so
  the long end should outperform DV01-neutral. H1: long ZB / short ZF (DV01-neutral, one unit each)
  from the 15:00 mark four sessions before the last session of the month to the 15:00 mark of the
  last session (the EOM-1 clock). Secondary: UB / ZN.
- **M2 PREMAC-1, the two sessions before payrolls and CPI.** A risk premium is earned for holding
  duration into scheduled macro risk (as before FOMC). H1: ZN long from the 15:00 mark two sessions
  before each employment report and each CPI release (event calendar in `ustalpha.data.events`) to
  the 15:00 mark of the session before it. Secondary: payrolls only.
- **M3 AUCMID-1, pre-auction concession in 2-, 5- and 7-year notes.** Dealers make room for supply
  (AUC-2 found it at the long end only). H1: short the auctioned tenor's future (2y ZT, 5y ZF, 7y ZN)
  from the 15:00 mark five sessions before the auction to the 15:00 mark of the auction day.
  Secondary: hold to two sessions after (to see the reversal).
- **M4 TAXDAY-1, corporate tax dates drain reserves.** Payments to the Treasury General Account on
  the quarterly corporate tax dates (15th of March, June, September, December; next business day if
  a holiday) tighten funding; the front end cheapens into the date and recovers. H1: short ZT from
  the 15:00 mark three sessions before the tax date to the 15:00 mark of the tax date. Secondary: long
  ZT for the three sessions after.
- **M5 QRASIZE-1, refunding size changes.** When the quarterly refunding raises (cuts) nominal coupon
  auction sizes against the prior quarter, more (less) duration supply lies ahead. H1: at the first
  15:00 mark after the refunding statement, 2s10s steepener (long ZT, short ZN, DV01-neutral) for 10
  sessions if the announced total coupon size rose, flattener if it fell, flat if unchanged. Sizes
  from `ustalpha.data.fiscal_auctions` (announced offering amounts); the statement time from the
  calendars used by REF-1.

**Positioning and dealers**

- **M6 TFFAM-1, asset-manager flow momentum.** Real-money accumulation is slow and persistent. H1:
  each CFTC TFF release (public Friday 15:30 New York for the Tuesday report; delayed reports at
  their actual date or dropped), the 4-week change in asset managers' DV01-weighted net long across
  ZT, ZF, ZN, TN, ZB, UB, as a z-score over the trailing 156 reports; ZN long (short) 5 sessions when
  z >= +1 (<= -1). Secondary: the same with leveraged funds, sign reversed.
- **M7 TFFSTIR-1, crowded STIR shorts squeeze.** H1: leveraged funds' net position in Eurodollar
  futures (SR3 after the strip's switch date) as a share of open interest; when it is in the bottom
  decile of its trailing 156 reports (crowded short), long the red pack for 10 sessions; top decile,
  short. Secondary: whites.
- **M8 FRINV-1, dealer maturity-bucket inventory skew.** H1: from `nyfed_primary_dealer` (within a
  series break), z-score over 52 weeks of net coupon positions over 11 years minus net positions of 3-6
  years; z >= +1.5: 5s30s flattener (long ZB / short ZF) for 5 sessions; z <= -1.5: steepener.
  Dealers long the long end must sell it, so the sign follows the gap scan (rank 6) as written there.
  Secondary: threshold 1.0.
- **M9 CUST-1, foreign official selling.** H1: the 4-week change in Treasury securities held in
  custody for foreign official accounts (H.4.1, `custody_foreign_official_wmtsecl1.csv`, Wednesday
  level public Thursday 16:30 New York), as a z-score over 156 weeks; z <= -1 (official selling): ZN
  short 5 sessions; z >= +1: long. Secondary: ZF.

**Cross-asset**

- **M10 JPY-1, yen surge and risk-off.** H1: when 6J's 5-session settlement change is above +2.5%
  (yen strength, carry unwind), ZN long 5 sessions from the first 15:00 mark after the settlement is
  public. Secondary: threshold 2.0%.
- **M11 OILCRV-1, oil shocks and the curve.** H1: when CL's 10-session log change is above +15%
  (below -15%), 2s10s steepener (flattener) for 10 sessions. Secondary: 20%.
- **M12 VIXREV-1, flight to quality unwinds.** H1: when VIX (FRED, close; public next morning, so
  first usable mark the next session's 15:00) has risen more than 40% over 5 sessions and is above
  20, ZN short 10 sessions (the safe-haven premium bled out). Secondary: ZT instead of ZN.

**Short-rate curve**

- **M13 STIRCARRY-1, roll-down carry on the strip.** H1: every Friday, for whites, reds and greens
  compute the pack's expected one-quarter roll-down (its rate minus the rate of the adjacent nearer
  pack, per quarter of roll) divided by its trailing 63-session volatility; long the highest, short
  the lowest, DV01-neutral, hold one week. Secondary: long-only the highest.
- **M14 STIRMR-1, red-green slope reversion.** H1: slope = green-pack rate minus red-pack rate; z =
  (slope minus its 126-session mean) / sd; z >= +2: flatten (long greens / short reds) for 15
  sessions; z <= -2: steepen. Secondary: z threshold 1.5.

**Treasury curve and volatility**

- **M15 SLOPEMOM-1, 2s10s time-series momentum.** H1: sign of the 63-session change of the 2s10s
  slope (GSW 2y and 10y zero yields, public with their lag); hold the matching DV01-neutral steepener
  or flattener (ZT / ZN), rebalance every 21 sessions. Secondary: 126 sessions.
- **M16 CONVX-1, convexity hedging at multi-year lows.** Mortgage holders refinance when yields reach
  new lows and servicers buy duration to hedge, extending the rally. H1: when the GSW 10-year yield is
  at its 252-session low and its 10-session change is below -15 bp, ZN long 5 sessions. Secondary:
  the 10-session change below -10 bp.
- **M17 VRPZN-1, the ZN volatility risk premium.** H1: weekly, the near ATM implied volatility of ZN
  options (`zn_option_iv`, about one month) minus the 21-session realised volatility of ZN's 15:00
  changes, as a z-score over 156 weeks; z >= +1 (rich insurance): ZN long 5 sessions; z <= -1: short.
  Secondary: the term structure (near minus far IV) instead.
- **M18 PCR-1, option positioning extremes.** H1: weekly put/call open-interest ratio of ZN options
  (`zn_option_oi`, front two expiries), z-score over 156 weeks; z >= +1.5 (crowded puts): ZN long 5
  sessions; z <= -1.5: short. Secondary: z 1.0.

## Who screens what (after the harness is committed)

| cards | screener | output |
|---|---|---|
| M1-M5 | Claude background agent A | `L0/claude/b16a/` |
| M6-M9 | Codex | `L0/codex/b16/` |
| M10-M14 | Claude background agent B | `L0/claude/b16b/` |
| M15-M18 | Antigravity | `L0/agy/b16/` |

Every screener writes one module per card using the harness, tests for its input timing, and
`results.json`. A `book-candidate` gets a second implementation by a different agent from this text.

## Appendix: the brainstorm (2026-12-07)

About fifty ideas were written down against the data we hold (Treasury futures 1-minute bars,
settlements for ES, NQ, CL, GC, HG, 6E, 6J and the STIR strip, CFTC TFF and legacy COT, primary
dealer positions, SOMA lending and holdings, OFR and New York Fed repo, swap spreads, GSW curves,
TIPS breakevens, VIX, foreign custody, MSPD, auction results, the option chain and its derived IV,
skew and open interest, event calendars, speeches, EPU and foreign 10-year yields). Set aside:

- Already tested in some form: pre-FOMC (FOMC-1), month-end outright (EOM-1), post-FOMC drift
  (PFD-1), auction pressure (AUC-1/2), refunding gain (REF-1), 60/40 rebalancing (REB-1),
  equity-bond momentum (XMOM-1), 2y momentum (TSM-1), maturity momentum (MMOM-1), carry (CARRY-1),
  flies (FLY-1), supply (SUP-1), policy uncertainty (POL-1), commodity OI (COI-1), equity tails
  (TAIL-1, FPUT-1), foreign spread (INTL-1), trend vs inflation (CYCLE-1), seasonality (SEAS-3),
  speeches (SPK-1), SEP dots (SEP-1), option skew (VOL-1), option pinning (OPX-1), coupon
  settlement (INV-1), roll (ROLL-2), daily trend (TREND-1, TAD-1).
- Too few events in 2010-2022: Japanese fiscal year-end, debt-ceiling resolutions, January effect,
  QT cap changes.
- Data we do not hold: mortgage rates and MBS durations (CONVX-1 uses a yield-low proxy instead),
  consensus forecasts for surprise drifts, corporate issuance calendars, cash CUSIP prices before
  the owner's new daily cash closes arrive (cash RV, bill quarter-end, CTD basis and on/off-the-run
  ideas wait for that data; batch 17).
- In batch 15: swap spreads (SWSP-1), SOMA lending (SOMA-1), macro composite (ECON-1, which also
  covers copper/gold), TFF curve crowding (TFF-1), cross-tenor skew (OSKEW-1).

## Results

| card | screener | dev net bp/trade (t) | val net bp/trade (t) | L0 | book-candidate |
|---|---|---|---|---|---|
| M1 EOMC-1 | Claude agent A | -0.83 (-1.77) | -1.60 (-2.01) | fail | no (ZF richens more than ZB per DV01 at month-end) |
| M2 PREMAC-1 | Claude agent A | -0.22 (-0.66) | -0.07 (-0.12) | fail | no |
| M3 AUCMID-1 | Claude agent A | -0.22 (-0.55) | -1.47 (-1.23) | fail | no (no pre-auction concession in 2/5/7y) |
| M4 TAXDAY-1 | Claude agent A | -0.48 (-0.55) | +3.85 (1.25) | fail | no (dev loses; 2022 is 84% of val) |
| M5 QRASIZE-1 | Claude agent A | +1.28 (0.39) | +4.40 (1.59) | fail | no (12 dev events; ex-best-5 < 0) |
| M10 JPY-1 | Claude agent B | -5.32 (-1.56) | -6.28 (-1.14) | fail | no |
| M11 OILCRV-1 | Claude agent B | +3.85 (1.84) | +0.10 (0.03) | fail (t, MDE) | no (2015 is 67% of dev net; val flat) |
| M12 VIXREV-1 | Claude agent B | +1.34 (0.24) | -5.85 (-0.83) | fail | no |
| M13 STIRCARRY-1 | Claude agent B | +2.99 (1.02) | -7.44 (-1.77) | fail | no (2011 is 106% of dev net) |
| M14 STIRMR-1 | Claude agent B | -5.78 (-2.39) | -7.67 (-1.84) | fail | no (slope trends; reversion loses, Holm p 0.034 wrong sign) |

| M6 TFFAM-1 | Codex | no trades (0) | -3.12 (-0.77) | fail | no (no development trigger after holiday-shifted reports were dropped) |
| M7 TFFSTIR-1 | Codex | -1.62 (-0.20) | -94.85 (-2.56) | fail | no |
| M8 FRINV-1 | Codex | -0.30 (-0.25) | +0.59 (0.25) | fail | no (val ex-best-5 < 0) |
| M9 CUST-1 | Codex | -1.72 (-0.63) | +3.07 (0.71) | fail | no (val ex-best-5 < 0) |
| M15 SLOPEMOM-1 | Antigravity | +13.67 (2.37) | +4.80 (0.57) | fail (MDE only: 18.9 > 13.7 bp/trade, 23 trades) | no (2010-12 year share 41.9% of dev; val ex-best-5 < 0; one val year is 101% of val net) |
| M16 CONVX-1 | Antigravity | -2.81 (-0.75) | -0.87 (-0.12) | fail | no |
| M17 VRPZN-1 | Antigravity | -4.23 (-1.66) | +2.24 (0.62) | fail | no (wrong sign in dev; 2022 is 86% of val) |
| M18 PCR-1 | Antigravity | -2.39 (-0.71) | -1.54 (-0.35) | fail | no |

Batch 16 ends with no pass and no book candidate. Nearest miss: SLOPEMOM-1 (2s10s 63-day slope
momentum), positive in every development year but only 23 trades, concentrated, and weak in
validation; with batch 13 (STIR trend) and M14 (slope reversion loses) it points to slow curve trend
as a real but thin effect, which is a candidate for a pooled, many-curve design rather than a single card.
Reports: `L0/claude/b16a/`, `L0/claude/b16b/`, `L0/codex/b16/`, `L0/agy/b16/` (each `REPORT.md`).
