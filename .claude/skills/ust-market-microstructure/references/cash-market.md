# Cash Treasuries

## Venues

Coalition Greenwich, 28 October 2025, "The evolution of the U.S. Treasury CLOB":
in the first half of 2025 the U.S. Treasury CLOBs handled about $195 billion a
day, 16 percent above full-year 2024. BrokerTec (CME) handled 56 percent of
CLOB notional in 2025. The other two books in that piece are FMX (formerly
Fenics UST, launched 2018) and Dealerweb CLOB (Tradeweb, the successor of
eSpeed). Greenwich's sentence is that these CLOBs handle nearly all electronic
wholesale trading of on-the-run Treasuries. FMX's book is a profiled CLOB:
participants filter by counterparty profile rather than by firm name.
Dealerweb's CLOB sits next to streaming, sweep, and workup protocols.

That paper is about the wholesale CLOB. Dealer-to-client trading is a separate
channel, request-for-quote and streaming. This skill does not quote a
dealer-to-client market share.

Principal trading firms are not a 2025 share. The Joint Staff Report on 15
October 2014 (Treasury, the Board, the New York Fed, the SEC, and the CFTC,
July 2015) found that on that day PTFs were more than half of traded volume in
the electronic cash and futures markets, bank-dealers were next, both stayed in
the event window, and the PTF share rose inside the window. In the cash market
the ten most active PTFs did more than 90 percent of PTF activity. Depth
collapsed in the window. Those are facts about one day and its control days.

On-the-run concentration, a different and later sample: Liberty Street
Economics, 30 June 2026, "Liquidity Fades as Treasuries Age," using FINRA TRACE
from 1 January 2024 through 30 June 2024. Less than 4 percent of Treasury debt
outstanding, the on-the-runs, accounted for 65 percent of average daily volume
in that window. Off-the-runs are the seasoned issues. Do not reuse either
percentage as a current depth.

## Two meanings of on-the-run

FINRA's public tape, "About Treasury Securities Data," defines an on-the-run
nominal coupon as the most recently auctioned fixed-rate note or bond, starting
after the TRACE close on its auction day through the TRACE close on the auction
day of the next same-maturity issue. That window is a dissemination rule.

"The security issued most recently" is the economic notion used in the Liberty
Street piece above. The two clocks differ by hours around an auction. Say which
one a study uses. A when-issued position is a position in the security before
issue: Treasury's auction-rules summary says a bidder with a when-issued,
futures, or forward position in the security being auctioned cannot also bid
noncompetitively. The award itself is issued on the issue date in the
announcement. Do not collapse that into the TRACE window.

## TRACE

FINRA Regulatory Notice 24-06 and the 28 March 2024 press release: from 25
March 2024, end-of-day trade-level dissemination of on-the-run nominal coupons.
Professionals who subscribe get it the same day; the public file is free the
next day for personal, non-commercial use. Size caps in the notice: 2-year,
3-year, and 5-year $250 million; 7-year and 10-year $150 million; 20-year and
30-year $50 million. Historic TRACE for Treasuries starts as a product on 1
April 2024, six months delayed. Rule 6750(c) is the end-of-day on-the-run tape.
Rule 6750(d)(5) says a Treasury that is not an on-the-run nominal coupon is not
disseminated as a transaction. Bills and off-the-runs are in that exclusion.
Aggregates can still be published under the supplementary material, not by
individual off-the-run security.

## Auctions

The pattern below is TreasuryDirect's "General Auction Timing" and "When
Auctions Happen," current financing practice. Treasury says borrowing needs,
policy, the debt limit, and holidays change it. Read the announcement.

Bills, every week unless noted: 4-week and 8-week announced Tuesday, auctioned
Thursday, issued the next Tuesday. 6-week announced Thursday, auctioned the
next Tuesday, issued Thursday. 13-week and 26-week announced Thursday, auctioned
the next Monday, issued Thursday. 17-week announced Tuesday, auctioned
Wednesday, issued the next Tuesday. 52-week every four weeks, Thursday, then
Tuesday, then Thursday. Cash-management bills as needed, usually announced,
auctioned, and issued within one to seven days.

Notes: 2-year, 5-year, and 7-year monthly, announced in the second half of the
month, issued on the last calendar day, or the first business day of the next
month if that day is a weekend or holiday. 3-year monthly, announced in the
first half, issued on the 15th or the next business day. 10-year new issues in
February, May, August, and November; reopenings in the other eight months;
auctioned in the second week; issued on the 15th or the next business day.

Bonds: 20-year and 30-year new issues in those same four months, reopenings in
the other eight. Original 20-years are issued on the last calendar day or the
next business day. 20-year reopenings are issued on Friday of the auction week,
or the next business day if Friday is a holiday. 30-years are issued on the
15th or the next business day.

TIPS: 5-year new in April and October, reopened in June and December (since
2019). 10-year TIPS new in January and July, reopened in March, May, September,
and November. 30-year TIPS new in February, reopened in August. Auctioned on
the next-to-last Thursday of those months and issued on the last business day,
while the maturity stays mid-month, so buyers pay accrued from the 15th.

2-year FRNs: new in January, April, July, and October, issued on the last day
of the month or the next business day. Reopenings in the other months, issued
on the last Friday.

All securities except bills start accruing on the issue date or the dated date,
whichever is first. Accrued is added to the purchase price. The quarterly
refunding press conference is usually the first Wednesday of February, May,
August, and November ("How Auctions Work").

Closes, usual, not guaranteed: Treasury's auction-rules summary says bill and
FRN noncompetitive deadlines are usually 11:00 a.m. Eastern, half an hour
before competitive, and note, bond, and TIPS noncompetitive deadlines are
usually noon, one hour before competitive. "Auctions In Depth" says in most
cases noon and 1:00 p.m. A 10-year announcement retrieved with this skill
(CUSIP 91282CRX1, competitive close 10 November 2026, 1:00 p.m. Eastern) matches
the coupon case. A holiday press release (18 December 2025) shows both the
11:30 bill close and the 1:00 coupon close, and on that day an FRN was grouped
with the note at 1:00. The announcement wins.

Fleming, Liu, and Nguyen, New York Fed Staff Report 1188 (March 2026, revised
October 2026): across 33 years of intraday data, yields rise in the hours
before a Treasury auction and reverse afterward. That is a price-pressure fact,
not a trading rule.

## Settlement and financing

SEC Rule 15c6-1's T+1 compliance date of 28 May 2024 does not apply to
government securities. The Commission's small-entity guide and the T+1 FAQ both
say paragraph (a) excludes a contract for an exempted security, government
security, municipal security, commercial paper, bankers' acceptances, or
commercial bills. CME's "Understanding Treasury Futures" describes the cash
market's own custom as settlement on the next business day, with skip-day
settlement when the parties say so. Regular-way is that custom, not the equity
rule. Read the confirm.

Price the note with `clean_price` / `yield_from_clean` (street semi-annual,
actual/actual on the maturity cycle). Price the bill with `bill_price` (31 CFR
356 Appendix B: `P = 100 * (1 - d * r / 360)`, rounded to six decimals). The
short-bill investment-rate example in the appendix rounds the price ratio to
six decimals before multiplying; the function keeps full precision and the test
shows both. The year-length `y` is 366 only when the year starting on the issue
date contains 29 February. The appendix's own examples are 28 February 2019
(`y = 365`) and 1 March 2019 (`y = 366`).

Implied repo and the repo-adjusted CTD rank are in `references/futures.md`.
They take the issue's own financing rate so a special (a specific-issue rate
below the rate used for the rest of the basket) can change the ranking. This
skill does not ship a fails-charge calculator.
