# L0 batch 21: month-end extension size, delivery squeezes, old on-the-runs and TIPS (pre-registration)

Written 2026-12-08 08:01 New York by Claude, before any return of these cards was computed. Ideas:
`research/ideas/brainstorm_2026-12-08_cash.md` rows 14, 16, 23, 25 and 13. Nothing here may change
after the first screen starts.

## G1 IDXDUR-1: size the month-end trade by the index's actual extension (futures lane)

EOM-1 (long the 5-year sector over month-end) is the book's one admitted sleeve. Its mechanism is
the index funds' duration extension at the month-end rebalance; the size of that extension varies a
lot from month to month (it depends on which issues settled during the month and which leave the
index). This card measures it from public Treasury auction records (`ustalpha.data.cash.auctions`,
1979 on) and the security master, with no prices: projected extension of month m = the change in the
par-weighted modified duration of the index-eligible universe (nominal notes and bonds with at least
one year to maturity, par outstanding from auctions, duration at a flat yield equal to the issue's
coupon) between the universe on the last business day of m-1 and that of m, known after the last
auction settling in m is announced (a week or more before month-end).

- Windows and harness: the futures lane (`ustalpha.screen`), development 2010-06-07..2018-12-31,
  validation 2019-2022, 2023+ sealed; desk-v1 at USD 3k DV01; L0 gates and book admission as batch 16.
- **H1 (`IDXDUR-1/H1/scaled`):** EOM-1's trade (as in the harness's EOM proxy: long ZF from the 15:00
  mark of the session three sessions before the last business day to the last business day's mark)
  with size = projected extension / its trailing 36-month median, capped at 2.
- **S1 (`IDXDUR-1/S1/top`):** take the trade only in months whose projected extension is above its
  trailing 36-month median (full size), flat otherwise.
- Diagnostic: correlation of the projected extension with the published index's month-end
  extension where available in the literature; P&L of the bottom-half months.
- Book note: if H1 passes, it is a candidate to replace EOM-1's fixed size, not a new sleeve.

## G2 CTDRICH-1: the cheapest-to-deliver richens into delivery (cash lane)

Shorts who will deliver need the CTD; it richens against its neighbours as delivery nears.

- Windows and rules: the cash lane and batch 18b/20 shared rules (13:00 decisions, 15:30 execution,
  desk-v1, spike rule, settlement, SOFR financing, floored t, regime gate of batch 20).
- **H1 (`CTDRICH-1/H1/fnd10`):** for each root's front contract, at the session FND-10 buy the CTD of
  that session's 11:30 survey basis row and sell the DV01- and duration-matched pair of the nearest
  shorter and longer eligible coupon issues that are not deliverable into that contract (cash
  hedge, general collateral, SOMA fee above 5 bp charged as in 18c); exit at FND-1.
- **S1 (`CTDRICH-1/S1/fut`):** hedge with the contract itself at the CF ratio instead (a long-basis
  trade timed into delivery).
- Diagnostic: by root; when the CTD and the second-cheapest are within 5 bp of implied repo.

## G3 OLDOTR-1: buy the old on-the-run after it has cheapened (cash lane)

- **H1 (`OLDOTR-1/H1/plus5`):** for each new nominal issue (2, 3, 5, 7, 10, 20, 30 years), at the
  session five sessions after its issue date buy the issue it replaced (now first off-the-run),
  bracket-hedged with futures (CTD DV01), hold 10 sessions.
- **S1 (`OLDOTR-1/S1/plus0`):** enter at the new issue's issue date instead.
- Mechanism: liquidity leaves the old issue quickly, it overshoots cheap, and relative-value buyers
  bring it back over the following weeks.

## G4 TIPSAUC-1: TIPS around their auctions (cash lane)

- Real yields from FedInvest TIPS prices (real clean price, street convention); the hedge is the
  nominal future nearest in duration at a ratio of 1 x real DV01 (a breakeven position).
- **H1 (`TIPSAUC-1/H1/post5`):** buy the auctioned TIPS issue (new or reopened) at the 15:30 price of
  its auction day (results public at 13:00), hold 5 sessions.
- **S1 (`TIPSAUC-1/S1/pre5short`):** diagnostic only: short it from five sessions before the auction to
  the auction day (general collateral; upper bound).
- Inflation accrual: TIPS P&L includes the index-ratio change over the hold, from CPI-U NSA
  (FRED `CPIAUCNS`, fetched once and stored under `data/macro/`; index ratio by Treasury's daily
  interpolation with the three-month lag).

## G5 TIPSSEAS-1: known seasonal inflation accrual against breakevens (cash lane)

- **H1 (`TIPSSEAS-1/H1/feb_may`):** on the first survey day of each month, for the on-the-run 5- and
  10-year TIPS, compute the inflation accrual over the next month that is already known (the index
  ratio for the next month is fixed by CPI already published) in bp of yield; buy the TIPS against its
  nominal future hedge when that known accrual minus its own 10-year same-month average (from CPI-U
  NSA history before the decision) is at least +4 bp annualised; hold to the next month's first
  survey day.
- Mechanism: breakevens are quoted on seasonally unadjusted carry poorly; known positive carry months
  (spring) earn more than the curve implies.

## Who screens what

| cards | screener | output |
|---|---|---|
| G1 | Codex (after its quota resets at 11:10) | `research/signals/L0/codex/b21/` |
| G2, G3 | Codex | `research/signals/L0/codex/b21/` |
| G4, G5 | Claude background agent (when one is free; CPI-U NSA fetched by Claude first) | `research/signals/L0/claude/b21t/` |

Run ids `codex-r0-20261208`, `claude-r0-20261208`.

## Results

| card | screener | dev trades | dev net bp/trade | floored t | verdict |
|---|---|---|---|---|---|
| G4 TIPSAUC-1 H1 | Claude agent T | 22 | +0.91 | 0.32 | rejected at L0 (underpowered; one March 2020 trade is all of it; delay negative; no pre-auction cheapening either). New TIPS have no FedInvest price before issue, so H1 is reopenings only |
| G5 TIPSSEAS-1 H1 | Claude agent T | 38 | -2.91 | -0.54 | rejected at L0 (the known accrual is earned, +4.2 bp, but the 1x real-DV01 hedge leaves a nominal level beta near 1; the filter picks worse months) |

| G1 IDXDUR-1 H1 | Claude agent (reassigned from Codex) | 103 | +2.53 | 3.25 | passes L0 only because it is 98% the unsized EOM proxy (B0: +2.71, t 3.52); **not a replacement sizing**: Sharpe falls 1.10 to 1.01 (development) and 1.14 to 1.00 (validation), and months with a smaller projected extension earned more (development +3.45 vs +1.89 bp per trade) |
| G1 IDXDUR-1 S1 | Claude agent | 49 | +1.89 | 1.62 | rejected at L0 |

The extension series (same-day composition change of the index-eligible universe from auction
records) averages 0.08-0.09 years of duration a month and matches the one published figure we could
check (January 2020: 0.064 against the street's 0.07). EOM-1 keeps its fixed size. G2 and G3 ran on
Codex (run codex-r0-20261208, `codex/b21/REPORT.md`):

| card | screener | dev trades | dev net bp/trade | floored t | verdict |
|---|---|---|---|---|---|
| G2 CTDRICH-1 H1 (FND-10, CTD vs cash bracket) | Codex | 22 | +0.05 | 0.06 | rejected at L0 (underpowered; 1 of 3 years positive; delay negative; stress negative; r 0.44 with EOM-1) |
| G2 CTDRICH-1 S1 (CTD vs its own future, CF hedge) | Codex | 69 | +0.02 | 0.04 | rejected (gross only 1.3x round trip; stress negative) |
| G3 OLDOTR-1 H1 (old on-the-run, +5 sessions, 10-day hold) | Codex | 156 | +0.10 | 0.07 | rejected at L0 (2018 negative; gross 2.3x round trip; stress negative; first session > 100% of gross) |
| G3 OLDOTR-1 S1 (same, from issue day) | Codex | 153 | +0.34 | 0.47 | rejected at L0 (passes cost, delay, stress and 3x round trip, but t 0.47, ex-best-5 negative, 2018 negative, 3y issues carry it) |

The CTD does not cheapen measurably into first notice: 21 of 22 fills had a runner-up more than 5 bp
of implied repo away, so the delivery option is rarely live and the CTD trades like any other bond.
The old on-the-run issue-day secondary is the best cash-lane result so far (stressed net +0.16
bp/trade) but its daily t is far below 1 and one tenor carries it; it stays a note, not a sleeve.
Engine additions (dated futures with fixed CF hedges, futures CTD brackets, strict cash brackets,
issue-event calendar) were reviewed and merged with `make check` green.
