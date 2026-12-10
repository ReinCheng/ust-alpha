# Round 55 scout: a walk-forward machine over slow factor cells

Claude (scout), 2026-12-10. Read-only. Sources: `research/trials.csv`; L0 batch files 13, 15-17, 20, 25, 43, 48, 51; `claude/b48t/REPORT.md`; `claude/b51o|p/REPORT.md`; `round42_2026-12-09/SCOUT_BREADTH.md` card 7; `round51_2026-12-10/SCOUT_RULEFLOWS.md`; `CLOCKWF-1/FINAL.md`; `PROCESS.md`.

**No return or P&L of any rule was computed.** The one count made: sign flips of trailing 63, 126 and 252-session futures yield changes, from the 15:00 marks of `ustalpha.screen.marks.treasury_marks` with `sample="validation"` (nothing after 2022 read).

**Verdict: mostly a re-run; the untested remainder fails the PROCESS power gate before any data is read. Nothing proposed for dispatch.**

## 1. Has this machine been run? Mostly yes, under other names

| what the lens asks for | already run as | result |
|---|---|---|
| Time-series machine, strict eligibility + placebo, own-market trend and slope cells on the 12 CLOCKWF-1 instruments, holds up to a week | **STATEWF-1** (b48): 20 states incl. `zn_ret20`, `slope_2s10s_chg20`, `zn_zf_rel5`; H1/H5; 912-960 cells; training NW t >= 2.5, same sign both halves; 200 circular-shift placebos | Passed 2019-24 (Sharpe 0.90-1.06); 2025-26 read weak (0.11-0.54). **Trend and slope states never held in any year, either build** (held: ES, VIX, 6E, TGA, CL, ZN-ZF) |
| Same machine on trend events, lookbacks 21/63/252, holds to D+10 | **RULEWF-1** (b51): CTA-1 flips on ZN/ZB/ZF/ES, blend, Donchian-20/55, vol bands; 432 cells | **Rejected**: 2019-24 Sharpe -0.03/-0.08, placebo pct 45-55 |
| Carry, value, momentum at 3 horizons, walk-forward model, weekly | **XSROOTWF-1** (b43) | **Rejected**: IC ~0; drifts into a static ZN-ZT curve |
| Walk-forward model on many public daily features, 5-session target | **DAILYML-1** (b25) | **Rejected**: OOS IC ~0, sign flips by year |
| The single cells | TSM-1, TREND-1, CTA-1, XMOM-1, MMOM-1, CARRY-1, CCARRY-1, SLOPEMOM-1, SLOPEPOOL-1, STIRCARRY-1, STIRMR-1, STRD-1, SIHV-1, FLYPCA-1, BEMOM-1, ECON-1 | **All rejected** (dev t 0.0-0.6 for trend/carry; SLOPEMOM-1 a 2010-12 flattening artefact) |

## 2. What has not been run

Only monthly holds (H21) with carry/value cells inside a time-series machine. Sketch (for the power gate only, **not proposed**): SLOWWF-1, 3 factor families (TS momentum 126/252; carry+roll-down 21/63 avg; value = yield minus trailing 750-session mean, z-scored, 250/750) x 2 lookbacks x 8 instruments (ZT, ZN, UB, ZT/ZN, ZF/ZN, ZN/UB, red pack, ZQ m+3/m+6) = 48 cells; monthly rebalance at the 10th grid session; CLOCKWF-1 eligibility unchanged; 200 placebos shifted >= 24 months; windows as PROCESS, seal 2025-01-01.

## 3. Why it stops at the power gate

1. **Few bets.** Factor sign flips a year (dev / 2019-22): ZN 126-mom 1.7/1.8; ZN 252-mom 0.6/0.5; 2s10s 126 1.5/1.0; 2s10s 252 0.9/1.0; ZN/ZB 126 1.9/1.2. A 252-lookback cell has ~7 independent episodes in development; "same sign both halves" tests regime persistence, not skill.
2. **Training gate selects luck.** Monthly NW t >= 2.5 needs training Sharpe >= ~1.6 (2013) / ~0.86 (2019). Published single-country bond TS-mom/carry/value run ~0.3-0.5 gross; TREND-1 measured zero 2010-18. Qualifying cells would be the regime-lucky ones (2010-18 flattening, 2010-12 rally, 2022).
3. **Decision window cannot detect it.** 72 months; the gate needs measured Sharpe >= ~0.82; plausible true Sharpe 0.3-0.6. MDE > effect: stop at L0.
4. **No clean unseen window.** 2025-26 spent for the state family on this footprint (STATEWF-1 menu included trend and slope); a 23-month read of a Sharpe-0.8 book has expected t ~1.1 anyway.
5. **Menu widening adds noise** (CLOCKWF-2, CLOCKENS-1 fell to 0.81-0.85).

## 4. Other fields

- Gross vs cost: cost does not bind (monthly ZN yield sd ~20-25 bp; a Sharpe-0.4 cell earns ~2.5 bp a month vs ~one tick round trip). Noise binds.
- Correlation with CLOCKWF-1: expected 0.0-0.1 daily, but persistent level/slope exposure.
- Closest tested: STATEWF-1 (same machine, trend and slope states never held); RULEWF-1; XSROOTWF-1.
- Honest prior: ~5% pass the 2019-24 gate; ~2% become a usable sleeve.

## 5. Recommendation

Propose nothing; record the lens as closed. Reopen only with a slow input that is not a function of public prices (e.g. desk positioning, unavailable) or as a conditioning input inside FEAT-1, never as a sleeve with its own window.
