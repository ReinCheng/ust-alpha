# Gemini Deep Research #39: post-2020 intraday edges in Treasury and STIR futures (2026-12-07)

Gemini app, Deep Research, model Neon High; chat "US Treasury Intraday Quant Research", report title
"Post-2020 Intraday Alpha in CME Treasury and STIR Futures: Structural Shifts, Microstructure
Execution, and Testable Rules". Plan confirmed by Claude before it started. The prompt described
our 2010-2018 findings in general terms only (no desk cost, no private data). Notes by Claude, read
by scrolling the report; quotations kept short; every number below is Gemini's and **unverified**
until a Grok or Claude source check.

## What the report says

1. **Edges that grew after 2020 (Gemini's ranking).**
   - Index close moved from 15:00 to 16:00 ET (Bloomberg indices, 2021-01-14). Cites NY Fed Liberty
     Street "Treasury Trading at the Close" (2026-09): the 15:55-16:05 share of month-end volume rose
     from 11.6% (2021) to 20.4% (2025). Suggests a month-end 15:15-16:00 long and a post-16:00 fade,
     0.6-1.4 bp gross (its own estimate). One supporting "practitioner backtest" has a blank citation.
   - Monday-Thursday weekly Treasury options (Tuesday/Thursday added 2025-06-16) stop at 15:00 ET with
     no contrary instructions; claims concentrated dealer hedging 13:30-15:00. Says no study measures
     it directly; leans on Baltussen et al. (JFE 2021) intraday momentum and equity 0DTE work.
     0.25-0.70 bp, high decay risk.
   - Listed ICS: implied-in matching lets an aggressor in the spread book get a sub-tick price; says
     ICS round trips are 50-75% cheaper than crossing both outright legs at one tick each.
   - SOFR futures and repo stress (quarter-end SOFR spikes, reserves near a scarcity threshold),
     SR1-ZQ spread around the 08:00 ET SOFR fixing; 0.25-0.60 bp.
   - Treasury buybacks (from May 2024; 14:00 ET results), auction concession shrank (cites a 2026 NY
     Fed staff report: intraday auction pressure fell to 0.3-0.9 bp after 2015), central clearing
     2026-27 as episodic friction.
2. **STIR lead on the belly: "no credible evidence"** of an unconditional 1-10 minute lead from
   Eurodollar/SOFR reds into ZT/ZF; discrepancies close well inside a minute (cites Dobrev and
   Schaumburg; Mixon and Tuzun FEDS 2018-065 put level discovery in the 10-year and 5-year).
   Conditional exceptions: FOMC statement-to-press-conference drift (Gomez-Cram and Grotteria), CPI
   regime after 2020.
3. **Volume-conditioned reversal:** information moves are permanent (Brandt-Kavajecz 2004; Menkveld,
   Sarkar, van der Wel); non-news liquidity bursts revert (Christensen, Oomen and Renò, drift-burst
   hypothesis, ZN reversal after bursts). Conclusion: separate news clocks from non-news; fade only
   non-news high-volume bursts.
4. **Combining weak signals:** Grinold-Kahn correlation ceiling (IC 0.02 signals at pairwise rho 0.3
   saturate fast; distinct mechanisms matter more than count); internal netting, aim portfolios
   (Garleanu-Pedersen 2013), no-trade bands. Passive fills on Treasury FIFO books carry adverse
   selection close to the half-spread (one-session study). Realistic net Sharpe for 8 distinct
   event/flow rules about 1.0-1.3 (its estimate), capacity USD 150-350k DV01.
5. **Deep learning on charts or minute bars:** "no credible peer-reviewed out-of-sample evidence"
   that JKX-style CNNs or minute-bar Transformers earn net of cost in rates; order-book models predict
   only sub-second horizons; simple momentum beat Transformers in rates futures after costs (Lim et
   al. 2019; Wood et al. 2021).
6. **Eight ranked rules:** (1) month-end UB 15:15-16:00 long and post-16:00 fade; (2) FOMC statement
   to press-conference drift in ZF/SR3 reds; (3) Monday-Thursday WTO gamma pin/breakout in ZN 14:00-
   14:55; (4) non-news drift-burst reversal in UB/ZN; (5) stress-conditioned auction concession and
   reversal; (6) ICS-executed curve reversion after non-news dislocations; (7) SR1-ZQ month-end and
   quarter-end repo-stress ICS; (8) long-end buyback 14:00 fill surprise in NOB/BOB.

## Claude's reading against our own evidence (same day)

- **Agrees with batch 11:** STIR lead absorbed inside the first minute (STIRLEAD-1); no intraday
  CNN evidence (CHART-1, and CHART-2 pending); weak signals do not combine into net profit when each
  trades often (AGG-1). Gemini's correlation-ceiling point is not our failure mode: our components
  were nearly uncorrelated; the gross per trade was too small.
- **Disagrees on ICS cost:** Gemini compares a listed spread with crossing both outright legs at a
  full tick. Against desk-cost legging, our ICS-1 measured the listed round trip as *dearer* (0.21
  vs 0.089 bp), and the implied-in sub-tick improvement is not visible on one-minute bars.
- **Already covered:** rule 1 is EOM-1's mechanism (its README already cites the same Liberty Street
  notes); the 16:00 shift post-dates our development sample, so it belongs to EOM-1's forward ledger,
  not a new card. Rule 2 overlaps FOMC-1 and INTRA-2 (press-conference window). Rule 5 is the
  AUC family (rejected). Rule 6 is ICS-1 (rejected today). Rule 8 is OPS-1's territory.
- **New and testable later:** rule 7 (SR1-ZQ around month-ends and the 08:00 SOFR fixing) needs the
  STIR strip Codex is building; rule 4 matches the exploratory VOLREV-1 reading (high-volume non-news
  moves revert about 0.1 bp in ZB/UB), still about one round trip, so it needs a gross check first;
  rule 3 needs post-2025 option data (we hold one year of option trades) and options are inputs only.
- **Verification owed:** several 2026 working papers and a blank "practitioner backtest" citation;
  give a Grok source check before any of rules 3, 4 or 7 becomes a card.

## Source check (Grok, 2026-12-07; `grok_check/dr39_check.md`)

All six items PARTLY verified: the sources exist, but none measures what DR#39 used them for.
- Liberty Street "Treasury Trading at the Close" (Dyer, Fleming, Shachar, 2026-09-22) exists and the
  volume-share facts match; no source prints a month-end 15:15-16:00 rise or a post-16:00 fade in
  futures. The "0.6-1.4 bp" of rule 1 is Gemini's own estimate.
- Weekly Treasury options: listing date and 15:00 ET stop match CME (SER-9566); no measured gamma
  effect on ZN 13:30-15:00 was found (rule 3 unsupported).
- Drift bursts: Christensen, Oomen and Renò (J. Econometrics 2022) document drift bursts and later
  reversion in 10-year note futures, not split by news (rule 4 has a real source; our VOLREV-1
  exploratory reading was about one round trip).
- SR1-ZQ: quarter-end spikes are documented for cash SOFR only, not for futures or the 08:00 print
  (rule 7 unsupported as stated).
- NY Fed staff report 1188 (Fleming, Liu, Nguyen): cash on-the-run intraday auction pressure
  0.34-0.92 bp in 2015-2024, not a futures concession.
- Dobrev and Schaumburg measure cash against futures at milliseconds, not STIR against ZT/ZF.
