# VRP-1 · Selling delta-hedged one-month 20-delta Treasury futures strangles: pre-registration

**Closed 2026-12-07 before freezing: not tradable.** The owner confirmed that the desk cannot trade
options on futures. No holdout was declared, no extract was kept, and no option P&L was computed in
any window. The text below is the draft as it stood, kept as a record of the design; if the desk's
mandate changes, it must be re-registered (dates, prior exposure and windows re-checked) before any
number is computed.

**How the payoff was chosen (before any option P&L).** The first draft sold the at-the-money
straddle. Gemini Deep Research #36 (`research/lit/gemini_app/option_vrp_2026-12-07.md`, sources
checked by Grok in `grok_dr36/check.md`) points the premium at out-of-the-money strikes: on CME
settlements 1991-2018 the buyer of a one-month 10-year option held to expiry loses on average about
41% (puts) and 11% (calls) of premium at 1% out of the money and 71-76% at 3% (Bakshi, Crosby and Gao,
unhedged); across 19 CME markets the gamma premium is about twice as large in strangles as in
straddles (Dew-Becker, Giglio and Kelly 2021). The hedged ATM straddle has its own evidence (Choi,
Mueller and Vedolin: long Sharpe about -1.05 on 10-year, to 2012), while Heston and Todorov's ATM
straddle (Sharpe about -0.29 for the buyer, 2006-2020, hedging not stated) is weak next to their
hedged variance portfolio (2.97 for the seller, gross). No paper compares hedged OTM and ATM
Treasury positions directly. H1 is a short one-month 20-delta strangle, delta-hedged daily. DR#36 also proposes long 5-delta wings for
margin and tails; at about 7% IV a one-month 5-delta OZN option is worth about 3 ticks, so at the
decision cost of two ticks a crossing the wings cost most of their value and the condor's total cost
is about 30% of its net credit (against about 12% for the strangle and 4% for the ATM straddle; the
arithmetic is in section 4). The wings become secondary S3 and the tails are policed by the stress
gate. The ATM straddle is secondary S1. OZB and weekly options were dropped from the secondaries
(negative 30-year evidence; costs at one week). This choice used the literature and cost arithmetic
only.

Written by Claude on 2026-12-07. The hypothesis comes from published work before any of our data was
read for it: buyers of Treasury options pay more than the volatility that follows (a variance risk
premium), so a seller who hedges the direction daily earns that premium. What was read for this
registration: the literature notes listed under "Mechanism and sources", the option cost and stress
cards (`research/lit/option_costs/`, `research/lit/option_stress/`), the coverage reports of the IV
panel and of the settlement chain (`research/data_reports/zn_option_iv.md`, `option_chain.md`; counts,
open-interest medians and ten published IV levels on event dates, no option P&L), the option spread
measurement (`research/data_reports/option_spreads.md`; section 2b), and the project
records of every study that read Treasury option data (section 2b). **No straddle P&L, option return
or realized-versus-implied comparison has been computed by anyone in this project, in any window.**

Category: Volatility and options › Variance risk premium (book E: about one month). Study level
**L2**. Instruments: CME options on 10-year note futures (`OZN`), with 5-year (`OZF`) and bond
(`OZB`) options as secondaries; hedges in the option's own underlying future.

```
name / family / version: VRP-1 / options.variance_risk_premium / v1
                (alias neighbour of EVP-1's options.event_variance_premium, a card never studied;
                VOL-1 used option skew as a signal for futures, a different payoff)
lineage:        Gemini Deep Research #35 (research/lit/gemini_app/rates_strategies_2026-12-07.md) and its
                Grok check (grok_dr35/check.md); Choi, Mueller and Vedolin (Review of Finance 2017);
                Heston and Todorov (2006-2020, gross); Bakshi, Crosby, Gao (settlement-based option
                returns, AFA 2019); Wright (NBER 28306, event premia). Gemini DR#36 (research/lit/gemini_app/option_vrp_2026-12-07.md: payoff,
                tenor, wings, hedge clock); Dew-Becker, Giglio and Kelly (JFE 2021).
mechanism:      Investors and dealers' clients buy Treasury options as insurance against rate shocks
                (MBS convexity hedgers, callable-note issuers' hedges aside, asset managers' tail hedges);
                the seller who warehouses that risk is paid a premium for bearing jump and volatility
                risk. A daily delta hedge removes the direction and leaves the premium plus the
                variance surprise.
question:       Does selling a one-month OZN 20-delta strangle each month, delta-hedged daily at the
                settlement and held to expiry, earn a positive net P&L after option and futures costs,
                at N contracts a leg (USD 3k DV01 of underlying), and does it survive the 2023-2026
                stresses?
target:         H1 (decides). Net USD per trade per unit (one trade per monthly expiry), and the same in
                bp per USD 3k DV01 (USD / 3,000).
inputs+latency: Daily exchange settlements of options and futures (14:00 Chicago futures settlement
                clock), from `features/v1/option_chain`; every value used at session s is published by
                `available_at` of s, and every trade is filled at a settlement of s or later.
universe/time:  OZN serial and quarterly expiries 2010-07 .. 2026-11 (development and validation never
                computed for this payoff); holdout expiries 2023-01 .. 2026-11-20; forward from the
                December 2026 expiry.
landing shape:  book E, one strangle a month held to expiry (short overlaps of a few days between
                expiries), delta-hedged daily; always in.
kill criteria:  section 7, fixed at freezing.
```

**Candidate card (`PROCESS.md` section 1).**

| field | content |
|---|---|
| question | Does a daily-hedged short one-month OZN 20-delta strangle earn more than its costs? Benchmark: zero, the unhedged strangle, and the hedged ATM straddle (S1). Falsified by a holdout mean net ≤ 0, NW t < 1.0, or a stress loss not recovered (section 7). Decision it changes: whether a volatility sleeve, uncorrelated by construction with the directional calendar sleeves, enters the book. |
| sample | One trade a month: about 102 development, 48 validation and 47 holdout trades. The holdout can detect an annual Sharpe of about 1.0 at t 2.0, and 0.5 at t 1.0 (section 4). |
| portfolio fit | Short volatility, no fixed direction. Overlaps EOM-1 at every month end (EOM-1 is long ZN the last three sessions); a large rally makes EOM-1 money and costs VRP-1 gamma, a large sell-off costs both. Common stress: shock months (March 2020, 2022, March 2023, April 2025, March 2026). The book must cap it by premium or vega, not by DV01. |
| counterparty | The seller is paid by hedgers who buy protection (dealers' clients, asset managers, convexity hedgers); the trade is a risk transfer, not a forecast. |
| level | L2: round 1 by roles, red team, one holdout run by Claude, then a forward ledger. |
| owner question | Treasury futures options are not on the desk's tradable list (`AGENTS.md`). The verdict does not depend on it; the use field stays `none` until the owner confirms the desk can trade them. |

## 1. Definitions

All prices from the settlement chain (`features/v1/option_chain`, `research/data_reports/option_chain.md`).
A session is a valuation date of the chain (14:00 Chicago settlement clock). Point = USD 1,000 per contract.

1. **Expiries.** Every `OZN` serial or quarterly expiry X (one a calendar month; the last trading day
   L(X) is the Friday at least two business days before the last business day of the month before
   the option month, as in the definitions). Weeklies are not in H1.
2. **Entry session** E(X): the first session with calendar days to expiry ≤ 30 on which the
   strikes below can be chosen and every leg has a settlement. If none exists with at least 15
   calendar days to expiry, X is skipped and listed.
3. **Strikes**, chosen with the deltas of the previous settlement (E − 1, chain column
   `futures_delta`, contracts of series X live on E): the short put is the put whose delta is nearest
   −0.20 and the short call the call nearest +0.20, ties to the strike further from the money. If a
   strike cannot be chosen (missing deltas on E − 1), the entry moves to the next session. Strikes are
   locked for the life of the trade. S1 uses the strike nearest F_E (ties to the lower strike) for
   both legs; S3 adds a long put nearest −0.05 below the short put and a long call nearest +0.05 above
   the short call (the next listed strike out if none qualifies).
4. **Size.** One unit = N(X) contracts on each leg, N = round(3,000 / (F_E × 1,000 ×
   6.3 / 10,000)), the number of futures contracts whose DV01 at the project's fixed ZN duration (6.3)
   is USD 3k. Fixed for the trade. (S2: duration 4.1 for ZF.) The book sizes this sleeve by premium or
   vega later; the gates do not depend on N.
5. **Hedge (causal clock).** On each session s from E to the session before L, at the settlement:
   the hedge holds h_s = round(N × Σ_legs w_i Δ_i,s) contracts of the option's underlying future
   (w = +1 for a short leg and −1 for a long leg (S3's wings), so the hedge offsets the position's
   delta), where
   each Δ is the undiscounted Black-76 futures delta computed from **that leg's implied
   volatility at the previous settlement (s − 1)**, the futures settlement F_s and the time to expiry
   at s. A trader at the 14:00 Chicago close knows F_s (approximately) and yesterday's volatility, not
   today's settlement-implied delta, so the registered hedge never uses an IV published after the
   fill. The sale on E is at E's option settlements (strike chosen on F_E, a trade-at-settlement
   assumption covered by the crossing cost); the first hedge uses E − 1's IV of the same contracts
   (if they have none, the ATM IV of the same series on E − 1). If a leg has no valid previous IV, its delta is the intrinsic
   limit for a boundary mark (0 out of the money, ±1 in the money; chain column `delta_source`), and
   otherwise h_s = h_{s−1}. The fill is at F_s and pays `desk-v1`. Sensitivities (reported, never
   deciding): the idealised same-settlement delta, and the fully lagged delta Δ_{s−1}.
6. **Missing settlements.** A session without a settlement for a leg or the future carries the
   position: no re-hedge, and that session's P&L is booked at the next session with all marks.
   Holidays, the seven 2014 sessions with no option settlements and 2020-02-27 (no futures marks) are
   handled this way, never by dropping the expiry. The trailing partial session 2026-11-30 is outside
   every window. Contracts are tracked by the chain's `contract_key` (option root, series, strike,
   side), never by symbol or instrument id, so the 2016 ZB strike-symbol rename and the 2017 Wednesday
   re-listings cannot break a position.
7. **Expiry.** On L, every leg is settled at intrinsic on the futures settlement F_L
   (max(F_L − K, 0) for a call, max(K − F_L, 0) for a put; the 14:00 Chicago classification; strictly in
   the money is exercised, at the money is abandoned). The assigned futures (one per in-the-money option) and the
   hedge futures are closed at F_L. Early exercise is ignored (American options at the money with
   about one month to expiry; stated as a limitation). **The expiry-day option settlement is never
   used** (out-of-the-money expiring options settled at the 1/64 cabinet before 2021 and at zero
   after; review finding 3); only the intrinsic on F_L, the chain column `intrinsic_px`.
8. **P&L** (USD, per unit, session by session): option legs −N × 1,000 × Σ_legs w_i Δ(settlement_i);
   hedge leg h_{s−1} × 1,000 × (F_s − F_{s−1}); on L, the intrinsic replaces the option settlement.
   Premium is received at E; financing of the premium and margin are ignored (stated). Trade net =
   sum over sessions minus costs.
9. **Costs (decision, `opt-v1`, in `PROCESS.md`):** the entry crosses
   **two ticks of the option per contract on each leg** (`OZN` 1/64 point, USD 15.625; `OZF` 1/64 in
   every year, the conservative reading; `OZB` 1/64) plus **USD 1.71** in fees per contract; nothing
   on the expiry exit except **USD 0.55** per exercised or assigned contract; every hedge change and
   the closing of hedge and assigned futures pay **`desk-v1`** for an order of that many contracts.
   **Stress `opt-v1.5`:** three ticks per leg. Reported beside both: one tick, **`opt-m1`** (half a
   tick per crossing, the width measured from 2025-12..2026-11 Globex trades,
   `research/data_reports/option_spreads.md`), and the break-even number of ticks. The decision stays
   at two ticks because the measurement covers one recent year of small Globex prints only, while the
   development window starts in 2010; the verdict text states the measured width beside it.
10. **Windows** by the expiry date L (section 2). Theoretical-flag rows are used (they are the
    exchange's official settlements); a sensitivity drops trades with a theoretical-flagged leg on any
    session (rounded Friday preliminaries of 2015-11..2017-05 are not theoretical). Friday marks are
    preliminary by the +41 h publication cutoff; used as published. Open interest and volume are not
    inputs. The futures delta is undiscounted and the options are treated as European (Black-76, a
    flat 3% rate): declared limitations.
11. **Data version.** The chain rebuilt after the Antigravity fixes
    (`research/data_reports/review_agy/OPTION_CHAIN_FIXES.md`); the extract records its manifest.

## 2. Windows (`configs/holdouts.toml`, `[vrp1]`, by last trading day L)

| window | expiries | trades | status | use |
|---|---|---|---|---|
| development | 2010-07 .. 2018-12 | about 102 | option payoff never computed | gate 1 |
| validation | 2019-01 .. 2022-12 | 48 | option payoff never computed; IV features read as INTRA-1 inputs | gate 2 |
| holdout | 2023-01 .. 2026-11-20 | about 47 | option data never read (2b) | decides, once |
| forward | from 2026-12 | 24, then 36 | data that do not exist yet | validated |

### 2b. Prior exposure, stated in full

- **ZN option settlements and IV, 2010-2022, were read** by: the IV panel build and its report (ten
  ATM IV levels on 2013-06, 2020-03 and 2022-09 event dates are published), VOL-1 (25-delta skew as a
  month-end signal for ZN; development and validation; rejected), INTRA-1 (Block F option features
  2010-2018 in round 1, and 2019-2022 in holdout A, as forecast inputs for futures), OPX-1 (open
  interest and pinning on weekly expiry days; development and validation), GAM-1 (L0, development
  only). None computed an option P&L, a straddle return, or realized versus implied volatility.
- **2023-2026 option settlements were never read for a payoff** by any study or holdout run:
  VOL-1's, OPX-1's and TAIL-1's holdouts are declared and unrun; INTRA-1's holdout B extract cut
  option rows before 2023-01-01. **One exception, a cost measurement:** on 2026-12-07, before this
  registration was frozen, Claude measured the effective half-spread of `OZN` and `OZF` options from
  Globex trades of 2025-12..2026-11 (`scripts/measure_option_spreads.py`,
  `research/data_reports/option_spreads.md`). It read trade prices, aggressor sides and sizes, and
  priced each trade against a Black-76 mid from the previous and same-session settlement IV; it
  reported only spreads in ticks and print sizes by delta and days to expiry. No option return,
  straddle or strangle P&L, IV level or realized-versus-implied comparison was computed or looked at.
  It changed one thing here: the `opt-m1` row in definition 9 (reported, never deciding). The chain's coverage report (2023-2026 rows) gives counts and open-interest medians
  only. ZN futures in 2023-2026 were read by many holdouts (EOM-1, FOMC-1, SEAS-1, ONI-1, INTRA-1/2,
  EMR-1); the realized volatility of those years is public knowledge (MOVE peaks in March 2023,
  April 2025, March 2026; `research/lit/option_stress/`), and the option-implied level is not known
  to the author.
- **Unrun holdouts sharing the dates and reading ZN options:** `[vol1]`, `[opx1]`, `[tail1]` (ES
  options). They list this run as prior exposure afterwards.

## 3. Statistics

Per window, never pooled across windows, the holdout read once: trades, mean gross, mean cost (option
and hedge separately) and mean net per trade in USD per unit and in bp per USD 3k DV01; median, s.d.,
hit rate, skewness, the worst and best trade and the mean without each; NW t of the trade series in
date order (lag max(floor(4(T/100)^(2/9)), 2)); annualised Sharpe √12 × mean / s.d.; the daily P&L
series (all sessions, overlaps summed) with its NW t and maximum drawdown; by year;
leave-one-year-out t range; net at one, two (decision) and three (stress) ticks and break-even ticks;
the premium collected and the share of it kept; the theoretical-flag sensitivity.

**Benchmarks (reported, never gates):** zero; **(b) the unhedged short strangle** held to expiry
(same entries, strikes, costs without hedge trades); **(c) the variance carry**: entry ATM IV squared
minus realized variance of the future's daily settlement returns over the hold (a description of
the premium, not a P&L).

**Stress table (every window):** net P&L of trades whose life overlaps 2013-05-01..2013-07-31,
2014-10-01..2014-10-31, 2020-03-01..2020-04-30, 2022-01-01..2022-12-31, 2023-03-01..2023-04-30,
2025-04-01..2025-04-30, 2026-03-01..2026-04-30, each with the number of later trades needed to
recover it (section 7, gate 4).

## 4. Power, written down now (from published numbers; no data read)

Black-76 arithmetic at F = 110 and a one-month price IV of 7% (σ√T ≈ 2.2 points; published levels
6-9%): the ATM straddle is worth about 1.8 points (about 113 ticks), a 20-delta option about 0.25
point (16 ticks), a 5-delta option about 0.05 point (3 ticks). Decision cost per contract-leg: two
ticks plus USD 1.71. So the entry costs about 4% of premium on the straddle (S1), about 12% on the
20-delta strangle (H1: 32 ticks of credit, 4 ticks of cost) and about 32% of the net credit on the
condor (S3: 26 ticks of net credit, 8 ticks of cost), before hedge trades. Credit per unit of about
43 strangles: about USD 21k. Evidence on the premium: Bakshi, Crosby and Gao find the long 10-year
straddle held to expiry loses about 11% of premium (s.d. about 80%); out-of-the-money buyers lose
more (about 41% and 11% of premium at 1% out of the money, 71-76% at 3%; Bakshi, Crosby and Gao,
1991-2018, unhedged); Choi, Mueller and Vedolin put the delta-hedged ATM straddle at an annual Sharpe
of about 1.05 for the seller to 2012. If OTM buyers lose 25-40% of premium, the strangle keeps
about 8-13 ticks gross against 4 of cost. **Prior for the net annual Sharpe of H1: 0.3 to 1.0**,
about USD 2-4k a trade per unit, USD 100-200 a day.
Holdout (47 trades): expected t ≈ Sharpe × √(47/12) ≈ 1.0 at 0.5 and 2.0 at 1.0; P(t ≥ 1.0) about 0.5
and 0.84; P(t ≥ 2.0) about 0.16 and 0.5. The holdout can validate only if the Sharpe is near the top
of the prior.

## 5. Secondary family (at most three; reported in every window, never decide; Holm one-sided)

1. **S1, OZN ATM straddle:** the same entry, hedge, expiry and costs, strike nearest F_E (the payoff
   of Choi, Mueller and Vedolin and the benchmark of Heston and Todorov).
2. **S2, `OZF`** options, the H1 rule (duration 4.1, ZF hedge, `desk-v1` ZF; `OZF` tick taken as 1/64
   in every year).
3. **S3, OZN iron condor:** H1 plus long 5-delta wings (definition 3), DR#36's first rule without its
   regime gates.

3 tests. Reported, not counted: benchmarks (b) and (c), the stress table, the flag sensitivity.

## 6. Expectations written down now

The literature says the premium was large before 2012 and the best paper after that is gross. The
holdout years hold three volatility shocks (March 2023, April 2025, March 2026) and a high-volatility
regime in which implied volatility may have stayed above realized. I expect development to pass, the
2020 and 2022 trades to show the tail, and the holdout mean to be positive with t between 0.5 and 1.5.
My prior that the holdout passes the watch gates is about one in two, and that it validates about one
in six.

## 7. Gates (fixed at freezing)

Each window at `opt-v1`, USD 3k DV01 of underlying per unit, H1 only.

1. **Development:** mean net > 0 and NW t ≥ 1.0 (the book's admission bar), else **rejected**.
2. **Validation:** mean net > 0, else **rejected**.
3. **Holdout** (Claude, once): mean net ≤ 0 → **rejected**; NW t < 1.0 → **rejected**.
4. **Stress recovery** (all windows): for each stress period in section 3 with at least 12 later
   trades in data, the cumulative net must regain its level before the stress within 12 trades of the
   stress's last trade; a failure in development or validation → **rejected**, in the holdout →
   **rejected**. Periods with fewer than 12 later trades are reported as "cannot check".
5. Otherwise holdout NW t ≥ 2.0 → **validated**; else **watch**, use **forward watch** (use `none`
   while the owner question in the card is open).

**Forward** (after watch): at 24 and 36 forward trades, mean net ≤ 0 → rejected; holdout-plus-forward
NW t ≥ 2.0 → validated; at 36 otherwise closed as watch.

## 8. Process

`PROCESS.md` applies (studies by role, from 2026-12-07):

- **Extract** `scripts/study_extract_vrp1.py` → `data/studies/vrp1/`: chain rows of `OZN` and `OZF`
  serial and quarterly options with trade dates ≤ 2022-12-31 and expiry
  ≤ 2022-12-31 (a trade straddling the year end belongs to validation by its expiry and is complete
  in the extract only if its expiry is ≤ 2022-12-31), the underlying futures settlements, sessions,
  and the desk's per-order cost for ZF and ZN at USD 3k DV01.
- **Round 1:** Codex (implementation: the registered rule, the pure trade function the holdout calls,
  costs, stress, cost sensitivity) and Claude (mechanism: premium versus realized variance by year and
  regime, entry IV level, event content of each month, hedge error decomposition into gamma, vega
  and hedging-frequency parts). Each from `research/briefs/signal_vrp1_study.md`; blind to each other.
- **Red team** (Antigravity or Grok): look-ahead in settlements and deltas, the expiry handling,
  missing-day carry, cost arithmetic.
- **Holdout:** plan and script committed first; one run; receipt in `HOLDOUT.md`; then FINAL,
  `decision.json`, trials, registry, page.

## Mechanism and sources

- Gemini Deep Research #35, `research/lit/gemini_app/rates_strategies_2026-12-07.md`, and Grok's
  check, `research/lit/gemini_app/grok_dr35/check.md`: Treasury option variance premium as the one
  new uncorrelated family testable on held data; Heston-Todorov long-variance Sharpe −2.97 (10-year,
  2006-2020, gross); Choi, Mueller and Vedolin, variance swaps 1.1-2.4 after bid-ask to 2012,
  delta-hedged ATM straddle 0.5-1.1.
- `research/lit/option_stress/README.md`: no public post-2012 P&L of this book; Bakshi, Crosby and
  Gao settlement-based straddle returns; Wright's event premia; stress volatility levels.
- `research/lit/option_costs/README.md`: ticks, fees, exercise, and the missing at-the-money width.
- Gemini Deep Research #36, `research/lit/gemini_app/option_vrp_2026-12-07.md`: the premium sits
  in out-of-the-money strikes; ATM straddle +0.29 and variance portfolio 2.97 gross Sharpe on 10-year
  options 2006-2020 (Heston and Todorov); one-month tenor; once-daily hedge near the 14:00 Chicago
  settlement; no measured net evidence after 2020. Grok's check of its sources:
  `research/lit/gemini_app/grok_dr36/check.md` (claims partly supported; numbers above are the
  checked ones).

## Amendments

(none)
