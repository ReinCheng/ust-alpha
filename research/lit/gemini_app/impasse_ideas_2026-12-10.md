# Gemini Deep Research, 2026-12-10: "Escaping the Systematic Treasury Alpha Plateau"

Gemini desktop app (Deep Research, Neon High), chat "Treasury Alpha Research", report "US Treasury
Systematic Alpha Research", completed 2026-12-10 02:35 New York. Question: our impasse brief
(`research/briefs/impasse_ideas_2026-12-10.md`, sent without desk cost figures). The full report
(about 79,000 characters of text, 683 cited links) stays in the Gemini app; this file is Claude's
faithful condensed record of every section and number, followed by Claude's critique. **Every claim
is unverified** until a study or a citation check confirms it. Several cited items are dated 2026
(working papers, FEDS Notes, market commentary) and need checking before use.

## 1. Gemini's diagnosis of our pattern

- **Multiple testing.** About 3,000 rules over 14 years: with 300-500 effective independent trials the
  expected maximum pure-noise Sharpe is about 0.77-0.82 (0.95 at 3,000), Bonferroni 5% hurdle about
  1.0-1.15 (Bailey and Lopez de Prado deflated Sharpe). A single in-sample Sharpe 1.0 after 500
  effective trials has a deflated Sharpe probability of only 0.75. A stylised simulation (3,000 rules,
  30 themes, 2% true at Sharpe 0.25-0.55) gives an in-sample book of about 2.9 with 7 of 15 picks
  false: our 3.3-3.6 to 0.3-0.45 decay is what selection produces.
- **Autocorrelated states shrink the sample.** Daily market states with AR(1) 0.95-0.995 leave about
  6-65 effective observations in 10 years (N_eff = T(1-phi)/(1+phi)); choosing among 48 cells on that
  is noise fitting. Public clocks are nearly independent events (phi about 0), which is why the clock
  machine held and the state machine did not.
- **Single-path walk-forward** leaks regime persistence; 2019-2024 was one QE-to-tightening cycle.
  Stock-bond correlation flipped (about -0.34 in 2000-2021, about +0.06 in 2022-2025), and the
  FOMC statement-to-press-conference surprise correlation turned negative after March 2022 (Acosta,
  Ajello, Bauer, Loria, Miranda-Agrippino): rules trained on 2010-2021 carry obsolete signs.
- **Winner-take-all selection loses edge.** Seven Treasury futures span about 1.3 effective variance
  dimensions (Litterman-Scheinkman). In a stylised 48-cell simulation, argmax selection realises
  out-of-sample Sharpe 0.17 (wrong or zero cell 42% of the time on clocks, 66% on states);
  positive-part James-Stein / empirical-Bayes shrinkage across cells realises 0.39. Pool cells by
  duration bucket (front ZT/SR3, belly ZF/ZN, long TN/ZB/UB) and shrink (Jensen, Kelly and Pedersen
  2023, hierarchical shrinkage).
- **Validation:** replace single-path walk-forward with combinatorial purged cross-validation (CPCV)
  and reject designs with probability of backtest overfitting (PBO) above 0.30; pre-register search
  budgets so the deflated Sharpe counts every configuration.
- **Cash models were cost-bound because of turnover.** Daily re-ranking of ~350 CUSIPs turns over
  about 65x a year; Garleanu-Pedersen partial adjustment toward an "aim" portfolio (about 12x a year)
  cuts spread drag from about 160-260 to about 30 bp a year and, in their stylised case, lifts net
  Sharpe from 0.2-0.7 to about 1.1; executing cash-panel signals in futures gives 1.4 (stylised).
- **Risk:** volatility targeting helps bonds little as alpha (Man Group; Cederburg et al. 2020), use it
  only to stop high-volatility regimes dominating; neutralise PC1 (level) and PC2 (slope) at the book
  level; stress margins and repo (March 2020 margin hikes 30-100%; GCF-TGCR spread +60 bp then).

## 2. Twelve directions Gemini proposed (its standalone Sharpe priors in brackets)

1. **Option-adjusted cash-futures basis** (0.85-1.30, negative skew): implied repo minus GC minus the
   delivery-option value, long CTD / short futures at quarterly rolls when the wedge exceeds 25-35 bp
   and SOMA holds < 35% of the CTD; de-gross on repo stress (Barth and Kahn; Fleckenstein and Longstaff).
2. **Mechanical 60/40 and target-date rebalancing** (0.55-0.85): a portfolio-weight tracker from ES
   and ZN returns; intra-month threshold breaches (|w - w*| > 1.5-2.5%) predict next-day ZN
   (Harvey, Mazzoleni and Melone 2025, t about 3.1); signed month-end drift orthogonalised to the
   always-long month-end clock.
3. **Quarterly calendar-roll concession** (0.50-0.80): buy the front-back spread below fair value
   (CTD forwards, carry, delivery options) between FND-10 and FND-3, scaled on CTD-switch rolls and
   asset-manager vs leveraged-fund open-interest imbalance.
4. **STIR plumbing** (0.60-0.90): predict quarter-end SOFR-EFFR turns from a Fed net supply-demand
   index (ON RRP, reserves, dealer tri-party, sponsored repo) and trade SR1-ZQ; and a minute-by-minute
   step-function fit of ZQ/SR1/SR3 to FOMC jumps (Heitfield and Park), trading kinks of 1-1.5 bp.
5. **Deferred SOFR convexity-bias curvature** (0.40-0.65): SR3 years 3-5 vs 1-2 slope against the
   cash/futures 2s5s curve, net of a Hull-White convexity term fed by option implied vols.
6. **FOMC and Chair-speech shock decomposition** (0.50-0.75): sign the first 20 minutes by
   (dSR3, dES): pure monetary vs information shock (Jarocinski-Karadi); adaptive statement-to-press-
   conference slope (post-2022 reversal); asymmetric post-event drift; add Chair speeches and
   testimonies as events (Swanson and Jayawickrema).
7. **Asymmetric overnight inventory reversal** (0.45-0.70): after a late-US sell-off (13:30-16:15
   z < -1, no event next day) go long during the Tokyo and London opens; built-in falsification by the
   one-hour shift in the three US/Europe daylight-saving mismatch weeks (Boyarchenko, Larsen, Whelan,
   on E-minis; Adrian et al. on Treasury PTF inventory).
8. **Corporate issuance rate-lock and unwind from EDGAR** (0.40-0.65): FWP/424B5 intensity 08:00-13:30
   (timestamped), long-end flattener 14:00 to next 09:00; earnings-blackout issuance droughts.
9. **2024+ Treasury buybacks** (0.45-0.70): belly compression after long-end buybacks; and a CUSIP
   error-correction liquidity factor traded with Garleanu-Pedersen aiming.
10. **Fed-speak alignment** (0.35-0.55): cosine similarity of each speech to the Chair's latest press
    conference times the 30-minute SR3 move; aligned hawkish -> 2s10s flattener, unaligned hawkish ->
    steepener (Djourelova, Ferroni, Melosi and Villa, "One Fed, Many Voices").
11. **Treasury variance risk premium** (0.35-0.60): HAR-forecast realised variance minus implied
    variance by tenor, cross-tenor 5s30s tilt; pre-FOMC implied skewness (Bauer and Chernov).
12. **MBS convexity regime** (0.35-0.55): refinancing moneyness from the FRED 30-year mortgage rate;
    trend in 2-7 year futures only when near the money, fade otherwise.

## 3. Gemini's ceiling estimate

With Treasuries and STIR only (no options, swaps, foreign bonds or client flow), Sharpe 2-3 is "not
realistically achievable": the realistic ceiling is about **1.2-1.6** for a futures-only book of 6-10
orthogonal sleeves at about 0.5-0.6 each and pairwise correlation 0.1-0.2, and about **1.5-1.9** with
low-turnover cash-futures basis and buyback RV. Multi-strategy platforms reach 2.5-2.8 by stacking
swap-spread and basis balance-sheet rent, selling rates volatility, G10 sovereign breadth, sub-second
microstructure and flow, and many non-rates pods; a leveraged basis book can show a "synthetic" 2-3
that is negatively skewed liquidity risk. Its roadmap: (1) empirical-Bayes shrinkage, CPCV/PBO and
Garleanu-Pedersen turnover control; (2) directions 2, 4, 1, 3, 6, 8 and 9; (3) if 2-3 is required,
unlock G10 futures, cleared SOFR swaps or listed options.

## 4. Claude's critique

- **Already tested here (Gemini did not know):** direction 8 is ISSLOCK-1 (batch 39, rejected by two
  builds: supply days cluster but no price footprint); direction 3 overlaps ROLL-2 and SQZ-1
  (rejected); direction 7 overlaps ONI-1 (rejected by its holdout) and EXEC-1; direction 12 is MBS-1
  (batch 41, rejected), and the FRED mortgage series is not on disk; direction 4's turn leg overlaps
  TURN-1 (batch 27, underpowered); direction 1 overlaps batch 19 basis cards (rejected), and the
  basis is a balance-sheet business with repo and margin risk rather than a futures alpha.
- **Blocked by our rules:** direction 9's buyback leg sits on OPS-1's unrun holdout footprint
  (buyback days from 2024-05-01); it cannot be studied until that holdout runs.
- **Genuinely new and testable on our data:** the method changes (empirical-Bayes shrinkage instead of
  argmax; CPCV/PBO; Garleanu-Pedersen turnover for the cash model); direction 2 (threshold
  rebalancing, a different trigger from REB-1); direction 6 (sign by the SR3/ES pair, Chair speeches
  as events; differs from FOMC-1 H2 and SPK-1/2); direction 10 (alignment, not tone; differs from
  SPTONE-1); direction 11 (variance risk premium as a predictor; VRP-1 was closed only because options
  cannot be traded); direction 5 (convexity curvature; tick costs on SR3 packs to check).
- **The ceiling agrees with ours:** about 1.2-1.6 on this data. Sharpe 2-3 needs instruments or data
  outside the mandate (G10, swaps, options, flow). This should be told to the owner plainly.
- **Numbers to check:** the simulated figures (2.9 book, 0.17 vs 0.39 shrinkage, 1.1-1.4 cash rescue)
  are Gemini's own stylised simulations, not published results.
