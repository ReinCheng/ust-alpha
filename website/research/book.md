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
best sleeves we hold earn about 0.05-0.14 bp a session per unit (under ledger v1.1, the sole
admitted sleeve EOM-1 earns +0.1363 bp in development, +0.1222 in validation and +0.0532 on its
spent holdout). So the book needs both many sleeves, for Sharpe, and size, for dollars. How much
risk that means is a later step with the owner.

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
- **The book test and forward protocol (`research/book/FORWARD_BOOK-1.md`, revised 7 December 2026):**
  every sleeve admitted so far has already used its historical holdout, so the current book is judged
  on its forward ledger only (the original design gate was net Sharpe at least 1.0 with t at least
  2.0 on an unspent holdout). Under `FORWARD_BOOK-1.md`, while only `EOM-1` is admitted there is no
  separate `BOOK-1` ledger: it reads `COMBO-1`'s frozen 2027 `EOM-1` sleeve as monitoring only.
  `BOOK-1` activates at the first calendar quarter start with at least two sleeves meeting the frozen
  joining rule (ledger v1.1 checks, correlation below 0.30 on all shared sessions and below 0.40 on
  both-active and top-5% volatility sessions, and a validated holdout with NW t ≥ 2.0 for studies
  registered from 7 December 2026 or a passed forward window). Once active, the gate is read at
  December reviews with at least 250 sessions since activation: NW t ≥ 2.0 on at least 500 sessions
  for `book validated`, stopping if mean ≤ 0 on at least 500 sessions.

## How the sleeves are combined

1. **Per contract, intraday (closed 7 December 2026):** originally planned as one per-contract
   intraday forecast (`INTRA-1` / `INTRA-2`) so opposite trades net before cost. Both were rejected
   by their holdouts on 7 December and neither enters the book.
2. **Across sleeves:** equal risk per sleeve (from development-plus-validation daily sd), a
   Schäfer-Strimmer shrunk correlation matrix, no sleeve above 20% of book risk (once five or more
   sleeves are in), positions netted per contract before costs, and each sleeve's own kill rule. The
   earlier 3-SD book drawdown stop was withdrawn in the 7 December revision of `FORWARD_BOOK-1.md`
   before any forward data: no size, weight or sample is revised in response to P&L. Expected returns
   are not used until 120 forward sessions exist: they are too noisy to estimate.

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

*Morning of 7 December (before the re-read and holdouts):* if the re-read found four to six
admissible sleeves at Sharpe 0.4-0.8, the first book would sit near Sharpe 1.0-1.9 before new work
landed, and reaching 2-3 would need roughly ten more sleeves from the forecast and event work.

*End of day, 7 December:* the re-read is complete and admitted only one sleeve (`EOM-1`, development
Sharpe 1.25 / validation 0.99); the forecast work (`INTRA-1` and `INTRA-2`) closed with zero
sleeves; and Deep Research #33 and #34 estimate that thin US-rates sleeves cap around Sharpe
1.4-1.8 at best, with five G10 government bond futures sleeves adding only about 0.1-0.2.

## First count (7 December 2026)

*Ledger v1 (superseded the same day):* we rebuilt the daily P&L of 51 studied sleeves and applied the
admission rule, adding one check: a sleeve whose own holdout was already run and failed is out. Two
sleeves passed: the long end around Fed Treasury purchase operations (OPS-1 R1) and the five-year
month-end extension (EOM-1 ZF). Their equal-risk book showed a Sharpe of 2.33 in development and
1.74 in validation, at about USD 140-150 a day per USD 3k DV01 unit. These were the windows used to
choose the sleeves, so the numbers were optimistic, and one sleeve carried most of the weight before
its own holdout. At that rate USD 5k a day would have needed about USD 100k DV01.

**Update the same day: the buyback holdout (*ledger v1a, superseded by ledger v1.1 below*).** The
heavy sleeve's one-time test on the Treasury's buybacks (2024-2026) failed: the long-end pairs lost
money (−0.058 bp a pair, t −0.48), so OPS-1 R1 went out. The registered broad rule, OPS-1 H1, passed
its bar (+0.139 bp a pair, t 1.23), but only just: without its five best days it earns nothing, and
2025 lost. With R1 out, H1 briefly took its place: before the audit below, ledger v1a held EOM-1 ZF
and OPS-1 H1 (Sharpe 1.77 in development and 1.30 in validation, about USD 220 a day per unit,
needing about USD 66-69k DV01 for USD 5k a day).

**Audit and ledger 1.1 (current, same day).** An independent audit (Antigravity) reproduced the
ledger exactly but found that its rules let too much through. OPS-1 H1 earned most of its history
from the long-end pairs whose holdout had just failed; without them it fails. Its validation also
leaned on March-April 2020, when the Fed announced schedules day by day, so those pairs are now left
out. EOM-1 ZF was a refinement chosen with validation results on the table, so only each study's
pre-registered rules can now enter. Smaller fixes: each trade is judged in the window its study gave
it, year shares are checked per window, correlation shrinkage uses Schäfer-Strimmer on off-diagonal
terms, and validation is scored with weights set on development only. Across **53 rebuilt sleeves**
(16 variants skipped), **one sleeve passes**: the month-end index extension's pre-registered
ten-year rule (`EOM-1`, ZN H1), with a Sharpe of 1.25 in development (+0.1363 bp/session, USD
409/day/unit) and 0.99 in validation (+0.1222 bp/session, USD 367/day/unit); USD 5k a day would need
12.2-13.6 units (orders of about USD 36.7k-40.9k DV01), outside the sizes the desk cost table was
fitted on. One sleeve is not a book: under `research/book/FORWARD_BOOK-1.md`, `BOOK-1` activates
only once at least two sleeves qualify. Details: `research/book/ledger.md`,
`research/book/FORWARD_BOOK-1.md` and `research/book/review_agy/RESPONSE.md`.

## The aggregator test (8 December 2026)

The owner asked whether an aggregator can turn our many weak sleeves into a Sharpe of 2-3. We
combined the ledger's sleeves at equal risk, one per family, choosing them on development and
validation only, and scored the books on the holdouts each sleeve had already run (2022-2026).

| book | sleeves | development Sharpe | validation Sharpe | Sharpe on the spent holdouts |
|---|---:|---:|---:|---:|
| development >= 0.5, validation > 0 | 15 | 3.57 | 3.35 | 0.46 |
| development and validation >= 0.5 | 13 | 3.32 | 3.45 | 0.35 |
| development >= 0.3, validation > 0 | 19 | 3.33 | 3.33 | 0.46 |

In the windows used to pick them, the books reach the target. Out of sample they earn a Sharpe of
about 0.4: combining sleeves diversifies away noise, but when the sleeves were picked on the same
data, most of what looks like signal is selection. An aggregator multiplies real sleeves; it does not
create them.

Five sleeves had positive spent holdouts: FOMC-1 on the two-year (0.73), the 15:00 settlement window
on TN (SEAS-1c, 0.78), order flow (OFI-1b, 0.56), the month-end extension (0.54 on the five-year) and
the long-bond auction rule (AUC-1b, 0.16). Their equal-risk book earned 1.12 on those holdouts, but
it was chosen with those results in view, so that is an upper bound. It is now frozen as an
exploratory forward book, BOOK-2, paper-traded from 9 December 2026 beside BOOK-1. New research
goes first to the families that held out of sample: forced flows on fixed clocks and order flow.
Details: `research/book/AGGREGATOR_2026-12-08.md`.

## A walk-forward aggregator (9 December 2026)

The owner asked how high an aggregated signal can go on the data we hold. Instead of picking sleeves
by hand, a mechanical rule picked and weighted them each year using only earlier years, over all 53
recorded sleeves (`research/book/AGG-WF-1.md`, registered before the run).

| years | what the sleeves had seen | book Sharpe (main rule) |
|---|---|---|
| 2013-2018 | the rules were designed on these years | 2.30 |
| 2019-2022 | the rules were designed or checked on these years | 2.29 |
| 2023-2024 | unseen by the nine frozen sleeves that cover it | 1.66 |
| 2025-2026 | unseen (checked after the run) | -1.80 |
| 2023-2026 | unseen | 0.29 |

On data the rules had never seen, the book earns about 0.3 to 0.4, the same as the hand-picked books.
The 15:00 settlement-momentum sleeves worked in 2023-2024 and broke in 2025-2026; FOMC-1 faded;
month-end held best. The combiner is not the bottleneck: the book needs sleeves that hold out of
sample.

## A clock book that held on unseen years (9 December 2026)

Instead of designing sleeves by hand, CLOCKWF-1 lists every public clock we hold a calendar for (21:
month-end, quarter-end, the 15th, FOMC statements and minutes, the main releases, every auction
tenor, refunding), four windows around each and twelve futures instruments: 972 cells. Each year a
mechanical rule keeps at most one cell per clock, using only earlier years, and weights them
equally by risk (`research/signals/L0/batch_2026-12-09_b42_breadth.md`).

| years | what the machine had seen | book Sharpe |
|---|---|---|
| 2019-2024 | earlier years only (walk-forward), after an audit fixed an ambiguity in the rule | 1.04 (t 2.75, every year positive, above all 200 fake calendars) |
| 2025-2026 | nothing: read once, after the machine was frozen | **1.25** (t 1.76, both years positive) |
| 2025-2026 without the month-end cells | nothing | 1.20 |

It is the first book here that stays positive on years no part of it had seen, in the two years in
which the hand-built sleeves broke. Two years are short (t 1.76), and the Sharpe is about 1, not 2-3.
It becomes a forward-ledger candidate from January 2027; more clocks, instruments and windows are the
next lever.
