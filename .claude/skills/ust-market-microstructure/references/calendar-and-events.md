# Clocks and the research session

`event_clock` converts a timezone-aware timestamp to America/New_York and to
UTC. It does not know the economic calendar. A print at 08:30 matters only if
the caller knows that today is a release day. `near_minutes` (default 5) only
labels proximity. It is not a published constant.

## Fixed clocks the helper reports

| Name | Eastern time | What it is |
| --- | --- | --- |
| bls_pfei | 08:30 | BLS principal federal economic indicators. |
| bls_other | 10:00 | BLS releases that are not PFEIs. |
| bill_auction_usual | 11:30 | Usual competitive close for bills. |
| coupon_auction_usual | 13:00 | Usual competitive close for notes, bonds, and TIPS. |
| fomc_statement | 14:00 | FOMC statement, since the March 2013 change. |
| fomc_presser | 14:30 | Press conference on the meetings that have one. |
| cme_treasury_settle | 15:00 | End of the futures settlement window. |

BLS dissemination page: all seven PFEIs are scheduled at 8:30 a.m. Eastern, and
non-PFEI releases at 10:00 a.m. Eastern, on the dates of that year's calendar.
A lapse in appropriations moves dates. JOLTS is a 10:00 release on the December
2026 schedule, not an 08:30 print. Do not treat every 08:30 as payrolls.

Auction closes are the "usually" in Treasury's auction-rules summary and
"Auctions In Depth." The offering announcement can move them, including on the
day before a holiday. See `references/cash-market.md`.

Federal Reserve press release, 13 March 2013: regularly scheduled FOMC
statements moved to 2:00 p.m. Eastern, and on conference days the Chair's press
conference begins at about 2:30 p.m. The clock does not assume every meeting
has a statement or a press conference. Pass the year's dates.

CME lead-month Treasury futures settlement is 13:59:30-14:00:00 Chicago, which
is 14:59:30-15:00:00 New York. The flag `cme_settle_window` is inclusive of
both ends. The 15:00 clock is the end of that window, so a timestamp exactly at
15:00:00 is inside the window and zero minutes from `cme_treasury_settle`.

There is no month-end index time in this skill. Futures settlement above is not
a cash index strike. If a study needs an index time, put it in the assumption
note and do not borrow 15:00 from the futures window.

Staff Report 1188's auction-day pattern (yields up before the auction, down
after) is a research fact about those hours, not a clock the helper prints.
The helper will still show minutes to `coupon_auction_usual` on a day with no
auction.

## Research sessions

These labels match `session_bucket`. They are a partition of the Globex day for
research, aligned so that 08:20 is the start of the New York data hour and
15:00 is the futures settlement. They are not an exchange session list.
Intervals are half-open, `[start, end)`, in America/New_York, except where the
Globex halt overrides them.

| Label | When |
| --- | --- |
| asia | 18:00-24:00 and 00:00-02:00 |
| london | 02:00-07:00 |
| ny_pre | 07:00-08:20 |
| ny_data | 08:20-10:30 |
| ny_mid | 10:30-13:00 |
| ny_afternoon | 13:00-15:00 |
| ny_late | 15:00-17:00 |
| maintenance | Monday-Thursday 17:00-18:00 |
| weekend | Friday from 17:00, all Saturday, Sunday before 18:00 |

Sunday 18:00 is `asia` (the Globex reopen). Monday 17:30 is `maintenance`.
Friday 17:30 and Sunday 17:30 are `weekend`. Globex hours themselves are in
`references/futures.md`.

## Holiday calendar used by delivery dates

`bond_holidays` is documented in `references/futures.md`. It is an input to
business-day arithmetic, not a claim that the cash market and the exchange
share one list. SIFMA recommends a close; it does not set the CME calendar.
Pass the year's list when a date matters.
