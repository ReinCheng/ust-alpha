# Round 51 scout: published rates anomalies whose exact rule is untested here

Claude (scout), 2026-12-10. Lens: peer-reviewed or well-documented Treasury / rates futures anomalies.
No returns or P&L were computed. Only event dates were counted (FOMC calendar
`data/studies/intra1_hb/calendars/fomc_events.csv`, a business-day calendar). No data dated 2025 or
later was read except to count dates. No cost parameters are printed; "cost" below means the brief's
~0.3-1 bp round trip, or the repo's cost IDs (`desk-v1`, `tick-v1`) by name.

## 1. Bottom line

Nearly every classic rates-calendar anomaly already has a card here, usually more than one, and the
calendar clocks are covered by CLOCKWF-1/-2 (21 + about 40 clocks x 4-6 windows). Three published
rules have **never been run**. All three were written up in `research/signals/QUEUE_proposal_2026-12-05c.md`
(MPS-1, PER-1, and the FOMC-cycle reserve row) and have no row in `research/trials.csv` or `L0/`:

| rank | card | source | events 2010-2024 | gross vs cost (paper) | prior |
|---|---|---|---|---|---|
| 1 | **MPS-1**: predictable FOMC surprise, ZT/SR3 statement window | Bauer and Swanson (AER 2023) | 119 scheduled statements | 0.2-0.5 bp vs 0.3-1 bp: 0.3-1.5x | about 10-15% |
| 2 | **FOMCWK-1**: Fed put in FOMC-cycle even weeks, SR3 red pack | Cieslak, Morse and Vissing-Jorgensen (JF 2019) | 236 week-2/4 windows; 153 clear of month-end; about 70 after the ES-down condition | unknown; needs >= ~1 bp a window | about 5-10% |
| 3 | **PER-1** (closure only): intraday return periodicity in ZN | Heston, Korajczyk and Sadka (JF 2010) | ~3,760 sessions x 11 slots; ~5,000 trades | <= 0.05 bp vs 0.3+ bp: < 0.2x | money ~2%; IC ~15% |

Nothing here is a strong lead. MPS-1 is the only card where the paper's effect size reaches the cost.
FOMCWK-1 has a mechanism but no published bond-return result. PER-1 is a cheap check that closes
the last intraday-seasonality family and is not expected to make money.

## 2. Coverage check: candidates from the brief (all already tested)

| anomaly (source) | exact published rule | closest card(s) here | status | untested residue? |
|---|---|---|---|---|
| Intraday momentum (Gao, Han, Li and Zhou, JFE 2018, https://doi.org/10.1016/j.jfineco.2018.05.009; Baltussen, Da, Lammers and Martens, JFE 2021, https://doi.org/10.1016/j.jfineco.2021.04.029) | prev close -> t-30m predicts last 30m; first half-hour + 12th half-hour (SPY) | SEAS-1 (3 predictors x 3 windows, 7 contracts; SEAS-1b UB holdout negative), LETF-1 (UB 15:30-15:59), GAMMA-2 | rejected | none; the 16:00 post-2021 strike was covered by LETF-1/CLOSE16-1 |
| Pre-announcement drift, non-FOMC (Kurov, Sancetta, Strasser and Wolfe, JFQA 2019, https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2637528) | 30-min pre-release drift toward the surprise | PRE-1 (ISM mfg/svc, CB at 10:00), PREMAC-1, CLOCKMIN-1 (T-60..T) | rejected | other 10:00 releases (home sales, UMich) have no calendar on disk |
| Employment-day / announcement premium (Jones, Lamont and Lumsdaine, JFE 1998, https://econpapers.repec.org/RePEc:eee:jfinec:v:47:y:1998:i:3:p:315-337) | long bonds over announcement day | ANN-1 (NFP/CPI/PPI), PREMAC-1, NFPREV-1, CLOCKWF W1-W4 on NFP/CPI/PPI/ECI | rejected / in book menu | none |
| Uncertainty-conditioned pre-announcement premium (Hu, Pan, Wang and Zhu, JFE 2022) | S&P prior close -> release-5m | ANN-1 (bond analogue) | equity result only | a vol conditioner on ANN-1: not proposed (conditioners added nothing in EOM-1/FOMC-1) |
| Turn of month by maturity (Soebhag, Verwijmeren and Martinetti 2026, https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7601879; Etula, Rinne, Suominen and Vaittinen, RFS 2020, https://ideas.repec.org/a/oup/rfinst/v33y2020i1p75-111..html) | duration-scaled futures last day; liquidity pressure T-4..T | EOM-1 (+ refinements by tenor), EOMREV-1, EOMC-1, EOMSEAS-1, TDM10-1, CLOCKWF month-end | EOM-1 watch; rest rejected | none |
| Auction cycle (Lou, Yan and Zhang, RFS 2013, https://doi.org/10.1093/rfs/hht034; Fleming, Liu and Nguyen, NY Fed SR 1188, https://doi.org/10.59576/sr.1188) | pre-auction cheapening, post-auction recovery; intraday pressure | AUC-1, AUC-1b, AUC-2, AUCMID-1, TWINAUC-1, CLOCKWF auctions by tenor | rejected / in book menu | none |
| Payday / Social Security days | no Treasury-futures paper found | CLOCKWF-2 added the 15th, month start, claims | not proposed | SS Wednesdays: no literature, weak mechanism, widens the menu |
| FOMC cycle, even weeks (CMVJ, JF 2019) | equity premium earned in weeks 0, 2, 4, 6 | FOMC-1 covers week 0 (T-2..T+1); EQS-1 is the monthly Fed-put STIR card | **weeks 2/4 never tested** | **card 2** |
| Pre-FOMC Treasury drift (Lucca and Moench, JF 2015, https://doi.org/10.1111/jofi.12196: none in Treasuries; Pan and Peng working paper, https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf, unverified version) | day before FOMC | FOMC-1 H1 (T-2..T+1), FOMCSTIR-1, CLOCKWF FOMC W2 | FOMC-1 validated (watch in book) | none |
| Post-FOMC bond drift (Brooks, Katz and Lustig, NBER w25127, https://www.nber.org/papers/w25127) | yields drift with the surprise for weeks | PFD-1 (20 sessions), FOMCSIGN-1, FOMCCRV-1, MMOM-1 | rejected | none |
| Predictable FOMC surprises (Bauer and Swanson) | surprise regressed on pre-meeting news | **none run** (MPS-1 proposed 12-05, never started) | untested | **card 1** |
| Weekend / holiday (Johnston-Kracaw-McConnell-type day-of-week) | Monday / pre-holiday returns | WKD-1, WKD-2, GAP-1, HOL-1, HOLI-1 | rejected | none |
| End-of-day reversal / settlement pressure (Bogousslavsky and Muravyev, JFM 2023 for equities) | close pressure reverses | SETREV-1, SETMOM-1, SETLVL-1, CLOSE16-1 | rejected | none |
| Bond-equity lead-lag (Andersen, Bollerslev, Diebold and Vega, JIE 2007: same-interval only) | ES leads ZN | XA-1 (324 cells + 78 variants), EQS-1, EMR-1, EQDD-1 | rejected | none |
| Overnight drift (Boyarchenko, Larsen and Whelan, RFS 2023; equity) | post-selloff rebound at European open | ONI-1 (+ price-fade benchmark), ONINV-1, OPENVOL-1 | rejected in holdout | none |
| Seasonal affective / fall-spring Treasury seasonality (Kamstra et al.) | long Sep-Nov, short Mar-May | SEAS-3 | rejected | none |
| Intraday periodicity (Heston, Korajczyk and Sadka) | same slot at daily lags | SEAS-2 (static hour book) only | **dynamic rule never run** | **card 3** |
| ECB information-shock spillover (Jarocinski; card ECB-1) | US front end follows ECB info shocks for 3 days | none | untested | **not testable**: needs EA-MPD surprises and euro-rate/Stoxx intraday data, not on disk |

## 3. Card 1: MPS-1, predictable FOMC surprise in the statement window

- **Source.** Bauer and Swanson, "An Alternative Explanation for the 'Fed Information Effect'", AER
  113(3), 2023, https://doi.org/10.1257/aer.20201220 (NBER w27013, https://www.nber.org/papers/w27013);
  and "A Reassessment of Monetary Policy Surprises and High-Frequency Identification", NBER Macro
  Annual 37, https://www.nber.org/papers/w29939. The repo's 12-05 reading of AER Table 3 (author copy
  text read then): 30-minute surprises on pre-meeting news, 1990-2019, N 217, R^2 0.12-0.20; S&P 500
  and commodity coefficients positive (a rally predicts a hawkish surprise). Not re-read today.
- **Mechanism.** Markets under-estimate how strongly the Fed responds to public news since the last
  meeting, so the statement corrects them in a predictable direction. The authors call the
  predictability ex post (learning the reaction function), which is the main risk.
- **Exact rule (as frozen in `QUEUE_proposal_2026-12-05c.md` #41, unchanged).** News window: 15:00
  mark of the session after the previous scheduled statement to the 15:00 mark of the session before
  this one. z_ES = ES log change / its trailing sd; z_COM = equal-weight CL, HG, GC log change / sd;
  c = (z_ES + z_COM)/2. Position w = -clip(c, -1, 1) x USD 3k DV01 in ZT front. Enter at the close of
  the 1-minute bar 10 minutes before the statement time; exit at the close of the bar 20 minutes
  after. `desk-v1`, two orders; stress `tick-v1`. Secondaries as in the proposal (SR3/GE 2nd-4th,
  ZQ meeting month, slope + payrolls added, expanding OLS weights, exit at 15:00, non-ZLB only).
- **Events.** 119 scheduled statements 2010-2024 (94 at 14:00, 17 at 14:15, 8 at 12:30), 8 per year
  (7 in 2020); 8 unscheduled excluded. About 2010-2015 is zero-lower-bound with tiny ZT surprises,
  so effective n is nearer 70.
- **Windows (amended for today's spent years).** Development 2010-06..2018, validation 2019-2022,
  test 2023-2024 once. 2025-2026 is spent for clock and state families: report only, no decision;
  confirmation is forward from 2027-01.
- **Gross vs cost.** Proposal arithmetic: predictable part of ZT's window move 0.3-0.6 bp in sd, a
  sign rule earns 0.2-0.5 bp a meeting gross, against a 0.3-1 bp round trip: 0.3-1.5x. The SR3 red
  pack secondary may carry more surprise per DV01.
- **Closest tested.** CLOCKMIN-1 (FOMC minute windows, fixed sign chosen in training, rejected);
  FOMCSIGN-1 (post-statement, rejected); FOMC-1 H1 (unconditional drift, T-2..T+1). MPS-1 differs:
  the sign changes with pre-meeting news, inside 30 minutes.
- **Honest prior.** About 10-15% that development and validation both pass. One trade a meeting,
  small and noise-bound. The value is a mechanism test that would size every FOMC cell.

## 4. Card 2: FOMCWK-1, the Fed put in FOMC-cycle even weeks (front end)

- **Source.** Cieslak, Morse and Vissing-Jorgensen, "Stock Returns over the FOMC Cycle", JF 74(5),
  2019, 2201-2248, https://econpapers.repec.org/RePEc:bla:jfinan:v:74:y:2019:i:5:p:2201-2248
  (SSRN https://papers.ssrn.com/abstract=2687614). Since 1994 the US equity premium is earned in weeks
  0, 2, 4 and 6 of FOMC cycle time. About half comes from even-week rebounds after stock declines, and
  those rebounds predict later target cuts. That is a "Fed put" sent through informal channels around
  Board meetings. **The searches found no published even-week result for Treasury or STIR returns**
  (searches 2026-12-10; the 12-05 note cites a Gemini claim of no cycle in STIR, unverified). The
  bond side here is an implication drawn from the paper, not something it reports.
- **Mechanism (implied).** If the Fed signals easing in even weeks after equity weakness, front-end
  rates should fall in those weeks, conditional on a prior equity decline. EQS-1 (watch) is the same
  channel on a monthly clock. This card is the weekly clock the paper documents.
- **Exact rule.** Day 0 = scheduled statement session. Cycle week k covers sessions 5k-1..5k+3
  (the CMVJ convention as recalled; **confirm the day convention in the paper before
  pre-registration**). Trade weeks k = 2 and 4 only: week 0 belongs to FOMC-1, and week 6 almost
  always runs into the next meeting. Drop a window if it reaches the next meeting's T-2 or touches a
  month's last three sessions (EOM-1 and CLOCKWF month-end). Condition: ES front change from the
  15:00 mark of session 5k-7 to the 15:00 mark of session 5k-2 (the preceding odd week) < 0. Then
  go long the SR3 red pack (GE 5th-8th quarterlies before SR3 liquidity, a fixed switch date set at
  registration), USD 3k DV01 total, from the 15:00 mark of session 5k-2 to the 15:00 mark of session
  5k+3. Otherwise flat. `tick-v1`.
  Secondaries: (S1) unconditional even weeks; (S2) placebo odd weeks 1/3 with the same condition;
  (S3) ES-up even weeks (should not earn); (S4) ZF instead of the pack; (S5) scale by
  min(-r_ES / 2%, 1).
- **Events (dates counted only).** 236 week-2/4 windows 2010-2024 (118 each). 153 are clear of
  month-end (91 in 2010-2018, 62 in 2019-2024). The ES-down condition should keep roughly 40-50%,
  so about 60-75 trades. Not counted, because it needs returns.
- **Gross vs cost.** No published bond magnitude. The pack round trip (`tick-v1`) is small next to a
  weekly pack sd of several bp. Noise, not cost, decides it: with about 70 trades and a weekly sd of
  ~4 bp (ZLB years lower), the MDE is ~0.7 bp a window, above anything plausible from EQS-1
  (+0.52 bp per book month). Read it on the S1 unconditional set (153) as well.
- **Closest tested.** EQS-1 (monthly ES-down -> long STIR, 3-month hold; watch, validation leans on
  2020-02-28). FOMC-1 (week 0). CLOCKWF-2 included an FOMC blackout clock but no cycle-week clock.
- **Honest prior.** About 5-10%. The bond result is inferred, and n is small. If run, run it as a
  cheap L0 with EQS-1's tranches as a correlation check. A fail also closes CMVJ for rates.

## 5. Card 3 (closure only): PER-1, intraday return periodicity in ZN

- **Source.** Heston, Korajczyk and Sadka, "Intraday Patterns in the Cross-section of Stock Returns",
  JF 65(4), 2010, https://ideas.repec.org/a/bla/jfinan/v65y2010i4p1369-1407.html (arXiv
  https://arxiv.org/pdf/1005.3535.pdf): half-hour returns continue at daily lags for about 40 days.
  Bogousslavsky, JF 71(6), 2016, https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:6:p:2967-3006
  (infrequent rebalancers). Haendler, Heston, Korajczyk and Sadka, "The Intra-Day Stock Return
  Periodicity Puzzle" (SSRN 2025, https://papers.ssrn.com/ab_id=5749704; abstract-level from search).
  Today's search found **no Treasury-futures test** of this design.
- **Exact rule (as frozen in the 12-05 proposal #49).** For 30-minute slot k (09:00-14:30 ET, 11
  slots) on session t: m = mean ZN yield return in slot k over t-20..t-1 minus the slot's expanding
  mean since 2010-06, z-scored by its trailing sd. If |z| >= 1.5, take sign(m) x USD 3k DV01 over
  slot k. Excluded: 08:30/10:00 release slots on release days, FOMC days, 14:30-15:00. `desk-v1`.
- **Events.** About 3,760 sessions 2010-2024 x 11 slots; about 13% trigger, so about 5,000 trades
  (proposal estimate; 2,150 development sessions give about 3,000).
- **Gross vs cost.** 30-minute ZN sd about 1 bp. Any periodicity in one contract is likely
  <= 0.05 bp a trade against a 0.3+ bp round trip, so it fails on cost by construction. Run it as an
  **IC-only** information test (development and validation). A pass would make it an input to the
  INTRA forecast layer, not a sleeve.
- **Closest tested.** SEAS-2 (static hour-of-day book; validation t -3.3; family holdout spent),
  SEAS-1 (last half-hour momentum). PER-1's sign moves with each slot's recent history.
- **Honest prior.** ~2% for money and ~15% for a stable IC. Recommend it only because it is cheap
  and closes the family.

## 6. Considered and dropped

- **ECB-1 (Jarocinski information shocks -> US front end over 3 days).** Untested, with a
  documented multi-day effect, but it needs EA-MPD OIS/Stoxx surprises (not on disk). The proposal
  itself says 6E is no substitute. Blocked by the no-new-data rule.
- **Kurov releases beyond ISM/CB** (existing/pending home sales, UMich preliminary). No release
  calendar on disk; PRE-1's rejection and the 08:30 spent holdout argue against it anyway.
- **Hu-Pan-Wang-Zhu uncertainty conditioner on ANN-1.** A conditioner on a rejected card. Repo
  lesson: conditioners added nothing (EOM-1, FOMC-1).
- **Social Security Wednesdays / payday.** No rates literature found. 401(k) payday flows land on
  the 15th and month-end, already clocks.
- **PNF-1 (Menkveld-Sarkar-van der Wel post-release order flow at 10:00).** A price-discovery
  result, not a return anomaly; OFI-1/INTRA-2 cover the flow family.
- **Fleming-Nguyen-Rosenberg dealer-inventory weekly cycle.** The same calendar as auctions and
  coupon settlement (AUC-2, AUCMID-1, the 15th, month-end).

## 7. Search record (2026-12-10)

- "Cieslak Morse Vissing-Jorgensen FOMC cycle Treasury bond returns even weeks": the equity result
  was confirmed and no bond result found. The NYU and BIS PDFs did not open (404, landing page only).
- "Bauer Swanson ... predictability": publication confirmed (AER 2023; NBER w27013, w29939); the
  table detail comes from the repo's 12-05 reading.
- "intraday return periodicity Treasury futures Heston Korajczyk Sadka": no Treasury-futures test
  found; Baltussen et al. state their effect is distinct from HKS seasonality.
