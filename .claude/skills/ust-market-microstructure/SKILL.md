---
name: ust-market-microstructure
description: >-
  US Treasury cash and CME futures market structure for researchers and traders.
  Cash: dealer-to-client RFQ versus interdealer CLOBs, principal trading firms,
  on-the-run versus off-the-run, when-issued, the auction calendar, settlement,
  repo, and TRACE. Futures: TU/ZT, 3Y/Z3N, FV/ZF, TY/ZN, TN, TWE, US/ZB, WN/UB
  ticks, DV01, conversion factors, cheapest-to-deliver, notice and delivery days,
  basis, the quarterly roll, and Globex sessions. Scheduled clocks for 08:30
  releases, bill and coupon auctions, 14:00 FOMC, and 15:00 futures settlement.
  Tested scripts convert quotes, prices, yields, bills, ticks, DV01, factors,
  implied repo, delivery dates, and an event clock. Use when pricing a Treasury,
  reading a futures quote, dating a roll or delivery, or placing a timestamp on
  the session clock, even if nobody says "microstructure". Triggers: tick, DV01,
  CTD, basis, first notice, when-issued, on-the-run, TRACE, auction, FOMC,
  Globex, 国债期货, 转换因子, 最便宜可交割, 基差, 展期, 交割, 现券, 回购, 拍卖, 微观结构.
compatibility: Python 3.11+ standard library (pytest to run the tests).
metadata:
  version: "1.0"
---

# US Treasury market microstructure

Contract math and market-structure facts live here. Whether a signal is real is
`ust-alpha-research` and `quant-alpha-research`. Factor ideas are
`ust-factor-library`. Book sizing is `ust-portfolio-optimizer`. Child-order
schedules for any market are the external skill `quant-execution-microstructure`;
do not copy them into this folder.

The machine-readable numbers are `scripts/ust_micro.py` (`SPECS`, `CLOCKS`, and
the functions). If a sentence in `references/` disagrees with the script, re-check
the cited page and fix the script. Do not keep a second tick table in prose.

## Calculators

```bash
Q=<this skill's directory>/scripts
python $Q/ust_micro.py --help
python $Q/ust_micro.py quote --root TY --price 110-165
python $Q/ust_micro.py price --coupon 6 --yield-decimal 0.06 \
    --maturity 2026-08-15 --settle 2025-08-15
python $Q/ust_micro.py calendar --root ZN --year 2022 --month 6
python $Q/ust_micro.py clock --at 2024-06-12T08:28:00-04:00
```

Subcommands: `specs`, `quote`, `ticks`, `price`, `yield`, `bill`, `factor`,
`calendar`, `basis`, `clock`. Library functions are the same module. JSON on
stdout. A bad input exits 2.

## Workflow

### 1. Name the instrument and the clock

Fill `assets/assumption-note.md` before any price or date is used in a study.
A futures root is not a cash CUSIP. Say whether the price is clean or dirty, and
which timezone the timestamp uses. The clock rejects a naive timestamp.

### 2. Read the contract from the script

`specs` or `get_spec`. The table is outright ticks only. Calendar-spread ticks
are finer and have changed: the ZN specs page shows 1/8 of 1/32 ($3.90625) for
the spread and 1/2 of 1/32 ($15.625) for the outright. Read the live specs page
before using a spread tick. Do not round $15.625 to the cent and then multiply.
The third quote digit is not the same on TU, FV, and TY. Detail:
`references/futures.md`.

### 3. Price the cash leg

Notes and bonds: street semi-annual, actual/actual (`price`, `yield`). An odd
first coupon raises; 31 CFR 356 Appendix B owns that case. Bills: `bill`,
actual/360, purchase price per 100 rounded to six decimals. DV01 is the central
one-basis-point clean-price difference. Futures DV01 is the CTD's dollar DV01
divided by the conversion factor, for one contract's face. Recompute it when the
CTD changes.

### 4. Date delivery and the roll

`calendar`. First intention is two business days before the first business day
of the delivery month, for every root. The long group (ZN, TN, TWE, ZB, UB)
last-trades on the 7th business day before the last business day; the ZN specs
page says 12:01 p.m. Chicago, and that clock is not confirmed here for the other
long roots. The short group (ZT, Z3N, ZF) last-trades on the last business day
of the delivery month, and last delivery is the third business day of the next
month. `roll_window_start` is a research convention, five business days ending
on first intention, not the day volume switches. Do not splice returns across
contracts. Pass that year's holiday list when it differs from the default.
Detail: `references/futures.md`.

### 5. Place the timestamp

`clock`. Session names are a research partition of the Globex day in
America/New_York, not an exchange label. The helper does not know whether today
has a release or an auction. Usual closes, and the fact that an announcement
can move them, are in `references/calendar-and-events.md`.

### 6. Keep the two on-the-run meanings apart

FINRA's TRACE window (after the TRACE close on auction day through the TRACE
close on the next same-maturity auction day) is not the same statement as "the
most recently issued security." Auction patterns on TreasuryDirect are the
current financing pattern, not a statute, and holidays move them. Detail:
`references/cash-market.md`.

### 7. Hand off

A question about whether depth predicts returns is a factor study. Come back
here only for the contract, the clock, and the price.

## What this skill will not invent

- One official cash-market close. The futures lead-month daily settlement window
  is 13:59:30-14:00:00 America/Chicago.
- A month-end index strike. Pass one in if a study needs it.
- Micro Treasury futures inside `SPECS`. They are a different contract.
- A fails-charge amount. Confirm the current TMPG formula before coding one.
- Vendor prints, TRACE rows, or a live book. Tests use simulated inputs only.

## References

- `references/futures.md` — quotes, delivery, conversion factors, basis, sessions.
- `references/cash-market.md` — venues, on-the-run, auctions, settlement, TRACE.
- `references/calendar-and-events.md` — clocks, releases, the research sessions.
- `references/sources.md` — URLs for the pages those files rely on.
