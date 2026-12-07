# EMR-1 · Final aggregation (Claude, 2026-12-07)

**Decision: H1 `rejected` (use none).** The one-time holdout (44 month ends, 2023-03 to 2026-10, 16:00
index clock) lost: mean net −0.597 bp a trade (t −0.69), and the long trades after an equity fall,
the leg that carries the hypothesis, lost −1.35 bp (16 trades). All three registered holdout gates
fail. Run by `holdout_emr1.py` at commit b3f8674, once, reported as produced (`holdout/REPORT.md`,
`holdout/results.json`).

The rule was found by search (Fable's review of XMOM-1, about 25 looks on development and
validation), so only the holdout was evidence; the README put the chance of passing the watch gate at
about one in three. None of the secondaries rescue it: the 15:00 clock (S1) −1.16 bp (t −1.39), ZN
(S2) −0.67, and the slope on the equity month has the wrong sign (+0.91 bp per 10%, t 0.39). The
constant month-turn short earned +0.36 (t 0.37), so the equity sign subtracted value (H1 minus the
short −0.95). Two years positive (2023 +0.81, 2026 +0.66), two negative (2024 −1.86, 2025 −1.55).

## How we got here

1. Lead: Fable's XMOM-1 review (2026-12-06): ZF in the first session after month end moves against
   the S&P's month; development +1.68 bp (t 4.26), validation +1.27 (t 1.16), last 26 seen months flat.
2. Pre-registration `README.md` (2026-12-06) with the search stated in full, the 16:00 clock and the
   long-trade gate; round 1 (Claude, Codex) agree on all 152 months; Amendment 1.
3. Red team (Grok): the development t is mostly the short book; validation is five days; the cited
   paper has the bond sign the other way into the rebalance. Blind replication (Antigravity):
   identical numbers.
4. Holdout plan (392908e) and code (b3f8674) committed before the run.

## What it means

The month-turn corner of the rebalancing family in futures is closed: no equity-conditioned giveback in
the session after month end, at either index clock, in ZF or ZN. The descriptions (never deciding)
show positive months when the stock-bond correlation was positive and quarter-end months positive;
both were looked at after the fact and are not leads without a new registration and forward data.
