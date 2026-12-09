# PAT-2: chart patterns and price levels traded as practitioners trade them (pre-registration)

Written 2026-12-08 by Claude (push time in git), before any return of these rules was computed.

## Why a second pattern study

The owner's view (2026-12-08): technical patterns that many traders use should create the flows
that make them work. Earlier tests (TA scan wave 1 P01-P06, TAD-1, CHART-1) found nothing, but the
audit `research/audit/pattern_tests_audit_2026-12-08.md` shows they were not a fair test of
practice: no neckline or boundary confirmation, percentage tolerances that never bound intraday,
no volume, no pattern stops or targets, many patterns missing, no 2-hour or 4-hour bars, and the
two builds disagreed on trade counts by up to 16x. The literature review
(`research/lit/technical_analysis/chart_patterns_review_2026-12-08.md`) finds the best evidence for
price levels where orders cluster (Osler: round numbers, published levels, faster moves after a
crossing) and finds that breakout pushes tend to reverse. This study fixes the test.

## Rules

- **Patterns:** CP01-CP24 of `research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md`,
  sections 1 (common machinery: ATR zigzag pivots dated at confirmation, ATR-scaled tolerances,
  close-beyond confirmation, relative volume, structural stop, measured-move target, time stop),
  2 (each pattern) and 3 (Treasury adaptation), with **default parameters only** (the catalogue's
  alternatives are reported as sensitivity, never decide). Actual front-contract prices (no
  back-adjustment), no pattern across a roll.
- **Two hypotheses per pattern setting:** H1 follow the confirmed breakout as practitioners do; H2
  fade it (the literature's reversal of the breakout push). Both are in the family.
- **Bars and books:** 5, 15, 30, 60 minutes (intraday book: event quiet windows as the catalogue
  section 3, flat at 14:55 New York) and 2 hours, 4 hours, daily (multi-day book, positions may be
  held overnight; same event rule on entries).
- **Contracts:** ZN decides; ZT, ZF, ZB and UB replicate.
- **Levels (Osler test, part L):** round handles and halves and prior session/week/overnight highs
  and lows on actual ZN prices: (L1) bounce rate, price not beyond the level 15 and 30 minutes after a
  touch within one tick, against random levels drawn from the same price range; (L2) speed of the move
  for two hours after a crossing against random-level crossings; (L3) the trading rules CP21 and
  CP22 as above.
- **Diagnostics for every pattern (direction need not pay):** the Lo-Mamaysky-Wang test that the
  distribution of returns after confirmation differs from unconditional returns at the same time of
  day (Kolmogorov-Smirnov, by horizon 15 minutes to 1 day); volatility after confirmation; volume
  after confirmation against the same-time-of-day median.

## Windows and decision

- Data: 1-minute bars `data/norm/v1/ohlcv-1m/root=ZT|ZF|ZN|ZB|UB/`, years 2010-2024 only (the
  shared seal 2025-01-01 is never read).
- **Stage 1, development 2010-06-07..2018-12-31:** every setting run; Romano-Wolf stepdown on the
  daily net mean over the whole PAT-2 family (both hypotheses, all patterns and bars) for ZN, Hansen
  SPA for the best, BH q-values. A setting goes to stage 2 if Romano-Wolf rejects it, and also the
  five best ZN settings by development net t regardless (so that a weak true effect is not lost to
  the family correction).
- **Stage 2, validation 2019-2022 and recent 2023-2024, read once and only for the stage-2
  settings:** a setting passes if its pooled 2019-2024 daily net mean is > 0 with floored daily t >=
  2.0 (Holm across the stage-2 settings), positive in both 2019-2022 and 2023-2024, gross >= 3x the
  round trip, and at least one replication contract with the same sign. (No pattern rule has ever
  read 2019-2024; the audit confirms it.)
- **Costs:** the decision uses desk-v1 at USD 3k DV01 per order. The owner's lower tier desk-v2 is
  reported beside it and cannot decide until its all-in cost is measured from markouts
  (`research/audit/desk_v2_sensitivity_2026-12-08.md`, step 0).
- **Book use:** a pass is a book candidate under the BOOK rules (admission, correlation < 0.3 with
  the book, forward ledger).

## Integrity checks before any return

Each screener first writes, per pattern, bar size and contract, the number of detected and confirmed
patterns in development and ten sampled geometry plots per pattern on ZN, and states them in its
REPORT before computing any return. The two independent builds must agree on ZN confirmed counts
within 25% for each pattern and bar size; where they do not, that setting is reported as
ill-defined and cannot pass.

## Who screens what

Six independent Claude background agents (Codex and Antigravity are out of quota):
- Intraday bars (5, 15, 30, 60 minutes): `research/signals/PAT-2/claude_a/` and `claude_b/`.
- Multi-day bars (2 hours, 4 hours, daily): `claude_c/` and `claude_d/`.
- Levels (part L): `claude_e/` and `claude_f/`.
Pairs never read each other's folders. Run ids: `claude-r0-20261208` (a, c, e) and
`claude-r1-20261208` (b, d, f).

## Results

Six independent Claude screens, all complete (`claude_a` to `claude_f`). Every screen wrote its
rulings and its pattern counts before computing any return; 2019-2024 was read once, only for each
screen's frozen stage-2 list.

**Count agreement (integrity check).** ZN confirmed patterns in development: intraday screens A
and B agree within 25% in 71 of 96 pattern-bar cells (18 identical); multi-day screens C and D in
38 of 72 cells. The disagreements are mostly low-count cells and three definitional families
(rectangles CP10, channels CP19, failed breakouts CP22 on 30 minutes); under the rule those settings
are ill-defined and could not pass. The earlier scan's up-to-16x disagreement is gone.

**Verdict (Claude, 2026-12-08): PAT-2 rejected. No pattern, level or setting passes.**

| part | screens | stage 1 (development 2010-2018) | stage 2 (2019-2024, five settings each) |
|---|---|---|---|
| intraday patterns, 5-60 minutes | A, B | Romano-Wolf rejects 0 of 192 ZN settings in both; SPA p 0.57-0.63; ZT, ZF, ZB, UB also none | all fail (A: no setting positive in 2019-2022, best pooled floored t 0.57; B: 1-10 trades each, t -0.54 to 1.01) |
| multi-day patterns, 2h, 4h, daily | C, D | 0 of 144 in both; SPA p 0.94; best ZN t 1.51 | all fail (0-4 trades each; best floored t 0.76 and 1.41) |
| price levels (Osler L1, L2) and level rules CP21, CP22 | E, F | no bounce effect at round numbers or prior highs and lows (ZN within about +/-1 pp of random levels; Osler's FX effect was +4 to +6 pp); after crossing a round number the next 15 minutes are more volatile but not directional; L3: 0 of 28-32 settings, all lose at desk-v1 | all five fail in both screens |

- Classic shapes are rare once confirmation is required (for example 16 head-and-shoulders and 65
  double tops on ZN 15-minute bars in nine years), so most shapes cannot be tested with power on one
  contract. Double and triple tops and bottoms and broadening formations never trade at the
  catalogue defaults: the minimum depth (3 ATR) and the risk cap (3 ATR) contradict each other. With
  the cap removed (sensitivity only) the best t is 1.67-1.77.
- The level rules, the only settings with thousands of trades, lose before costs in both directions:
  price does not move after a confirmation, and the stop fill costs about a tick.
- Diagnostics: after confirmations volume is higher (median 1.16x the same time of day) and the
  next hour is a little more volatile (1.04x; KS tests reject on spread, not on direction). Patterns
  mark busier moments, not predictable direction.
- desk-v2 (the owner's lower cost tier, reported only) changes no verdict.
- One descriptive lead (screen E, not registered): with release minutes included, breaks of ZN's
  prior-session lows continue slightly more than breaks of random prices in all three windows,
  consistent with stop-loss clustering below prior lows. It was picked after the fact from 324 cells
  without latency or cost; it can only be a new pre-registration.
