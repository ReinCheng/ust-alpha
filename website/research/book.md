# The book: many sleeves, one optimizer

Written on 7 December 2026. The owner's goal is one trading strategy built from many: a book
with an annual Sharpe of 2-3 that earns about USD 5k a day. The full design is in
`research/BOOK_2026-12-07.md`; this page is its summary. Which sleeves we look for is on
[Where we go next](next.md).

## What the target asks for

USD 5k a day is USD 1.26m a year. At a book Sharpe of 2.5 the daily P&L would swing by about USD
32k (one standard deviation), with a worst day of about USD -84k roughly once a year if returns
were normal (real tails are fatter). At Sharpe 2.0 the swing is about USD 40k; at 3.0 about USD
26k. At USD 3k DV01 one yield bp is USD 3k, so USD 5k a day is 1.67 bp a day per 3k unit. The
best sleeves we hold earn 0.05-0.12 bp a session per unit. So the book needs both many sleeves,
for Sharpe, and size, for dollars. How much risk that means is a later step with the owner.

## Breadth is where the Sharpe comes from

For N sleeves of Sharpe s with average correlation r, the book's Sharpe is about
s x sqrt(N / (1 + (N - 1) r)), and never above s / sqrt(r). Sleeves needed for a book Sharpe of 2.5:

| Sleeve Sharpe | r = 0 | r = 0.05 | r = 0.10 |
|---:|---:|---:|---:|
| 0.5 | 25 | not reachable (cap 2.2) | not reachable (cap 1.6) |
| 0.7 | 13 | 34 | not reachable (cap 2.2) |
| 1.0 | 7 | 9 | 15 |

Our studied sleeves trade different clocks and are almost uncorrelated (daily correlations
between -0.05 and +0.04 in the COMBO-1 panel). That is our one structural advantage. The target
therefore means about 10-25 independent sleeves of Sharpe 0.5-1.0 each, after their own costs.

## Why we kept nothing, and what changes

A sleeve with a true Sharpe of 0.5 shows a t of only about 1.4 over eight years. Our gate asked
each sleeve alone for t of at least 2, so it rejected most of the sleeves a book needs. The
opposite error is real too: two seasonal rules looked strong for years and then lost in their
holdouts. So the hard test moves from the sleeve to the book:

- **Sleeve admission** (development and validation): a written mechanism, a pre-registered rule,
  net mean above zero in both windows after the desk cost, development t of at least 1.0, still
  positive without the five best days, no more than 40% of the net from one year, and correlation
  with the book below 0.3. A sleeve that passes is a book candidate, not validated. Since the
  audit below, also: no year above 40% of development net or 60% of validation net, and a sleeve
  that holds the trades of a sleeve whose holdout failed enters only without them.
- **The book test** (the decision): the construction rule is fixed in advance, then the combined
  book is run once on data no admitted sleeve used for selection, then in a forward paper ledger.
  It passes at a net Sharpe of at least 1.0 with t of at least 2.0. A book of noise sleeves shows
  a Sharpe near zero there, whatever each sleeve looked like before. Every sleeve admitted so far
  has already used its historical holdout, so the current book is judged on its forward ledger
  only.

## How the sleeves are combined

1. **Per contract, intraday:** all intraday signals on a contract go into one forecast (INTRA-1),
   so opposite trades net before they are sent and the cost is paid once.
2. **Across sleeves:** equal risk per sleeve, a shrunk correlation matrix, no sleeve above 20% of
   book risk, positions netted per contract before costs, each sleeve's own kill rule, and a book
   drawdown rule that halves size after a loss of three daily standard deviations. Expected
   returns are not used until 120 forward sessions exist: they are too noisy to estimate.

## Where the sleeves come from

| Source | Sleeves expected |
|---|---:|
| Studied signals re-read under the admission rule | 3-8 |
| INTRA-1 and INTRA-2 forecasts (ZN, then ZF and ZB) | 1-4 |
| Event sleeves (auctions, releases, FOMC press conference, settlement, Fed operations, quarter end, refunding) | 2-5 |
| Option and flow data already held | 1-3 |
| Slow sleeves, daily to weekly | 3-6 |
| Listed spreads (one cost) | 1-3 |

Status, 7 December (later): the event-minute forecast INTRA-2 was rejected by its holdout
([INTRA-2](../signals/intra-2.md)) and the slow "Fed put" sleeve FPUT-1 on development
([FPUT-1](../signals/fput-1.md)); neither passes the ledger.

Status, 7 December (end of day): the all-day forecast INTRA-1 is closed as well. Its IC of about
0.02 never paid a round trip, and on its second holdout it fell to 0.0069 (t 0.78)
([INTRA-1](../signals/intra-1.md)). It is not a book input: neither a sleeve nor the per-contract
forecast of step 1 above. The forecast row of the table above therefore adds no sleeve.

## Honest expectation

If the re-read finds four to six admissible sleeves at Sharpe 0.4-0.8, the first book is near
Sharpe 1.0-1.9 before the new work lands. Reaching 2-3 needs roughly ten more sleeves from the
forecast and event work. That is months of work, and the book's holdout may still say no.

## First count (7 December 2026)

We rebuilt the daily P&L of 51 studied sleeves and applied the admission rule, adding one check:
a sleeve whose own holdout was already run and failed is out. Two sleeves pass: the long end around
Fed Treasury purchase operations (OPS-1 R1) and the five-year month-end extension (EOM-1 ZF). Their
equal-risk book shows a Sharpe of 2.33 in development and 1.74 in validation, at about USD 140-150 a
day per USD 3k DV01 unit. These are the windows used to choose the sleeves, so the numbers are
optimistic, and one sleeve carries most of the weight before its own holdout. At that rate USD 5k
a day would need about USD 100k DV01. Two sleeves is a start; the target needs ten or more. Details:
`research/book/ledger.md`.

**Update the same day: the buyback holdout.** The heavy sleeve's one-time test on the Treasury's
buybacks (2024-2026) failed: the long-end pairs lost money (−0.058 bp a pair, t −0.48), so OPS-1 R1
is out. The registered broad rule, OPS-1 H1, passed its bar (+0.139 bp a pair, t 1.23), but only
just: without its five best days it earns nothing, and 2025 lost. With R1 out, H1 takes its place.
The book is now EOM-1 ZF and OPS-1 H1: Sharpe 1.77 in development and 1.30 in validation, about
USD 220 a day per unit, so USD 5k a day would need about USD 66-69k DV01. Still two sleeves, both
thin.

**Audit and ledger 1.1 (same day).** An independent audit (Antigravity) reproduced the ledger
exactly but found that its rules let too much through. OPS-1 H1 earned most of its history from
the long-end pairs whose holdout had just failed; without them it fails. Its validation also leaned
on March-April 2020, when the Fed announced schedules day by day, so those pairs are now left out.
EOM-1 ZF was a refinement chosen with validation results on the table, so only each study's
pre-registered rules can now enter. Smaller fixes: each trade is judged in the window its study
gave it, year shares are checked per window, and validation is scored with weights set on
development only. One sleeve passes: the month-end index extension's pre-registered ten-year
rule (EOM-1), with a Sharpe of 1.25 in development and 0.99 in validation, about USD 370-410 a day
per unit; USD 5k a day would need orders of about USD 37-41k DV01, outside the sizes the desk cost
table was fitted on. One sleeve is not a book. Details: `research/book/ledger.md` and
`research/book/review_agy/RESPONSE.md`.
