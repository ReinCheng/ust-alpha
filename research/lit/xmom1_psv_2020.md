# Pitkäjärvi, Suominen and Vaittinen (2020), "Cross-asset signals and time series momentum": notes for XMOM-1

Claude, 2026-12-03. Pre-registration reading for XMOM-1 (`research/signals/QUEUE_proposal_2026-12-03.md` §18).
No market data was read.

- Journal: *JFE* 136(1), 2020, 63-85, DOI 10.1016/j.jfineco.2019.02.011 (https://research.vu.nl/en/publications/cross-asset-signals-and-time-series-momentum/).
- First version: SSRN 2891434, December 2016 (https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2891434).

**Full text read on 2026-12-03** (the owner downloaded the ScienceDirect PDF; kept locally, not in the
repository). The section "Verified against the full text" below supersedes the findings where they
differ. The earlier caveat and secondary sources are kept for the record.

## Verified against the full text (JFE 136(1), 63-85)

Corrections to the findings further down:

- The JFE abstract says the XTSMOM Sharpe is **45% higher** than TSMOM (not "over 40%"). Footnote 1:
  annualised gross Sharpe, Jan 1980 to Dec 2016: diversified XTSMOM **0.89**, TSMOM **0.61**,
  buy-and-hold **0.52**.
- XTSMOM beats TSMOM in **19 of 20 countries** (Fig. 6; "all but one"), not 18. It also has the higher
  Sharpe in every decade.
- Sample: monthly, **Jan 1980 to Dec 2016**, MSCI equity and Datastream Benchmark Government Bond total
  return indexes at the **five-year** maturity, 20 developed countries (§2.1). USD returns for the
  portfolios; excess over local one-month rates for country signals.

Confirmed:

- **Rule (§4.2).** Take a long (short) position only when the asset's own past k-month excess return
  and the cross-asset predictor agree. For a **bond** index that means own bond return > 0 **and** the
  same country's equity return < 0 for a long, the mirror for a short; otherwise hold the risk-free
  asset. Excess returns, signs only.
- **Scaling (§4.2).** Because XTSMOM is often flat, its weights are **scaled up each month** so that the
  capital in active positions equals TSMOM's. We must declare our own analogue (a fixed DV01 when
  active is the natural one).
- **No volatility scaling** in the main results (§2.4); the Internet Appendix says vol-scaled results are
  qualitatively similar.
- **Grid (Table 2).** Lookbacks and holds of 1, 3, 6, 9, 12, 24, 36, 48 months. Alpha t-statistics
  over TSMOM, the bond and equity markets and Fama-French-Carhart: 2.07-5.04, all significant. The
  headline is k = 12, h = 1 (t 3.27). Holds longer than one month average overlapping positions.
- **Alpha (Table 3).** 0.54% a month (t 4.32) with factor controls; 0.25% (t 3.16) after also controlling
  for TSMOM. TSMOM is spanned by XTSMOM (alpha −0.02%, t −0.38, Table 4).
- **Futures.** The Internet Appendix reruns both strategies on futures for the five countries of
  Moskowitz et al. (2012): "qualitatively similar" (§2.1, footnote 3). No futures figures in the paper.

**There is no US bond-leg Sharpe or t-statistic in the paper.** Fig. 6 shows US XTSMOM and TSMOM
Sharpes for the US bond and equity legs combined, as a chart only; bond-only results are in the
Internet Appendix, which we do not have. The US-specific sections (5-7) study flows, margin debt and
the economy, not the bond-leg trading result.

**The most useful number for us is Table 1 Panel B** (pooled over 20 countries, monthly bond excess
return by regime, gross):

| regime | index-months | bond return / month | bond Sharpe (annual) |
|---|---:|---:|---:|
| bond +, equity − (XTSMOM long bond) | 1,856 | +0.31% | 0.29 |
| bond −, equity + (XTSMOM short bond) | 1,357 | −0.07% | −0.09 |
| bond +, equity + (flat) | 2,980 | +0.20% | 0.24 |
| bond −, equity − (flat) | 711 | +0.36% | 0.32 |

Reading: past equity returns carry more of the bond signal than past bond returns do. Bonds earned
about 0.32% a month after negative equity years and about 0.11% after positive ones (Panel A); the
own-bond split is 0.24% vs 0.07%. The "flat" bond-down/equity-down regime has the **highest** bond
return. And the short side is weak: in the one regime where XTSMOM shorts bonds, bonds lost only
0.07% a month, in a 1980-2016 bull market. For XMOM-1 this means:

1. The proposal's equity-only rule (H1b: long ZN after a negative 12-month ES return, short after a
   positive one) has at least as much support in Table 1 as the paper's agreement rule; both stay
   declared, and both are counted.
2. A long-only variant (long after negative equity years, flat otherwise) should be declared, since the
   short leg earned almost nothing even in the paper's sample.
3. Most of the paper's 45% gain comes from equity legs and from diversification across 20 countries;
   a single US bond leg should be expected to be weak.

## Findings from secondary sources (2026-12-03, before the full text)

**Original access caveat (before the PDF arrived): the full text could NOT be read.**

- ScienceDirect (bronze open access) returned HTTP 403 to automated and in-app browsers.
- SSRN, Wiley and ResearchGate showed bot-verification pages, which were not bypassed. Claude in Chrome was not connected.
- The Aalto repository copy (https://aaltodoc.aalto.fi/items/24652182-a602-4ea5-ab2e-07a0850d997e) is the thesis summary only.

Below, "verified" means confirmed from the published abstract or from **two independent secondary sources** that describe the
method. **Every page or table reference to the paper itself, and every number not listed as verified, is unverified.**


Sources used:

- (A) The JFE abstract, via Semantic Scholar's API (https://api.semanticscholar.org/graph/v1/paper/DOI:10.1016/j.jfineco.2019.02.011).
- (B) The CXO Advisory summary of the December 2016 SSRN version, 24 January 2017 (https://www.cxoadvisory.com/equity-premium/cross-asset-class-intrinsic-momentum/).
- (C) Pitkäjärvi's doctoral thesis summary, Aalto 2023 (bitstream above).
- (D) Bouyahia, Aalto MSc thesis 2021, supervised by Suominen, which re-implements the rule
  (https://aaltodoc.aalto.fi/server/api/core/bitstreams/6cdbb811-7dee-4a27-bdea-ecf50b9006a4/content), §2.1.2 p. 9 and §5.2.1 p. 38.


1. **Core claim (A, verified).**
   - Past *bond* market returns positively predict future *equity* returns.
   - Past *equity* returns **negatively** predict future *bond* returns.
   - A diversified cross-asset TSMOM (XTSMOM) portfolio has a Sharpe ratio "over 40% higher" than standard TSMOM.
   - (Corrected above: the JFE text says 45%.)
   - The proposed cause is slow-moving capital in bond and equity markets.
2. **Data (B; C confirms "twenty countries").**
   - Monthly total-return indices for equities and **constant 5-year-maturity government bond indices** in 20 developed countries.
   - Excess over 1-month US T-bills. The SSRN 2016 sample is January 1980 to December 2015.
   - The JFE sample end is **unverified**. Indices, not futures.
3. **The bond-leg rule (B explicit; D describes the matching equity-leg rule; the paper's wording is unverified).** For each country, each month:
   - **long the bond if its own past return is positive AND the equity past return is negative**;
   - **short if bond past return < 0 AND equity past return > 0**;
   - **flat when the two signs agree.**
   - The equity leg mirrors this: long if both are positive, short if both are negative.
   - So the bond position needs *own-bond momentum and the cross-asset signal to agree*. The equity signal alone does not set it.
   - Past returns are cumulative excess returns: sign(P_t/P_{t−12} − 1 − r_f), per D eq. 1, p. 24.
4. **Lookback and holding (B; D).**
   - Main specification: **12-month lookback, 1-month hold**, rebalanced monthly. Longer holds use overlapping positions averaged.
   - Grid tested: lookbacks and holds of 1, 3, 6, 9, 12, 24, 36 and 48 months. The "diversified" portfolio averages across countries and across lookback/hold pairs (B).
   - C and D's summaries of the paper both say "past twelve months".
5. **Weighting (D, p. 9; unverified in the paper).** The main portfolios are *not* volatility-scaled, to isolate the momentum effect. D reports that results "remained consistent" with volatility scaling. B's comparison chart scales each portfolio to 10% volatility only after the fact.
6. **Results (B; numbers unverified).**
   - XTSMOM beats TSMOM on gross Sharpe ratio in **18 of 20** countries (B; the JFE text says 19 of 20).
   - For the **US** (and UK, Canada) the improvement is "modest". For Japan there is none.
   - XTSMOM has significant alpha after controlling for TSMOM and standard factors, and TSMOM and cross-sectional momentum do not span it (D, p. 9).
   - Lag regressions show continuation for the first 12 months and reversal at longer lags (B).
   - **No US bond-leg Sharpe or t-statistic could be found in any accessible source: unverified.**
7. **Robustness claims (D, p. 9; B; unverified in the paper).**
   - Holds across lookback/holding pairs.
   - A "smile": XTSMOM earns more in up markets, TSMOM more in down markets.
   - The slow-moving-capital evidence uses flow proxies: past returns predict future demand changes (C).
   - Past bond and equity returns also predict real activity over the next 12 months (C).
8. **Critiques and replications.**
   - Pitkäjärvi, "Decomposing Cross-Asset Time Series Momentum" (SSRN 3714611, 2020; abstract read via Semantic Scholar):
     - 71-79% of the XTSMOM-minus-TSMOM return is *market timing*.
     - He argues that neither the Goyal-Jegadeesh (2018) net-long critique nor Huang, Li, Wang and Zhou, "Time series momentum: Is it there?" (*JFE* 135(3), 2020, 774-794) applies.
     - This is by the paper's own first author, so it is not independent.
   - Ahn, Hambusch and Hong, *JRFM* 19(1), 2026 (abstract read): overlapping-return constructions mechanically inflate measured TSMOM strength. This is relevant to the 12-month overlapping signal and to any multi-hold averaging.
   - No independent out-of-sample (post-2016) replication of the *bond leg* was found.
   - Follow-ups use other assets: crude-oil volatility to equities (*JBF* 2022), industrial metals (Xu et al., *Accounting & Finance* 65(3), 2025), China stocks and bonds (2026).
   - CXO's caveats (B): gross of costs; indices, not tradables; tests partly in-sample; the sample is a 35-year bond bull market.

## Implications for our pre-registration

**Parameters to fix in advance**

- **Primary rule = the paper's bond leg exactly (H1).** At a fixed monthly date:
  - long ZN if ZN's 12-month excess return > 0 and ES's 12-month excess return < 0;
  - short ZN in the mirror case;
  - flat otherwise.
  - Futures returns are already excess, so use roll-adjusted ZN and ES total returns and no T-bill subtraction. Declare the roll-adjustment method.
- **The proposal's rule is a different hypothesis (H1b, declared as such).** Its rule is short ZN if ES 12m > 0, long if ES 12m < 0, ignoring ZN's own sign. It matches the predictive-regression finding (past equity returns predict bond returns negatively), not the XTSMOM portfolio.
  - Run both, and count both.
  - H2 (does cross-asset add to own TSMOM?) is then the comparison H1 vs ZN-only TSMOM, which is the paper's headline.
- **Instrument.** The paper uses a 5-year constant-maturity index, so **ZF is the closest match**. Declare ZF or ZN as primary, the other as a variant.
- **Lookback and hold.** 12 months and 1 month primary. Declare 1-month as a variant and count it.
  - Weekly rebalancing of a 12-month signal adds turnover with no support in the paper. Prefer monthly.
  - Pick a **mid-month** rebalance day so EOM-1 flows are not mixed in.
- **Sizing.** Unscaled (paper) vs a declared volatility target. Pick one as primary.

**Pitfalls**

- **The agreement filter can make H1 flat most of the time.** When stocks and bonds rally together (falling yields with rising equities), their 12-month signs agree and the bond leg is out.
  - If the 2023-2026 holdout has mostly same-sign 12-month returns, H1 will have very few active months.
  - Pre-declare a minimum-active-months rule and the verdict if it is not met: inconclusive, not reject.
- **Very low breadth.** About one US time series, with signal flips a few times a year. The holdout has about 44 monthly holds, most of them overlapping in information. Expected holdout t is well under 1 even if the effect is real; the proposal says the same.
- **US is the weak case.** The improvement over TSMOM is "modest" in the US (B). Most of the 40% Sharpe gain is from diversification across 20 countries, which we cannot replicate.
- **Regime.** The paper's sample is 1980-2015. Do not tune the lookback on 2010-2022.
- **Overlap with our other studies.**
  - REB-1 (1-day, opposite sign) and TSM-1 (own-bond momentum, correlated with H1 by construction, since H1 requires own-bond momentum).
  - Measure the correlation with TSM-1 before any combination.

**Expected edge per trade (own arithmetic; the paper does not give a US bond-leg figure)**

- Assume a US bond-leg Sharpe of 0.2-0.4 (a prior, not from the paper) and a 5-10-year yield volatility of about 20-25 bp a month.
- Expected gain ≈ 0.3/√12 × 22 ≈ **1-2.5 yield bp per active one-month hold**, against about 0.1 bp of desk cost per ZN round trip.
- Cost is not the binding constraint; statistical power is.
