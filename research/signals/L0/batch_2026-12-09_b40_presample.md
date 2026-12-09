# L0 batch 40: two cash cards read once on the untouched 2011-2017 history (pre-registration)

Written 2026-12-09 by Claude (push time in git), before any return of these cards on 2011-2017 was
computed. The cash history 2011-07-01..2017-12-29 (`presample` in `configs/holdouts.toml`, prices the
owner added on 2026-12-08) has been read by one study only (OTRPRE-1's one-time test, a different
footprint: on-the-run notes between a new issue's announcement and issue). It is the only untouched
cash sample we hold, and it contains Operation Twist and QE3: 660 Fed coupon purchase operations
2011-2014 with accepted par by CUSIP (`data/ops/fed_tsy_ops_details.csv`, counted for this file; no
price read).

## Cards

| card | rule | why it is here |
|---|---|---|
| **QEPOST-1R** (QEPOST-1 reversed) | batch 35 QEPOST-1 H1 (`CARDS_round3.md` Rank 2) with **the sign reversed**: after each Fed coupon purchase, **short** the included CUSIPs in the operation's top third of accepted share (and >= 0.5% of outstanding), **long** the nearest-maturity included CUSIP with zero accepted (within 1 year), DV01-matched, USD 3k DV01 on the short leg; entry `eod_px` of d if `closeTime` <= 14:30, else d+1; exit `eod_px` of d+5; the SOMA lending fee is charged on the short leg (now the bought CUSIP); the operation's P&L is the mean over its pairs | Batch 35 found the card's sign wrong in both of its windows: after an operation the bought CUSIPs cheapened against the rejected ones (residual-controlled intercept about -0.3 bp, t about -5, both screens; card-direction net -0.08 to -0.17 bp an event). The reversal is **results-informed**; this is its first clean test. Mechanism: the Fed's purchase richens what it buys during the operation; the richening is given back afterwards (the CUSIP-level version of the give-back OPS-1 found for the sector). |
| **STRIPNET-1 S1** (twin hedge) | batch 35 STRIPNET-1 S1 exactly as registered there (`CARDS_round3.md` Rank 3) | Positive in development, validation and recent in both batch 35 screens, floored t 0.2-1.0: the sign held three times but there were too few months. 2011-2017 adds about 75 months. Not reversed, not changed. |

Everything else (exclusions, pairing, bracket and twin rules, financing, costs, clustering, floored
daily t, the delay and 2x-cost checks) is as in batch 35 and its binding rules. Financing before SOFR
exists uses EFFR, as the cash engine already does for the pre-sample.

## Pass rule (one run per screen, no retries)

For each card, on 2011-07-01..2017-12-29:
1. net per event > 0 at desk-v1 with the SOMA fee charged (decision version);
2. floored daily t >= 2.0;
3. net > 0 in at least 3 of the 4 calendar years 2011-2014 (QEPOST-1R; operations of size end in
   2014) or in at least 5 of the 7 calendar years 2011-2017 (STRIPNET-1 S1; 2011 is half a year);
4. net > 0 at 2x cost and with a one-session delay;
5. both screens agree in sign.

Reported beside, deciding nothing: QEPOST-1 in the card's original direction (the exact negative of
the reversed gross before costs, a check), the residual-controlled regression, the d+1..d+20 path,
Operation Twist sales (2011-09..2012-12, `Outright Coupon Sale`) as a mirror event set with the sign
flipped, and the event counts by year.

**If a card passes** it becomes a conditional cash sleeve candidate. QEPOST-1R is active only when
the Fed or the Treasury buys by CUSIP; its live use would run on Treasury buybacks (weekly since
2024-05), which needs a further free download (buyback results by CUSIP) and the owner's approval,
and a forward ledger. STRIPNET-1 S1 goes to the book proposal with its batch 35 windows. **If a card
fails** it is closed; the pre-sample is then spent for its footprint.

## Who screens what

Two independent Claude agents, each running **its own batch 35 code** with two changes only: a
`presample` sample (dates as above) and, for QEPOST-1, a `reverse` switch that flips both legs
(and moves the SOMA fee to the new short leg). Before reading 2011-2017, each agent shows on the
development window (already read in batch 35) that the reversed gross equals minus the original gross
to rounding.
- Screen A: `research/signals/L0/claude/b40a/` from `claude/b35a/run_b35a.py` (`claude-r0-20261209`).
- Screen B: `research/signals/L0/claude/b40b/` from `claude/b35b/run_b35b.py` (`claude-r1-20261209`).

Data gaps (for example front and next CTDs before 2018, used only for exclusions) are reported
before any return is read, with the rule used instead.

## Results

Two independent screens (A `claude/b40a`, B `claude/b40b`), one pre-sample run each, after each
showed on development that the reversed gross is exactly minus the original. Decision version:
desk-v1 with the SOMA fee, USD 3k DV01.

| card | screen | events | net bp per event | floored daily t | years > 0 | 2x cost | delay |
|---|---|---|---|---|---|---|---|
| QEPOST-1R | A | 393 operations (1,073 trades) | -0.147 | -4.42 | 0 of 4 | -0.210 | -0.160 |
| QEPOST-1R | B | 379 operations | -0.145 | -4.66 | 0 of 4 | -0.209 | -0.162 |
| STRIPNET-1 S1 | A | 66 months (148 pairs) | -0.079 | -0.26 | 3 of 7 | -0.137 | +0.002 |
| STRIPNET-1 S1 | B | 64 months (134 pairs) | +0.038 | -0.22 | 3 of 7 | -0.019 | +0.072 |

**Decision (Claude, 2026-12-09): both cards fail and are closed; the pre-sample is spent for their
footprints.**
- QEPOST-1R fails every item, in both screens, with a large negative t. In 2011-2014 the CUSIPs the
  Fed bought did **not** give back their richening: in the card's original direction the spread kept
  rising for weeks (+0.08 bp at d+5, +0.32 bp at d+20, t about 7 in screen A; the reversed path in
  screen B falls to -0.31 bp, t -7.2). That is the stock effect of D'Amico and King (2013): during QE3
  the Fed held what it bought and float shrank for good. In 2018-2022 (reserve management, then the
  2020 market-function purchases) the bought CUSIPs cheapened instead. The sign depends on the
  regime, so neither direction is a rule; the original direction is also too small after cost
  (net +0.019, t 0.6).
- STRIPNET-1 S1 is flat (screens disagree in sign, t about -0.2, 3 of 7 years positive): the
  positive signs in batch 35's three windows were noise.
- Data rulings differed in detail (A rebuilt CTDs with the library builder, B used a two-note proxy;
  both added 2011-2017 early closes from the SIFMA convention, not yet checked against SIFMA's
  archive); the event counts differ by 4% and every conclusion agrees.
