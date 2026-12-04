# Gemini Deep Research #16 · Combining weak Treasury futures signals (2026-12-03)

Source: Gemini desktop app, Deep Research, report "Combining Weak, Multi-Horizon Signals in a U.S.
Treasury Futures Book" (report card dated 2026-12-03; plan amended by Claude and started 15:12, see
README row 16). Transcribed and summarised by Claude; not quoted at length.
Every figure below is Gemini's and **unverified** unless marked. Gemini's own "illustrative
Monte Carlo" numbers are a simulation it describes, not evidence: we cannot rerun it.

The prompt described six weak sleeves (FOMC window, month-end duration bid, intraday order-flow
fade, auction cycle, post-release momentum, option skew) with annual net Sharpe 0.3-1.0, sparse
events and short histories. No desk cost parameters or private numbers were sent.

## 1. Headline

- Combine with **volatility-normalised equal risk contribution (ERC)** on a **heavily shrunk
  correlation matrix**, **no estimated mean-return weights**, central contract-level netting,
  hard key-rate and parallel DV01 caps, and a pre-registered multiple-testing gate.
- Mean-variance (plug-in or Bayesian-shrunk means) loses out of sample when histories are under
  8-10 years.
- Realistic live outcome: 42-65% of the orthogonal ideal `sqrt(sum SR_i^2)`; for six sleeves of
  0.45-0.85 that is about 0.67-1.05 live.
- Six Treasury contracts are about **1.57 effective independent bets** (Meucci entropy; PCA level
  88.5%, slope 8.5%, curvature 2.1%). Sharpe 2-3 in Treasury futures alone at weekly or slower
  horizons is "structurally constrained"; it needs passive intraday microstructure breadth, curve
  RV, options variance/skew premia, or other sovereign curves.

## 2. Evidence on combination methods

- DeMiguel, Garlappi and Uppal (RFS 2009): no MVO variant beats 1/N out of sample; estimation
  windows of thousands of months needed.
- In low-N, low-signal settings ERC / risk parity (Maillard, Roncalli and Teïletche 2010) or HRP
  (López de Prado 2016) sit between 1/N and minimum variance without inverting noisy means.
- Carver (2019, practitioner) single-dataset futures test: naive Markowitz SR 0.82, shrinkage 0.96,
  bootstrapped MVO 0.97, handcrafting 1.01, equal weight 1.02.
- Gemini's simulation (6 unit-vol sleeves, SR 0.45-0.85, correlation 0.05): Ledoit-Wolf covariance
  with sample means lifts 2-year OOS SR only 0.887 → 0.937; ERC + Ledoit-Wolf gives 1.407. Mean-
  informed rules (Kan-Zhou three-fund, Barroso-Saxena 2022) only pass ERC after 8-10 years.
- Signal-level ("integrated") vs portfolio-level ("mixed") weighting: for a long/short futures book
  they are nearly equal (GSAM 2018 simulation 1.42 vs 1.40) **if trades are netted centrally**.
  Recommended: a hybrid two-stage pipeline (sleeves in risk units → shrunk-ERC weights → one target
  DV01 vector per contract → net orders).

## 3. Covariance with sparse, asynchronous sleeves

- Mark every sleeve at one synchronous cutoff (CME 14:00 CT settlement) and estimate correlations
  on 3-day overlapping or weekly returns (Epps effect makes daily/intraday covariances biased to 0).
- Zero-padded daily series of event sleeves diversify calendar-time variance genuinely, but hide
  **collision risk**: 2-year (97%) and 5-year (74%) auctions fall on days 21-30, colliding with
  month-end; event sleeves all load on the level factor.
- Four-step estimator: Stambaugh (1997) MLE for unequal histories; Higham (2002) nearest
  correlation matrix weighted by overlap; linear shrinkage toward a positive prior ρ0 = 0.10-0.20
  (δ ≈ 0.5), negative pairwise correlations floored at 0 when sizing the diversification multiplier;
  a factor-implied (level/slope/curvature key-rate) covariance floor.

## 4. Why breadth is smaller than the count of signals

- Equicorrelation: `M_eff = M / (1 + (M-1)ρ)`; ρ = 0.20 turns 12 signals into 3.75, 40 into 4.55
  (ceiling 1/ρ = 5).
- Common factor in trade returns (β ≈ 0.9 for duration sleeves) makes naive N_eff overstate breadth
  (Soloviov, working paper).
- Overlapping holdings: AR(1) φ = 0.4 cuts effective breadth to about 43% and inflates naive Sharpe
  about 1.5×.
- Time-varying IC caps Sharpe scaling (Qian and Hua 2004).
- Brandt and Kavajecz (2004): about 80% of order-flow impact across maturities is one common factor.
- Conclusion: a directional book at weekly or slower horizons tops out near **SR 1.0-1.5 live**.

## 5. Haircuts to expect

- Stress correlation spikes (to 0.45 among directional/event sleeves): six-sleeve ERC SR → 0.99.
- Post-publication decay: McLean and Pontiff (2016) −26% statistical, −58% post-publication;
  Suhonen, Lennkh and Perez (2017) median bank alternative-beta Sharpe 1.20 backtest → 0.31 live;
  fixed-income curve strategies more robust but alphas roughly halved.
- Combined with 30% decay: illustrative book 0.67 (42% of ideal).
- Signal-specific (unverified, check before citing): Hillenbrand (2025) 3-day FOMC windows carry the
  pre-2020 decline in 10-year yields; a San Francisco Fed working paper (2026) reports the effect
  became noisier in 2020-2025 (−0.98 bp/day on 10Y inside windows, t −1.78). Lou, Yan and Zhang (2013)
  for auction price pressure.

## 6. Execution

- Shadow ledger per sleeve (un-netted fills for attribution and correlation estimates) plus one
  central netting engine; netting cuts turnover 5-10% in AQR's equity multistyle work.
- Gârleanu and Pedersen (2013) trade partially toward an aim portfolio; slower-decaying signals get
  more weight; +20% net Sharpe on multi-horizon commodity signals.
- ±10% no-trade buffer on slow continuous sleeves (option skew, vol scaling); event entries bypass it.
- CME TAS on ZN/ZB for slow rebalances; ICS spreads (FYT, NOB) when sleeves net across tenors.

## 7. Worked example (Gemini's illustrative numbers)

Six sleeves with SR 0.65/0.75/0.85/0.55/0.60/0.45 → orthogonal ideal 1.60. Steps:
1. Unit calendar volatility per sleeve (active-day vol × sqrt(active fraction)).
2. Weekly correlations at the settlement mark; sample average off-diagonal 0.047; shrink δ = 0.5 to
   ρ0 = 0.10 → 0.073, smallest eigenvalue 0.61 → 0.76.
3. ERC weights 15-19% (largest: the intraday fade, least correlated).
4. Diversification multiplier 1/σ_unit = 2.11 (cap 2.5); active-day DV01 per sleeve; un-capped
   collision 3.8× steady-state DV01, so a hard net parallel DV01 cap at about 1.9× steady state.
5. Ex-ante book SR = DM × weighted SR = 2.11 × 0.649 = **1.37** (85% of ideal; 1/N on the same
   matrix 1.34).
6. Deflated Sharpe audit on four years of daily returns (not read in full).

## 8. Ranked procedure (Gemini's ten steps)

1. One synchronous daily mark per sleeve (shadow ledgers), bottom-up vol target, unit calendar risk.
2. Central contract-level netting; hard key-rate and parallel DV01 caps (1.5-2× steady state).
3. ERC on a conservatively shrunk correlation matrix (ρ0 0.10-0.15), DM capped at 2.5.
4. Pre-registered trial ledger; deflated Sharpe / FDR gate before allocation.
5. CPCV, PBO < 0.25 and SPA on the full candidate family.
6. Re-test contaminated holdouts on other tenors and other sovereign futures.
7. Six-month live shadow incubation with a sequential test before capital.
8. Execution buffering, TAS, ICS spreads.
9. PCA factor floor and an intraday liquidity kill-switch.
10. Add orthogonal breadth (curve flies, options variance premia, passive intraday microstructure,
    G10 curves) before tilting weights by estimated Sharpe.

## Claude's reading for COMBO-1

1. **It confirms the panel result and the method we already use.** COMBO-1 part 1 found near-zero
   correlations among survivors and a four-rule book at dev Sharpe 1.48 / val 0.73. Gemini's live
   expectation of 42-65% of the orthogonal ideal is the right way to read that: our survivors' ideal
   is well under 2, so the combined book will not reach the owner's 2-3 target by weighting alone.
2. **Adopt for COMBO-1 part 2:** equal risk (not Sharpe-tilted) weights; correlations at one daily
   15:00 mark from weekly returns; shrink toward ρ0 = 0.10 and floor negatives at 0 for the
   multiplier; report collision days (month-end × auction × FOMC) separately; charge every leg at the
   USD 3k convention (our public rule, which also ignores netting savings: conservative).
3. **Do not adopt:** Gemini's Monte Carlo numbers as evidence, its DV01-per-sleeve figures (they are
   for a hypothetical USD 100m pod), or the ICS/TAS margin claims without CME documents.
4. **Breadth is the route, as CONCLUSIONS.md already says.** The concrete orthogonal additions it
   names map to our queue: curve RV (CRV-1 rejected, CARRY-1 in study), options variance/skew (VOL-1
   rejected so far), passive intraday microstructure (OFI-1b watch), other sovereigns (no data).
   The 1.57 effective bets across six contracts argues against adding more directional ZN/ZF
   variants of existing ideas.
5. To verify before any citation on the site: Hillenbrand (2025), the SF Fed 2026 working paper, the
   Soloviov tetrachoric and breadth papers, and the GSAM 2018 numbers.
