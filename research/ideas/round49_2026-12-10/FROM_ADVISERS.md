# Round 49 candidates from the AI advisers (opened 2026-12-10)

Collects the testable directions each adviser gave in answer to
`research/briefs/impasse_ideas_2026-12-10.md`, after Claude's critique. The 4-hour research job picks
from this list (highest rank first). Codex, Grok and Antigravity add their sections when their quotas
return (12-14, 12-12, 12-13).

## Gemini Deep Research (2026-12-10; `research/lit/gemini_app/impasse_ideas_2026-12-10.md`)

| rank | candidate | what is new against our record | data on disk | honest window | notes |
|---:|---|---|---|---|---|
| 1 | **CLOCKEB-1**: CLOCKWF-1's cells pooled by duration bucket and window with empirical-Bayes (positive-part James-Stein) shrinkage instead of keeping one argmax cell per clock | the selection step, the one design element Gemini argues loses most edge | as CLOCKWF-1 | 2013-2024 walk-forward vs CLOCKWF-1 (must beat it in both halves); 2025-2026 spent for the clock family, so forward ledger only | a method change on the one book that held; pre-register shrinkage target and pooling before any number |
| 2 | **CASHPANEL-GP**: CASHPANEL-WF-1's ranking (real, above every placebo, but net Sharpe 0.4) traded with Garleanu-Pedersen partial adjustment toward an aim portfolio (turnover capped near 12x a year) | turnover control, not a new signal | FedInvest 2011-2024 | walk-forward 2014-2024; the cash family's 2025-2026 is unread, so one pre-registered read is possible | cost-bound signal; this is the direct fix Gemini proposes |
| 3 | **REBALTH-1**: 60/40 and target-date weight tracker from ES and ZN; next-day ZN after an intra-month threshold breach (bands 1.5, 2.0, 2.5% averaged), plus the signed month-end drift orthogonalised to EOM-1 | the trigger (threshold breach on non-month-end days), unlike REB-1's calendar rebalancing | ES, ZN bars | futures 2010-2018 / 2019-2022 / 2023-2024; 2025-2026 unread for this family | Harvey, Mazzoleni and Melone (2025); check the paper |
| 4 | **FOMCSIGN-1**: sign the 20 minutes after FOMC statements and Chair speeches/testimonies by the (dSR3, dES) pair (pure monetary vs information shock); adaptive statement-to-press-conference slope; asymmetric T+1..T+10 drift (dovish pure -> long ZF/ZN; hawkish pure -> 2s10s flattener) | conditioning on shock type and adding Chair speeches; FOMC-1 H2 and SPK-1/2 used neither | 1-second/1-minute SR3, ES, Treasury futures; speech timestamps | futures windows; 2025-2026 unread for this footprint? check FOMC-1's spent holdout (FOMC days 2023-2026 read) | event count small (FOMC 8 a year; Chair speeches 10-20) |
| 5 | **FEDALIGN-1**: cosine similarity (TF-IDF) of each non-Chair speech to the Chair's latest press conference times the 30-minute SR3 move; aligned hawkish -> 2s10s flattener, unaligned -> steepener, t+30m to t+3d | alignment, not tone (SPTONE-1 failed on tone) | speech texts and times; SR3, ZT, ZN | futures windows | needs press-conference transcripts: check whether the speech archive holds them |
| 6 | **TVRP-1**: HAR-forecast realised variance minus implied variance (ZF, ZN, ZB) as a monthly predictor of futures excess returns and of the 5s30s curve | options as inputs only; VRP-1 was closed because options cannot be traded, not tested as a futures predictor | option chains/IV (`data/features/v1/zn_option_iv`, `option_chain`), 1-minute bars | monthly, low power (about 12 a year): judge with care | Choi, Mueller and Vedolin (2017) |
| 7 | **SR3CVX-1**: deferred SR3 slope (years 3-5 vs 1-2) against the cash/futures 2s5s slope, net of a Hull-White convexity term from implied vols; fade |z| > 1.5 | new (convexity bias) | SR3 strip, option IVs, cash curve | 2018-2024 (SR3), Eurodollar before | tick-v1 costs on packs may eat it |

Not taken: basis carry (batch 19), calendar roll (ROLL-2, SQZ-1), overnight reversal (ONI-1), EDGAR
rate-locks (ISSLOCK-1), MBS regime (MBS-1; mortgage series not on disk), buyback belly (OPS-1 holdout
footprint), STIR turns (TURN-1; about four events a year).
