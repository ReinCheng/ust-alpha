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

(to be filled after the screens)
