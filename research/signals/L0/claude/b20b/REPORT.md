# L0 batch 20b: IDXOUT-1 second screen and maturity-matched hedges (Claude, run claude-r1-20261208)

Pre-registration: `batch_2026-12-08_b20b_idxout.md`, card E2 and the shared cash rules of batch 20, and the 18b rules they reference. Development window 2018-01-02..2020-12-31 only. This screen was written blind to the first screener's code and report. Costs are desk-v1 at USD 3k DV01 per order; no cost parameters are printed.

## Last date read per dataset
- FedInvest prices: 2020-12-31
- Auction table: auction dates up to 2020-12-31
- ZT and ZN 15:30 marks: 2020-12-31
- Basis v1: 2020-12-31
- SOFR/EFFR: 2020-12-30

## Rulings (written before any return was computed; full text in `results.json`)
- **R1 Data.** Only 2018-2020 is read, through the cashrv readers. The basis and auction tables are filtered to dates up to 2020-12-31.
- **R2 Month end (ME).** ME is the last FedInvest survey session of a calendar month. ME±k counts survey sessions.
- **R3 Exit month.** A note maturing on date M is below one year from the day after M minus one calendar year. The month of that day is its exit month, and it leaves at that month's ME.
  - Example: a note maturing 2019-11-15 leaves at November 2018's ME.
  - A note maturing 2019-10-31 also leaves at November's ME, because on 31 October it has exactly one year left.
- **R4 H1 universe.** Nominal fixed-coupon notes and bonds, not callable, exiting this month, with a BUY quote released by 13:00 on ME. There is no stale-quote filter and no on-the-run filter.
- **R5 Entry and exit.**
  - Entry at ME's 15:30 `eod_px`, with the 18b spike rule.
  - No entries on early-close sessions. This drops five MEs (three 31 Decembers, 2018-03-29 and 2019-11-29) and 21 notes.
  - Exit at ME+5, moved to the next full session if needed, with the 18b exit rule applied jointly to all legs.
- **R6 H1 hedge.**
  - Short ZT at the note's entry DV01.
  - The futures DV01 is the basis v1 CTD DV01 of the contract held into the next session. It comes from the EOD snapshot, else the 11:30 snapshot, else the last earlier value.
  - An ME with no ZT 15:30 mark (2020-06-30) has no H1 trade. This dropped 4 trades.
- **R7 H1b bill.**
  - The bill is chosen at 13:00 on ME: the bill with a quote whose maturity is nearest the note's. Ties go to the earlier maturity. Bills maturing before the due exit are excluded.
  - Cash-management bills are excluded, judged by the CUSIP's original auction. A regular bill later reopened as a cash-management bill stays eligible. (I fixed this before any return was computed; my first version also excluded regular bills reopened as cash-management bills in 2020.)
  - Bill yields and DV01 use T+0 settlement, the FedInvest convention.
  - A bill's EOD price on a session before a full holiday fails the spike rule. A price audit before returns showed a gap of -0.84 bp on those sessions against -0.06 bp on others. This dropped the two Labor Day MEs, 11 trades.
- **R8 S1b stayer.** Chosen at 13:00 on ME: a nominal note that stays in the index past this ME, has at most 1.5 years left, and has the nearest maturity. Ties go to the earlier maturity, then CUSIP. Short at equal DV01, general collateral.
- **R9 Accounting.** The 18b library: daily mark-to-market, coupons, T+1 settlement, SOFR financing (EFFR before 2018-04-02). Shorts earn general collateral.
- **R10 Costs.** The note, the stayer and the bill use the 2-year cash bucket. ZT uses its own model.
- **R11 Gates.** Batch 20's five gates. Fewer than 100 trades means underpowered.
- **R12 Pass.** A card passes L0 only if all five gates pass. For H1b and S1b, the file's "gross positive with t >= 2" is also checked; it fails for both anyway.
- **R13 Diagnostics.** As registered: by year, by quarter-end, the ME-5..ME+10 gross path, index-size share, level and slope exposure, concentration.

## Round trips (before returns, mean per trade)
- H1: 0.070 bp (no futures rolls fell inside any hold)
- H1b: 0.068 bp
- S1b: 0.068 bp

## Results by card (development; 750 sessions)

| | H1 (ZT hedge) | H1b (bill hedge) | S1b (stayer) |
|---|---|---|---|
| trades | 131 | 124 | 135 |
| gross bp per trade | +4.08 | -0.02 | +0.10 |
| net bp per trade | +4.01 | -0.08 | +0.03 |
| daily net mean (bp) | +0.700 | -0.014 | +0.005 |
| USD per day at 3k DV01 | +2,099 | -42 | +15 |
| floored daily net t | **2.36** | -0.12 | 0.03 |
| floored daily gross t | 2.40 | -0.02 | 0.10 |
| net by year 2018 / 2019 / 2020 (bp) | +43 / +208 / +274 | +8 / +2 / -20 | -1 / -5 / +10 |
| net without March-April 2020 (bp) | +330 | +25 | -24 |
| gross / round trip | 58x | -0.2x | 1.4x |
| gross shifted one session | +2.44 | -0.22 | +0.37 |
| session-one share | 39% | n/a (gross ≤ 0) | n/a (gross ≤ 0) |
| stress (2x desk-v1, SOFR + 10 bp), daily net | +0.65 | -0.06 | -0.04 |
| gate 1: net t ≥ 2 | pass | fail | fail |
| gate 2: regime | pass | pass | fail |
| gate 3: gross ≥ 3x round trip | pass | fail | fail |
| gate 4: delay and session one | pass | fail | pass |
| gate 5: cost stress | pass | fail | fail |
| **L0** | **pass** | **fail** | **fail** |

In S1b, gate 4 passes but not cleanly: the shifted gross is positive, and the session-one gross is negative.

**By entry year, gross per trade:**
- H1: 1.06 / 4.69 / 6.44 bp in 2018 / 2019 / 2020. The profit grows with the 2019-2020 cuts.
- H1b: +0.27 / +0.11 / -0.36 bp.
- S1b: +0.04 / -0.05 / +0.29 bp.

**Quarter-end versus other month-ends, gross per trade:**
- H1: 3.77 vs 4.15 bp.
- H1b: +0.38 vs -0.13 bp.
- S1b: -0.95 vs +0.37 bp.
- No quarter-end pattern holds across hedges.

## Diagnostics

**Gross path ME-5..ME+10 (Figure 1), cumulative bp per unit DV01, set to zero at ME:**
- **Exiting note minus stayer (135 events):** flat. It stays within about ±0.6 bp throughout, with SE 0.2-0.3. After ME it reads -0.20 at ME+1, +0.39 at ME+5 and +0.18 at ME+10. There is no index-exit signature.
- **Exiting note minus bill (120 events):** the note cheapens about 1.1 bp against the bill from ME-5 to ME (SE about 0.25), then is flat after ME (+0.12 at ME+5). That pre-ME move is a post-hoc observation from a diagnostic, not a tradable registered card. E2's S1 short is labelled an upper bound.
- **Exiting note minus ZT (131 events):** -2.5 bp before ME, then +4.2 bp by ME+5. This is the H1 profit, and it disappears once the 1-year-versus-2-year curve is hedged.

**Size:**
- The exiting notes are on average 1.4% of index market value (0.2-2.8%; issued amounts, ignoring buybacks and SOMA holdings).
- Correlation of month gross with this share: H1 +0.32, H1b -0.50, S1b +0.35.
- No consistent size response. H1b loses most in the high-share months.

**Exposure (per-trade gross regressed on the ZT yield change and the ZN-minus-ZT change):**
- H1: ZT beta -0.11 (t -2.3); intercept +3.9 bp. The intercept's t is iid and overstated because trades overlap within a month. The 1y-2y slope cannot be seen with futures alone, which is why the bill hedge is the real test.
- S1b: ZT beta -0.055 (t -3.3); intercept +0.03 bp.

**Concentration:**
- H1: best day 16% of net, best month 37%. Without the best 1% of trades: +3.63 bp per trade. Leave-one-year-out daily means are 0.96 (without 2018), 0.63 (without 2019) and 0.50 (without 2020).
- H1b and S1b totals are about zero, so their shares are meaningless.

**Hedge matching:**
- Bill maturity gap: median 7 days, maximum 15.
- Stayer maturity gap: median 30 days, maximum 43.

## Decision rule
H1 passes L0, and both H1b and S1b fail L0, so the file's second branch applies:
- E2 is recorded as a front-end curve effect, not an index flow, and closed as a sleeve.
- The curve effect may be carded separately.
- No validation read is triggered.

## Doubts
1. **Exit-month convention.** R3 follows the text ("falls below one year during month m"). A note maturing on a month end leaves one month after a forward-looking index rule would remove it. The identical 131-trade count suggests the first screener made the same choice. A forward-looking rule would move most events by a month; it was not tested.
2. **Entry sets differ slightly between cards.** H1b lost 16 trades (11 to the pre-holiday bill rule, 5 to note spikes), H1 lost 4 to the missing ZT mark, and S1b keeps 135. The verdicts do not hinge on these few trades, because H1b and S1b gross are about zero.
3. **18b-style stress (information only).** Charging each order the larger of desk-v1 and the survey half-spread leaves H1 with only +0.03 bp a day. The survey half-spread on one-year notes is wide.
4. **Size diagnostic.** It uses issued amounts and clean prices, not index amounts outstanding.
5. **Path diagnostic.** Hedges are chosen at ME, so the pre-ME part of the path uses ME's choice. Five events were dropped for a missing ME-5 start mark.

## Figures
- `fig1_exit_vs_hedges_path.png`: mean gross path ME-5..ME+10 against the stayer, the bill and ZT, with ±2 SE bands.
- `fig2_cumulative_net.png`: cumulative daily net P&L of the three cards.



Files are in `<local path>`:
- screen_b20b.py
- test_screen_b20b.py
- results.json
- trials.jsonl (101 rows, code hash matches the final script)
- fig1_exit_vs_hedges_path.png
- fig2_cumulative_net.png
