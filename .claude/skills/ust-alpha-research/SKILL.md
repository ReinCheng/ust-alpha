---
name: ust-alpha-research
description: Fail-closed research protocol for intraday (5-30 minute) alpha in US Treasuries - cash OTR 2y-30y and CME futures TU/3Y/FV/TY/TN/TWE/US/WN - covering outright duration, curve, fly and basis signals. Use when proposing, building, testing, validating or promoting any UST signal or factor, when designing targets/labels, or when judging whether a backtest result is real. Triggers include alpha, signal, factor, IC, backtest, 因子, 信号, 回测, 验证.
---

# UST intraday alpha research protocol

Every signal is false until it survives the gates below. Prefer small, falsifiable
slices that can reject an idea quickly over broad builds.

Load references as needed:
- `references/instruments.md` - contract specs, DV01 conversion, sessions, roll, event calendar
- `references/validation.md` - CV scheme, statistics, multiple-testing, falsification matrix
- Factor ideas: the `ust-factor-library` skill. Combining and sizing: `ust-portfolio-optimizer`.

## 1. Research contract (write before coding)

Put this at the top of `research/signals/<name>/README.md`:

```
name / family / version
mechanism:      why this should predict (who is forced to trade, what info is slow)
target:         instrument or structure (TY outright | 2s10s | 5s10s30s fly | TY basis), horizon h in {5,10,15,30}m
inputs + latency: data sources, max staleness, assumed decision latency
universe/time:  sessions included (default 07:00-17:00 ET), events included/excluded
landing shape:  standalone alpha | conditioner/gate | combine-only feature
kill criteria:  what result rejects it (set BEFORE seeing results)
```

## 2. Canonical target

- Forward return measured in **bp of yield**, DV01-normalized, so tenors and structures are comparable:
  `y_fwd(t,h) = -(P_mid(t+δ+h) - P_mid(t+δ)) / DV01_per_price_unit` (positive = yields up; pick one sign convention project-wide and keep it).
- `δ` = decision latency (default 1s); features use only data with timestamp ≤ t.
- Futures: front contract until roll window, then the most-liquid contract (open interest/volume switch); never splice a price gap into a return.
- Curves/flies: DV01-weighted combos of legs (e.g. 2s10s = y10 - y2; fly 2s5s10s = 2*y5 - y2 - y10), or PCA-hedged weights estimated on a trailing window only.
- Mask returns that cross the session break (17:00-18:00 ET) or a data gap > 2x bar size.

## 3. Feature hygiene

- Causal only: rolling stats with `closed='left'` / shifted; no full-sample z-scores, PCA or demeaning.
- Normalize with rolling robust z-score (median/MAD, window ≥ 5 days of bars), clip at ±5.
- Use mid prices, not last trade, for returns; flag stale quotes (no update > N s).
- Event windows: tag bars within [-5m, +30m] of tier-1 releases (CPI, NFP, FOMC, PCE, retail sales, ISM, refunding, auctions at 13:00 ET). Always report results with and without event bars.

## 4. Evaluation gates (fail-closed, in order)

| Gate | Pass condition (defaults; tighten per signal) |
|---|---|
| G0 data trust | Coverage ≥ 98% of session bars; no duplicate/backward timestamps; roll handled; spot-checks vs a second source |
| G1 predictive | Pooled Spearman IC at target h with Newey-West t ≥ 3 (lags ≥ h/bar); IC same sign in ≥ 70% of months |
| G2 decay & delay | IC decay curve over h ∈ {1,5,10,15,30,60}m is plausible; IC at +5s delay ≥ 70% of base (otherwise it's latency alpha we can't capture) |
| G3 robustness | Holds across years, vol regimes (terciles of realized vol), event vs non-event, and at least 2 adjacent tenors; parameter neighborhood stable (no knife-edge) |
| G4 economics | Net of half-spread + fees + slippage stress 1.5x: mean net bp per trade > 0 with t ≥ 2; capacity vs top-of-book size reported |
| G5 multiple testing | Logged in `research/trials.csv`; deflated Sharpe > 0.95 probability or survives Holm/White-RC within its family; PBO < 0.3 for tuned variants |
| G6 incremental | Adds out-of-sample IC/Sharpe to the current combined model (partial IC after orthogonalizing on existing signals) |

Report the decision as one of: `reject` · `watch` (promising, blocked by data/sample) · `research-pass` (G0-G4) · `combinable` (G0-G6) · `production-candidate` (combinable + paper trading ≥ 4 weeks). Never merge these labels.

## 5. Validation scheme

- Walk-forward by month: train on trailing window, test next month; or purged K-fold with embargo ≥ h + feature lookback.
- Final holdout: a window declared in `configs/` BEFORE any test touches it, untouched until a signal reaches `combinable`. Never the most recent months of a panel we have already studied: `consumed_holdout` in `configs/data_sources.toml` lists windows that are already used up, and any result whose sample intersects them is exploratory only.
- Placebos: time-shuffle within day, sign-flip, and random-signal baseline must show IC ≈ 0.
- Details and formulas: `references/validation.md`.

## 6. Logging

Every evaluated variant (even failed ones) appends one row to `research/trials.csv`:
`date, signal, version, params, target, h, ic, ic_t, net_bp_per_trade, sharpe, n_obs, gate_reached, decision, notes`.
The count of trials per family feeds the deflated-Sharpe and Holm adjustments.

## 7. Second opinions

Before marking anything `combinable`, use the `ai-fleet` skill: send the signal code, target code and results to `--all` for a goldfish review focused on lookahead, leakage, roll/session errors, cost realism and overfitting. Fix or rebut every high-severity finding in writing.
