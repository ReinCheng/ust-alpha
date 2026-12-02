# Hand reconciliation

Fill in one row per bar and use actual units and prices. Keep quote and book currency visible.

| Bar | Prior units | Decision / release / fill clock | Executed units | Fill price | Close mark | End units | Principal or variation | Carry | Fee | Quote cash | FX to book | Book NAV |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Opening state | 0 | | 0 | | | 0 | 0 | 0 | 0 | 0 | | |
| | | | | | | | | | | | | |

## Compare the hand and engine results

| Check | Expected | Observed |
| --- | ---: | ---: |
| A decision on a closed bar fills within the next eligible interval | | |
| An opening timestamp exactly at the deadline is ineligible | | |
| Total signed position changes equal ending inventory | | |
| Flat-to-flat quote P&L matches both fill prices, carry and both fees | | |
| Roll close and reopen reconcile without counting the price gap | | |
| Base NAV rolls forward through marked P&L and prior exposure FX | | |
| Absolute executed notionals agree with total turnover | | |

The known-answer futures example buys two contracts at 101 and sells at 102. A multiplier of
1,000 and a fee of 2 per contract per side imply gross P&L of 2,000, fees of 8 and net P&L of
1,992 in the quote currency. A mark of 103 after entry produces 4,000 of variation before the
exit realizes the remaining −2,000.
