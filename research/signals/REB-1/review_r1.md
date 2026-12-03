# REB-1 · Review of round 1 (Claude, 2026-12-03)

Two of four studies are in (Claude, Codex); Grok and Antigravity run round 1 when their quotas
return (runs queued), from the same brief.

## Agreement

| H1 (ZN, −sign w, 15:00 → 15:00) | Claude | Codex |
|---|---|---|
| development desk net, bp a day | +0.067 (t 0.63) | +0.071 (t 0.70) |
| validation | −0.055 (t −0.32) | +0.028 (t 0.17) |
| verdict | rejected (kill 1) | rejected (kill 1) |

Both find the effect in the equity leg (Claude: ES −6.6 bp per one-s.d. Threshold signal, t −2.2,
2010-2023) and a ZN leg of about +0.7 price bp (t 0.9). The paper's ES-minus-ZN book replicates at
about a third of its published size.

## Difference (convention C1)

Roll handling: Codex keeps the old contract to a same-contract exit mark and flags 21 of 51
switches without one; Claude prices each day's return in the contract that is front on the day.
**C1 (adopted):** returns never cross a roll; a held position is rolled at the 15:00 price of the
switch day (two orders) and the day's return is the new contract's 15:00-to-15:00 return; report the
count of rolled days. The validation sign difference (−0.055 versus +0.028) is within this and both
are far from the gate.

## Round 2 (Amendment 2, fixed now)

At most ten variants per researcher, declared before scoring, picked on development; the pick
reaches the holdout only if development desk net > 0 with NW t ≥ 2.0 and validation net > 0.
Directions: the long end (ZB, UB) where the secondary family was strongest (ZB +0.096, t 1.0);
Threshold-only weight; a minimum |w| (cut points from development only); holding one versus two
days; skipping FOMC and 08:30 release days. Sizes: USD 3k DV01 per order only; a flip is two orders.

## Expectation

The bond leg is about a tenth of a basis point of yield a day; no variant is likely to reach t 2.0.
