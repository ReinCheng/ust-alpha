> Source: Codex worker run runs/20261127-211250_factor-spec (GPT-6). Implementation spec, not evidence; validate every factor with ust-alpha-research.

# Intraday US Treasury factor specification

**59 factors** covering 5-, 10-, 15-, and 30-minute horizons. The specification includes 49 directional signals and 10 conditioners. Expected signs are research hypotheses for the stated targets. True CTD, implied-repo, and auction-tail factors have explicit data gates. The OTR cash–futures proxies and scheduled auction factors use the stated feeds.

## 1. Instruments, clocks, and canonical targets

### Instrument identifiers

The futures aliases used below map to CME Globex as follows. Under `F`, each root is a separate instrument. `C2`, `C3`, `C5`, `C7`, `C10`, `C20`, and `C30` denote the BrokerTec OTR nominal Treasury benchmarks. `TWE`, `US`, and `WN` remain separate roots. CME quotes TU and 3Y at $2,000 per price point per contract and the other six at $1,000. Store futures prices as decimal points and read outright tick sizes from point-in-time contract metadata. [CME Treasury futures contract conventions](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)

| Research alias | CME Globex |
|---|---|
| TU | ZT |
| 3Y | Z3N |
| FV | ZF |
| TY | ZN |
| TN / UXY | TN |
| TWE | TWE |
| US | ZB |
| WN | UB |

### Clock and eligible observations

- Store exchange and receive timestamps in UTC. Use `America/New_York` for session and calendar logic. Default decisions occur on each whole minute in **08:00–16:00 ET**, clipped to the intersection of required venue sessions and holiday schedules. Event factors use the stated event-relative second. Minute or second refers to the decision grid, even when a feature uses ticks.
- At a cut `s`, use data received strictly before `s` and source-timestamped before `s`. Use the last valid two-sided mid. Maximum quote ages are 5 seconds for futures and USDJPY and 10 seconds for cash yields. An authoritative snapshot of an unchanged live book can refresh the observation. Repeated vendor copies of an old mark inherit its original timestamp. Reject crossed books, sequence gaps affecting the calculation, and venue halts. Align markets using backward as-of joins.
- Windows are `[a,b)`. Point changes require valid endpoints and a single continuous session and instrument identity. Window statistics require at least 80% of scheduled samples or return pairs and an intact feed for any trade or book-event sums. A verified no-trade period has zero volume. A volume ratio with zero denominator is missing. An invalid feature or label is null.
- For continuous factors, suppress signals when the formation or holding interval intersects a **known** blackout. Use `[e−5m,e+10m)` for designated US releases and competitive auction closes, and `[e−5m,e+60m)` for FOMC statements and press conferences. The macro set is CPI, Employment Situation, Personal Income and Outlays, PPI, retail sales, advance GDP, and ISM manufacturing and services. Event factors can use their own event window. Apply blackout rules for other known events, except that the dedicated FOMC press factor can use its associated statement window. Keep unscheduled shocks in simulated live labels and tag them for reporting.
- Use the active contract and actual cash CUSIP for each leg. Resolve the OTR identity from the feed or a point-in-time venue benchmark map. Cash windows with unresolved identity are ineligible. Use the same contract or CUSIP throughout a label. Suppress windows crossing a venue break, roll, cash benchmark change, or early close. Horizons are elapsed wall-clock time within the eligible segment.

### Roll adjustment and DV01

For each Treasury futures root, compare current and next quarterly **outright** volume over completed CME sessions. Roll at the next session open after next-contract volume exceeds current-contract volume for two consecutive completed sessions, or at the start of the session five exchange business days before the earlier applicable first-notice or last-trade date, whichever comes first. Use dates known at the time. Commit to the roll once triggered. Count unique outright trades and omit separately reported calendar-spread trades.

For a continuous price series, apply a forward-only additive offset at the roll. At the first valid synchronous old/new mark `b` at or after the switch, set `offset_new = offset_old + mid_old(b) − mid_new(b)`. Publish the new series from `b` onward and keep the earlier history as published. Use raw contract mids for P&L, basis, and old/new comparisons. The offset cancels in same-contract returns.

Freeze positive risk estimates for the session using information through the prior session. For a cash security, let `d_c = [P(y−0.5bp)−P(y+0.5bp)]` in price points per $100 par per bp, using its coupon schedule and settlement convention. Where basket data are supplied, use the prior-session CTD and `D_f = multiplier_f × d_CTD / CF_CTD` in dollars per bp per contract. Store the risk estimate and CTD identifiers separately from intraday daily-contract selection. Treasury pricing and CME conversion factors follow the security and delivery-month conventions. [Treasury pricing rules](https://www.treasurydirect.gov/files/laws-and-regulations/auction-regulations-uoc/31-cfr-part-356.pdf), [CME conversion factors](https://www.cmegroup.com/trading/interest-rates/us-treasury-futures-conversion-factor-lookup-tables.html)

**Quote-only risk mode.** With the stated feeds, estimate futures DV01 from a contract-specific OLS regression with an intercept over the previous 20 completed research sessions. Regress nonoverlapping 1-minute raw futures point changes on the corresponding price-direction cash change in bp. Use synchronized eligible rows, omit blackouts, and require at least 500 pairs and a strictly positive slope. Set `D_f = multiplier_f × slope`. Use these risk proxies in root order:

| Futures | Cash risk proxy |
|---|---|
| TU, 3Y, FV, TY, TN, TWE, WN | C2, C3, C5, C7, C10, C20, C30, respectively |
| US | Equal-weight price-direction changes of C10 and C20 |

The proxy absorbs benchmark beta and can vary with the delivery basket and market regime. Record `risk_mode` on every observation. Fit and evaluate proxy-risk and CTD-risk labels as distinct series. For cash yields alone, use the first-order price return `−Δy_bp`. Cash dollar sizing and exact cash P&L require security terms.

### Target equation

At decision `t`, use entry cut `a=t+1s` and exit cut `b=t+H+1s`, with `H ∈ {5m,10m,15m,30m}`. The one-second offset is a fixed research latency assumption.

Define price-direction changes in bp:

\[
R_f(a,b)=\frac{M_f\,[m_f(b)-m_f(a)]}{D_f},
\qquad R_c(a,b)=-[y_{c,\mathrm{bp}}(b)-y_{c,\mathrm{bp}}(a)].
\]

With cash security terms, exact cash mode uses `[P(y_b)−P(y_a)]/d_c` with both marks priced on the same settlement basis and `d_c` frozen for the session. Positive `R` means long duration earned positive mark-to-market P&L. For signed DV01 weights `w` fixed at decision time:

\[
Y(w,H)=\frac{\sum_i w_iR_i(a,b)}{\max(1,\tfrac12\sum_i |w_i|)}.
\]

This gives one outright unit for `O(i)` and one unit of one-sided DV01 for balanced curves and flies. For dollar sizing, use leg units proportional to `w_i/D_i` before contract rounding. All listed targets are **mid-mark returns**. Futures executable validation uses entry and exit bid/ask, depth and fees. Cash and basis executable validation requires cash bid/ask and, where relevant, funding and borrow. Missing executable fields leave the corresponding strategy at the mark-research stage.

| Notation | Signed DV01 weights |
|---|---|
| `O(i)` | `+1` in `i` |
| `S(i,j)` | `+1` in `i`, `−1` in `j` |
| `Fly(a,b,c)` | `−(c−b)/(c−a), +1, −(b−a)/(c−a)` on the three cash tenors |
| `FlyPC(a,b,c)` | Belly `+1`. Solve the two wing weights for zero loading on cash PCs 1 and 2. |
| `A(n)` | `Fly` using the immediately adjacent cash tenors around auction tenor `n`. At endpoints use `S(C2,C3)` or `S(C30,C20)`. |
| `B(c,f)` | `S(c,f)`, positive for long cash and short futures |

For example, positive `Y(S(C2,C10),H)` is a steepening return. Positive `Y(Fly(2,5,10),H)` is belly outperformance.

## 2. Feature normalization and notation

**Continuous robust z-score.** `Z(x)` uses the preceding 60 completed eligible research sessions for the same factor, instrument or structure, risk mode, and decision grid. Pool historical minute decisions within ±15 minutes of the current ET clock time. Require 200 finite values from at least 20 sessions. Fit the median and MAD to this pool and use:

\[
Z(x)=\operatorname{clip}\left(
\frac{x-\operatorname{median}(x_{\rm hist})}
{\max(1.4826\,\operatorname{MAD}(x_{\rm hist}),10^{-8})},-5,5\right).
\]

Use the floor in input units. Use 0.01 bp for bp-valued continuous features. Compute statistics from historical factor values available at their original decision cuts. For gated continuous signals, fit the z-score to the underlying statistic where it is defined, then apply the signal gate. Keep distinct populations for any documented source variants.

**Event robust z-score.** `ZE(x)` uses the same median/MAD/clipping rule over the most recent 60 earlier occurrences of the same release series or event type, anchor, target, and, for auctions, tenor. Require 15 occurrences. Use a `10⁻⁸` floor in the reported statistic's units or 0.01 bp for a price response. Use the first-published value and the last consensus snapshot timestamped before the scheduled release. If the historical feed cannot establish when the actual became available, omit the numerical surprise factor. Scheduled-close auction features remain available with the auction calendar.

**Seasonal prior.** `Prior(P)` takes the target labels in historical pool `P`. Clip each label to the pool median ± five times `max(1.4826×MAD,0.02bp)`. Divide the sum of clipped labels by `n+10`. `Scale(P)` is that same floored MAD scale. Use only labels whose exit cut preceded the current session and apply the standard label eligibility rules. `clip5` clips to `[-5,5]`. Indicator and bounded raw features explicitly specify their own scaling.

**Formula notation**

- `r(i,L)=R_i(t−L,t)`. `r(w,L)=Σw_i r(i,L)/max(1,Σ|w_i|/2)`. Use explicit start/end cuts where shown. `g(w,s)=−Σw_i y_i,bp(s)/max(1,Σ|w_i|/2)` for cash structures.
- `Dev(w,L)=g(w,t)−mean(g(w,t−1m),...,g(w,t−L))` for integer-minute `L`. Use the current structure weights for every term and the common cash identity within the window.
- `V_i(L)=Σq` and `I_i(L)=Σh q/Σq` over trades in the last `L`; `h=+1` for buyer aggression and `−1` for seller aggression. `bid_k`, `ask_k` are prices, `qb_k`, `qa_k` are displayed sizes, `tick_i` is in points, and `tickbp_i=multiplier_i×tick_i/D_i`. Book aggregates use 1-second samples.
- `X_j(L)=10⁴ log(m_j(t)/m_j(t−L))` for ES, NQ, USDJPY, and FGBL. A positive USDJPY move means dollar appreciation against the yen. Freeze external futures contract choices at the research-session start. For ES, NQ and FGBL, select the nearest of the two most liquid unexpired quarterly contracts by prior-session outright volume if volumes tie, otherwise select the higher-volume contract of the nearest two unexpired quarterly contracts. Use same-contract changes within windows and the actual Eurex overlap for FGBL. `S_k(L)=100×[SR3_k(t)−SR3_k(t−L)]` in bp, with `k` counting consecutive quarterly reference periods starting at the first period whose start is strictly after the research date. Hold those selections throughout the session. SR3 is quoted as 100 minus the reference rate. [Eurex Euro-Bund contract specifications](https://www.eurex.com/ex-en/Euro-Bund-Futures-2655736), [CME Three-Month SOFR specifications](https://www.cmegroup.com/markets/interest-rates/stirs/three-month-sofr/specs)
- `beta(i|j)` is the OLS slope with intercept of simultaneous 1-minute changes in dependent series `i` on moves in driver `j`. Use the previous 20 completed sessions, at least 500 complete eligible pairs, and available venue overlap. Use the same units for fitting and the feature. A catch-up gap is missing when its fitted slope is nonpositive. `U(x)=1` if the condition `x` holds, otherwise `0`.
- For PCA, fit the covariance of synchronized, nonoverlapping 5-minute cash changes in bp across `[C2,C3,C5,C7,C10,C20,C30]`, using the previous 40 completed sessions and at least 600 eligible rows. `V3` is the matrix of the first three unit eigenvectors. Freeze it for the session. For `FlyPC`, reject a two-wing loading matrix with condition number above 20 or either absolute wing weight above 3.
- In YAML, a root `i ∈ F` expands to eight features, each normalized and modeled separately. `expected_sign` is the slope hypothesis for the named positive-position target, conditional on eligibility. For gates, `null` means no directional sign.

## 3. Directional factors

### Order flow and microstructure

For snapshot OFI, with `s′=s−1s`, define:

\[
e_s=\mathbf1_{bid_s\ge bid_{s'}}qb_s
-\mathbf1_{bid_s\le bid_{s'}}qb_{s'}
-\mathbf1_{ask_s\le ask_{s'}}qa_s
+\mathbf1_{ask_s\ge ask_{s'}}qa_{s'}.
\]

Here prices and sizes are level 1. Include a pair only when both snapshots are valid. The L2 sums below use verified displayed size. A confirmed empty level contributes zero.

```yaml
- name: l1_microprice_pressure
  family: order_flow_microstructure
  formula: "Z(mean_15s((ask_1*qb_1 + bid_1*qa_1)/(qb_1+qa_1)/tick_i - mid/tick_i))"
  inputs: [futures_l1]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: positive
  economic_rationale: "The larger inside queue can favor a price move toward the thinner side."
  known_pitfalls: "Fleeting quotes, implied depth, and thin books can dominate."
  tradable_as: outright

- name: weighted_ten_level_imbalance
  family: order_flow_microstructure
  formula: "Z(mean_30s(sum_k=1..10((qb_k-qa_k)/k) / sum_k=1..10((qb_k+qa_k)/k)))"
  inputs: [futures_l2]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: positive
  economic_rationale: "Near-book and deeper liquidity asymmetry can persist through several executions."
  known_pitfalls: "Displayed orders can disappear. Level ranks shift as the best price moves."
  tradable_as: outright

- name: snapshot_ofi_60s
  family: order_flow_microstructure
  formula: "Z(sum_60s(e_s) / mean_60s((qb_1+qa_1)/2))"
  inputs: [futures_l1_1s]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: positive
  economic_rationale: "Bid additions and ask depletion identify demand arriving at the touch."
  known_pitfalls: "One-second snapshots net intermediate events. Fit snapshot and tick variants separately."
  tradable_as: outright

- name: aggressive_volume_imbalance_60s
  family: order_flow_microstructure
  formula: "Z(I_i(60s))"
  inputs: [futures_trades, aggressor_side, trade_size]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: positive
  economic_rationale: "Persistent marketable demand can outlast the observation window."
  known_pitfalls: "Check trade deduplication and spread-leg classification, especially near rolls."
  tradable_as: outright

- name: persistent_aggressor_flow
  family: order_flow_microstructure
  formula: "Z(sign(I0)*min(abs(I0),abs(I1))*U(I0*I1>0)); I0=I on [t-60s,t); I1=I on [t-120s,t-60s)"
  inputs: [futures_trades, aggressor_side, trade_size]
  sample_freq: 1m
  target: "Y(O(i),10m), i in F"
  expected_sign: positive
  economic_rationale: "Consecutive same-sided slices are consistent with order splitting."
  known_pitfalls: "A single parent order can dominate both windows and bias apparent sample size."
  tradable_as: outright

- name: large_print_imbalance
  family: order_flow_microstructure
  formula: "Z(sum_120s(h*q*U(q>=Q90))/sum_120s(q*U(q>=Q90))); Q90 is the empirical 90th percentile of trade size for this root in the prior 20 sessions within ±15m of decision time, with at least 200 prints"
  inputs: [futures_trades, aggressor_side, trade_size]
  sample_freq: 1m
  target: "Y(O(i),10m), i in F"
  expected_sign: positive
  economic_rationale: "Unusually large marketable clips can reveal time-sensitive demand."
  known_pitfalls: "Vendor aggregation and block reporting can change the trade-size distribution."
  tradable_as: outright

- name: absorbed_aggressive_flow
  family: order_flow_microstructure
  formula: "Z(I_i(120s)) if abs(I_i(120s))>=0.40 and abs(r(i,120s))<=tickbp_i; missing otherwise"
  inputs: [futures_trades, aggressor_side, trade_size, futures_l1, futures_dv01]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: negative
  economic_rationale: "Substantial one-sided aggression with little price movement can signal resilient passive supply."
  known_pitfalls: "A large order still in progress can break through the absorbing queue. Stale mids create false absorption."
  tradable_as: outright

- name: aggressive_execution_distance
  family: order_flow_microstructure
  formula: "Z(sum_60s(h*q*max(0,h*(trade_price-pretrade_mid)/tick_i))/sum_60s(q))"
  inputs: [futures_trades, aggressor_side, trade_size, futures_l1, tick_size]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: positive
  economic_rationale: "One-sided executions far from the preceding mid reveal urgency and consumed liquidity."
  known_pitfalls: "Join the immediately preceding valid quote by sequence. With 1s data use the last completed pre-trade second and normalize the variant separately."
  tradable_as: outright
```

### Multiscale momentum and reversal

```yaml
- name: momentum_1m
  family: momentum_reversal
  formula: "Z(r(i,1m))"
  inputs: [futures_mid, futures_dv01]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: positive
  economic_rationale: "Short information and execution waves can continue beyond the first minute."
  known_pitfalls: "Delayed venue marks and single-tick changes can account for apparent continuation."
  tradable_as: outright

- name: momentum_5m
  family: momentum_reversal
  formula: "Z(r(i,5m))"
  inputs: [futures_mid, futures_dv01]
  sample_freq: 1m
  target: "Y(O(i),10m), i in F"
  expected_sign: positive
  economic_rationale: "Large risk transfers and discretionary repricing can take several minutes."
  known_pitfalls: "Overlapping lookbacks and labels inflate naive significance."
  tradable_as: outright

- name: momentum_15m
  family: momentum_reversal
  formula: "Z(r(i,15m))"
  inputs: [futures_mid, futures_dv01]
  sample_freq: 1m
  target: "Y(O(i),15m), i in F"
  expected_sign: positive
  economic_rationale: "Persistent rates repricing can extend across multiple liquidity cycles."
  known_pitfalls: "An omitted event can dominate the estimate and change its sign."
  tradable_as: outright

- name: cash_momentum_30m
  family: momentum_reversal
  formula: "Z(r(i,30m))"
  inputs: [brokertec_otr_yields, otr_identity]
  sample_freq: 1m
  target: "Y(O(i),30m), i in {C2,C3,C5,C7,C10,C20,C30}"
  expected_sign: positive
  economic_rationale: "Cash-sector demand and dealer inventory adjustment can propagate slowly."
  known_pitfalls: "Use venue freshness checks and point-in-time OTR identity. Cash execution costs are unobserved."
  tradable_as: outright

- name: quiet_market_pop_reversal
  family: momentum_reversal
  formula: "Z(r(i,30s)) if abs(I_i(30s))<=0.20 and median_30s((ask_1-bid_1)/tick_i)<=1; missing otherwise"
  inputs: [futures_l1, futures_dv01, futures_trades, aggressor_side]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: negative
  economic_rationale: "A price pop amid balanced trades and tight spreads can be transient."
  known_pitfalls: "Small print counts can create a misleading balanced-flow reading."
  tradable_as: outright

- name: momentum_acceleration
  family: momentum_reversal
  formula: "Z(r(i,5m)-R_i(t-20m,t-5m)/3)"
  inputs: [futures_mid, futures_dv01]
  sample_freq: 1m
  target: "Y(O(i),10m), i in F"
  expected_sign: positive
  economic_rationale: "A change in price velocity can detect a newly active intraday driver."
  known_pitfalls: "The signal also becomes positive when an earlier selloff stalls. Evaluate both cases."
  tradable_as: outright

- name: trade_vwap_dislocation
  family: momentum_reversal
  formula: "Z(multiplier_i*(mid(t)-sum_5m(q*trade_price)/sum_5m(q))/D_i) if abs(I_i(5m))<=0.25; missing otherwise"
  inputs: [futures_mid, futures_trades, trade_size, aggressor_side, futures_dv01]
  sample_freq: 1m
  target: "Y(O(i),5m), i in F"
  expected_sign: negative
  economic_rationale: "With balanced flow, displacement from recently traded prices can reflect temporary liquidity pressure."
  known_pitfalls: "A thin or stale VWAP remains far from fair value after genuine repricing."
  tradable_as: outright
```

### Cross-asset lead–lag

```yaml
- name: es_risk_rotation
  family: cross_asset_lead_lag
  formula: "Z(X_ES(2m))"
  inputs: [es_mid]
  sample_freq: 1m
  target: "Y(O(TY),5m)"
  expected_sign: "Negative in flight-to-quality regimes; estimate the sign by regime."
  economic_rationale: "Rising equity prices can reduce demand for Treasury duration during risk rotation."
  known_pitfalls: "Inflation and policy shocks can make equities and Treasuries move in the same price direction."
  tradable_as: outright

- name: nq_equity_specific_move
  family: cross_asset_lead_lag
  formula: "Z(X_NQ(3m)-beta(NQ|ES)*X_ES(3m))"
  inputs: [nq_mid, es_mid]
  sample_freq: 1m
  target: "Y(O(TN),10m)"
  expected_sign: "Negative under a growth or risk-on interpretation; regime-dependent."
  economic_rationale: "Growth-sensitive equity leadership can transmit to long-duration rates."
  known_pitfalls: "Mega-cap news and reverse causality from rates can dominate the residual."
  tradable_as: outright

- name: usdjpy_duration_lead
  family: cross_asset_lead_lag
  formula: "Z(X_USDJPY(3m))"
  inputs: [usdjpy_mid]
  sample_freq: 1m
  target: "Y(O(TN),10m)"
  expected_sign: "Negative in US-rate-differential regimes."
  economic_rationale: "A dollar rally against the yen can reflect higher US yields before Treasury quotes fully adjust."
  known_pitfalls: "BoJ news, intervention, and yen-funded position unwinds change the interpretation."
  tradable_as: outright

- name: bund_tn_catchup
  family: cross_asset_lead_lag
  formula: "Z(beta(TN|FGBL)*X_FGBL(5m)-r(TN,5m))"
  inputs: [fgbl_mid, tn_mid, tn_dv01]
  sample_freq: 1m
  target: "Y(O(TN),10m)"
  expected_sign: positive
  economic_rationale: "Global duration shocks can reach the Bund before the comparable US segment catches up."
  known_pitfalls: "Use simultaneous venue hours and roll-safe marks. Euro-specific shocks create false gaps."
  tradable_as: outright

- name: sofr_front_tu_catchup
  family: cross_asset_lead_lag
  formula: "Z(beta(TU|SR3_2)*S_2(2m)-r(TU,2m))"
  inputs: [sr3_2_mid, tu_mid, tu_dv01]
  sample_freq: 1m
  target: "Y(O(TU),5m)"
  expected_sign: positive
  economic_rationale: "The policy path can reprice in SOFR futures before front-end Treasury futures fully follow."
  known_pitfalls: "Quarter changes and stale SR3 marks can create gaps. Treasury and SOFR spreads can also reprice."
  tradable_as: outright

- name: sofr_policy_slope_lead
  family: cross_asset_lead_lag
  formula: "Z(S_1(5m)-S_4(5m))"
  inputs: [sr3_1_mid, sr3_4_mid]
  sample_freq: 1m
  target: "Y(S(TU,FV),15m)"
  expected_sign: positive
  economic_rationale: "Easing priced more strongly in nearby quarters can favor TU on a DV01-matched basis."
  known_pitfalls: "Quarter-end funding expectations and differing market liquidity can dominate the calendar move."
  tradable_as: curve
```

### Cross-tenor lead–lag

For the long-end driver, `L_end(L)=[r(US,L)+r(WN,L)]/2`. Fit its beta from the same equal-weight 1-minute driver. For all catch-up factors, the beta regression uses the lagging target as the dependent series.

```yaml
- name: tu_to_3y_catchup
  family: cross_tenor_lead_lag
  formula: "Z(beta(3Y|TU)*r(TU,2m)-r(3Y,2m))"
  inputs: [tu_mid, 3y_mid, futures_dv01]
  sample_freq: 1m
  target: "Y(O(3Y),5m)"
  expected_sign: positive
  economic_rationale: "The more active front-end contract can lead price discovery in the adjacent tenor."
  known_pitfalls: "Infrequent 3Y quote updates can turn this into a stale-mark effect."
  tradable_as: outright

- name: ty_to_tn_catchup
  family: cross_tenor_lead_lag
  formula: "Z(beta(TN|TY)*r(TY,2m)-r(TN,2m))"
  inputs: [ty_mid, tn_mid, futures_dv01]
  sample_freq: 1m
  target: "Y(O(TN),5m)"
  expected_sign: positive
  economic_rationale: "TY can absorb information before TN adjusts to the common duration shock."
  known_pitfalls: "The roots carry different curve exposures, which can change at CTD switches."
  tradable_as: outright

- name: tn_to_cash_10y_catchup
  family: cross_tenor_lead_lag
  formula: "Z(beta(C10|TN)*r(TN,2m)-r(C10,2m))"
  inputs: [tn_mid, tn_dv01, brokertec_otr_10y]
  sample_freq: 1m
  target: "Y(O(C10),5m)"
  expected_sign: positive
  economic_rationale: "Futures can provide faster price discovery than the adjacent cash benchmark."
  known_pitfalls: "Venue latency, stale yields, and cash execution spreads can absorb the apparent edge."
  tradable_as: outright

- name: cash_5y_to_7y_catchup
  family: cross_tenor_lead_lag
  formula: "Z(beta(C7|C5)*r(C5,3m)-r(C7,3m))"
  inputs: [brokertec_otr_5y, brokertec_otr_7y]
  sample_freq: 1m
  target: "Y(O(C7),10m)"
  expected_sign: positive
  economic_rationale: "The more active 5-year benchmark can lead repricing in the intermediate sector."
  known_pitfalls: "A 7-year auction or CUSIP change creates a tenor-specific move."
  tradable_as: outright

- name: long_bond_complex_to_twe
  family: cross_tenor_lead_lag
  formula: "Z(beta(TWE|L_end)*L_end(5m)-r(TWE,5m))"
  inputs: [us_mid, wn_mid, twe_mid, futures_dv01]
  sample_freq: 1m
  target: "Y(O(TWE),15m)"
  expected_sign: positive
  economic_rationale: "Broad long-end demand can reach TWE after repricing in US and WN."
  known_pitfalls: "Thin TWE liquidity and 20-year supply shocks can leave a persistent gap."
  tradable_as: outright
```

### Macro releases, auctions, and FOMC

`e` is the scheduled event time, rounded up to the one-second grid. For numeric releases, require the first-published observation by the decision cut, with the simultaneous release bundle keyed by scheduled timestamp. Use one price-reaction row per eligible bundle. For auctions, `e` is the announced **competitive close**. Schedule-based factors take their marks relative to that cut. Actual result availability requires a separate receive timestamp. FOMC statements and press conferences have distinct calendar anchors. Apply the next event's own start boundary to a statement-only target. [Treasury auction process](https://treasurydirect.gov/auctions/how-auctions-work/), [Treasury auction announcements and results](https://treasurydirect.gov/auctions/announcements-data-results/announcement-results-press-releases/), [Federal Reserve FOMC timing history](https://www.federalreserve.gov/econres/feds/files/2025048pap.pdf)

```yaml
- name: pre_macro_positioning_fade
  family: event_conditioned
  formula: "At t=e-8m for scheduled CPI or Employment Situation, ZE(R_TY(e-23m,e-8m)); pool by event type."
  inputs: [macro_calendar_vintage, ty_mid, ty_dv01]
  sample_freq: "once per eligible release"
  target: "Y(O(TY),5m)"
  expected_sign: negative
  economic_rationale: "Pre-release inventory reduction can reverse ahead of the data."
  known_pitfalls: "Leaks and earlier releases can cause informed pre-positioning. Ensure the holding window ends before e."
  tradable_as: outright

- name: core_cpi_surprise
  family: event_conditioned
  formula: "At t=e+30s, ZE(first actual core CPI seasonally adjusted MoM in percentage points minus its pre-release consensus in percentage points)."
  inputs: [macro_calendar_vintage, core_cpi_first_actual, core_cpi_consensus]
  sample_freq: "once per eligible CPI release"
  target: "Y(O(TU),10m)"
  expected_sign: negative
  economic_rationale: "A hotter core inflation print can lift expected policy rates and depress TU."
  known_pitfalls: "Consensus timestamps and unit conventions matter. Headline CPI and other components may conflict."
  tradable_as: outright

- name: payroll_surprise
  family: event_conditioned
  formula: "At t=e+30s, ZE(first actual total nonfarm payroll change minus pre-release consensus, both in thousands of jobs)."
  inputs: [macro_calendar_vintage, payroll_first_actual, payroll_consensus]
  sample_freq: "once per eligible Employment Situation release"
  target: "Y(O(FV),15m)"
  expected_sign: negative
  economic_rationale: "Stronger employment can raise expected policy rates and real yields."
  known_pitfalls: "Unemployment, earnings, and revisions can offset the headline. Historical revised prints create lookahead."
  tradable_as: outright

- name: macro_first_minute_continuation
  family: event_conditioned
  formula: "At t=e+60s for CPI or Employment Situation, ZE(R_TY(e-1s,e+60s)); pool by event type."
  inputs: [macro_calendar_vintage, ty_mid, ty_dv01]
  sample_freq: "once per eligible release bundle"
  target: "Y(O(TY),5m)"
  expected_sign: positive
  economic_rationale: "Further interpretation and hedging can extend a repricing that survives the first minute."
  known_pitfalls: "Release latency, wide spreads, and first-minute reversals materially affect realizable returns."
  tradable_as: outright

- name: auction_concession_continuation
  family: event_conditioned
  formula: "At t=e-16m, ZE(r(A(n),20m)), where n is the auctioned nominal tenor."
  inputs: [auction_calendar_vintage, brokertec_otr_yields, otr_identity]
  sample_freq: "once per eligible nominal auction"
  target: "Y(A(n),15m)"
  expected_sign: positive
  economic_rationale: "An auction sector already cheapening can continue to concede before the competitive close."
  known_pitfalls: "The OTR proxy can diverge from the auctioned WI security. Pool by tenor and check reopenings separately."
  tradable_as: "fly for interior tenors; curve for 2y and 30y"

- name: auction_close_displacement_fade
  family: event_conditioned
  formula: "At t=e+2m, ZE(r(A(n),32m)), spanning e-30m through e+2m."
  inputs: [auction_calendar_vintage, brokertec_otr_yields, otr_identity]
  sample_freq: "once per eligible nominal auction"
  target: "Y(A(n),15m)"
  expected_sign: negative
  economic_rationale: "Concession and inventory hedges can unwind once bidding closes and allocations become known."
  known_pitfalls: "Results receipt can fall before or after the decision. A weak auction can prolong cheapening."
  tradable_as: "fly for interior tenors; curve for 2y and 30y"

- name: auction_result_tail
  family: event_conditioned
  formula: "Optional. Let p be the first result receive time rounded up to a second. At t=p+15s, ZE(high_accepted_yield_bp - WI_mid_yield_bp(e-1s)), for the same auctioned CUSIP."
  inputs: [auction_calendar_vintage, timestamped_auction_result, timestamped_wi_mid]
  sample_freq: "once per eligible result"
  target: "Y(A(n),10m)"
  expected_sign: negative
  economic_rationale: "A positive tail reveals weaker demand than the pre-close market implied."
  known_pitfalls: "Requires WI history and results timestamps beyond the stated feeds. An OTR quote can introduce a security mismatch."
  tradable_as: "fly for interior tenors; curve for 2y and 30y"

- name: fomc_statement_policy_repricing
  family: event_conditioned
  formula: "At t=e+90s from the statement, ZE(mean_k=2..4(100*(SR3_k(e+90s)-SR3_k(e-1s)))). Require exit before the scheduled press conference."
  inputs: [fomc_statement_and_press_schedule, sr3_mids]
  sample_freq: "once per eligible statement"
  target: "Y(O(TU),15m)"
  expected_sign: positive
  economic_rationale: "Repricing across several future quarters measures the direction of the policy-path revision."
  known_pitfalls: "The statement and projections can arrive together. Preserve their joint anchor and distinguish the press conference."
  tradable_as: outright

- name: fomc_press_incremental_repricing
  family: event_conditioned
  formula: "At t=e+3m from the press conference start, ZE(R_TN(e-1s,e+3m))."
  inputs: [fomc_press_schedule, tn_mid, tn_dv01]
  sample_freq: "once per eligible press conference"
  target: "Y(O(TN),10m)"
  expected_sign: positive
  economic_rationale: "A press conference can introduce additional path or term-premium information after the statement."
  known_pitfalls: "Later questions can reverse the opening move. Use the press anchor from the contemporaneous schedule."
  tradable_as: outright
```

### Seasonality and roll

For seasonal priors, use the exact ET decision minute in earlier eligible sessions. `P60` is the previous 60 sessions at that clock minute with at least 30 valid labels. `P120,D` is the same weekday within the previous 120 sessions at that minute with at least 15 valid labels. `P120` is the all-weekday pool from those 120 sessions with at least 60 valid labels.

```yaml
- name: time_of_day_return_prior
  family: seasonality
  formula: "clip5(Prior(P60)/Scale(P60)); estimate each pool on the exact target and horizon."
  inputs: [et_session_calendar, historical_completed_targets]
  sample_freq: 1m
  target: "Y(O(i),15m), i in F"
  expected_sign: positive
  economic_rationale: "Recurring execution schedules can produce a signed clock-time return prior."
  known_pitfalls: "DST, early closes, and event clustering can create spurious time patterns."
  tradable_as: outright

- name: weekday_steepener_prior
  family: seasonality
  formula: "clip5((Prior(P120,D)-Prior(P120))/Scale(P120)), with D equal to the current ET weekday."
  inputs: [et_session_calendar, historical_completed_targets]
  sample_freq: 1m
  target: "Y(S(TU,TN),30m)"
  expected_sign: positive
  economic_rationale: "Weekly issuance and hedging routines can create a return increment at the same clock minute."
  known_pitfalls: "Holiday weeks reduce effective sample size. Auction schedules can explain apparent weekday effects."
  tradable_as: curve

- name: month_end_duration_window
  family: seasonality
  formula: "U(last scheduled joint CME and US cash full-or-short trading date of the calendar month and 15:00<=ET(t)<15:30); raw binary."
  inputs: [cme_session_calendar, us_cash_session_calendar]
  sample_freq: 1m
  target: "Y(O(WN),30m)"
  expected_sign: positive
  economic_rationale: "Month-end duration demand can concentrate in the long end late in the session."
  known_pitfalls: "Extension size and direction vary. Early closes, quarter-end, and holidays change the usable sample."
  tradable_as: outright

- name: deferred_contract_roll_catchup
  family: seasonality
  formula: "Z(r(old,3m)-r(next,3m)) on the eight exchange sessions strictly before the hard roll date, while old is active and next has at least 20% of old-plus-next outright volume accumulated since the CMA session open."
  inputs: [old_and_next_futures_mids, old_and_next_futures_dv01, cumulative_session_outright_volume, contract_calendar]
  sample_freq: 1m
  target: "Y(O(next),5m), for each root with both contracts eligible"
  expected_sign: positive
  economic_rationale: "The deferred book can lag a move in the old contract during volume migration."
  known_pitfalls: "Use the CME session open for cumulative volume and raw prices for both contracts. Delivery-basket differences and thin deferred books can keep the gap open."
  tradable_as: outright
```

### Curve and fly relative value

```yaml
- name: cash_2s10s_slope_displacement
  family: curve_fly_rv
  formula: "Z(Dev(S(C2,C10),60m))"
  inputs: [brokertec_otr_2y, brokertec_otr_10y]
  sample_freq: 1m
  target: "Y(S(C2,C10),15m)"
  expected_sign: negative
  economic_rationale: "A steepening away from the recent slope can reverse as temporary sector pressure clears."
  known_pitfalls: "A genuine policy-path repricing can make the prior hour an obsolete anchor."
  tradable_as: curve

- name: cash_2s5s10s_belly_displacement
  family: curve_fly_rv
  formula: "Z(Dev(Fly(2,5,10),45m))"
  inputs: [brokertec_otr_2y, brokertec_otr_5y, brokertec_otr_10y]
  sample_freq: 1m
  target: "Y(Fly(2,5,10),15m)"
  expected_sign: negative
  economic_rationale: "Localized belly richening can mean-revert against linearly interpolated wings."
  known_pitfalls: "Maturity interpolation hedges a linear maturity slope. Actual key-rate loadings and convexity can differ."
  tradable_as: fly

- name: cash_10s20s30s_belly_displacement
  family: curve_fly_rv
  formula: "Z(Dev(Fly(10,20,30),60m))"
  inputs: [brokertec_otr_10y, brokertec_otr_20y, brokertec_otr_30y]
  sample_freq: 1m
  target: "Y(Fly(10,20,30),30m)"
  expected_sign: negative
  economic_rationale: "Sector-specific supply and inventory can temporarily displace 20-year curvature."
  known_pitfalls: "Sparse 20-year marks, auctions, and cash execution costs can overwhelm the mid-based signal."
  tradable_as: fly

- name: pca_residual_5s7s10s
  family: curve_fly_rv
  formula: "Z(w'*(I7-V3*V3')*r_cash_vector(15m)/max(1,sum(abs(w))/2)); w is Fly(5,7,10) embedded in the seven-tenor vector."
  inputs: [all_seven_brokertec_otr_yields, trailing_cash_pca]
  sample_freq: 1m
  target: "Y(Fly(5,7,10),10m)"
  expected_sign: negative
  economic_rationale: "Belly richening left over after removing the dominant curve moves can reflect local pressure."
  known_pitfalls: "Stale cash marks can look like idiosyncratic residuals. Freeze PCA loadings out of sample."
  tradable_as: fly

- name: pc_hedged_cash_belly_level
  family: curve_fly_rv
  formula: "Z(Dev(FlyPC(2,5,10),60m))"
  inputs: [all_seven_brokertec_otr_yields, trailing_cash_pca]
  sample_freq: 1m
  target: "Y(FlyPC(2,5,10),30m)"
  expected_sign: negative
  economic_rationale: "The belly can revert relative to wings chosen to hedge the two dominant curve modes."
  known_pitfalls: "Nearly collinear wing loadings amplify noise and execution costs. Apply the specified solve and weight bounds."
  tradable_as: fly
```

### Cash–futures basis, CTD, and implied repo

The first two factors use OTR cash proxies and DV01-matched futures. The other three require **point-in-time deliverable baskets, conversion factors, security terms, settlement calendars and synchronized deliverable cash mids**. The funding-spread factor additionally requires issue-specific term repo to the chosen delivery date. Gate each factor on its own required fields. SOFR futures represent expected compounded overnight rates and cannot identify an individual bond's term financing or specialness. [CME Treasury basis](https://www.cmegroup.com/education/courses/introduction-to-treasuries/the-basics-of-treasuries-basis), [CME delivery and implied-repo treatment](https://www.cmegroup.com/content/dam/cmegroup/education/files/understanding-treasury-futures.pdf), [New York Fed on specific-issue repo](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates)

For each eligible deliverable `c`, fix cash settlement date `s` and use the earliest permitted delivery date `d>s` for the contract, from the calendar known at `t`. Use the same `d` for the basket. Define `Pdirty` in points per $100, the invoice `J = CF(c,f)×m_f(t)+AI_c(d)`, and `τ(u,d)=actual_days(u,d)/360`. Sum coupons `C_q` retained by the delivering holder with payment in `(s,d]`, determined by the cash entitlement schedule. The annualized implied simple repo rate, as a decimal, is:

\[
IRR_c=\frac{J+\sum_q C_q-Pdirty_c}
{Pdirty_c\,\tau(s,d)-\sum_q C_q\,\tau(q,d)}.
\]

Require a positive denominator. This convention reinvests retained coupons at the implied rate. Select the maximum-IRR candidate under the common date convention, breaking exact ties by CUSIP. This is the **fixed-date CTD estimate**. An actual delivery model can also price timing and other delivery options. Fix the selected CUSIP for the target at the decision cut. For ordinary CTD-basis features, require this selection to match the session's futures risk CUSIP. The switch factor explicitly uses the session-risk CUSIP as its cash leg.

```yaml
- name: otr_10y_tn_basis_displacement
  family: basis_ctd_implied_repo
  formula: "Z(r(B(C10,TN),5m))"
  inputs: [brokertec_otr_10y, tn_mid, tn_dv01]
  sample_freq: 1m
  target: "Y(B(C10,TN),10m)"
  expected_sign: negative
  economic_rationale: "A short-horizon cash-versus-futures displacement can unwind after one venue leads."
  known_pitfalls: "OTR specialness, benchmark turnover, and maturity mismatch can keep the proxy displaced."
  tradable_as: basis

- name: otr_20y_twe_basis_displacement
  family: basis_ctd_implied_repo
  formula: "Z(r(B(C20,TWE),15m))"
  inputs: [brokertec_otr_20y, twe_mid, twe_dv01]
  sample_freq: 1m
  target: "Y(B(C20,TWE),30m)"
  expected_sign: negative
  economic_rationale: "Temporary segmentation of 20-year cash and futures liquidity can produce a closing gap."
  known_pitfalls: "Sparse TWE quotes and security-specific 20-year demand make stale reversals particularly likely."
  tradable_as: basis

- name: ctd_gross_basis_displacement
  family: basis_ctd_implied_repo
  formula: "Optional. G(s)=(Pclean_c(s)-CF(c,f)*mid_f(s))/d_c. Use Z(G(t)-median(G(t-1m),...,G(t-30m))) with the same CUSIP, contract, CF and frozen d_c throughout."
  inputs: [deliverable_clean_cash_mid, futures_mid, conversion_factor, cash_dv01, ctd_selection]
  sample_freq: 1m
  target: "Y(B(c,f),15m), with c the fixed-date CTD and f in F"
  expected_sign: negative
  economic_rationale: "A sudden widening of the converted clean-price basis can reverse after temporary imbalance."
  known_pitfalls: "Delivery options, specialness, and asynchronous off-the-run quotes can explain the displacement."
  tradable_as: basis

- name: ctd_implied_repo_excess
  family: basis_ctd_implied_repo
  formula: "Optional. Z(10000*(IRR_c(t)-repo_c(t;s,d))), where repo is the contemporaneous issue-specific executable simple ACT/360 financing rate as a decimal."
  inputs: [deliverable_dirty_cash_mid, futures_mid, conversion_factor, coupon_and_accrual_schedule, settlement_calendar, issue_specific_term_repo]
  sample_freq: 1m
  target: "Y(B(c,f),30m), with c the fixed-date CTD and f in F"
  expected_sign: positive
  economic_rationale: "An unusually high implied return relative to funding can attract buyers of cash against futures."
  known_pitfalls: "Term financing and borrow can be stale or indicative. The delivery option and balance-sheet cost can sustain the excess."
  tradable_as: basis

- name: near_ctd_switch_basis_dislocation
  family: basis_ctd_implied_repo
  formula: "Optional. Z(r(B(c0,f),5m)) if the fixed-date CTD was c0 at t-5m and differs at t, and 10000*(IRR_rank1(t)-IRR_rank2(t))<=5. Here c0 is the session-risk CUSIP."
  inputs: [deliverable_cash_mids, futures_mid, full_deliverable_basket, conversion_factors, coupon_and_accrual_schedules, dv01]
  sample_freq: 1m
  target: "Y(B(c0,f),5m), f in F"
  expected_sign: negative
  economic_rationale: "A near-tie switch can accompany transient dislocation against the previously dominant deliverable."
  known_pitfalls: "A durable change in CTD or delivery-option value can invalidate the fade. Require both ranked quotes and the old cash quote to be current."
  tradable_as: basis
```

## 4. Ten conditioning variables for regime-dependent weights

The `tradable_as` fields refer to the example target sleeve. Each value is an input to its signal-weight or eligibility model. Fit weights on prior data by target and horizon, with chronological splits and purge any training observation whose label overlaps the next split. Use a main signal and its signal-by-conditioner interactions, or predefined regime bins with minimum sample counts. Keep missingness explicit for each gate.

For the volatility formulas, use consecutive, nonoverlapping changes ending at `t`. `RV5` uses sixty 5-second intervals. The shock-share measure uses fifteen 1-minute intervals. For ES–TY correlation, use synchronized paired 1-minute changes.

```yaml
- name: realized_volatility_5m
  family: volatility_liquidity_regime
  formula: "Z(sqrt(sum of squared 5s price-direction bp returns over [t-5m,t)))"
  inputs: [futures_mid, futures_dv01]
  sample_freq: 1m
  target: "Weight Y(O(i),10m), i in F"
  expected_sign: null
  economic_rationale: "High realized volatility changes signal persistence and execution risk."
  known_pitfalls: "Stale marks suppress measured volatility. Feed resets and roll gaps can inflate it."
  tradable_as: outright

- name: shock_share_15m
  family: volatility_liquidity_regime
  formula: "max(u_j^2)/sum(u_j^2) over 15 one-minute bp returns u_j; raw fraction; missing if the sum is zero"
  inputs: [futures_mid, futures_dv01]
  sample_freq: 1m
  target: "Weight Y(O(i),5m), i in F"
  expected_sign: null
  economic_rationale: "A single burst suggests a different price process from sustained volatile trading."
  known_pitfalls: "One bad tick can dominate the ratio. Event windows need their own calibration."
  tradable_as: outright

- name: inside_spread_state
  family: volatility_liquidity_regime
  formula: "Z(median_2m((ask_1-bid_1)/tick_i))"
  inputs: [futures_l1, tick_size]
  sample_freq: 1m
  target: "Weight Y(O(i),5m), i in F"
  expected_sign: null
  economic_rationale: "Wide spreads increase the hurdle for short-horizon signals."
  known_pitfalls: "Tick regimes and implied quote handling vary by contract and venue feed."
  tradable_as: outright

- name: displayed_depth_state
  family: volatility_liquidity_regime
  formula: "Z(log(1+median_2m(sum_k=1..5(qb_k+qa_k))))"
  inputs: [futures_l2]
  sample_freq: 1m
  target: "Weight Y(O(i),5m), i in F"
  expected_sign: null
  economic_rationale: "Thin depth raises the impact of both informational flow and ordinary liquidity demand."
  known_pitfalls: "Displayed size can disappear and can omit reserve liquidity."
  tradable_as: outright

- name: trading_activity_state
  family: volatility_liquidity_regime
  formula: "Z(log(1+V_i(2m)))"
  inputs: [futures_trades, trade_size]
  sample_freq: 1m
  target: "Weight Y(O(i),10m), i in F"
  expected_sign: null
  economic_rationale: "Trade intensity helps distinguish active price discovery from isolated changes."
  known_pitfalls: "Spread-leg duplication, roll volume, and feed outages distort turnover."
  tradable_as: outright

- name: mid_update_fraction
  family: volatility_liquidity_regime
  formula: "Count of valid adjacent 1s pairs with different mids divided by count of valid adjacent pairs over [t-2m,t); raw fraction."
  inputs: [futures_l1_1s]
  sample_freq: 1m
  target: "Weight Y(O(i),5m), i in F"
  expected_sign: null
  economic_rationale: "A low update rate flags discrete or sluggish price discovery."
  known_pitfalls: "A genuine quiet market and a stale feed can show the same fraction. Use feed-health flags."
  tradable_as: outright

- name: cash_futures_synchronization
  family: volatility_liquidity_regime
  formula: "Fraction of scheduled seconds over [t-2m,t) with both C10 and TN valid and absolute source-mark timestamp difference <=2s; raw fraction."
  inputs: [brokertec_otr_10y_mark_timestamps, tn_mark_timestamps]
  sample_freq: 1m
  target: "Weight Y(B(C10,TN),10m)"
  expected_sign: null
  economic_rationale: "Poor synchronization increases false catch-up and basis observations."
  known_pitfalls: "Transmission timestamps and repeated vendor marks can overstate synchronization."
  tradable_as: basis

- name: equity_rates_correlation_regime
  family: volatility_liquidity_regime
  formula: "Pearson correlation of 1m ES log changes and TY price-direction bp changes over the past 30m. Require at least 24 pairs and nonzero variance; raw [-1,1]."
  inputs: [es_mid, ty_mid, ty_dv01]
  sample_freq: 1m
  target: "Weight Y(O(TY),5m)"
  expected_sign: null
  economic_rationale: "The contemporaneous stock–bond relationship helps identify equity-lead sign changes."
  known_pitfalls: "The short-window estimate is noisy and can be dominated by a single common move."
  tradable_as: outright

- name: scheduled_event_proximity
  family: volatility_liquidity_regime
  formula: "max(0,1-d/30m), where d is time to the next designated macro, auction, or FOMC event in the schedule known at t. Set to 0 if no known event falls within 30m."
  inputs: [macro_calendar_vintage, auction_calendar_vintage, fomc_calendar_vintage]
  sample_freq: 1m
  target: "Weight Y(O(i),15m), i in F"
  expected_sign: null
  economic_rationale: "Approaching scheduled information alters inventory, liquidity, and signal half-life."
  known_pitfalls: "Calendar revisions and timezone errors leak timing information. Unscheduled news is outside this variable."
  tradable_as: outright

- name: roll_participation_share
  family: volatility_liquidity_regime
  formula: "V_deferred_since_open/(V_near_since_open+V_deferred_since_open), using the same near/deferred quarterly pair from ten exchange sessions before the hard switch through the session before that date. Use 0 outside that window."
  inputs: [near_and_deferred_futures_trades, cme_session_calendar, delivery_calendar]
  sample_freq: 1m
  target: "Weight Y(O(i),10m), i in F"
  expected_sign: null
  economic_rationale: "Volume migration changes the informativeness and execution cost of each delivery month."
  known_pitfalls: "Pin the pair across the active switch. Using end-of-session volume intraday creates lookahead."
  tradable_as: outright
```