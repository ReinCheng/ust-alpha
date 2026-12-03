# STIR-1 round 2 · Claude (2026-12-03)

Ten variants declared before scoring (`round2_declared.json`, committed 70f8cc5), scored with
`round2.py` (results `round2.json`). All use one exchange spread order: CME's SR1-ZQ
intercommodity spread is in the instrument definitions from 2018 with a 0.25 bp tick at every
first-seen date, and quarter-bp settlements occur in every year 2018-2026 (Gemini's claim that the
tick fell to 0.25 bp only in June 2026 does not match our data). Cost 0.37 bp per round trip
(0.25 spread tick + USD 2.50 per contract per leg), stress 0.495 bp.

| id | rule | dev n | dev gross | dev net (t) | val n | val net (t) |
|---|---|---:|---:|---:|---:|---:|
| V01 | H1, all months | 54 | +0.255 | −0.115 (−0.52) | 24 | −0.152 (−0.76) |
| **V02** | **H1, quarter-end months** | 18 | +0.935 | **+0.565 (1.15)** | 8 | **−0.616 (−4.20)** |
| V03 | H1, quarter-end, RRP < USD 100 bn | 12 | +0.762 | +0.392 (0.64) | 0 | – |
| V04 | H2, k ≥ 1 | 18 | +0.319 | −0.051 (−0.16) | 7 | −0.691 (−5.45) |
| V05 | H2, RRP < USD 100 bn | 13 | +0.327 | −0.043 (−0.10) | 0 | – |
| V06 | H3 | 22 | +0.420 | +0.050 (0.08) | 10 | −0.295 (−1.57) |
| V07 | H3, RRP < USD 100 bn | 14 | +1.018 | +0.648 (0.74) | 0 | – |
| V08 | H3, RRP gate, entry 3 days before | 15 | +0.867 | +0.497 (0.63) | 0 | – |
| V09 | H3, RRP gate, entry 10 days before | 13 | +1.500 | +1.130 (1.08) | 0 | – |
| V10 | H3, RRP gate, exit 3 days after | 14 | +0.768 | +0.398 (0.35) | 0 | – |

**Pick V02** (highest development t with at least 12 development trades). It fails the gate:
validation net −0.616 bp a trade (t −4.20, 8 trades). Holm p is 1.00 for every variant. STIR-1 stays
rejected for Claude; the holdout is not used.

**A design limit found here.** RRP stayed above USD 100 billion from December 2022 through November
2024, so every RRP-gated variant has no validation trades: a rule conditioned on a scarce-reserve
regime can only be checked on 2018-2019 (development) and on 2025-2026 (the holdout). Gated rules
were therefore not eligible as picks in practice; if the scarce-reserve story is pursued, it needs
a forward test from 2026-12, not this sample.

**Cheaper execution does not rescue the unconditional rules**: at 0.37 bp, H1, H2 and H3 earn
−0.115, −0.051 and +0.050 bp a trade in development and lose in validation.

---

# STIR-1 round 1 · Claude

Run: `uv run --locked python research/signals/STIR-1/claude/study.py` on the extract built by
`scripts/study_extract_stir1.py` (nothing after 2024-11-29). Outputs: `results.json`, `trades.csv`
(dates, contract months, spreads and returns in bp; no settlement prices).

## (a) What I did

The pre-registration and Amendment 1 as written. S(m) = 100 × (SR1 − ZQ settlement) of contract
month m, in bp. Final values rebuilt from FRED fixings (calendar-day averages, non-business days
take the previous business day's rate; business days = SOFR publication dates). Costs per trade:
one tick on each leg (0.25 bp for every SR1 and ZQ month traded here) + USD 2.50 per contract per
leg = **0.62 bp per spread trade**; stress 1.5 ticks per leg = 0.87 bp.

Checks before any return was computed (Amendment 1): rebuilt finals against the exchange's on the
66 leg-months where both exist: largest difference 0.05 bp, none over 0.5 bp. Causality: every
entry spread recomputed from settlements truncated at its entry date is unchanged (135 of 135).

Deviations:
1. **SR1 pre-launch rows (Amendment 2).** SR1 began trading on 2018-05-07. The extract carries two
   earlier SR1 "settlements" (2018-04-27 and 2018-05-04) with no open interest and no volume; the
   first H1 trade (contract 2018-05, entry 2018-04-27) entered on one of them and lost 40.7 bp
   gross, four times any other month. Those rows are dropped; H1 development has 54 trades instead
   of 55. With the row kept, H1 development is −1.109 net (t −1.49); the verdict is the same.
2. Entries and exits use the last settlement on or before (entries) or the first on or after
   (exits) the scheduled business day when a leg did not settle that day (holiday calendars differ
   between SOFR publication and CME).

## (b) Results (per trade, bp of rate; USD at USD 3k DV01 per leg)

| | window | trades | gross | net | NW t | hit | skew | stress net |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 long S(m) to final | development | 54 | +0.255 | −0.365 | −1.64 | 0.39 | −0.78 | −0.615 |
| | validation | 24 | +0.218 | −0.402 | −2.00 | 0.38 | +0.04 | −0.652 |
| H2 month-end carry-over | development | 18 | +0.319 | −0.301 | −0.93 | 0.33 | +0.26 | −0.551 |
| | validation | 7 | −0.321 | −0.941 | −7.41 | 0.00 | −0.59 | −1.191 |
| H3 tax dates | development | 22 | +0.420 | −0.200 | −0.31 | 0.23 | +3.35 | −0.450 |
| | validation | 10 | +0.075 | −0.545 | −2.90 | 0.30 | +0.31 | −0.795 |

At USD 3k DV01 per leg the net is about −USD 1,090 (H1), −900 (H2) and −600 (H3) per trade in
development.

**Kill criteria:** for each of H1, H2 and H3, criterion 1 (development mean net ≤ 0), 2
(validation mean net ≤ 0) and 3 (stress) all fire. **All three are rejected; the holdout stays
unread.**

## (c) September 2019 and the regimes

- H1's worst trade is the September 2019 contract (−10.7 bp net: the spread went from −5.0 at entry
  to −15.1 at the final), as the pre-registration expected. Without it H1 development is +0.45
  gross, −0.17 net (t −0.67). 2018-2019 contracts: +0.33 gross, −0.29 net; 2020-2022: +0.21 gross,
  −0.41 net (t −2.28). Quarter-end months +0.94 gross, +0.32 net (t 0.64, 18 trades) in
  development and −0.87 net in validation; other months lose in both.
- H3's best trade is also September 2019 (+14.4 bp: short the spread into the 16 September tax
  date). H3 is positive in 2019 only (+2.23 net a trade) and negative in every year from 2020.
- H2 earns +0.32 gross in development and −0.32 in validation: the carry-over is priced.

## (d) Secondary family (development; 17 cells; one-sided Holm)

No cell has Holm p below 1.0. The best are H1 quarter-end months (+0.32 net, t 0.64), H3 with the
RRP gate (RRP below USD 100 billion the previous day: 14 trades, +0.40 net, t 0.46) and H3 with the
three-day exit and the gate (+0.15). H2 with k ≥ 2 loses (−0.42, t −3.63). 20 variants evaluated in
all (3 primary, 17 secondary).

## (e) Data problems

- The SR1 pre-launch placeholder settlements (deviation 1).
- Exchange final settlements are missing for most contract months (Amendment 1); the rebuilt
  values agree with every exchange final present to 0.05 bp.
- Open interest and volume are missing on many deferred-month settlements of both contracts (1,743
  SR1 and 51,711 ZQ rows); they are not used.

## (f) What I would change

The gross edges are positive in development for all three rules (+0.26 to +0.42 bp) and at most
two thirds of the two-leg cost. CME's SR1-ZQ intercommodity spread trades as one order; if its
tick is 0.25 bp (Gemini says from June 2026; unverified) a round trip would cost about 0.37 bp
instead of 0.62, which would still leave H1 and H2 short of their development gross. Only H3 with
the RRP gate clears that lower cost in development, on 14 trades, mostly September 2019. A forward
test of H3 (gated) priced as an exchange spread order is the one lead; it is not a candidate.

## (g) For the website

The futures market prices the gap between the secured (SOFR) and unsecured (EFFR) overnight rates
month by month. We asked whether selling protection against funding squeezes earns a premium, and
whether two predictable calendar squeezes (a month-end rate that carries into the next month, and
quarterly tax dates) are underpriced. In 2018-2024 all three trades earned a few tenths of a basis
point before costs, less than the cost of trading two contracts, and the protection-selling trade
lost 10.7 bp in the September 2019 repo spike. The funding basis is priced fairly; none of the three
trades survives the cost.
