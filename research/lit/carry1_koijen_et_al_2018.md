# Koijen, Moskowitz, Pedersen and Vrugt (2018), "Carry": notes for CARRY-1

Claude, 2026-12-03. Pre-registration reading for CARRY-1 (`research/signals/QUEUE_proposal_2026-12-03.md` §15).
No market data was read. Sources were fetched and read in full text, except where marked **unverified**.

- Journal: *JFE* 127(2), 2018, 197-225, DOI 10.1016/j.jfineco.2017.11.002 (https://econpapers.repec.org/RePEc:eee:jfinec:v:127:y:2018:i:2:p:197-225).
- Text read: CBS accepted manuscript (https://research-api.cbs.dk/ws/files/57294842/lasse_heje_pedersen_et_al_carry_acceptedmanuscript.pdf).
  Page numbers below are the manuscript's printed pages, not the JFE pages. Table numbers follow the manuscript.
- Also read: Brooks and Moskowitz, "Yield Curve Premia", draft of July 2017 (https://conference.nber.org/conf_papers/f96333/f96333.pdf).
  Its later publication status is **unverified**.
- Also read: Beekhuizen, Duyvesteyn, Martens and Zomerdijk, "Carry Investing on the Yield Curve", EFMA 2017 version
  (https://www.efmaefm.org/0EFMAMEETINGS/EFMA%20ANNUAL%20MEETINGS/2017-Athens/papers/EFMA2017_0407_fullpaper.pdf).
  It was published in *FAJ* 75(4), 2019, 51-63 (https://econpapers.repec.org/RePEc:taf:ufajxx:v:75:y:2019:i:4:p:51-63). The FAJ text was not read.

## Findings

1. **General definition (§2, p. 7, eqs. 2-5).** Carry is the futures excess return if the spot price does not
   change: C_t = (S_t − F_t)/X_t. Expected return = carry + expected price change. Carry is observable ex ante.
2. **Finite-maturity assets (§2.4, p. 11, eq. 10).** For an asset with τ periods left, C = (S^{τ−1} − F^τ)/F^τ.
   The assumption is that the *maturity-τ−1 yield* stays where it is today. That is the "curve unchanged" assumption,
   and it is what creates roll-down.
3. **Bond carry formula (§2.5, p. 12, eqs. 11-13).**
   - The paper builds synthetic one-month bond futures from zero-coupon yields.
   - Exact: C = (1+y_τ)^τ / [(1+r_f)(1+y_{τ−1})^{τ−1}] − 1 (eq. 11). Equivalently C = (f_{τ−1,τ} − r_f)/(1+r_f), the forward-spot spread (eq. 12).
   - Approximation: C ≈ (y_τ − r_f) − D_mod·(y_{τ−1} − y_τ) (eq. 13), i.e. "slope" plus "roll-down".
   - They compute the exact eq. 11, not the approximation.
   - The period is one month. The risk-free rate is the one-month rate.
4. **Futures vs synthetic (p. 12, footnote 12).** In countries with bond futures, synthetic futures returns correlate
   above 0.95 with actual futures returns. Actual futures were not used, because usually only the front contract is liquid (p. 11).
5. **Duration scaling across US maturities (§2.6, p. 13, eq. 14).**
   - Each bond is backed by capital X = F·D, so returns and carry are both divided by duration.
   - Carry per unit duration is C(X=F)/D. This is equivalent to a DV01-weighted book, measured in yield-like units.
6. **Slope (curve) position (§2.7, p. 13, eq. 15).** The test asset is long the 10-year and short the 2-year, each
   duration-scaled: C_slope = C_10Y/D_10Y − C_2Y/D_2Y. Returns are computed the same way.
7. **Data (§3.1, p. 15).**
   - US Treasury *returns*: CRSP constant-maturity portfolios (1-12, 13-24, 25-36, 37-48, 49-60, 61-120 months), August 1971 to September 2012.
   - US *carry*: Gürkaynak-Sack-Wright (GSW) zero curve.
   - Global level and slope: 10 countries, from November 1983 (US slope) to September 2012.
   - Table 1 Panel B (p. 18) lists the US maturities as 1, 2, 3, 5, 7 and 10 years.
8. **Construction (§3.2, pp. 19-20, eqs. 19-22).**
   - Cross-sectional rank weights, scaled to $1 long and $1 short.
   - Rebalanced monthly on end-of-month "current carry" (carry1m). Carry1-12 is the 12-month average of carry.
9. **US Treasury results, cross-section (Table 2, p. 21). US Treasuries (maturity), carry1m:**
   - Mean 0.46%/yr, SD 0.67%, skew 0.47, kurtosis 10.46, Sharpe 0.68. The equal-weight passive book has Sharpe 0.57.
   - Carry1-12: Sharpe 0.78 (Table 2 Panel C, p. 22).
   - Global 10Y-2Y slope carry: Sharpe 1.03 (by region 0.85, Panel B). Global 10Y level carry: Sharpe 0.52.
   - No t-statistics are printed in Table 2. Own arithmetic: 0.68 × √41.1 years ≈ t 4.4 for US maturities.
10. **US Treasuries take back part of the carry (Table 4, p. 29; text p. 30).**
    - Panel regression r = a_i + b_t + c·C: with both fixed effects, c = 0.45 (t 2.65); with none, c = 0.64 (t 2.14).
    - The two single-fixed-effect rows read 0.60 (t 1.68) and 0.59 (t 4.27). Which row is which effect did not survive text extraction (**unverified**).
    - c < 1 means part of the carry is lost to price moves. For the global 10Y-2Y slope, c = 0.81 (t 4.91) with both effects.
11. **Timing vs cross-section (§3.7, pp. 32-33, eq. 24, Table 6).**
    - Timing weight = sign(C − threshold). The threshold is 0, or the expanding mean of carry.
    - US Treasuries: Sharpe 0.60 against 0, but 0.31 against the expanding mean (skew −1.26, kurtosis 22).
    - Global 10Y-2Y slope timing: Sharpe 0.44 against 0 and 0.46 against the mean.
    - Table 5 (p. 32): for the US maturity carry trade, 99.3% of the cross-sectional fit is static (fixed-effect correlation).
      The time-series correlation of average carry with next-period return is only 9.1%; for global slope it is 5.9%.
    - So most of the US carry premium is a *static* tilt across maturities, not timing.
12. **US slope carry is small and on average negative (Table 1 Panel B, p. 18).** The US 10y-2y duration-scaled slope
    (from November 1983) has mean excess return −0.1%/yr, SD 0.7%, mean carry −0.1%/yr and carry SD 0.1%. Per unit
    of duration, the 2-year usually carries more than the 10-year. A sign-of-carry rule on 2s10s will therefore mostly
    hold the *steepener* (long the 2-year DV01).
13. **Costs (Table 9, p. 37).**
    - US maturities carry1m: turnover 2.5; Sharpe 0.68, 0.63, 0.57 and 0.39 at 0, 1, 2 and 5 half-spreads.
    - US carry1-12: turnover 0.5; Sharpe 0.78 falling to 0.71 at 5 half-spreads.
    - Global slope carry1m: 1.03 falls to 0.55 at 5 half-spreads.
14. **Risk (Tables 10-11, pp. 40-41).**
    - US Treasury carry is the one carry strategy that *hedges* liquidity and volatility risk: volatility-change loading +0.10 (t 2.37) and liquidity −0.29 (t −0.37).
    - Its monthly alpha is 0.94% at 10% volatility (t 5.98).
    - Global slope carry has an LMW downside alpha of 0.79% (t 5.14).
15. **Brooks and Moskowitz (2017 draft).**
    - Carry measure: the term spread over the local 3-month rate. Roll-down is omitted (footnote 8, p. 11); their appendix says it is negligible.
    - Slope carry and momentum are scaled to a constant duration D = 10 (eqs. 5-6, p. 13).
    - Momentum is the **12-month** past duration-neutral return, not 1-month.
    - Data: quarterly zero curves for 7 countries, 1971-2016 (p. 6).
    - Live JPM GBI portfolios (March 1995 to April 2016, Table IX Panel B, p. 28): slope carry 1.5%/yr, t 3.2, Sharpe 0.69.
      The multi-style slope portfolio has Sharpe 0.73. Both are **cross-country**; there is no US-only slope figure.
16. **Beekhuizen et al. (EFMA 2017): US curve carry is weak and depends on the funding rate.**
    - Design: JPM/Datastream maturity buckets 1-3y to 15+y, US from January 1985; rank on carry per duration (eq. 3, p. 7).
    - US Sharpe is **0.11** with 3-month Eurocurrency funding: mean 0.05%/yr = carry 0.45% − yield changes 0.40%, SD 0.47% (Table 3).
    - US Sharpe is **0.52** with 1-month T-bill funding (text, p. 9). The 10-country average Sharpe is 0.68.
    - The 2019 FAJ abstract reports a global information ratio of about 1.0. The FAJ figures were not read: **unverified**.
17. **No published test of a futures-only, DV01-neutral US curve-carry strategy was found.** This means ZT/ZF/ZN/ZB/UB with CTD roll-down.
    An AQR-style practitioner piece (Advisor Perspectives, February 2026) uses "duration-adjusted excess yield plus rolldown"
    for 16 bond futures, but for level, not curve: **unverified**, not read in full.

## Implications for our pre-registration

**Parameters to fix in advance**

- **Signal in yield bp per week, per unit DV01.**
  - Per leg: carry_n ≈ (y_n − r)·Δ/D_n + (y_n − y_{n−Δ}), with Δ = 1/52, from eq. 13 divided by duration.
  - Slope carry = carry(long-end leg) − carry(short-end leg).
  - State whether the exact eq. 11 or this approximation is used.
- **Curve input.** GSW zero yields at each contract's *CTD maturity*, not the nominal tenor: ZT ≈ 1.75-2y, ZF ≈ 4-4.3y, ZN ≈ 6.5-7.5y, ZB ≈ 15-25y, UB ≈ 25y+.
  - Fix the CTD-maturity proxy rule in advance, because we hold no CTD data.
  - Use the curve point-in-time, with the declared publication lag.
- **Funding rate r.** This is the decisive choice (finding 16).
  - For futures, the right rate is the term repo implied to delivery. Use SOFR from April 2018.
  - Before 2018 a proxy must be named in advance (for example the GSW 3-month or a T-bill). We do not hold a pre-2018 repo series: check.
  - Report the T-bill version as a declared sensitivity, not as a second shot.
- **Signal variants, declared in advance:**
  - Rebalance: monthly (paper) and weekly (proposal).
  - Rule: sign-vs-0 *and* sign-vs-expanding-mean (Table 6).
  - Carry: carry1m vs carry1-12 (smoother, cheaper, Sharpe 0.78 in the US).
  - Count every variant as a trial.
- **Universe.** 2s10s (ZT/ZN) and 5s30s (ZF/ZB or UB). Fix one long-end contract (the UB roll history is shorter) and the DV01 convention (same as CRV-1).

**Pitfalls**

- **Expect mostly steepeners.** By finding 12, the per-DV01 carry of the front end usually wins. Illustration with made-up numbers, not data:
  r = 4.0%, y2 = 4.2%, y10 = 4.5%, D2 = 1.9, D10 = 8, and local slope 10 bp/yr at 2y and 4 bp/yr at 10y.
  - 2y carry = 20.5 bp/yr; 10y carry = 10.3 bp/yr.
  - Slope carry ≈ −10 bp/yr, so the rule says steepener.
  - This makes CARRY-1 a near-static steepener and correlates it with level moves through the 2s10s beta to Fed easing.
  - Measure the time-in-steepener share on development data only.
- **The paper's US edge is mostly static cross-section (finding 11).** A two-asset timing rule is the *weak* version (US timing vs mean: Sharpe 0.31). Our single-slope test is closer to that than to the 0.68.
- **Funding sensitivity (finding 16).** The same US curve-carry test runs from Sharpe 0.11 to 0.52 depending on the short rate. Any r choice made after seeing results is p-hacking.
- **Futures carry is not bond carry.**
  - Futures returns are already excess of repo.
  - Carry over a contract's life includes CTD roll-down, convergence of the net basis (the delivery option decays) and the quarterly roll.
  - Using GSW zero carry as the signal is a *proxy*. Footnote 12's 0.95 correlation is for level futures abroad, not for US curve spreads.
- **Fat tails.** US carry kurtosis is 10-22 (Tables 2 and 6). Inversion regimes (2006-07, 2022-24) flip the sign.
- **The proposal's H2 mismatch.** Brooks and Moskowitz use **12-month** duration-neutral momentum, not 1-month. Either cite them for 12-month, or label 1-month as our own variant.

**Expected edge (rough, from the papers; own arithmetic)**

- KMPV US maturity carry: 0.46%/yr per unit duration on each side, i.e. about 46 yield bp a year, or about 0.9 bp a week, per unit DV01 per side, gross. That is cross-section over 6 maturities, 1971-2012.
- Beekhuizen et al., US, 1985-2014: 5 bp a year (Eurocurrency funding).
- A realistic prior for a single US slope timed on carry is **5-25 yield bp a year gross**, which is 0.1-0.5 bp a week.
- At the desk cost (about 0.2 bp per two-leg round trip), this only works with low turnover: carry1-12, a no-trade band, and monthly or slower rebalancing.
- The proposal's "about 10x" is optimistic for the US. Treat 2-5x as the planning case.
