# COMBO-1 · Claude: equal risk contributions on shrunk weekly correlations

Written by Claude on 2026-12-03 after Codex's panel part 2 (`../panel_report.md`). Method from
Gemini Deep Research #16 (`research/lit/gemini_app/combining_2026-12-03.md`), fixed before running
(`erc.py` docstring). Results in `results.json`; numbers are desk-net yield bp per session per
USD 3k DV01 unit, all sessions counted, annualised with √252.

## Result

| Set | Weights | Validation bp / USD a session (Sharpe) | Holdout bp / USD a session (Sharpe) |
|---|---|---:|---:|
| Three: FOMC-1 H1, EOM-1, OFI-1b | inverse daily vol (Codex) | +0.0454 / 136 (1.19) | +0.0785 / 235 (1.52) |
| Three | ERC, shrunk weekly correlation | +0.0467 / 140 (1.20) | +0.0797 / 239 (1.53) |
| Five: adds AUC-1, GK-112C | inverse daily vol (Codex) | +0.0210 / 63 (0.58) | none |
| Five | ERC, shrunk weekly correlation | +0.0211 / 63 (0.57) | none |

Weights for the three: ERC 19% / 23% / 58% against inverse vol 19% / 22% / 59%. Weekly development
correlations run from −0.05 to +0.14 (FOMC-1 H1 with EOM-1 is the only positive pair); shrinking
them toward 0.10 changes the weights by about one percentage point.

## Reading

1. **The weighting method does not matter here.** With correlations near zero, equal risk
   contributions and inverse volatility coincide, as Deep Research #16 predicted. Breadth decides
   the result, not the optimiser.
2. **Adding AUC-1 and GK-112C hurts.** Their validation edges are small (+0.046 and +0.046 bp a
   session in the panel), so equal risk gives them weight they do not earn: the five-set validation
   Sharpe is half the three-set's.
3. **The holdout row is not a fresh test.** It reuses the three components' published holdouts,
   and the three were kept partly because those holdouts were positive. Read the validation row
   (Sharpe about 1.2, USD 140 a session) as the honest estimate.
4. **Distance to the target.** About USD 140 a session against USD 3,000 at Sharpe 2-3: under
   independence, sleeves of this quality (Sharpe about 0.65 each) would need about 10 in all for
   Sharpe 2 and 22 for Sharpe 3 (Codex's breadth table), and the P&L target needs roughly twenty
   times the edge. More signals of the same size cannot close that gap at USD 3k DV01
   per order; it needs either much larger size on the slow sleeves (cost barely grows with size for
   EOM-1 and FOMC-1, see their Table 2b) or sleeves with far more trades.
5. **Collisions.** Two or more of the three sleeves hold risk on 291 of 2,142 development sessions;
   FOMC-1 H1 and EOM-1 correlate at +0.34 on the 151 sessions both are active, all windows pooled (meetings near month
   end). A combined book nets those two ZN longs into one position.

Verdict: COMBO-1 stays in study (watch). Next: a size-aware version (each sleeve at its
P&L-maximising size within the fitted cost range) and OFI-1b's one-minute-delay haircut.

## Size-aware book (added 2026-12-03, `book.py`, `book.json`)

Rules fixed in the `book.py` docstring before the first run. The fixed-weight book above keeps each
sleeve at 19-59% of USD 3k DV01 all the time, so most of the risk budget sits idle: the sleeves
hold risk on few sessions and rarely at once. The **cap book** never holds more than USD 3k DV01
gross, but lets each trade use the whole budget when it is alone: a calendar trade (FOMC-1 H1,
EOM-1, both known in advance) runs at 3k, or 1.5k when an FOMC hold and a month-end hold overlap;
OFI-1b runs at 3k on sessions with no calendar position open and is flat on the others. Costs are
charged at the real order size. Desk net per session at USD 3k DV01 of risk:

| Book | Development | Validation | Holdout (reused) |
|---|---:|---:|---:|
| Fixed weight (inverse vol) | USD 214, Sharpe 1.74 | USD 136, Sharpe 1.19 | USD 235, Sharpe 1.52 |
| **Cap book** | **USD 597, Sharpe 1.31** | **USD 455, Sharpe 1.05** | **USD 778, Sharpe 1.41** |
| ~~Cap book, OFI-1b one minute late~~ (superseded, see note) | ~~USD 543, Sharpe 1.19~~ | ~~USD 473, Sharpe 1.09~~ | ~~USD 700, Sharpe 1.26~~ |
| Sum book (every trade at 3k; breaks the cap) | USD 718, Sharpe 1.41 | USD 611, Sharpe 1.23 | USD 1,006, Sharpe 1.59 |

Superseded 2026-12-05 (results audit, finding M6): the delay row above shifted OFI-1b by its average
delay effect. Codex's trade-level replay (`../codex/REPLAY.md`), which re-prices every delayed fill,
gives validation USD 447 on time and USD 423 one minute late (−24; Sharpe 1.06 → 1.00 with 15:00
marks), development 645 → 597 and the reused holdout 806 → 720: the delay lowers P&L in every window.

The sum book holds more than USD 3k on 291 of 2,142 development sessions (97 of 871 in
validation, 68 of 643 in the holdout). The cap book keeps 997 of 1,438 OFI-1b trades in
development (385 of 518 in validation, 266 of 349 in the holdout) and halves 60 of 169 calendar
trades (22 of 67, 16 of 51). Checks: at full size the book's P&L equals the panel's desk net to
the fourth decimal in every window, and every calendar trade is booked once.

**Capacity, no risk cap.** Each sleeve at the order size that maximises its expected development
P&L: FOMC-1 H1 and EOM-1 at 20.5k DV01 per order (the largest fitted ZN size), OFI-1b at 10.74k
in ZF. Summed: USD 4,012 a session in development, USD 3,782 in validation, USD 6,267 on the
reused holdouts, Sharpe 1.1-1.5, with up to 51.7k DV01 open at once.

**Reading.**

1. Using the idle budget triples the money at the same risk limit: USD 455 a session on
   validation against 136, at a slightly lower Sharpe (1.05 against 1.19), because the calendar
   trades now carry most of the risk.
2. ~~The one-minute delay costs OFI-1b little inside the book (it lowers development and holdout, and
   raises validation); the book does not depend on OFI-1b's first minute.~~ Superseded by
   `../codex/REPLAY.md` (results audit M6): the delay lowers the book in all three windows
   (validation 447 → 423 a session).
3. **The USD target is reachable in size, not in risk-adjusted terms.** About USD 3.8k a session
   on validation is there if the desk runs these rules at their P&L-maximising sizes, but that is
   about 50k DV01 of risk and Sharpe about 1.1: the owner's target asks for USD 3k on USD 3k DV01
   at Sharpe 2-3, about 1 bp a session; the cap book makes 0.15 bp. Breadth of new, independent
   sleeves remains the route to the Sharpe; size is the route to the dollars.

Verdict unchanged: COMBO-1 stays in study. The cap book replaces the fixed-weight book as the
reference combination at USD 3k DV01.
