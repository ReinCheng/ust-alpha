# Timing and input schema

## Normalize first

Use UTC with explicit time zone offsets or `Z` in CSV. Build sessions from the exchange calendar,
including daylight saving time and shortened sessions. Treat a bar as `[bar_start, bar_end)`.
Trade events at the right boundary belong to the next bar. A vendor timestamp may denote the start,
end or publication time. Translate it before aligning features and orders. Use the first available
timestamp of a release or revision as seen by the strategy, with as-of joins and a staleness bound.
Confirm causality by replaying a prefix and perturbing later inputs. [LEAN time periods](https://www.quantconnect.com/docs/v2/writing-algorithms/key-concepts/time-modeling/periods)

The default `0s` latency uses a discrete tie convention where a completed observation and an
already-released order can be processed before the eligible open at the same timestamp. Use
positive latency when a real feed or venue cannot guarantee that ordering. If a release falls in
the middle of a bar, the engine waits for the next eligible full bar. `fill_ts` is an opening
timestamp for `next-bar` and the bar-end recognition timestamp for `vwap` and `limit`. For those
window models the simulated fills are assumed to occur within the half-open interval.

A timed next-open exit needs a zero target whose release can reach an open strictly before its
`deadline_ts`. For a separate close-based exit model using one-second bars, precommit the execution
window and use the last completed in-window bar, with `bar_start < deadline_ts` and
`bar_end <= deadline_ts`. That close is a benchmark unless an admissible order was already working
and the fill model justifies execution at that price. [Backtrader order execution](https://www.backtrader.com/blog/posts/2015-08-08-order-creation-execution/order-creation-execution/)

## Bars CSV

| Column | Meaning |
| --- | --- |
| `bar_start`, `bar_end` | Required ordered, non-overlapping timestamps |
| `segment` | Required contiguous block identifier. Give each permitted trading block a distinct identifier and split at every roll or study-defined session break |
| `open_px`, `close_px` | Required executable reference and marked price in quoted price points. Use clean prices for bonds |
| `high_px`, `low_px` | Required with any `limit` decisions. Trade-based extrema, bracketing the open and close |
| `vwap_px`, `volume_units` | Required with any `vwap` decisions. Actual traded VWAP and volume measured in the same units as the target. Zero-volume rows may leave VWAP empty |
| `contract` | Optional identifier of the dated contract or issue, constant within each segment |
| `accrued_open_px`, `accrued_close_px` | Required for bonds. Accrued per quoted point at execution and mark, respectively. Split intervals when execution settlement accrual changes |
| `cash_flow_quote_per_unit` | Optional quote currency per unit held coming into the bar. Book the flow before its new fills |
| `fx_to_base` | Optional book currency per unit of quote currency at the mark, default 1 when currencies coincide |
| `dv01_quote_per_unit` | Optional positive long-unit DV01 magnitude in quote currency per yield bp |

The caller supplies eligible intervals and detects missing bars, stale prints and quote gaps
before simulation. A timestamp gap can represent distinct trading clocks or missing data. The
engine uses `segment` as the boundary for inventory and order eligibility. Supply dated contract
identifiers for any futures roll audit and use tradable raw prices for fills and cash P&L.

## Decisions CSV

| Column | Meaning |
| --- | --- |
| `decision_ts` | Required unique, increasing timestamp inside the declared segment, including its end for an auditable `no_bar` decision |
| `available_at` | Required latest availability among inputs used for the decision, including sizing and liquidity estimates |
| `segment` | Required identifier of the eligible bar block |
| `target_units` | Required signed desired position after a fill. Futures use whole contracts |
| `fill_model` | Optional `next-bar` (default), `vwap` or `limit` |
| `deadline_ts` | Optional strict deadline for the open and inclusive latest end for window fills |
| `limit_px` | Required for a limit instruction, in traded clean price points for bonds |
| `impact_liquidity_units` | Required for aggressive orders with impact enabled. Order-time estimate of comparable tradable volume |

The latest released target mapped to a candidate bar supersedes earlier targets for that bar,
including when the replacement expires at its deadline. Each intent gets one attempt, sized
against filled inventory just before that attempt. Reissue an unfilled
target with a new decision when the strategy calls for a retry. A `no_bar` intent never crosses
into another segment. The order file records candidate bar bounds and final status, including
`superseded`, `expired`, `unchanged`, and model-specific misses. An explicit zero target executes
under the same timing rules as entries. The default flat-ending rule catches exits that failed
to execute. `--allow-open-end` permits marking the last segment's remaining inventory.
