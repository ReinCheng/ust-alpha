# Research order

Agreed with the owner on 2026-11-30. The roadmap (`docs/ROADMAP.md`, step 5) fixed only the first
study; after each study the next one is chosen by the rules below, and this file records the order and
the reason for each place. Statuses live in `registry.toml`.

## How the next signal is chosen

1. **Data with a long history.** The test must run on data we hold since 2010 (1-minute bars,
   settlements, STIR futures, options), so that development, validation and a one-time holdout can be
   kept apart. Ideas that need trade-by-trade order flow or depth wait until enough months that no one
   has looked at have accumulated (the free trade window is 12 months, depth 1 month).
2. **Effect at least three times the round-trip cost.** GK-112 and AUC-1 were real intraday effects
   that one tick of cost removed.
3. **Strong public evidence** (peer-reviewed or central-bank research) and a clear mechanism.
4. **An unused holdout for that family of events.** Used: Treasury auctions (AUC-1), month ends
   (EOM-1), FOMC meetings (FOMC-1). Still clean: 08:30 releases 2024-01..2025-07 (GK-112 never
   ran its holdout).
5. **Rotate the books**: intraday (A, B), one to ten days (C, D), weeks (E), STIR.

## Done

| # | Signal | Book | Why it came here | Status |
|---|---|---|---|---|
| 1 | [GK-112](https://reincheng.github.io/ust-alpha/signals/gk-112/) fade the first minute after 08:30 releases | A | Roadmap step 5: the only round-3 quick-test survivor testable on 1-minute bars since 2010; release times fixed in advance; hundreds of events | rejected (GK-112C, ride it: watch) |
| 2 | [AUC-1](https://reincheng.github.io/ust-alpha/signals/auc-1/) Treasury auction price pressure | A/B | Roadmap's next two (GK-115, CX-056) need order flow that exists only for the last 12 months, mostly already seen, so no clean holdout; CX-056 was below cost. Auctions: Fed research, minute-exact times, 1,000+ auctions since 2010 | watch (AUC-1b rejected on the holdout) |
| 3 | [EOM-1](https://reincheng.github.io/ust-alpha/signals/eom-1/) month-end duration bid | C | Lesson from 1-2: move to holds of days where the effect is many times the cost; shortlist #2 | watch (first positive holdout) |
| 4 | [FOMC-1](https://reincheng.github.io/ust-alpha/signals/fomc-1/) FOMC-window drift (H1) and statement vs press conference (H2) | C + A | FOMC holdout untouched; moves of several bp against a 1.4 cost; shortlist #1 | H1 validated (holdout +21.2, t 1.22, thin); H2 rejected |
| 5 | [ZQ-1](https://reincheng.github.io/ust-alpha/signals/zq-1/) risk premium in Fed funds futures | E, STIR | Rotate to the STIR book; a published premium (Piazzesi and Swanson 2008) with settlement data since 2010 | rejected (holdout clean) |
| 6 | [SEAS-1](https://reincheng.github.io/ust-alpha/signals/seas-1/) intraday momentum into the 15:00 settlement | A/B | First of the five re-planned signals: daily trades, 16 years of history, a published effect, an unused holdout | rejected (SEAS-1b lost in the holdout, −0.037 bp a day, t −1.76) |
| 7 | [OFI-1](https://reincheng.github.io/ust-alpha/signals/ofi-1/) order-book imbalance and trade flow | A | The highest-frequency candidate and the desk's own execution signal | watch (OFI-1b fade of extreme strip-wide flow: holdout +0.031 bp a day, t 0.84; H1 rejected) |
| 8 | [CRV-1](https://reincheng.github.io/ust-alpha/signals/crv-1/) intraday curve and butterfly reversion | A/B | Spreads revert within minutes to hours; uncorrelated with outright duration | rejected (gross +0.045 bp a trade, about half the legs' cost) |
| 9 | [XA-1](https://reincheng.github.io/ust-alpha/signals/xa-1/) equity and macro futures leading Treasury futures | A | Many trades a day, 16 years of history | rejected (gross edge about half the round trip) |
| + | [REF-1](https://reincheng.github.io/ust-alpha/signals/ref-1/) pre-refunding gain in the long bond | C | A published effect around the quarterly refunding announcement | rejected (lost in 2019-2022; without month-end days nothing is left) |
| + | [SEAS-2](https://reincheng.github.io/ust-alpha/signals/seas-2/) time-of-day drift across the 23-hour session | B/C | Follow-up to SEAS-1 over the whole session | rejected (SEAS-2c lost in the holdout, −0.050 bp a day, t −1.08) |

## Next, in order (re-planned 2026-12-01)

**The owner's target:** a signal or a combination with an annual Sharpe of 2-3 that earns about
USD 3k a day on USD 3k of DV01 (about 1 bp of yield a day), consistently. The desk-cost review
(`DESK-1/SUMMARY.md`) showed that trades firing once a month or once a meeting cannot get there
(EOM-1 and FOMC-1 together: about USD 0.5k a day at USD 3k DV01, Sharpe 0.5-1.3). The target needs
many independent trades a day with small edges that the desk's low execution cost leaves intact,
combined across uncorrelated signals. Every study now pushes its signal to its limit (all
contracts, directions, horizons, filters and sizes, every variant counted) and reports the desk view;
development, validation and one holdout run keep the search honest.

Status on 2026-12-03 (late): 7-9 are done (table above); 10-15 are in study (pre-registered, Claude and
Codex studies in, Grok and Antigravity queued for their quota resets); the home page lists where each
stands. 16-19 come next, in this order.

| # | Signal | Category › subcategory | Why here |
|---|---|---|---|
| 10 | **STIR-1**: the SOFR-EFFR funding basis in SR1-ZQ futures (redefined 2026-12-03) | Rates and funding › STIR basis | Uncorrelated with duration and calendar signals; no published backtest; settlements in hand since 2018 |
| 11 | **ATT-1**: attention-conditioned reaction after 08:30 releases (fade after high pre-release attention, drift after low) | Macro events › Releases | Kroner (FEDS 2025-022); the 08:30 holdout 2024-01..2025-07 is still unused (GK-112 never ran it); attention proxies from futures volume and volatility we hold since 2010 |
| 12 | **REB-1**: pension and 60/40 rebalancing flows (mid-month threshold and month-end), ES against ZN | Calendar and flows › Rebalancing | Harvey, Mazzoleni and Melone (NBER w33554): next-day t −3.5 to −3.7; the mid-month part is not the EOM-1 month-end bid; ES and ZN 1-minute bars since 2010 |
| 13 | **VOL-1**: weekly Treasury variance premium and option-implied skew | Volatility › Options | Uncorrelated with direction and calendar; waits for complete weekly-option data |
| 14 | **COMBO-1**: a book combining the survivors | Portfolio | Uncorrelated small edges are how a Sharpe of 2-3 is reached |
| 15 | **CARRY-1**: 2s10s futures curve carry, weekly, always in (Fed GSW curve + EFFR) | Curve and relative value › Carry | First weekly, calendar-free sleeve; Koijen et al. (JFE 2018); scout proposal 2026-12-03 ranked it first |
| 16 | **TSM-1**: front-end time-series momentum (ZT/ZF, weekly) | Momentum › Policy-path trend | Scout proposal `QUEUE_proposal_2026-12-03.md` |
| 17 | **HLW-1** (= GK-401): fade the long end's overreaction to 2-year impulses (ZT-ZN curve) | Curve and relative value › Short-rate pass-through | Hanson, Lucca and Wright (2021); literature note in `research/lit/` |
| 18 | **XMOM-1**: equity-to-bond cross-asset momentum (ZN, weekly) | Cross-asset › Equity-to-bond | Pitkäjärvi, Suominen and Vaittinen (JFE 2020), checked against the full text (`research/lit/xmom1_psv_2020.md`) |
| 19 | **ANN-1**: the macro-announcement premium on release days | Macro events › Announcement premium | Scout proposal |
| later | 08:30 second design, AUC-1 5-year pre-leg (paper trading), repo, basis, cash relative value | | Lower frequency or missing data |

The order can change when a study teaches something new; every change is dated here.

- 2026-12-01: SEAS-1 moved first (its data and holdout were ready; XA-1 waits for the cross-asset
  symbol mapping); OFI-1 second, because SEAS-1 showed the money sits in the last minutes before
  the settlement, where order flow is the natural next question.
- 2026-12-03: STIR-1 redefined from "SOFR futures leading the 2-year" (Deep Research #10: no evidence,
  edges far below the cost) to the SR1-ZQ funding basis (Deep Research #13), pre-registered in
  `research/signals/STIR-1/README.md`.
- 2026-12-03: next three fixed after STIR-1 round 1 (owner: study each signal one by one, fully):
  STIR-1 is finished first (round 2; Grok and Antigravity round 1 when their quotas return; FINAL;
  WP12), then ATT-1, REB-1, VOL-1, COMBO-1. ROLL-1 was dropped as a stand-alone study (Deep Research
  #8: no roll drift; its month-end part folds into EOM-2, its spread relative value into the basis
  book).
- 2026-12-03 (later): STIR-1 rounds 1-2 by Claude and Codex: rejected (gross edges +0.26 to +0.42 bp a
  trade below the 0.62 bp two-leg cost; one exchange spread order at 0.37 bp does not rescue it); Grok
  and Antigravity round 1 queued for their quota resets. REB-1 (pre-registered, extract, round 1 by
  Claude and Codex): rejected; the rebalancing effect is in equities, the ZN leg is +0.7 price bp per
  one-s.d. signal (t 0.9). ATT-1 (pre-registered after Deep Research #14, round 1 by Claude and
  Codex): rejected; neither fade-after-high-attention nor drift-after-low-attention holds, and
  2022-2024 release moves kept going. SEAS-2c (long UB 18:00-00:00, found by the reconciled trial
  ledger, SEAS-2 Amendment 2) goes to its one holdout run. Next after these: VOL-1 (Codex is building
  the ZN option implied-volatility panel), then COMBO-1.
- 2026-12-03: while Grok and Antigravity were out of quota, Claude helper agents joined: a stand-in
  third VOL-1 study (claude-b), a scout for signals 15-19 (`QUEUE_proposal_2026-12-03.md`), literature
  notes (CARRY-1, HLW-1, XMOM-1). CARRY-1 pre-registered (07ef327) and its round 1 started (Codex,
  Claude; Grok and Antigravity after their VOL-1).
- 2026-12-03 (late): Done table brought up to date (OFI-1, CRV-1, XA-1, REF-1, SEAS-2); 10-15 marked in
  study; 16-19 (TSM-1, HLW-1, XMOM-1, ANN-1) added from the scout proposal; GK-401 is HLW-1.
