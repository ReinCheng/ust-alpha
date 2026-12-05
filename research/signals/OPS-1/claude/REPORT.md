# OPS-1 round 1: Claude's study

Signal: on each New York Fed coupon purchase (or sale) day, a DV01-neutral futures pair. It is long
the future whose shortest deliverable maturity lies in the operation's range (short on sales) and
short the nearest future that no operation that day covers. The pair is held from the 15:00 mark
of the session before to the close of the operation window. Pre-registration:
`research/signals/OPS-1/README.md` (no amendment). Code: `study.py` (deterministic, about 10 s).
Numbers: `results.json`. Trials: `trials.jsonl` (run `claude-r1-20261205`).

Units: yield bp per unit (one unit = USD 3k DV01 per leg). Decision cost `desk-v1`: four orders
at USD 3k DV01 per pair, two per leg, each at its own root's cost. Stress `tick-v1`: one tick plus
USD 2.50 per contract per round trip, both legs. "Per day" means the sum over that operation day's
pairs. NW t uses lag max(floor(4(T/100)^(2/9)), 2), which is 5 here.

## (a) What I did, and every deviation

1. **Operations.** The table has 1,592 rows. All are accounted for: 935 are mapped and 657 are
   excluded, each with a reason (`results.json` → `exclusions`). The exclusions are: 270 rows of
   other types (TIPS 197, bills 52, FRN 11, agency 10); 6 coupon operations below USD 100 million;
   288 operations whose range covers no future's shortest deliverable; 92 operations whose covered
   futures had no unpurchased hedge (March-April 2020 full-curve days); and 1 with no exit bar.
   `study.py` asserts that operations = mapped + excluded.
2. **Sector map, hedge, exit.** These follow the pre-registration exactly:
   - The sector date S_F is the first day of the front contract's delivery month plus m_F. The
     delivery month comes from the symbol's month code, checked against the expiration's month.
   - TN enters the universe from 2016-01-11.
   - A future covered in both directions on the same day is skipped (this never happened).
   - The hedge G is the nearest uncovered future by |m_G − m_F|; a tie goes to the shorter.
   - The exit is the latest close time among the operations covering F.
   - Both legs use the contract that is front on d, so no return crosses a roll.
3. **Marks.** The entry is the C1 mark: the close of the last bar starting 14:00-14:59 New York
   on the session's calendar day. The exit is the close of the bar starting one minute before the
   close time; the fallback is the last bar starting in the 15 minutes before it, same session.
   The fallback was used for 6 of 984 F exits.
4. **Deviations and interpretations.** Each is stated so the other studies can compare.
   - D1, return sign. Section 1.7 writes the leg return as "−(price bps)/D per unit long". Read
     literally, a long position would earn when its price falls. That contradicts "long the future
     whose sector the Fed buys" and the mechanism (the sector richens). I use the P&L of the long,
     +price bps/D, which is what CRV-1 does. The literal reading only flips every sign.
   - D2, entry session. "The session before" is the last session before d on which both legs'
     contracts have a mark, so both legs enter at the same moment. For 26 of 984 pairs this is
     not the calendar-previous session, because of holiday half-sessions.
   - D3, the 08:59 split and S2. The overnight/intraday split uses the 08:59 bar with the same
     15-minute fallback as the exit. S2 uses the 08:44 bar with that fallback. Both parts are
     measured on the entry price, so overnight + intraday = gross exactly.
   - D4, annualised Sharpe. It uses operation days per calendar year of the window: 61 in
     development (the window includes 2015-2018, which had almost no operations) and 92 in
     validation.
   - D5, benchmark (b). It is compared on gross. Both sides use the same roots and four orders,
     so the costs cancel. "No coupon operation of any size" means no coupon purchase or sale row of
     any amount.
   - D6, S4 size. The numerator is the summed par accepted of F's covering operations. The
     reference is the median par of single operations that covered any future, over the previous
     60 operation days; at least 20 such operations are required, otherwise the pair is not
     traded (23 pairs). **Causality caveat:** the same-day par accepted is published only after
     the window closes. As written, S4 is therefore not tradable at entry. Read it as a proxy for
     the announced size; round 2 should use announced amounts.
   - D7, the USD 100 million filter. It reads par accepted, which is also known only at the close.
     It stands in for the Desk's pre-announced small-value exercises. The amount-scramble check
     keeps each amount on its side of USD 100 million and shows the H1 positions are unchanged.
   - D8, S5 (MBS). There is one pair per day, exiting at the latest close among that day's
     qualifying TBA purchases. The development dates run 2013-12..2018 (998 days).
   - D9, the SUP-1 diagnostic. It uses the monthly positions (`held_w`) published in the SUP-1
     Claude study's `results.json`, because the extract has no supply data.
5. **Causality self-checks (both pass).**
   - Every close at or after each pair's exit was scrambled, using a 30-day slice for each of the
     984 pairs. Entry session, entry, 08:59 and exit prices, and contracts were all identical.
   - Every amount accepted was scrambled. The H1 pair list (date, F, G, direction, exit) was
     identical.
6. **Not pre-registered, reported as a diagnostic.** I added a wider benchmark: the same pairs on
   every session within ±30 days that had no coupon operation (`benchmark_wide_non_operation_sessions`).
   I added it because the headline looked strong enough to need a check against drift.

## (b) Results and verdict

**H1 headline (desk cost, USD 3k DV01 per order):**

| window | op. days | pairs | sales | gross/pair | net/pair | net/day | NW t (day) | Sharpe ann. | hit | stress net/pair |
|---|---|---|---|---|---|---|---|---|---|---|
| development 2010-08..2018 | 515 | 532 | 2.8% | 0.268 | **0.185** | 0.191 | **3.61** | 1.16 | 59% | −0.104 (t −2.1) |
| validation 2019..2022 | 368 | 452 | 0% | 0.199 | **0.115** | 0.142 | **1.76** | 0.82 | 53% | −0.150 (t −2.2) |

In USD per unit, net, development / validation:
- per pair: about 554 / 346;
- per operation day: about 573 / 425;
- per year: about 35k / 39k.

- **Concentration.**
  - Development: best day 2010-09-01 (+6.3 bp); worst 2010-11-04 (−8.7 bp). The mean is 0.179
    without the best day and 0.208 without the worst. The leave-one-year-out t ranges from 3.08
    to 3.62.
  - Validation: best day 2020-04-08 (+9.5); worst 2020-03-02 (−6.6). The mean is 0.116 without
    the best day and 0.160 without the worst. The leave-one-year-out t ranges from **0.32** (2021
    dropped) to 2.11.
- **By year** (net per pair):
  - Development: 2010 +0.76, 2011 +0.23, 2012 +0.12, 2013 +0.13, 2014 +0.11; the 2016-2017
    test-size operations (6 pairs) add about +0.05. Every year 2010-2014 is positive.
  - Validation: 2019 −0.33, 2020 +0.08, 2021 +0.24, 2022 −0.01. Validation rests on 2021.
- **By future** (net per pair):
  - Development: UB +0.25 (278 pairs, almost all against ZB, pair t 6.7); ZF +0.22; ZN +0.13;
    ZB +0.03; ZT −0.06.
  - Validation: ZF +0.39 (t 2.9); UB +0.27 (t 3.1); ZT +0.21; TN +0.14; ZN −0.10; ZB −0.29.
- **Purchases and sales.** Development purchases alone earn +0.200 per pair (t 4.0, 517 pairs);
  sales lose −0.34 (15 pairs). Validation has no sale pairs.
- **Overnight and intraday** (gross per pair):
  - Development: overnight 0.141 (t 3.7), intraday 0.128 (t 4.3).
  - Validation: overnight 0.118 (t 2.2), intraday 0.081 (t 2.4).
  - About half the edge is in place before 09:00 on the operation day. That contradicts the
    expectation in section 6 that the overnight part would be empty.
- **Benchmark (b), matched non-operation days at d ±7 and ±14:**
  - Development: (b) earns 0.096 gross per pair. **H1 − (b) = +0.207 per pair (t 2.34, 357
    days)**, with 370 of 532 pairs matched.
  - Validation: (b) earns 0.008. H1 − (b) = +0.126 (t 1.20), with 299 of 452 pairs matched.
- **Wider benchmark (diagnostic).** On every non-operation session within ±30 days, the same pairs
  earn −0.026 (development) and −0.015 (validation) gross per pair. F alone, signed, earns −0.19
  and +0.06. The pair's edge appears only on operation days. It is not a drift of the pair, nor a
  bias from a fixed-duration hedge.
- **Diagnostics.**
  - Validation without 2020-03-12..04-30: 350 days, net 0.080 per pair, 0.091 per day, t 1.18.
  - Correlation of the monthly H1 net position with SUP-1's monthly position: −0.50 over all
    months and −0.33 over operation months. Both follow QE, with opposite signs.
- **Deflated Sharpe** of development H1 against the 7 evaluated rules: 0.80.

**Secondary family** (development only; daily net; one-sided p from the NW t; Holm over 6 tests):

| test | days | net/day | NW t | Holm p |
|---|---|---|---|---|
| S1 outright (F alone) | 515 | 0.738 | 4.82 | **<0.0001** |
| S2 entry 08:44 | 515 | 0.068 | 2.12 | 0.050 |
| S3 post-operation give-back (exit → 15:00, reversed) | 515 | 0.069 | 2.06 | 0.050 |
| S4 size by amount (see D6) | 495 | 0.163 | 2.37 | 0.035 |
| S5 agency MBS days, long ZN / short ZF | 998 | −0.031 | −1.14 | 0.87 |
| S6 purchases only | 501 | 0.206 | 4.03 | 0.0001 |

The best secondary is S1 (outright, Holm p about 4e-6). It carries the purchased sector's outright
rally on operation days, an unhedged duration bet; the wider benchmark shows F alone loses on
nearby non-operation days. S3 is positive: part of the richening is given back between the
operation close and 15:00.

**Kill criteria** (section 7, at `desk-v1` and USD 3k DV01 per order):

1. Development, mean net per pair > 0 and NW t ≥ 1.5: 0.185 and t 3.61. **Pass.**
2. Validation, mean net per pair > 0: 0.115. **Pass.**
3. Benchmark: H1 exceeds (b) in development by 0.207 (t 2.34). **Pass**, so the verdict is not
   capped at `watch`.
4. L1 → L2: criteria 1-2 pass, so the rule goes to Grok and Antigravity blind studies and then
   one buyback holdout run by Claude. It was not run here.

**My verdict: passes the L1 gates; proceed to L2.** I attach these reservations:
- The edge is about 0.2-0.3 bp gross per pair, smaller than one tick. Under the `tick-v1` stress
  the net is negative in both windows (t about −2), so the rule lives only at desk-level costs.
- Validation is weak. The day t is 1.76; it drops to 1.18 without March-April 2020, and the
  leave-one-year-out t falls to 0.32 without 2021. Benchmark (b) is not beaten significantly in
  validation (t 1.2).
- The deflated Sharpe is 0.80, below 0.95.

## (c) Comparison with the literature

The reference figures below come from the pre-registration's lineage notes. I had no network
access to re-read the papers.

- **D'Amico and King (JFE 2013).** In the 2009 programme the purchased sector's yields fell about
  3.5 bp on operation days, measured security by security. My gross pair edge is 0.27 bp in
  development (2010-2014 programmes, mostly QE2, Twist and QE3), about 8% of that. This is close
  to the "tenth of it" floor the pre-registration set because futures see a sector only through
  one deliverable. The direction agrees: purchased-sector futures richen against an unpurchased
  neighbour on operation days, and not on nearby non-operation days. Sales (Operation Twist's
  short end) lose in my sample, but there are only 15 pairs.
- **NY Fed SR 1183 (2026).** It reports flow effects in 2020-2022 that work through relative
  prices within and across sectors, strongest in the 2-7 year sector. My validation agrees in
  part: ZF (the 4y2m-deliverable 5-year) is the best future (+0.39 net per pair, t 2.9), and ZT
  is positive. UB is also strong, and ZN and ZB are negative. The pair design, set before the
  data, measures exactly the cross-sector relative price that SR 1183 points to.

## (d) Data problems

- **The TN root before 2016 is another product.** `rolls()` lists TN contracts from 2010-10
  (TNX0, TNG1, on a monthly cycle) but the extract has no TN bars before session 2016-01-12. I
  ignore TN before 2016-01-11, as pre-registered.
- **Test-size operations above the filter.** The pre-registration says no operation of size fell
  in 2014-11..2018. In fact 8 operations of USD 200-400 million in 2016-2017 (small-value
  exercises) pass the USD 100 million filter. They give 6 development pairs (about +0.05 net per
  pair), which is immaterial, but they show that the filter does not catch every test operation.
- **One missing exit.** On 2020-02-28 (ZN roll day) the ZN front contract has only 480 bars,
  starting 08:00 UTC, and none in 10:45-10:59 New York. Operation OR 022820 1 is therefore listed
  as "no exit bar".
- **A missing session.** 2014-10-03 is absent from `sessions()` and from the rolls, so one MBS
  day is not traded.
- **Full-curve days.** In March-April 2020, 92 operations covered futures with no unpurchased
  hedge, because the Desk bought every sector on the same day. Those days drop out of H1 by
  construction.
- **Sales are thin.** Most Twist sales (2011-2012) covered maturities under the ZT deliverable, so
  only 15 sale pairs exist. The pre-registration's question about sales is effectively untested.
- **Amounts known late.** Par accepted (the USD 100 million filter and S4) is known only after the
  close; see D6 and D7.

## (e) What I would change in round 2 (declared before scoring; development decides)

1. Replace the fixed durations (CRV-1) with time-varying CTD durations for the hedge ratio. Check
   whether the UB/ZB result survives a duration-neutral hedge; the wide benchmark suggests it
   does.
2. Size S4 with the Desk's announced amounts (schedule ranges) instead of par accepted.
3. Map the sector with the CTD maturity rather than the shortest deliverable, and test entry at
   the schedule's announcement.
4. Add a cost-robust version: hold only pairs whose roots have the lowest tick cost relative to
   duration (ZF, ZN, UB), and report the tick stress.
5. Split validation into reinvestment (2019-2020-02) and the 2020-2022 programme.

## (f) Plain language

When the Fed bought Treasury bonds in a given maturity range, the futures contract tied to that
range tended to gain a little against its neighbour. The gain ran from the afternoon before the
purchase to the end of the purchase window. It was about a quarter of a basis point a trade, a
few hundred dollars per USD 3k DV01. It showed up clearly in 2010-2014 and weakly in 2019-2022,
and it did not appear on nearby days without purchases. The edge is smaller than one tick of
trading cost: it survives only at the desk's own low execution cost. Validation leans on 2021.
The rule passes the first-stage gates and goes to the next stage of independent checks, with
those warnings attached.
