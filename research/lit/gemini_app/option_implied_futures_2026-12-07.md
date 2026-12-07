# Gemini Deep Research #38: option-implied information as a predictor for Treasury, SOFR and Fed funds futures (2026-12-07)

Question (summary): the desk trades futures only (owner, 2026-12-07: no options). What does the evidence
say about implied volatility, skew, event-implied moves, the FOMC uncertainty cycle, the rates variance
premium and volatility timing as predictors for futures direction, curve or fly trades at daily to
weekly horizons? Gemini app, Deep Research, Neon High; plan confirmed before it ran. Report title:
"Option-Implied Information for US Treasury, SOFR, and Fed Funds Futures: Empirical Evidence,
Microstructure Hurdles, and Futures-Only Signal Design" (chat "Treasury Futures Research Plan"). Summary
in Claude's words; every claim is Gemini's and unchecked unless stated.

## What it says

1. **Implied volatility is for sizing, not direction.** The strongest use of option data in a futures
   book is a de-biased forward volatility estimate for risk budgets and cross-tenor sizing. Levels,
   changes and MOVE/VIX ratios do not beat the historical mean for next-month Treasury returns (a
   practitioner out-of-sample test 2002-2026; consistent with Cieslak-Povala 2016: bonds carry little
   variance-risk exposure).
2. **The rates variance premium lives inside options.** Short Treasury variance earns Sharpe about 2
   net in Choi-Mueller-Vedolin (2017) and up to 3.7 gross in Heston-Todorov (2024), but as a predictor of
   futures returns it has no power at one month (|t| <= 1.27); only 3-12 month evidence in unreplicated
   pre-2015 samples. Volatility targeting did not raise Treasury Sharpe 1988-2017 and lowered it 1963-2017.
3. **Skew.** Bauer and Chernov (JF 2024): option-implied 10-year yield skewness (ISK, CME TY options,
   5-day smoothed) predicts 3-month excess returns and survey forecast errors, weaker after 2010. Futures
   trend with price skew (continuation, not reversal), also in CME CVOL vendor work (Norland 2019, 2023;
   gross, in-sample). KC Fed policy-rate skew (KCPRS) is descriptive and failed in 2022-23.
4. **Event channel.** MPU (Bauer-Lakdawala-Mueller) conditions FOMC and CPI responses in opposite ways;
   event-implied moves around FOMC/NFP from weekly options (2011-2020) are working-paper evidence.

## Its five futures-only constructions (ranked)

1. De-biased hybrid volatility (implied plus realised) for sizing every sleeve (risk tool, not alpha).
2. Weekly composite of ISK (orthogonalised to level, slope, curvature) and the 5-minus-21-day change in
   KCPRS, z-scored, traded Friday 14:30-14:55 in TY/FV/US; kill if Sharpe < 0.35 or t < 1.8.
3. MPU-conditioned FOMC and CPI response (post-FOMC continuation when dovish and MPU falls; 5s10s
   catch-up when pre-FOMC MPU is high).
4. Cross-tenor skew differentials into curve spreads via CME ICS and SR3 packs (steepeners when
   front-end call skew is rich), weekly.
5. Equity crash probability gated by a negative stock-bond correlation: tactical long TY/US.

## Claude's reading

- Points 1-2 agree with our closed VOL-1 (skew -> next-month ZN, rejected by three studies) and
  TAIL-1 (equity left tail -> ZN, rejected): construction 5 is TAIL-1 with a correlation gate, and
  construction 2 overlaps VOL-1. Neither is a new family without a new mechanism.
- Usable now: construction 1 as the book's risk model input (sizing, not a sleeve); construction 3 as a
  conditioner for FOMC-1 (validated) in a round 2, if MPU data are held point in time.
- Construction 4 is new for us (skew differentials into ICS curve spreads) but rests on vendor,
  in-sample work; a candidate card at most, after the STIR strip exists.
- Nothing here is intraday; the owner's 2026-12-07 priority (intraday chart signals) is handled in
  `research/signals/L0/batch_2026-12-07_intraday.md`.
