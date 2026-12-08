# L0 batch 20: CUSIP-level forced flows, bills and two futures sleeves (pre-registration)

Written 2026-12-08 07:56 New York by Claude, before any return of these cards was computed. Ideas:
`research/ideas/brainstorm_2026-12-08_cash.md` (rows 1-10). Nothing here may change after the first
screen starts.

## Shared rules for the cash cards E1-E8 (fixed now)

- **Windows:** the cash lane (`configs/holdouts.toml [cashlane]`): development 2018-01-02..2020-12-31;
  validation 2021-2022 read once after Claude reviews a development pass; 2023+ sealed. Readers refuse
  later dates (`ustalpha.cashrv.windows`).
- **Clocks and prices:** as batch 18b: decisions at 13:00 New York from data available by then (the
  11:30 survey, auction results, SOMA lending published by ~12:20, calendars known in advance);
  execution at the same day's 15:30 snapshot (`eod_px`, futures 15:30 marks); the 18b spike, settlement
  (bond-market calendar), financing (SOFR; EFFR before 2018-04-02) and daily mark-to-market rules.
- **Hedge:** coupon cards use the two-future bracketing hedge of 18b, with futures DV01 taken from the
  basis table's CTD (`ustalpha.data.basis`) instead of the synthetic CTD. Bill cards use the SOFR
  futures strip as stated per card.
- **Size and cost:** USD 3k DV01 per cash position; desk-v1 for every order at its own size and bucket
  (cash bucket nearest remaining maturity; **ruling: bills and coupons under 1.5 years use the 2-year
  bucket**); SOFR futures orders cost one tick per order (`tick-v1`). Round trips stated before returns.
- **Gates (development, H1 decides):** 18b items 1, 3, 4 (delay keeps positive gross; session-one
  share at most 50% where the hold is longer than one session) and 5 (cost stress: desk-v1 doubled,
  SOFR + 10 bp funding); item 2 (regime) becomes "net positive in at least two of 2018, 2019, 2020 and
  in development without March-April 2020". Cards with fewer than 100 development trades are
  screened but marked "underpowered" and cannot pass L0 on t alone.
- **Book track:** a card failing L0 only on t but with development t >= 1.0, every other gate passed
  and |correlation with EOM-1| < 0.3 is flagged as a sleeve candidate for Claude's review (BOOK
  section 2); validation is read only after that review.

## Cards

### E1 IDXIN-1: new issues into the month-end index rebalance
New nominal notes and bonds (first issues, not reopenings) whose issue date falls in month m and that
have a FedInvest price on the session five sessions before the last business day of m (ME-5) enter
the major Treasury indices at the m-end rebalance. **H1 (`IDXIN-1/H1/me5`):** buy each at ME-5's
15:30 price, bracket-hedged, exit at ME's 15:30 price. **S1 (`IDXIN-1/S1/me3post`):** hold to ME+3 (does
the richening reverse?). Diagnostic: by tenor; size of the issue against index market value.

### E2 IDXOUT-1: notes leaving the index at one year
Notes and bonds whose remaining maturity falls below one year during month m leave the indices at the
m-end rebalance. **H1 (`IDXOUT-1/H1/post5`):** buy each at ME's 15:30 price (after the forced sale),
hedged with ZT at the CTD-DV01 ratio, exit at ME+5. **S1 (`IDXOUT-1/S1/pre5short`):** diagnostic only (a
short from ME-5 to ME at general collateral, labelled an upper bound). Diagnostic: hedged with the SR3
pack covering the bond's remaining life instead of ZT.

### E3 REOPEN-1: after a reopening settles
For every reopening of a 10-, 20- or 30-year issue (and 3-year reopenings where they exist), **H1
(`REOPEN-1/H1/settle10`):** buy the reopened CUSIP at the 15:30 price of its reopening issue date,
bracket-hedged, hold 10 sessions. **S1 (`REOPEN-1/S1/auction5`):** enter at the auction day's 15:30
price instead (the auction result is public at 13:00), hold 5 sessions.

### E4 NEWISS-1: the new on-the-run's first weeks
**H1 (`NEWISS-1/H1/first20`):** buy every new nominal on-the-run issue (2, 3, 5, 7, 10, 20, 30 years) at
the 15:30 price of its first FedInvest session, bracket-hedged, hold 20 sessions (or until the next
new issue of the tenor if sooner). Long only (specials make a short a different trade). **S1
(`NEWISS-1/S1/first10`):** 10 sessions.

### E5 BILLSR3-1: bills against SOFR futures after supply shocks
For each bill with 90-185 days to maturity (excluding 52-week bills within four weeks of a 26-week
reopening of the same CUSIP), spread = bill money-market yield (from `buy_px`) minus the compounded
SOFR forward over the bill's life implied by the SR3 (and SR1 for the stub) settlement curve of the
previous session (available before 13:00). **H1 (`BILLSR3-1/H1/z175`):** when the spread's 60-session
z-score >= 1.75, the spread is at least 6 bp above its 60-session mean and net bill issuance over the
past four weeks (auction results) is positive, buy the bill and sell the DV01-matched SR3 strip; exit
at |z| <= 0.25 or after 20 sessions. At most one open trade per bill and three per day.

### E6 CMB-1: cash-management bills at issue
For every cash-management bill (auction term outside the regular 4, 8, 13, 17, 26 and 52 weeks, or
flagged as such in the auction table), **H1 (`CMB-1/H1/issue10`):** buy at the 15:30 price of its first
FedInvest session and hold 10 sessions or to two sessions before maturity, hedged by shorting the
DV01-matched regular bill of nearest maturity (cash, general collateral). P&L relative to the hedge.

### E7 SECLEND-1: rising SOMA lending demand
For each eligible coupon CUSIP (batch 18b universe, on-the-run included), lending demand = par lent by
the SOMA in that CUSIP (sum over the day's operations), published by ~12:20. **H1
(`SECLEND-1/H1/surge5`):** when demand is above the CUSIP's own 60-day 90th percentile and at least USD
1 billion, buy the CUSIP at that day's 15:30 price, bracket-hedged, hold 5 sessions; one open trade
per CUSIP. Mechanism: borrowing pressure makes an issue special and its cash price richens.

### E8 HUMP20-1: the 20-year sector against its wings
Sector residual = mean NSS residual (18b fit) of eligible bonds with 17-22 years to maturity. **H1
(`HUMP20-1/H1/z175`):** when its 120-session z-score >= 1.75 (cheap), buy an equal-DV01 basket of those
bonds hedged with TN and UB (DV01- and duration-matched), exit at z <= 0.25 or after 20 sessions.
Mirror short side as diagnostic only.

## Futures cards E9-E10 (the futures lane's windows and harness)
Harness `ustalpha.screen` (development 2010-06-07..2018-12-31, validation 2019-2022, holdout 2023+
sealed), desk-v1 at USD 3k DV01 per leg, L0 gates and book admission as batch 16.

### E9 COUPON15-1: mid-month coupon and principal reinvestment
**H1 (`COUPON15-1/H1/zn`):** long ZN from the 15:00 mark three sessions before the 15th of February,
May, August and November (refunding coupon and principal dates; if the 15th is not a session, the next
session) to the 15:00 mark of that date. **S1 (`COUPON15-1/S1/allmonths`):** every month's 15th. **S2
(`COUPON15-1/S2/zb`):** ZB instead of ZN.

### E10 SLOPEPOOL-1: pooled curve momentum
Four DV01-neutral curves: ZT/ZF, ZF/ZN, ZN/ZB, ZT/ZN. For each, signal = sign of the 63-session change
in the curve's yield spread (15:00 marks), position sized to equal ex-ante risk (60-session
volatility of the curve's daily spread change); rebalance weekly (Fridays). **H1
(`SLOPEPOOL-1/H1/lb63`):** the equal-risk sum of the four. **S1 (`SLOPEPOOL-1/S1/lb126`):** 126 sessions.
Book track as batch 16.

## Who screens what

| cards | screener | output |
|---|---|---|
| E1-E4 | Codex | `research/signals/L0/codex/b20/` |
| E5, E6 | Claude background agent P | `research/signals/L0/claude/b20p/` |
| E7, E8 | Claude background agent Q | `research/signals/L0/claude/b20q/` |
| E9, E10 | Claude background agent R | `research/signals/L0/claude/b20r/` |

Run ids `codex-r0-20261208`, `claude-r0-20261208`. A passing card gets an independent second screen
before anything else.

## Results

Codex hit its usage limit at dispatch (resets 11:10), so every card was screened by Claude background
agents (P: E5-E6, Q: E7-E8, R: E9-E10, S: E1-E4); a passing card gets a Codex second screen.

| card | screener | dev trades | dev net bp/trade | dev t | val t | verdict |
|---|---|---|---|---|---|---|
| E9 COUPON15-1 H1 | agent R | 34 | -0.81 | -0.50 | +1.65 | rejected at L0 (underpowered; dev loses; S1 all months dev t 1.31 from 2013-15 only, val t -0.60) |
| E10 SLOPEPOOL-1 H1 | agent R | 152 | +0.63 | +0.43 | +0.18 | rejected at L0 (gross 2.4x RT; ex-best-5 < 0 both windows; flatteners earn, steepeners lose) |
| E5 BILLSR3-1 H1 | agent P | 17 | +4.29 | +1.04 | | rejected at L0 (t). Book-track flag read literally (fails only t, t >= 1, EOM-1 r -0.01); Claude review: not admitted for a validation read: 17 trades, none in 2018, one day (2020-03-18) is half the net, weak hedge (leg correlation -0.39), level beta 0.35. A pooled constant-maturity bill-SOFR spread would be a new card |
| E6 CMB-1 H1 | agent P | 170 | +0.32 | +0.66 | | rejected at L0 (t; session-one share 53%; funding stress) |

Data note from agent P: FedInvest end-of-day bill prices in 2018-2020 are for T+1 settlement (the
buy/sell survey prices are T+0); `research/data_reports/fedinvest.md` is corrected.
| E1 IDXIN-1 H1 | agent S | 86 | +0.39 | +0.73 | | rejected at L0 (t; underpowered; S1 to ME+3 t 0.95) |
| E2 IDXOUT-1 H1 | agent S | 131 | +4.00 | +2.37 | | **passes L0 as written**; registered SR3-hedge diagnostic: gross +0.40, net -0.63 bp, so the ZT-hedged profit is mostly a 1y-vs-2y curve position (2019-2020 cuts); unregistered placebo (notes with 1.25-2 years left, same windows, ZT hedge): gross +0.85 bp. Claude review: mechanism not established; independent second screen and a maturity-matched bill hedge (batch 20b) before any validation read |
| E3 REOPEN-1 H1 | agent S | 51 | +0.06 | +0.16 | | rejected at L0 (gross 1.7x RT; regime; stress) |
| E4 NEWISS-1 H1 | agent S | 155 | +0.25 | +0.15 | | rejected at L0 (t; stress; S1 10 sessions t 0.94) |
| E7 SECLEND-1 H1 | agent Q | 146 | -0.08 | -0.11 | | rejected at L0 (gross -0.0004 bp: cash and hedge cancel in every bucket) |
| E8 HUMP20-1 H1 | agent Q | 7 | +0.17 | +0.33 | | rejected at L0 (underpowered; gross 2.9x RT; best day 96% of net) |
