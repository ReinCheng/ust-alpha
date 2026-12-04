# COMBO-1 forward-window draft

Claude freezes the rule, code, data sources, calendar and evaluation dates before the first
scored session. The proposed run is a shadow book with simulated orders. This document is a draft.

## Frozen inputs

| Sleeve | Version for Claude to pin at freeze | Decision and hold |
|---|---|---|
| FOMC-1 H1 | ZN primary H1, historical implementation at `e8c8517` | Long from 15:00 New York two eligible sessions before a scheduled policy statement through 15:00 the following eligible session |
| EOM-1 | ZN three-session primary, historical implementation at `59f1f29` | Long from 15:00 New York on E−3 until 15:00 on E, the last eligible session of the month |
| OFI-1b | Merged tick-rule `v01`, historical implementation at `08d35c6` | Fade the ZT/ZF/ZN/ZB/UB 10-minute strip score at magnitude at least 3 in ZF using the trailing 20 eligible sessions' same-clock RMS and at least four valid roots. Use the frozen 08:35–14:55 clock, FOMC embargo from 13:59, one position and 10-minute hold |

Pin the exact implementations and separately record the shadow fill protocol with the freeze.
For OFI-1b, retain timestamped signal readiness and sample the first executable quote after order
release. Record missed fills and the one-minute-late shadow case using the original signal. For
calendar orders schedule the mark or exit using the published holiday hours, including early
closes. An absent executable price causes a missed order or an unresolved exit. The last bar
close remains the daily pricing convention. [FOMC-1](../../FOMC-1/FINAL.md) ·
[EOM-1](../../EOM-1/FINAL.md) · [OFI-1b](../../OFI-1/FINAL.md) · [CME Globex trading hours](https://www.cmegroup.com/trading-hours)

## Orders, risk and costs

- The USD 3,000 gross DV01 limit binds both the sum of absolute sleeve positions before netting
  and the sum of absolute physical positions by dated contract. Check both after every simulated
  open, close and roll and before accepting a new order.
- Size calendar positions once at entry across their published holding intervals. Use USD 3,000
  DV01 alone and USD 1,500 for each of two scheduled overlaps. Record the public schedule vintage
  and timestamp any amendments as they arrive. An amended calendar leaves existing positions at
  their entry sizes. Skip new orders that would breach the cap.
- Process due exits and the closing legs of required rolls first. Process calendar openings and
  replacements before OFI-1b. Reserve the entire entry-through-exit sessions for calendar risk,
  inclusive, so an OFI-1b signal that day is blocked. An eligible OFI-1b order uses the full
  USD 3,000 DV01. An unexpected conflict while OFI-1b is held blocks new open orders until the
  ledger can apply the published priority and the cap.
- The primary cost convention is `desk-v1` on the net order in each dated ZN contract at each
  execution time. Opposite same-time changes offset and same-direction changes combine. ZF orders
  and changes in distinct ZN expiries are charged individually. Also report `desk-v1` with each
  sleeve paying its own orders. Hold the dated calendar contract through ordinary volume rolls.
  If a required roll is triggered under the frozen delivery rule, record one close and one open,
  each priced in its own contract. [Combination and cost rules](../../PROCESS.md#9-combinations-combo-1-and-after)

## Proposed evaluation calendar

Evaluate January 4 through December 31, 2027, inclusive, using the CME holiday and shortened-session
calendar in force at each decision. Include observed flat sessions. Start the book flat and use
only earlier data for the OFI warm-up. Confirm the sample's prior exposure in the freeze record.
The separate OFI-1F exercise overlaps the proposed period through February 26, 2027. Keep any
information from that exercise out of COMBO-1 rule changes. [OFI-1F window](../../OFI-1/FINAL.md)

The November 12, 2026 revision schedules policy statements for January 27, March 17, April 28,
June 9, July 28, September 15 and November 17, 2027. October 26–27 is strategy-only and produces
no H1 trade or statement embargo. Use each timestamped public revision for orders that are still
pending. [Federal Reserve revised 2027 calendar](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm)

Mark all open contracts at 15:00 New York with the 14:59 bar close. Carry and flag a missing mark
using the last available price. Preserve true mark dates and the trade's entry-window attribution.
Evaluate economics once at the scheduled end after reconciling trades and daily gross, cost and
net. Report net USD per session, daily standard deviation, annualized Sharpe, maximum drawdown,
sleeve correlations and the paired OFI delay impact. The year has seven scheduled policy
statements and twelve month ends, so it gives limited precision on the calendar sleeves.

## Stop conditions

Suspend new shadow orders when the cap is breached, the order or price chronology fails, the
contract or position ledger cannot be reconciled, an open position lacks a current mark, or a
required calendar update or cost snapshot is missing. Carry and flag existing risk, record any
unfilled exits and resume only after Claude reconciles the incident. Apply the operational rules
without revising the score, size or sample in response to P&L. If gross, cost or net fails the
end-of-window reconciliation, withhold the result. If mean desk-net P&L is non-positive at the
scheduled review, retain the result as forward evidence and leave the book out of promotion.
