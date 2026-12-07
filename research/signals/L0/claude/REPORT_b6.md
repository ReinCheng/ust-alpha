# L0 batch screen 6: CSR-1 calendar-spread residual mean reversion (Claude)

Run `claude-r0-20261206`, 2026-12-06. Card: `research/signals/L0/batch_2026-12-06f.md` (sizing in
`power_b6.md`). Extract `l0b6`, development sessions 2010-06-07..2018-12-31 only. Code
`screen_b6.py` (sha256 22e66aeb1a3a...; hashes in `results_b6.json`), tests `test_screen_b6.py` (14,
synthetic), trials `trials_b6.jsonl` (H1, S1, S2 and the legged stress). Units: front-leg yield bp
per trade at USD 3k DV01 of the front leg (spread points x 100 / duration; ZN 6.3, ZB 15). Decision
cost `spread-v1` (average per trade ZN 0.203 bp, ZB 0.085 bp); Newey-West lag 5. No variant
searched. (Report text written by the screening agent, condensed by Claude at intake.)

**Verdict: CSR-1 stops at L0.** H1 (ZN) and S1 (ZB) each fail all four pass rules. H1 gross is
+0.02 bp a trade (gross t 0.21), about a tenth of the round trip. Neither arm reaches t > 1, so the
card's condition for an independent Codex screen is not met.

## Settled details (fixed before results)

- Marks: close of the listed spread's last bar starting 14:00-14:59 NY; front and neighbour marks
  in the same window (PROCESS 2b C1). Changes from the previous marked session, never across a pair.
- Regression: OLS with intercept of the spread change on the front yield change and the
  neighbour-minus-front yield change (ZN uses ZF at 4.4; ZB uses ZN), last 20 marked sessions with
  at least 12 changes; z from the sd of the previous 60 residuals (at least 30).
- Entry |z| > 2, side -sign(z) (S2 +sign(z)); fill at the first spread bar 15:00-15:14, else the next
  session's first 14:00-14:59 bar, else no trade; no entry at or after FND-2.
- Exit at the first marked session where z crosses zero, else FND-1 forced, else the third marked
  session. Overlapping triggers are separate events.

## Results

| arm | events | /yr | gross | net | hit | NW t net | 2010-12 / 2013-15 / 2016-18 net (N) | best-5 removed net (t) | MDE | gross / RT |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 ZN | 51 | 6.2 | +0.024 | -0.179 | 0.47 | -1.57 | -0.192 (11) / +0.007 (23) / -0.422 (17) | -0.322 (-3.33) | 0.331 | 0.12x |
| S1 ZB | 38 | 4.6 | +0.080 | -0.006 | 0.37 | -0.09 | -0.033 (18) / +0.115 (13) / -0.160 (7) | -0.134 (-4.93) | 0.197 | 0.93x |
| S2 ZN reversed | 51 | 6.2 | -0.024 | -0.228 | 0.27 | -2.00 | -0.215 (11) / -0.414 (23) / +0.016 (17) | -0.422 (-4.78) | 0.331 | -0.12x |

- Gross NW t: H1 0.21, S1 1.24, S2 -0.21. Neither reversion nor momentum shows on ZN.
- S1 (ZB) gross +0.08 bp comes from 2013-15; net is zero and turns negative without the best five.

**Legged stress** (H1 trades priced on the outrights at four `desk-v1` orders): 49 trades, gross
+0.359, net +0.251, t 0.95, negative without the best five. Not evidence: one leg's price is more
than 5 minutes stale on 65% of trades (more than 60 minutes on 35%), because the deferred contract
seldom trades; the same trades at listed prices with four desk orders net -0.084 bp. A fair legged
test needs quotes (`bbo-1s`).

## Count funnel (ZN / ZB)

Exchange sessions 2200 / 2200 -> marked (spread traded 14:00-14:59) 1234 (56%) / 1017 (46%) -> with a
z 1157 / 941 -> |z| > 2: 70 (8.5 a year) / 58 -> traded entries 51 / 38. Exits: z zero-cross 44 / 36,
third mark 7 / 2, FND-1 forced 0 / 0. Most trades end at the next marked session.

## Notes

- Units follow the card (points x 100 / duration); `power_b6.md` scaled by price, so its bp figures
  are about 0.8x these. Ratios and verdicts are unaffected.
- PROCESS 2c diagnostics were not computed at L0.
