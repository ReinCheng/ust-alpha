# Gemini Deep Research #21: FOMC minutes and SEP dot-plot anchoring (2026-12-05)

Asked in the Gemini app (Deep Research, Neon High) on 2026-12-05 01:35; plan read and confirmed by
Claude; report "Systematic Rates and STIR Signals Outside FOMC Statement Day: Evidence on FOMC
Minutes and SEP Dot-Plot Anchoring" (about 540 web sources). Read by Claude on 2026-12-05 (main
text and the ranked rules; source list skimmed). Gemini's claims; numbers are its quotes, not
verified. Several papers it cites are 2026 working papers whose tables it could not read.

## Main findings
1. **Minutes are the least informative scheduled FOMC event since press conferences began (2011).**
   Less than half the rate volatility of statements, about a third of statement-plus-press-conference
   windows. Nechio and Wilson (FRBSF EL 2016-37): mean absolute 5-year move just under 5 bp on minutes
   days vs 6.5 bp on statement days, 3.0 bp median across all days. Noguer i Alonso (2026 preprint,
   104 releases 2010-2024): next-month ZQ RMS revision 0.458 bp in [−10, +20] minutes vs 0.167 bp on
   control days, and the revision does not improve EFFR forecasts.
2. **Minutes tone is not predictable usefully before release.** Cieslak and McMahon (2023 WP),
   Cieslak, Hansen and Pang (Dallas Fed WP 2630): minutes hawk-dove tone tracks the transcript, but
   intermeeting speeches have already transmitted that stance (no incremental bond risk-premium
   effect, t −1.28 to +0.31). No reliable pre-release drift (Rosa 2013; Jubinski and Tomljanovich
   2013). Press conferences reversed statement surprises often in 2022-2024 (Narain and Sangani,
   IJCB 2026), but no study shows a tradable "minutes walk-back" return.
3. **Only minutes edge: post-release text novelty**, a latency race. Humann, Kanelis, Kranzmann and
   Siklos (FRL 2026): paragraph-level novelty predicts move size; staff- vs committee-tilted novelty
   predicts direction. Requires parsing within seconds of 14:00; 80-100% of the move may be priced
   before 14:01:30. Not reproducible with our data (no real-time text feed).
4. **SEP dots anchor slowly, in both directions.** Engstrom (FEDS 2026-026): forecasters adjust
   sluggishly away from stale dots; markets less so. D'Amico, King and Torralba (Chicago Fed Letter
   527, 2015-2026): day-0 pass-through of dot surprises β 0.20-0.34 (t 3.8-10.0); market forwards then
   drift about +13% of the remaining gap per quarter toward the SEP (p < 0.10), the SEP moves −9% per
   quarter toward the market; half-life about 2.8 quarters; adj. R² only 0.02. Cieslak (RFS 2018) and
   Bauer and Chernov (JF 2024) for expectation errors and option skewness as predictors.
5. **No published cost-adjusted backtest** of trading SR3/ZT on the market-minus-dots gap.
6. **Pre-FOMC day −1 long-end drift** (Pan and Peng 2025 WP): 10-year −0.81 bp (t −2.42), larger
   when macro attention is high; 2-year insignificant; attenuated after 2021.

## Ranked rules (Gemini)
1. Risk-off and skewness filter on stale dots: ZT or SR3, entered on a Friday 15:00-15:45, exit at
   the next SEP day or after 20 days; fails in stagflationary sell-offs.
2. Post-SEP partial pass-through drift: on SEP days, trade ZT / next-year SR3 strip in the direction
   of the dot surprise (vs survey) if day-0 repricing absorbed less than half; enter T+1 10:30-11:30,
   exit T+20 15:00; four events a year.
3. Intermeeting macro and speech breakaway from stale dots: ZT or SR3 after CPI/PCE/NFP or a
   Governor speech in SEP weeks 4-10; hold 2-6 weeks.
4. Minutes text-novelty breakout in ZF (latency race; not feasible here).
5. Uncertainty-conditioned pre-FOMC day −1 long-end drift.

## What we take from it
- CX-035 (minutes tone) is dropped: no pre-release predictability, small moves, and the only edge
  needs a real-time text feed.
- CX-208 (stale dots) is the stronger lead, but needs a survey of the dots (we hold no Bloomberg or
  SME survey) or a market-only proxy (SR3 strip vs the SEP median, both free: SEP medians from the
  Fed site); with 4 events a year, 2015-2022 gives about 32 events: L1 at best. Rule 2 is the
  candidate if a survey-free definition of the surprise can be fixed before data.
- Rule 5 (pre-FOMC day −1) touches the FOMC-1 footprint (its windows span T−2..T+1): check FOMC-1's
  holdout exposure before any card.
- The cost table in the report is Gemini's estimate, not ours; never compare it to the desk cost
  in public text.
