# INTRA-1 round 1 review (Claude, 2026-12-07)

## Claude build (`claude/REPORT.md`, development only; 2016-2018 seen, not evidence)

2,101 sessions kept (102 of 2,203 dropped: roll days, half days and thin sessions), 72 decisions a
session. The walk-forward information coefficient is positive and significant on the tuning years:
M2 (gradient boosting, 300 iterations) is chosen at both horizons, IC 0.0202 (t 3.28) at 15 minutes
and 0.0243 (t 2.72) at 30 minutes; ridge with a light penalty is close behind (0.019, t 3.2 at 15
minutes). The same frozen pipeline on ZF gives IC 0.024 and 0.033 (t 3.85 and 3.92); on ZB 0.006
and 0.004 (not significant). The money test fails, as section 4 expected: the primary rule (top
decile of |forecast|) nets +0.20 round trips a trade at 15 minutes (daily t 0.74, all of it in
2016) and -0.34 at 30 minutes. The secondary rule (|forecast| >= 3 round trips) nets +2.43 round
trips a trade at 15 minutes on 0.34 trades a day (t 1.63) and +0.48 at 30 minutes (t 0.82).

So the inputs forecast ZN's next 15-30 minutes with an IC of about 0.02, below the break-even IC of
about 0.035-0.05 written in section 4. Points to settle before holdout A:

1. The choice between models is within noise (top four within one standard error at 15 minutes);
   the README rule is followed literally.
2. The most important inputs are the auction clock (`to_auction`, `since_auction`): possibly an
   auction-day time-of-day pattern rather than new information. The model is long 65-69% of the
   time; daily P&L correlates 0.17 / 0.12 with ZN's own day return (part duration beta).
3. Block F (options, secondary) was added after ZN option open interest and implied volatility
   (2010-06..2018-12) were put in the extract: IC with F 0.0211 (t 3.40) at 15 minutes and 0.0236
   (t 2.62) at 30 minutes, against 0.0202 and 0.0243 without; the differences are noise (t 0.38 and
   -0.18). The 30-minute top-decile rule turns from -0.34 to +0.66 round trips a trade with F, which
   Claude reads as trades crossing the threshold by chance, since the IC did not move. Options add
   nothing measurable at 15-30 minutes. (An expiry calendar in the extract held listings after 2018;
   it was not used and has been removed.)
4. A second, independent build is owed (Codex reached its usage limit with the code half written;
   back 2026-12-11). Holdout A is not run before the two builds agree on the input matrix.

What this means for the book (`research/BOOK_2026-12-07.md`): an IC of 0.02 is real information but
not a stand-alone strategy. Its use is as the forecast layer that other sleeves' trades are timed
and netted against, and the event-local version (INTRA-2), where the same IC acts on moves three to
ten times larger.

## Reconciliation, step 2 (2026-12-07): complete

Both builds applied the lead decisions (R4 actual calendar clocks, FRN excluded; R6/R8 Claude's
readings; Block F two inputs, unsigned gamma; non-circular 5-day bootstrap; no 14:25 decision at
h = 30; ZN residual kept in the replication). All six round-6 matrix hashes (h 15 and 30 x
2016-2018) are identical across the builds. Both choose M2 (HistGB) 300 iterations at both
horizons. Pooled tuning IC (seen): 15 minutes 0.0200 (t 3.3), 30 minutes 0.0233 (t 2.6). Money is
about zero: the primary rule nets about +0.07 to +0.09 round trips a trade (daily NW t 0.25 and
0.19) and turns negative with a one-bar-later fill. Block F adds no IC. Open question left as coded
by both builds: in the ZF/ZB replication, blocks C and E use the replicated root (the README says
only the target and cost change). Antigravity's review (`review_agy/REVIEW.md`): no look-ahead; the
corruption test passed; carry into `HOLDOUT.md`: compute `days_to_me` from a holiday calendar, not
from the sample's last session (holdout B ends mid-month).
