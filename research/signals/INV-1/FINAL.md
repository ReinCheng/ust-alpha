# INV-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criteria 1 and 2 in both studies), use none, decided at `desk-v1`, USD
3k DV01 per order. Stage closed.** Long ZN for five sessions from each coupon settlement, sized by
the primary-dealer allotment just settled, earns nothing in 2011-2018 (net +0.009 bp a hold, NW t
0.02, both studies) and loses in 2019-2022 (−0.80 bp, t −0.98 Claude, −0.97 Codex). The gross return
is zero before costs, does not rise with the allotment, and matches the source paper's own
post-2010 finding. No round 2. The holdout (2023-01..2026-11-20) was not used.

## What was tested

Pre-registration `README.md` (2026-12-04, L1, fast track; Amendment 1 at close). For every
settlement date s of fixed-coupon nominal notes and bonds: I_s = primary-dealer allotment settling
on s in ZN-duration equivalents; size w = min(I_s / median of earlier clusters, 1.5) / 1.5 (24-cluster
warm-up); long ZN at w × USD 3k DV01 from the 15:00 mark of s for five marked sessions, exiting
early before EOM-1's month-end window; overlapping clusters skipped. Two `desk-v1` orders per hold.
Placebo: the same hold from the Wednesday of weeks with no settlement and no EOM-1 day. Development
2010-06-07..2018-12-31, validation 2019-2022, by settlement date; data from the CARRY-1 extract.

## Round 1 (`review_r1.md`, with its correction of 2026-12-06)

Desk net per hold at the held size, yield bp per USD 3k DV01 (NW t) [holds].

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) |
|---|---|---|
| H1 development | +0.009 (0.02) [182] | +0.009 (0.018) [182] |
| H1 development, mean w | 0.566 | 0.566 |
| H1 validation | −0.803 (−0.98) [95] | −0.800 (−0.971) [94] |
| Stress (`tick-v1`), development / validation | −0.089 / −0.914 | −0.089 / −0.911 |
| Placebo, development | +0.04 | +0.279 |
| H1 minus placebo, development (Welch t) | −0.03 (−0.03) | −0.270 (−0.280) |

Kill 1 (t < 1.5) and kill 2 (validation mean ≤ 0) fire in both. In USD at 3k DV01: +546 a year in
development, about −57k a year in validation (Claude). The development mean comes from the second
half of 2011 (13 holds, +5.57 bp a hold); without 2011 the development t is −0.99. Six secondaries
(total accepted, tenor-matched roots, three sessions, mid-month only, month-end only, without FOMC
holds): no development t above 0.3, Holm p 1.00 for each. The one validation hold on which the
studies differ is the 2020-06-30 cluster (a short vendor session), not the test auction the round-1
review named.

## Robustness

- **Stress.** One tick plus USD 2.50 a round trip: −0.089 in development and −0.914 (Claude),
  −0.911 (Codex) in validation. Both studies look the tick up by instrument id, symbol and date, so
  the tick bug of the other Claude studies does not touch INV-1 (`claude/REPORT.md` section (a)).
- **Cost is not the issue.** Cost is 0.03 bp a hold against a gross of zero (Fable review).
- **Leave one year out.** Development t from −0.99 to 0.43; validation −1.36 to −0.25 (Claude).
- **Size rule.** Unit size gives the same answer; charging each order at its own size moves the
  means by 0.002 bp (Fable review).

## What the Fable review added (`research/audit/fable_review_2026-12-05/INV-1.md`: PASS)

1. **Third implementation.** An independent rebuild finds the same 277 holds with the same dates;
   development net +0.0086 (t 0.018), validation −0.803 (t −0.98). Claude's study re-ran unchanged.
2. **Five checks of the idea's best form, all fail** (bar fixed beforehand: pooled 2011-2022 t ≥ 2.0
   and the right sign in both windows). The return does not rise with the allotment (pooled slope t
   −0.31) or with a dealer-share surprise (t −1.02, wrong sign); the sessions between auction and
   settlement add nothing outside month-end (+0.46 bp, t 0.64, for mid-month clusters), and at
   month-end they are EOM-1 again; no high-volatility state; the settlement-week sessions against
   every other session earn +0.02 bp a hold (t 0.02).
3. **The source predicts the null and names the cause.** The paper's post-2010 coefficients are
   insignificant (Table 10), and investment funds replaced dealers at auction (Table 11). The
   primary-dealer share of coupon awards fell from 46% (2010-2012) to 10% (2025-2026).
4. **No clean test could confirm what is left.** Outright ZN has 11.5 bp of noise a hold and the
   effect lives in the level of yields, so no hedge cuts it. The unspent window (98 clusters) can
   only detect 2.3 bp a hold; a 0.5 bp effect would need about 2,100 holds.
5. **Two record errors**, now corrected in `review_r1.md`: the hold on which the studies differ, and
   the stale "AUC-1 on watch".

## What stays unspent

The `[inv1]` holdout 2023-01-01..2026-11-20 was never run. No post-settlement statistic of any year
of it was computed; other holdouts read some of its ZN prices for other questions (AUC-1 auction
days, EOM-1 month-end marks). With 98 clusters it cannot detect an effect of the size still
possible, and no rule has earned it. With AUC-1, AUC-2 and REF-1, the auction and settlement supply
family is closed in futures at every horizon tested; OPS-1 (official purchases) and SUP-1 (duration
supply, monthly) are different questions.

## Lessons for the textbook

1. Read the source's post-crisis table before registering: here the paper said the effect was gone,
   and why.
2. Translate the source's clock with care: "the week after issuance" in the paper starts at the
   auction, not at settlement.
3. A null before costs with no relation to the sizing variable is a stronger rejection than a
   result killed by costs: the effect is absent, not merely too small to trade.

## Reproduce

```bash
uv run --locked python scripts/study_extract_carry1.py   # INV-1 reads the CARRY-1 extract
uv run --locked python research/signals/INV-1/claude/study.py
uv run --locked python research/signals/INV-1/codex/study.py
```
