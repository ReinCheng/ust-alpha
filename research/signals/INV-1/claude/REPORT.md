# INV-1 study (Claude, round 1): dealer inventory compensation after coupon settlement

Run `claude-r1-20261204`; code `study.py` (its SHA-256 is in `results.json`). Reproduce from the
worktree root:

```
USTALPHA_DATA_DIR=<carry1 extract> .venv/bin/python research/signals/INV-1/claude/study.py
```

Outputs: `results.json` (every number below), `holds.csv` (one row per cluster: dates, public
auction inventory, size, status and derived returns; no prices) and `trials.jsonl` (20 records).
Units: yield bp per USD 3k DV01 at the held size w x 3k (x 3,000 = USD). Net = gross minus two
`desk-v1` orders at USD 3k DV01, scaled by w. "Unit gross" = gross per unit DV01 before sizing.

## (a) What I did, and every deviation

Implemented `research/signals/INV-1/README.md` as written:

- **Marks and returns** (PROCESS 2b, C1): the close of the last own-date 14:00-14:59 New York bar
  of the session's front contract (all 3,141 ZN marks are the 14:59 bar). Grid = sessions with a
  mark (97 sessions have none and are spanned). Each grid return is measured in that session's
  front from the previous grid mark, so positions roll at 15:00 on the session before the front
  switches and no return spans two contracts. A hold's return is the sum of its grid returns.
- **Clusters**: fixed-coupon notes and bonds (no TIPS or FRNs), new issues and reopenings, grouped
  by `issue_date` s; an auction joins s only if `auction_date` < s. Universe s >= 2010-06-07:
  304 clusters to 2022 (207 in development, 97 in validation).
- **Inventory and size**: I_s = sum of `primary_dealer_accepted` x D(`original_security_term`) / 6.3.
  w = min(I_s / median(I of all earlier clusters in the universe), 1.5) / 1.5, warm-up 24 clusters
  (the first sized cluster is 2011-06-15).
- **Entry, exit, overlap**: entry at s's 15:00 mark (or the last marked session before s); exit
  five marked sessions later or earlier at the mark of the last marked session before the month's
  third-to-last trading session (EOM-1's entry); holds under two sessions and entries inside an
  open hold are listed, not traded.
- **Costs**: two `desk-v1` orders per hold at the 3k per-order cost scaled by w; stress `tick-v1`
  (one tick, looked up by instrument id + symbol + date, + USD 2.50 per contract per round trip).
- **Statistics**: per hold in date order, Newey-West lag max(floor(4(T/100)^(2/9)), 2),
  development and validation separately; concentration, by year, daily Sharpe; placebo and Welch
  t; S1-S6 in development with one-sided Holm; deflated Sharpe over the 7 candidates.
- **Causality self-check (passed)**: for each of the 280 scored clusters, every ZT/ZF/ZN/ZB close
  from 15:00 New York on the entry session was replaced by noise, and every auction row with
  `auction_date` >= s got random amounts, terms and issue dates (moved within +-40 days, so some
  fall on or before s). Grids, calendars, clusters, sizes and the plans of H1, S1, S3, S4, S5 and
  the placebo were rebuilt. Every decision with key <= s was identical. Two positive controls show
  the check can fail: halving an in-cluster allotment changes the decisions, and corrupting the
  14:59 entry bar changes the hold's return (9 probes each).
- **Accounting identity** (asserted): development 207 = 182 traded + 24 warm-up + 1 overlap + 0
  too short + 0 data drops; validation 97 = 95 + 0 + 1 + 1 + 0.

Interpretations and deviations, all fixed before any result was seen:

1. **Auction rows from 2023 on are not loaded.** These are holdout clusters, which L1 does not run.
   Their sizes cannot reach a scored decision because w uses earlier clusters only. The 11 newest
   rows (2026-10/11) also carry "Yes" in the allotment columns.
2. **EOM-1 window and cutoff.** Trading days follow EOM-1 amendment 1: a regular session that
   trades to 13:00 on its own date. E_m is the last trading day. The cutoff C_m is the last
   ZN-marked session before E_m's third-to-last trading day. The window is (C_m mark, E_m mark].
   An entry on E_m is allowed because EOM-1 exits there. An entry inside a window is listed as
   "too short": this happened once, for the 2019-06-26 cluster. I checked that no traded hold
   covers a window session.
3. **Placebo.** Calendar weeks run Monday to Sunday. A week is excluded if any day is a coupon
   settlement date (any fixed-coupon cluster) or a session in (C_m, E_m]. Each week is assigned to
   a window by its Wednesday. The placebo uses H1's exit rules: the EOM-1 cutoff, at least two
   sessions, and no entry inside an open placebo hold. It covers the whole window from 2010-06,
   and I also report it from H1's first trade (2011-06-15).
4. **S4 and S5** rerun the H1 rule on the eligible clusters only, so overlap is judged among
   their own holds. Sizes still use the median of all earlier clusters. **S6** keeps H1's holds
   that contain no FOMC statement: no scheduled or unscheduled statement date d with
   entry < d <= exit. A statement on the entry day at 14:00 comes before the entry mark.
5. **S2 legs** hold each auction's DV01 share of I_s (PD x D_tenor) in its root, with roots taken
   from the original term. Legs in the same root are merged, which changes nothing because the
   cost is linear in size. Each root uses its own grid and D.
6. **Rolls.** The pre-registration charges two orders per hold, and here that is exact: no traded
   hold contains a roll. The extract's front switches on the first session of the delivery month.
   Month-end entries (on the last session before the switch) therefore buy the new contract at
   the entry mark, and mid-month holds never reach a switch.
7. **Daily Sharpe** uses the daily net P&L on ZN grid sessions from the window start to the later
   of the window end and the last exit. It is zero between holds, books the costs on the entry and
   exit sessions, and is annualised by sqrt(252).

## (b) Results and verdict

**H1** (long ZN at w x USD 3k DV01, five sessions from settlement):

| | development | validation |
|---|---|---|
| clusters (mid / month-end / other) | 207 (103 / 100 / 4) | 97 (48 / 47 / 2) |
| traded holds (mid / month-end / other) | 182 (91 / 88 / 3) | 95 (48 / 46 / 1) |
| mean w | 0.566 | 0.666 |
| mean unit gross (bp per unit DV01) | +0.101 | -1.286 |
| mean gross at w (bp) | +0.039 (NW t 0.08) | -0.767 (t -0.94) |
| **mean net at w (bp)** | **+0.009** | **-0.803** |
| **NW t net** (lag) | **0.02** (4) | **-0.98** (3) |
| median net, sd net (bp) | +0.13, 6.22 | -0.91, 7.75 |
| hit rate (net) | 51.1% | 42.1% |
| annualised Sharpe, daily series | 0.01 | -0.49 |
| stress net (bp), NW t | -0.089, -0.18 | -0.914, -1.12 |
| USD per hold / per year (3k) | +26 / +546 | -2,409 / -57,222 |
| best hold (bp, date) | +18.85 (2011-09-15) | +27.47 (2020-03-02) |
| worst hold | -30.95 (2013-06-17) | -18.22 (2021-12-31) |
| mean without best / worst | -0.10 / +0.18 | -1.10 / -0.62 |
| leave-one-year-out NW t range | -0.99 .. 0.43 | -1.36 .. -0.25 |

By year, mean net in bp (holds): 2011 +5.57 (13, t 2.85); 2012 -1.08 (25); 2013 -1.27 (24); 2014
-0.30 (24); 2015 +0.64 (24); 2016 -0.01 (23); 2017 +0.37 (24); 2018 -1.21 (25); 2019 +0.93 (24);
2020 -0.70 (24); 2021 -0.93 (24); 2022 -2.59 (23). The small positive development mean comes
entirely from the second half of 2011: without 2011, the development t is -0.99.

**Placebo** (the same hold at size 1 from the Wednesday of weeks with no settlement and no EOM-1
day; reported, not a test). Development: 175 holds, mean net +0.04 bp (t 0.05), or +0.39 bp over
the 154 holds from H1's first trade. Validation: 82 holds, -2.93 bp (t -1.98), driven by 2022's
sell-off (-9.67 bp a hold). **H1 minus placebo**: development -0.03 bp (Welch t -0.03, p 0.98);
validation +2.13 bp (Welch t 1.29, p 0.20). In unit gross (both per unit DV01 before costs), the
differences are +0.01 bp and +1.59 bp. The validation difference reflects 2022's falling prices
hitting the placebo harder than H1. Its sign does not hold in development.

**Secondary family** (development, one-sided p from the NW t, Holm over 6):

| test | holds | mean w | mean net (bp) | NW t | p | Holm p |
|---|---|---|---|---|---|---|
| S1 total accepted | 182 | 0.672 | +0.016 | 0.03 | 0.488 | 1.00 |
| S2 tenor-matched roots | 182 | 0.566 | +0.113 | 0.27 | 0.392 | 1.00 |
| S3 three-session hold | 183 | 0.564 | -0.428 | -1.02 | 0.846 | 1.00 |
| S4 mid-month only | 91 | 0.651 | -0.140 | -0.20 | 0.579 | 1.00 |
| S5 month-end only | 88 | 0.480 | +0.171 | 0.29 | 0.385 | 1.00 |
| S6 holds without FOMC | 153 | 0.565 | -0.044 | -0.10 | 0.541 | 1.00 |

None passes. Deflated Sharpe of H1 in development (7 candidates): per-hold Sharpe 0.001 against
an expected maximum of 0.055 under the null; DSR 0.23.

**Kill criteria** (judged at `desk-v1`, USD 3k DV01 per order):

1. Development: mean net +0.009 bp > 0, but NW t 0.02 < 1.5. **Reject.**
2. Validation: mean net -0.80 bp <= 0. **Reject.**
3. L1 -> L2: **not triggered.**

**Verdict: reject.** Power note: the development standard error of the mean net is about 0.46 bp
at the held size. The pre-registered detectable effect (about 1 bp a hold at t 1.5) is roughly two
standard errors from what was found, so this rejection is not only low power.

## (c) Comparison with Fleming, Nguyen and Rosenberg (NY Fed SR 299, rev. 2024; JFE 2024)

Units, from the paper's own tables (https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr299.pdf):

- **Table 7** (weeks of 1990-07-04 to 2020-12-30) regresses each security's weekly excess return
  on dealers' weekly position changes. The note states that returns are in basis points and
  position changes in billions of dollars. Returns are price returns minus the 3-month bill rate,
  Wednesday to Wednesday. Positions are FR 2004 net positions at **market value** (paper, data
  section). They are aggregate coupon positions, not duration-weighted or security-specific. The
  issuance-driven part is 0.165 x that week's total coupon issuance (their footnote 35).
- The next-week coefficient β3 is **+3.225 bp of the on-the-run 10-year note's weekly excess price
  return per USD 1 billion of the previous week's issuance-driven coupon inventory** (SE 0.652).
  For the 5-year it is 2.078 and for the 2-year 0.645.
- **Table 10 Panel B** (from 2001-08) replaces this with broker-dealers' auction purchases in USD
  billions. The 10-year coefficient is 4.640** before the crisis and 7.217** during it, but 0.461
  (SE 1.193) in 2010-2014 and 0.922 (SE 1.460) in 2015-2020, neither significant. The authors
  write that the post-auction appreciation "dissipates after the crisis".

Any size comparison is loose. Their coefficient is a slope in price bp per USD 1bn of market
value. Our size is relative to a median, and our return is a yield bp level against a placebo. A
dealer allotment of about USD 30bn per cluster (the 2011-2022 mean) at the post-2010 point
estimates would imply roughly 14-28 bp of 10-year price, or about 1.6-3.3 yield bp at D = 8.5.
Those estimates are statistically zero, though. We find +0.10 bp (development) and -1.29 bp
(validation) unit gross per hold, and +0.01 bp against the placebo in development. That matches
the paper's own post-crisis finding of no compensation, not its full-sample coefficient.

## (d) Data problems

- **Treasury test auctions**: there are two USD 25 million reopenings, settling 2019-06-26 (a
  10-year) and 2021-12-06 (a 20-year). Each forms its own tiny cluster (I = USD 0.03bn and 0.06bn).
  They cost nothing here: the first starts inside EOM-1's window and is not traded, and the second
  falls inside the 2021-11-30 hold and is skipped. Both still enter later medians, but they are
  two of about 200 values.
- **`original_security_term` on reopenings**: in 2013-2022, 17 auctions sold as 2-, 3- or 5-year
  notes are reopenings of older 5-, 7- or 10-year notes. The pre-registered mapping gives them the
  longer tenor's duration. This touches 16 clusters. Recomputing sizes with the auctioned tenor
  (a size diagnostic only, no returns) gives a correlation of 0.984 with the H1 sizes; 14 clusters
  move by more than 0.05 in w, at most by 0.27. It cannot turn the result.
- **2015-11-05**: a 2-year reopening was delayed by the debt limit and settled on its own. It was
  skipped because it fell inside the 2015-11-02 hold.
- **Auction CSV**: 11 rows from 2026-10/11 hold "Yes" in the allotment columns. None of them is
  read here (see (a)1).
- **Prices**: no ZN grid return is missing, all marks are the 14:59 bar, and there are no roll
  problems (see (a)6). The largest unit-gross hold is 51 bp (March 2020).

## (e) What I would change in round 2

Under the fast track, round 2 does not happen if Claude and Codex both reject. If it opened, I
would declare at most these, chosen on development only:

1. Exclude Treasury test auctions (offering under USD 1bn) and map duration by the auctioned
   tenor (`security_term`). This is a data rule, not a search.
2. Size by the surprise, not the level: the dealer share of the auction against its expanding
   median by tenor. Expected supply is announced a week before, so the level is largely priced.
3. Enter at the auction result, not at settlement. The paper's β3 is for the week after
   acquisition, and the auction-cycle literature puts most of the concession's reversal in the
   first days after the auction. At settlement, much of that may already be gone.
4. Report H1 hedged against the placebo, as a beta-neutral or excess-over-placebo series, so that
   2022's trend does not dominate.

None of these is likely to clear the cost: the unit-gross edge in development is 0.1 bp a hold
against a per-hold standard deviation of about 11 bp per unit DV01.

## (f) Plain language

The idea is that when the Treasury sells new notes, the big dealers must take whatever investors
do not, and they get paid for carrying it as prices recover over the next week. I tested this on
10-year futures from 2011 to 2022. On each settlement day I bought more when dealers had taken
more than usual, held for five trading days, and avoided the month-end days another study already
covers. In 2011-2018 it made about nothing: +0.01 bp a trade after costs, a t-statistic of 0.02.
All of that came from the second half of 2011. In 2019-2022 it lost 0.8 bp a trade. It did no
better than buying the same contract in ordinary weeks. None of the six variations helped. The
paper that proposed the idea also finds the payment vanished after the 2008 crisis. Verdict:
reject.
