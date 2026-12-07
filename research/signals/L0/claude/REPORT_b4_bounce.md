# L0 batch 4: bid-ask bounce diagnostic (Claude)

Declared after the verdict; it cannot change it. ZN only. Every fill (entry and exit) is priced at
the fill minute's (high + low) / 2 instead of its close; triggers, exits and holding times are
unchanged (close-based). Code `screen_b4_bounce.py` (reuses `screen_b4.py` unchanged), numbers
`results_b4_bounce.json`. Yield bp at USD 3k DV01, desk-v1 net, daily net t Newey-West lag 5.

| leg | gross / trade, close → mid | net / trade, close → mid | daily net t, close → mid | daily gross t, close → mid | mid: 2010-12 / 2013-15 / 2016-18 daily net (t) |
|---|---|---|---|---|---|
| MOM-1 H1 | -0.0141 → -0.0173 | -0.0684 → -0.0716 | -13.1 → -13.8 | -3.1 → -3.8 | -0.51 (-8.4) / -0.50 (-9.6) / -0.28 (-6.1) |
| MOM-1 S2 | -0.0097 → -0.0128 | -0.0640 → -0.0672 | -13.6 → -14.8 | -2.3 → -3.2 | -0.57 (-6.3) / -0.65 (-7.4) / -0.91 (-12.9) |
| MOM-2 H1 | -0.0298 → -0.0307 | -0.0841 → -0.0851 | -11.4 → -11.7 | -4.3 → -4.6 | -0.25 (-6.5) / -0.24 (-7.8) / -0.17 (-6.1) |
| MOM-2 S2 | -0.0317 → -0.0287 | -0.0860 → -0.0830 | -7.0 → -6.9 | -2.6 → -2.4 | -0.26 (-4.6) / -0.19 (-5.3) / -0.06 (-1.9) |

Entry minutes closing at the favourable extreme (high for longs, low for shorts): MOM-1 H1 43.7% of
12,958 (38.7% excluding one-price minutes); MOM-2 H1 44.5% of 5,631 (39.8%).

Reading: closes sit at the extreme somewhat more than chance, but midrange fills move gross by at
most 0.003 bp a trade, in both directions, far below the half-tick worst case (about 0.12 bp). The
bounce does not explain the losses; the gross edge stays negative and the verdict stands.
