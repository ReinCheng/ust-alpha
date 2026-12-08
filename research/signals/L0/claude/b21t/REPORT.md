# L0 batch 21: G4 TIPSAUC-1 and G5 TIPSSEAS-1 (cash lane), Claude screen

Run id `claude-r0-20261208`. Development window 2018-01-02..2020-12-31 only. Cost model desk-v1 at USD 3k DV01 per order. Code: `screen_b21t.py`, whose sha256 is in `trials.jsonl`.

## Data read (last date read per dataset)

- **CPI-U NSA levels:** through the November 2020 data month, released 2020-12-10. Rows released after 2020-12-31 are never read.
- **BLS CPI release calendar:** rows through 2020-12-10. Data months before 2009-11 are missing from the calendar, so they are assumed released on the 15th of the next month at 08:30 New York. This affects only old history: pre-2009 base CPIs and the 10-year averages.
- **Auction table:** through 2020-12-22.
- **FedInvest prices:** through 2020-12-31.
- **Futures 15:30 and 11:30 marks:** through 2020-12-31.
- **Basis table:** 11:30 survey snapshot only, through 2020-12-31.
- **SOFR/EFFR:** through 2020-12-30. This is everything published by 2020-12-31.

## Rulings (written in the script before any return was computed)

- **R1 Clock.** Decisions are made at 13:00 New York. Auction results are public at 13:02 (asserted to be before 15:30). Execution is at the day's FedInvest EOD price and the futures 15:30 marks.
  - Spike rule as in 18b, applied to real yields.
  - No entry on early-close days; an exit due on one moves to the next full session.
  - A trade whose exit would fall after 2020-12-31 is not entered.
- **R2 Sessions.** A session is a FedInvest survey date. Settlement is T+1 on the bond-market calendar.
- **R3 TIPS accounting.**
  - The FedInvest price is the real clean price. Invoice = (real clean + real accrued) × index ratio.
  - A coupon is paid as real coupon/2 × the index ratio on its coupon date.
  - Financing is the entry invoice × SOFR (EFFR before 2018-04-02) over the settlement nights.
  - Daily mark-to-market; daily and trade sums must match (checked).
- **R4 Index ratio.** Treasury's rule: reference CPI = CPI(m−3) + (d−1)/D × (CPI(m−2) − CPI(m−3)), rounded to 5 decimals.
  - Base = reference CPI on the original dated date.
  - Every index ratio used at a decision or mark uses only CPI released by that day's 15:30. This is asserted: 0 violations.
- **R5 Size.** USD 3k real DV01, where real DV01 = index ratio × one-bp bump of the real price.
- **R6 Hedge.** Short the nominal future nearest in duration, at 1 × real DV01.
  - "Nearest" compares the TIPS real duration at 11:30 with the future's duration (basis-table 11:30 CTD futures DV01 / 11:30 futures price).
  - The hedge DV01 is that CTD DV01 for the contract held after the entry mark.
  - Result: 5-year TIPS → ZF, 10-year → TN (once ZN), 30-year → UB.
- **R7 Costs.** desk-v1 on every order.
  - TIPS use the nominal cash bucket nearest their remaining maturity; the future uses its root.
  - Futures rolls inside a hold cost two orders.
- **R8 Gates.** b20 shared rules: floored daily t ≥ 2; positive in two of three years and positive without March-April 2020; gross ≥ 3× round trip; one-session delay keeps positive gross and session-one share ≤ 50%; cost stress (desk-v1 doubled on every order, long TIPS funded at SOFR + 10 bp).
  - Under 100 trades = underpowered.
  - Book track: fails only on t, t ≥ 1, |correlation with an EOM-1 proxy| < 0.3. The proxy is long ZF from the third-last to the last session of each month.
- **R9 Diagnostics** never change a verdict: the 18b half-spread stress, level and slope betas, concentration, impulse paths, P&L components, and stale-quote counts. The 18b stale filter is not applied to these event cards.
- **A1 (G4 events).** Only auctions of at least USD 1 billion count; this drops a USD 25 million 2020-07-10 record.
- **A2 (G4 new issues).** New issues have no FedInvest price before their issue date, so H1 = reopenings only.
  - Diagnostic D1 adds new issues through the outgoing same-tenor issue.
  - The 2019-04-18 auction (an early close, and a new issue) is skipped.
- **A4 (G4 S1).** Short the reopened issue from 5 sessions before the auction to the auction day. The short earns the general-collateral rate, with no specials fee.
- **S1r (G5 timing and issues).** Decide at 13:00 on the first survey session of each month. Trade the on-the-run 5- and 10-year TIPS: the latest new issue with issue date on or before that day.
- **S2r (G5 signal).** Known accrual = 12 × (CPI(m−2)/CPI(m−3) − 1), in annualised bp. It is the same number for both issues; it is not divided by each issue's duration.
- **S3r (G5 benchmark).** The mean of the same quantity for the same calendar month over the 10 previous years. Trade when the excess is at least +4 bp.
- **S4r (G5 hold).** Hold to the next month's first survey session. The December 2020 decision would exit in 2021, so it is not entered.

## Round trips (desk-v1, bp per unit DV01, stated before returns)

| leg | round trip (bp) |
|---|---|
| TIPS, 5-year bucket | 0.028 |
| TIPS, 10-year bucket | 0.027 |
| TIPS, 30-year bucket | 0.036 |
| ZF | 0.040 |
| TN | 0.041 |
| UB | 0.048 |

A hedged round trip is about 0.07-0.09 bp.

## G4 TIPSAUC-1 H1 (`TIPSAUC-1/H1/post5`): rejected at L0, underpowered

- **Trades:** 22 reopenings, none skipped, no forced exits.
- **Per trade:**

  | | bp per trade |
  |---|---|
  | Gross | +0.99 |
  | Round trip | 0.079 |
  | Net | +0.91 |
  | Gross / round trip | 12.6× |

- **Daily:** net +0.027 bp, USD +80 a day at 3k DV01.
- **Gates:**
  - **t: fail.** Floored t 0.32. Standard errors: iid 0.084, NW10 0.070, NW21 0.065 bp.
  - **Regime: fail.** Net was −16.5 bp in 2018, −14.9 bp in 2019 and +51.5 bp in 2020. Without March-April 2020 it is −19.3 bp.
  - **Gross ≥ 3× round trip: pass.**
  - **Delay: fail.** Shifted one session, gross is −1.16 bp per trade (17 trades; 4 shifted entries land on early closes or spikes, 1 has no in-window exit). Session-one gross is −1.08 bp per trade against a +0.99 mean.
  - **Cost stress: pass.** +0.024 bp a day.
- **Underpowered:** yes. **Book track:** no (t < 1). Correlation with the EOM-1 proxy: −0.07.
- **By year (net bp per trade):** 2018 −2.06 (8 trades), 2019 −2.14 (7), 2020 +7.36 (7).
- **By tenor (net bp per trade):** 5-year −1.25 (6), 10-year +1.51 (12), 30-year +2.37 (4).
- **Components per trade:** TIPS leg +7.24 bp (of which inflation accrual +0.58 and funding −0.40); futures hedge −6.25 bp.
- **Impulse path:** mean cumulative gross is −1.05 bp at session 5 and +1.04 bp at session 10. The 95% band is about ±2-3 bp throughout, so there is no visible post-auction rebound.
- **Exposure:** level beta +0.19, slope beta −0.38, R² 0.05. Net after removing level and slope: t 0.64.
- **Concentration:** the best day is 2.5× the total and the best trade 2.0×. Net without the best trade is −0.92 bp per trade. t without 2020 is −1.74. The total is one March 2020 trade.
- **Half-spread stress:** −0.001 bp a day.
- **S1 (diagnostic, pre-auction short at GC):** 21 trades, gross −0.69, net −0.76 bp per trade, t −0.53. There is no pre-auction cheapening to harvest.
- **D1 (new issues by proxy, 35 trades):** gross +0.06, net −0.02 bp per trade, t −0.01.

## G5 TIPSSEAS-1 H1 (`TIPSSEAS-1/H1/feb_may`): rejected at L0, underpowered

- **Decisions:** 35 months; 19 taken, giving 38 trades (5-year and 10-year each month taken). No forced exits.
  - Taken months are spread over the calendar: January 3, February-April 2 each, May 1, June 2, and the rest of the year.
  - Mean excess: +229 bp in taken months, −243 bp in months not taken. The +4 bp threshold is effectively "above the 10-year average".
- **Per trade:**

  | | bp per trade |
  |---|---|
  | Gross | −2.83 |
  | Round trip | 0.076 |
  | Net | −2.91 |

- **Daily:** net −0.147 bp, USD −442 a day at 3k DV01.
- **Gates (all fail):**
  - **t: fail.** Floored t −0.54.
  - **Regime: fail.** Net was −5.7 bp in 2018, +49.7 bp in 2019 and −154.4 bp in 2020. Without March-April 2020 it is +4.4 bp, but only one year is positive.
  - **Gross ≥ 3× round trip: fail.** Gross is negative.
  - **Delay: fail.** Shifted gross is −2.37 bp per trade; session-one gross is +0.21 bp against a negative mean.
  - **Cost stress: fail.** −0.157 bp a day.
- **Underpowered:** yes. **Book track:** no. Correlation with the EOM-1 proxy: −0.11.
- **By year (net bp per trade):** 2018 −0.53 (14 trades), 2019 +4.50 (12), 2020 −13.08 (12).
- **By tenor (net bp per trade):** 5-year −3.14, 10-year −2.68.
- **Components per trade:**

  | component | bp per trade |
  |---|---|
  | Inflation accrual | +4.24 |
  | Funding | −2.16 |
  | TIPS leg total | +2.92 |
  | Futures hedge | −5.75 |

  The known accrual is earned, but real yields move against the breakeven position.
- **Exposure:** level beta +0.98 bp per bp of nominal yield change, R² 0.20. The 1× DV01 breakeven hedge leaves a large short-duration exposure. Net after removing level and slope: −0.035 bp a day, t −0.14.
- **Signal vs trade gross:** correlation +0.14 within H1, −0.18 across all months.
- **Diagnostics:**
  - All months unconditionally (70 trades): net −0.44 bp per trade, t −0.13.
  - Months not taken (32 trades): net +2.49 bp per trade, t 0.76. The filter picks the worse months.
- **Stale quotes:** 4 entries had an unchanged 11:30 quote.

## Doubts

1. G4's decision set is reopenings only, because FedInvest has no price for new issues before issue date. Whether a when-issued price would change the answer is untested.
2. Both cards hedge at 1 × real DV01, as written. That is a breakeven position with a near one-for-one nominal-yield beta in G5, so the results mostly measure rate direction in a sample that includes the March 2020 TIPS dislocation.
3. G5's "bp of yield ... bp annualised" is read as an annualised carry rate (ruling S2r). A per-issue yield-bp reading (divided by duration) would trade fewer months.
4. TIPS are costed with nominal cash buckets. Real TIPS costs are likely higher, and the half-spread stress is already negative for both cards.
5. Base CPI is computed from CPI levels rather than read from Treasury's published reference CPI. It matches by hand: the April 2018 5-year issue gives a base of 248.39153 and an index ratio of 1.00241 on 2018-05-01.
6. Shifted-delay entries that land on early closes are skipped. That removes 3 of 22 G4 trades and 2 of 38 G5 trades.
7. The EOM-1 proxy uses the cash lane's 15:30 marks, not the futures lane's 15:00 marks.

Files are in `research/signals/L0/claude/b21t/`:
- `screen_b21t.py`
- `test_screen_b21t.py`
- `results.json`
- `trials.jsonl`
- `fig1_tipsauc_impulse.png`
- `fig2_cumulative_net.png`
