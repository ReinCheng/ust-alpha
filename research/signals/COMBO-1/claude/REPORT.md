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
