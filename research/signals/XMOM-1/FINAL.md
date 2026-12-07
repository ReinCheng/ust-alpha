# XMOM-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criterion 1 for H1, H1b and H1c in both studies), use none, decided at
`desk-v1`, USD 3k DV01 per order. Stage closed.** The bond leg of Pitkäjärvi, Suominen and
Vaittinen's cross-asset momentum, traded in ZF from the month-end 15:00 mark (long when ZF's own
12-month trend is up and ES's is down, short in the mirror case), earns +0.769 bp of yield a month in
2011-2018 (NW t 0.68) against a gate of 1.5. The equity-only and long-only versions fail too, and the
equity filter makes the rule worse than the bond's own trend in both windows, the reverse of the
paper's headline. No round 2. The holdout (2023-03-20..2026-11-20, REB-1's unused window) was not
used and could not have tested the signal: the trailing-year equity return was negative at no more
than the first three of its 44 month ends.

## What was tested

Pre-registration `README.md` (2026-12-03; Amendment 1 at close). At the last Treasury session of
each month, from 14:55 New York marks, fill at the 15:00 mark, hold one month, ZF at USD 3k DV01:
**H1** long if R_ZF(12) > 0 and R_ES(12) < 0, short if R_ZF(12) < 0 and R_ES(12) > 0, else flat;
**H1b** −sign(R_ES(12)); **H1c** long if R_ES(12) < 0, else flat. Benchmarks: own trend (TSMOM) and
buy-and-hold. Development decisions 2011-06..2018-12 (91), validation 2019-01..2023-02 (50).

## Round 1 (`review_r1.md`)

Desk net, bp of yield a month (NW t) [months measured].

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) |
|---|---|---|
| H1 development | +0.769 (0.68) [91] | +0.930 (0.53) [47] |
| H1 validation | +3.470 (1.25) [50] | −0.669 (−1.06) [14, 13 flat] |
| H1b development / validation | −0.525 (−0.27) / −0.842 (−0.18) | −1.251 (−0.65) / +0.271 (0.05) |
| H1c development / validation | +0.789 (1.32) / −1.321 (−0.54) | +0.280 (1.22) / −1.302 (−0.42) |
| H1 minus TSMOM, development / validation | −1.280 (−0.89) / −4.293 (−1.24) | −2.309 (−1.20) / −6.664 (−1.15) |

Kill 1 fires for all three rules in both studies; H1b and H1c also fail kill 2 in Claude's study. All
ten secondaries are near zero (Holm p 1.0; Claude's best S09 volatility-scaled +0.699, t 0.64).
Claude's H1 is worth about USD +2,308 a month in development at a Sharpe of 0.22. Codex voids any
month with a missing mark, so its validation H1 covers 14 months, 13 of them flat: not evidence. The
Fable rebuild agrees with Claude on all 141 months to 0.00005 bp and with Codex on every month Codex
measured; the two studies differ only in which months they keep.

## Robustness

- **Stress** (one tick plus USD 2.50; Claude): H1 +0.739 development, +3.443 validation. Costs are
  0.007 bp a month against a gross of +0.776 and decide nothing.
- **Concentration.** H1's validation profit rests on early 2022 (best month 2022-02, +75.0 bp;
  without it +2.010).
- **ES chain.** Bridging the 52 ES contract changes (diagnostic only) flips 7 equity signs: H1
  development +1.067 (t 0.90); H1c +1.086 (t 1.61) crosses the gate but fails validation (−1.188).
- **Clock.** Entry and exit three sessions later: H1 +0.78 → +0.56 in development (Fable review,
  error 4). The month-end clock does not decide the verdict.

## What the Fable review added (`research/audit/fable_review_2026-12-05/XMOM-1.md`: PASS)

1. **The paper never promised this result.** From its Table 1 Panel B, one country's bond leg under
   the agreement rule has an implied Sharpe of about 0.15, below buy-and-hold (0.21) and no better
   than own trend (0.16); the paper's 45% gain comes from the equity legs and twenty countries.
   README Amendment 1 corrects the power comparator (0.29 was the bond's own Sharpe in the long
   regime).
2. **The signal hardly varies.** ES's trailing-year return was negative at 6 of 91 development and 13
   of 50 validation decisions, five episodes in all; the one long episode, 2022, went the wrong way
   (stocks fell because rates rose).
3. **The equity filter subtracts value**: H1 trails own trend by 2.4 bp a month pooled (t −1.5);
   slopes of the next ZF month on the 3-, 6- and 12-month ES return are zero.
4. **Records**: Codex is a partial study (error 3); `trials.jsonl` now marks Codex's validation line
   (14 months, 13 flat); the 20 secondary cells are not yet in the structured ledger (error 7).
5. **By-product → EMR-1.** In the first session after a month end, ZF moves against the ES return of
   the month just ended (development gross +1.72 bp a trade, t 4.09; found after the fact, about 25
   looks, absent since 2021). Not a reopening of XMOM-1: registered on 2026-12-06 as **EMR-1**
   (`research/signals/EMR-1/README.md`), decided only on the 44 month ends of 2023-03..2026-10 and a
   forward window.

## What stays unspent

The `[xmom1]` holdout dates (REB-1's) were never read for any equity-conditioned Treasury statistic;
they are now EMR-1's holdout, for a different footprint (E → E+1). A later REB-1 follow-up that passes
development needs a forward window (`configs/holdouts.toml`).

## Lessons for the textbook

1. Read the source's own table for the leg you can trade: a multi-asset headline can hide a bond leg
   below buy-and-hold.
2. A slow binary signal that sits on one side 87% of the time is a constant position plus a few
   episodes; count the episodes, not the months.
3. The same equity fall can mean easing (bonds rally) or inflation (bonds fall); a rule that cannot
   tell the two apart will lose in the second.

## Reproduce

```bash
uv run --locked python scripts/study_extract_reb1.py   # XMOM-1 reads the REB-1 extract
uv run --locked python research/signals/XMOM-1/claude/study.py
uv run --locked python research/signals/XMOM-1/codex/study.py
```
