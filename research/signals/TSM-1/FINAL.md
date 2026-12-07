# TSM-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criterion 1 in both studies), use none, decided at `desk-v1`, USD 3k DV01
per order. Study level L1. Stage closed.** Holding the 2-year note future (ZT) for a week in the
direction of its last 21-session return loses before costs in 2010-2018 (gross −0.401 bp of yield a
week, net −0.412, NW t −1.60) and trails simply holding ZT (t −1.97). The validation gain (+0.650,
t 0.71) is one episode: three weeks carry 95% of it, all in FOMC weeks of 2020 and 2022. The source
paper itself reports that the one-month effect fell after 2008 and that the short side adds nothing.
No round 2. The holdout (2023-01..2026-11) was not used; it is partly exposed (README Amendment 1).

## What was tested

Pre-registration `README.md` (2026-12-04, L1, fast track; Amendment 1 at close), from Sihvonen,
"Yield Curve Momentum" (Review of Finance 2024). At the 15:00 New York mark of each week's last
session, S = the sum of ZT's last 21 daily 15:00-to-15:00 returns (each within one contract); long
ZT at USD 3k DV01 if S > 0, short if S < 0, held to the next decision; trade only on a change.
Benchmark: always long ZT. Development 2010-06-07..2018-12-31, validation 2019-2022; data from the
CARRY-1 extract.

## Round 1 (`review_r1.md`)

Weekly desk net at USD 3k DV01 per order, bp of yield (NW t) [weeks].

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) |
|---|---|---|
| H1 development | −0.412 (−1.60) [443, 0% flat] | −0.231 (−1.32) [378, 52% flat] |
| H1 development, gross | −0.401 (−1.56) | −0.225 |
| H1 validation | +0.650 (0.71) [208] | +0.147 (0.45) [171] |
| Always long ZT, development / validation | +0.255 / −0.890 | +0.215 / −1.488 |
| H1 minus always long, development | −0.667 (−1.97) | −0.446 (−1.37) |
| Best secondary, development t | S4 lookback 63, +0.16 | S1 ZF, −0.19 |

Kill 1 fires in both. Claude's H1 is about USD −1,237 a week in development (annual Sharpe −0.53).
Codex blanked the signal for about a month after every unmarked session (52% of development weeks
flat); convention C1 (`review_r1.md`) follows Claude's reading. The one-sided 95% upper bound of the
development mean is about +0.01 bp a week (Sharpe about 0.02): the effect is ruled out, not merely
undetected. Secondaries (ZF, monthly, long only, 63 sessions, scaled): none passes, Holm p 1.00.

## Robustness

- **Stress (one tick plus USD 2.50; Claude, ticks looked up by instrument id, symbol and date):**
  −0.540 (t −2.06) in development, +0.586 (t 0.64) in validation. TSM-1's Claude study is the one
  that found the id-only tick bug (`review_r1.md`); its own stress is correct.
- **By year:** six of nine development years negative.
- **FOMC weeks:** validation without FOMC weeks −0.143 (t −0.16); in them +4.71 (t 1.46): policy
  shocks, not a steady trend. The post-FOMC drift was registered separately as PFD-1 (rejected).
- **Concentration in validation:** best week +56.1 bp; without it +0.382.

## What the Fable review added (`research/audit/fable_review_2026-12-05/TSM-1.md`: PASS)

1. Byte-identical re-run of Claude's study and an independent rebuild: all 651 weeks agree to 0.0005
   bp, no position differs. The sign was checked twice (the mirror rule has development t +1.52 and
   loses in validation, −0.67). Cost is 0.011 bp a week, 3% of the gross loss.
2. **The literature, read fully, predicts this.** The paper's appendix: the effect "clearly fall[s]"
   after the financial crisis; the long/short form is worse than long-only at every maturity; the
   2-year long/short Sharpe is about 0.39, against 0.43 for buy-and-hold. The "0.3-0.8" in the power
   note was the bond's own Sharpe after positive months (README Amendment 1).
3. **Excuses checked:** ZF, development after liftoff (−0.08, t −0.17), all weeks off the floor
   (+0.20, t 0.28), volatility-scaled weeks (development Sharpe −0.54), the paper's regression on
   21-session blocks (ZT slope −0.08 against the paper's +0.18). Only the validation block slope
   matches the paper (+0.18), from 2022 and early 2020.
4. **Mechanism in futures:** in the 2016-2018 hikes the 2-year yield rose about 150 bp but ZT's
   excess return was only 43 bp of yield against the holder: the path was priced in the forwards.
5. **Prior exposure was misstated** (README Amendment 1): FOMC-1's holdout computed ZT's 20-session
   trend sign at its 2023-2026 meetings.
6. Neighbours all null: ZF, monthly, long-only, 63 sessions, scaled, PFD-1, MMOM-1, and the 12-month
   trend inside XMOM-1.

## What stays unspent

The `[tsm1]` holdout 2023-01-01..2026-11-20 was never run, but it is partly exposed for this family
(FOMC windows; README Amendment 1) and its broad path is public (March 2023 was the worst week in
decades for a short front-end trend position). A front-end trend question can only be judged forward;
a Sharpe-0.4 single-market trend needs about 14 years to reach t 1.5.

## Lessons for the textbook

1. Read the source's appendix: here it already reported the post-2008 break and that the short side
   does not help.
2. Compare a trend rule with simply holding the asset: H1 trailed always-long ZT.
3. A validation gain made of three weeks of policy shocks is an episode, not a trend.

## Reproduce

```bash
uv run --locked python scripts/study_extract_carry1.py   # TSM-1 reads the CARRY-1 extract
uv run --locked python research/signals/TSM-1/claude/study.py
uv run --locked python research/signals/TSM-1/codex/study.py
```
