# TA-SCAN engine interface (owner of this file: agent A)

Written 2026-12-07 before any rule was scored. Agent B writes family modules against this; any
change is recorded under "Changes" at the bottom with a date and a reason.

## Family module

A family module exposes `RULES: dict[str, RuleSpec]` (key = rule ID, e.g. `"S01"`).
Agent A's families live in `ustalpha.ta.families_a`; agent B's in the package
`ustalpha.ta.families_b` (its `__init__.py` must expose one merged `RULES`). The runner imports
`ustalpha.ta.families_b` if it is importable and runs every rule in it.

```python
from ustalpha.ta.engine import Context, RuleSpec

RuleSpec(id="S01", bar_sizes=(5,), fn=my_fn)  # frozen dataclass (kw_only)


def my_fn(bars: pd.DataFrame, ctx: Context) -> pd.Series: ...
```

- `id: str` - rule ID as in `catalogue.md`.
- `bar_sizes: tuple[int, ...]` - subset of (5, 15, 30, 60). Bar-size rules use all four; S rules
  `(5,)`; M, X, I rules one fixed size (the size whose bar closes are the decision times, e.g. X01
  decides on 5-minute closes -> `(5,)`; the candidate ID carries that size).
- `fn(bars, ctx) -> Series`: target position at each bar close.

## What `fn` receives

The engine calls `fn` once per **contract segment** (a maximal run of consecutive sessions with the
same front contract in `rolls.parquet`), per bar size. So indicators carry across sessions within a
contract and never across a roll; the first bars of a new contract are warm-up.

`bars` (one contract, one bar size), sorted, unique index:

| column | meaning |
|---|---|
| index `close_time` | bar close time, tz-aware UTC (a bar is known at its close) |
| `open, high, low, close` | float, from the one-minute bars inside the bar |
| `volume` | float, sum of one-minute volume |
| `session_date` | `datetime.date`, the CME session the bar belongs to |
| `instrument_id` | int64, constant inside a segment |
| `n_minutes` | number of one-minute bars inside (a bar with no minute does not exist) |
| `tod_ny` | int, New York minute of day of the close time (e.g. 08:50 -> 530) |
| `on_day` | bool, the close time's New York date equals `session_date` (False for the evening/overnight part that belongs to the next date's session) |

Bars are built per session and contract from one-minute bars (one-minute bar `ts` = its start;
the B-minute bar starting at `s` covers one-minute bars with `ts` in `[s, s+B)`, `s` aligned to
the hour in UTC, which is aligned to the New York hour too), and never span a session break.
One-minute bars (B = 1) are in the same format (`close_time` = start + 1 minute).

`ctx: Context` (frozen dataclass):

| field | type | meaning |
|---|---|---|
| `root` | `str` | traded root (ZF, ZN, TN, ZB, UB) |
| `contract` | `int` | instrument_id of the segment |
| `bar_minutes` | `int` | bar size of `bars` |
| `sessions` | `tuple[date, ...]` | the segment's sessions in order |
| `bars_by_size` | `Mapping[int, DataFrame]` | this segment's bars at 1, 5, 15, 30, 60 minutes (same format), for multi-timeframe rules |
| `calendars` | `Calendars` | `fomc_block_from: Mapping[date, int]` (New York minute of day from which an FOMC day is blocked), `auction_days: frozenset[date]`, `bls_days: frozenset[date]` |
| `aux` | `Mapping[str, Mapping[int, DataFrame]]` | other roots' bars (`"ES"`) at 1, 5, 15, 30, 60 minutes, whole development sample, front contract per session, all contracts concatenated in the same format (`instrument_id` changes at ES rolls; a rule must not form a return across an `instrument_id` change) |

`fn` must be causal: the value at bar t uses only rows with `close_time <= t` (of `bars`, of the
other sizes and of `aux`). It must not mutate its inputs.

## What `fn` returns

A `pd.Series` with **exactly the index of `bars`**, values in {-1, 0, +1} (int or float), **no
NaN** (warm-up is 0). The value at bar t is the position the rule wants to hold after the close of
bar t (+1 = long one unit of USD 3k DV01). It is a **state**, not an event: "hold +1 until the exit"
is written as +1 on every bar from the entry bar to the bar before the exit bar.

The engine alone handles fills, the window, quiet windows, forced exits, costs and statistics.
Family modules never touch them, and never know whether the engine forced them flat.

## Position semantics in the engine (exact)

Let tau be the close time of bar t, in New York time on the session's own date (`on_day`).

1. **Fill**: a position change decided at tau fills at the close of the one-minute bar starting at
   tau (price known at tau + 1 minute), forward-filled within the session if that minute has no
   bar. A decision whose fill minute lies after the session's forced-flat time is not filled.
2. **Zones** for the decision at tau:
   - OPEN: `on_day`, 08:20 <= tau <= 14:30, and (quiet variant) tau not in a blocked window:
     position := target.
   - HOLD: `on_day`, 14:30 < tau < 14:55, not blocked: keep the position if the target equals it,
     else go flat (no new entries, a reverse only closes).
   - FLAT: everything else: position := 0.
3. **Forced exits** fill at their own minute (no delay), at the close of the one-minute bar that
   ends at that time: 14:55 (the close of the 14:54 bar) or the session's last bar if earlier;
   quiet variant also at the start of every blocked window that day.
4. **Quiet variant** blocked windows (by tau, half-open): [08:00, 09:00) and [09:30, 10:30) every
   session; [12:30, 13:30) on coupon auction days (every date in `coupon_auctions_to_2018.csv`);
   on FOMC days (every date in `fomc_events.csv`) from `fomc_block_from` to the end of the day,
   where `fomc_block_from = min(13:30, statement time - 30 min)` (13:30 for the 14:00 and 14:15
   statements, 12:00 for the eight 12:30 statements of 2011-12). The BLS calendar is not needed:
   the 08:00-09:00 window applies every session as the catalogue says. No news-shock rule.
5. **Re-entry**: because the target is a state, after a forced exit the engine re-opens at the next
   OPEN decision if the target is still non-zero (e.g. after the 09:30-10:30 quiet window).
6. **Trades and costs**: a trade is a maximal run of one non-zero position; a flip closes one trade
   and opens another at the same fill. Every trade pays two desk orders at USD 3k DV01 (desk-v1).
   Gross yield bp = side x (exit / entry - 1) x 10^4 / duration (ZF 4.4, ZN 6.3, TN 8.0, ZB 15,
   UB 22). Trades are intraday (flat by 14:55), each booked to its session.
7. **Daily series**: net (and gross) summed by session over eligible sessions (a session with at
   least one one-minute bar between 08:20 and 14:30 on its own date), 0 on sessions without a
   trade. TN from 2016-01-11.

## Helpers (optional) in `ustalpha.ta.signals`

`hold_until_reverse(long_cond, short_cond)` (the "flip" exit), `state_machine(long_entry,
short_entry, long_exit, short_exit, max_hold=None)` (entry/exit rules; an opposite entry reverses;
at a bar the exit is checked first, then the entry), `cross_above`, `cross_below`, `cross_any`.
Indicators: `ustalpha.ta.indicators`.

## Changes

(none)
