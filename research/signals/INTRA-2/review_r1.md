# INTRA-2 · Round 1 review (Claude, 2026-12-07)

Claude agent build intaken (`claude/`); Codex's independent build is running. Development only;
2016-2018 chose c and has been read, so nothing here is evidence.

**Events.** 1,095 kept of 1,105 candidates (2010-06..2018): 716 training, 379 tuning; target sd
1.73 bp (30 min) and 1.35 (15 min), as the README's power note. The overlap and 14:59 rules never
bind. (The agent doubted the 13:00 close of the 2016-09-12 3-year auction; 3-year notes do close at
13:00, so the merged event is right.)

**Tuning IC.** 15 minutes: 0.111 (t 1.92) at c = 0.001, falling as c rises, so the choice sits at
the edge of the registered grid. 30 minutes: 0.070-0.072 (t 1.2) flat in c, choice c = 0.01. The
first-minute ride alone (M0) is about zero (−0.003 / +0.020), so on this window the edge is not
GK-112C (gate 5 would hold). Roughly four times INTRA-1's IC, as the event-local idea expected,
but under t 2 on 379 events.

**Money (seen).** 30 minutes: 63 trades a year, net 1.78 round trips a trade, event-day t 1.09;
×2 cost t 0.48. It rests on 2016 (IC 0.25; 2018 −0.14) and on FOMC (IC 0.51 on 24 events; BLS
0.05, auctions 0.03); without the five best days the mean is about zero.

**What the model does.** Opposite large weights on the ZF and ZN reactions (correlation 0.97):
in effect a 5s-vs-10s reaction spread, the kind of loading that is fragile with little shrinkage.
A negative intercept carries the 2010-2015 post-event rally, so 82% of trades are long; with the
type means removed the IC is still 0.081. ZF as the target replicates better (IC 0.148, t 2.72 at
15 minutes; 0.134, t 2.38 at 30) than ZN; ZB weaker.

**Reading.** Promising in IC, thin in money, concentrated in one year and one event type. Next:
compare with Codex (event list first, then the matrix), Antigravity look-ahead review, then
HOLDOUT.md and holdout A once. Correlation with FOMC-1/OPS-1 days to be computed by Claude at
admission (the brief kept those folders from the agent).

## Reconciliation, step 1 (Claude build, 2026-12-07)

Every input difference was traced in both codes. Claude's build adopted four readings (vol_rx_rel over
all earlier candidate events of the type with whatever history exists; rv60_rel with whatever
history exists; on_range_bp as H/L − 1; auction tenor in decimal years). Codex is asked to adopt three
(pre30_ZN from the last bar of the session; rv60_rel on simple returns converted to yield bp on the
last-bar grid; the event-type sd of the target with ddof 0) and to report matrix moments after its
last-bar fill. Fed Codex's inputs, Claude's code reproduces Codex's IC grid exactly. New Claude grid:
15 minutes c 0.001 IC 0.118 (t 2.06, still the grid edge); 30 minutes c 0.001/0.01/0.1 = 0.0714 /
0.0717 / 0.0717 (a tie in the fifth decimal). The registered rule (highest pooled IC) stands; once
both builds produce identical matrices it gives one answer, which `HOLDOUT.md` will record.
