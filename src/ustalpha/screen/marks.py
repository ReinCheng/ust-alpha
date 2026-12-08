"""Daily marks for slow signals: Treasury 15:00 marks, CME settlements, STIR pack settlements.

Every reader takes ``sample`` and never returns a row past that sample's end (``windows``); the
start may be earlier for lookback. Results are cached in-process (``functools.cache``): a 9-year
read of one root takes well under a second.

Treasury futures (``treasury_marks``)
    Mark of session d = the close of the last one-minute bar of the front contract that starts
    14:00-14:59 New York on d (normally the 14:59 bar, which closes at 15:00; PROCESS 2b, C1), from
    the latest ``rates_1m`` panel (``ustalpha.data.store.latest_version``). ``available_at`` is
    that bar's close. A session without such a bar has no mark (holiday or early close); the next
    return spans it inside one contract. The front is the panel's (``rolls``: the previous
    session's volume leader). **Rolls**: on the last marked session of a contract (``roll_out``)
    the position is carried into the next front at the same 15:00 mark, priced from the next
    contract's own 14:00-14:59 bar in ``norm/v1/ohlcv-1m`` (``next_px``). The return into session
    d is therefore always ``mark(d) - mark(d')`` of the contract held into d, where d' is the
    previous marked session: a return never spans two contracts. If the next contract has no bar
    on the roll session, ``prev_px`` is missing and the return into d is NaN (a "roll gap": the
    engine treats the position as closed at the old mark and reopened at the new one).
    **Yield conversion**: ``bp_per_point`` = yield bp per 1.00 price point of the contract,
    ``100 / dv01_bp`` with ``dv01_bp`` from ``ustalpha.risk.dv01.futures_dv01_bp_series`` (RISK-1:
    synthetic CTD from the GSW par curve dated strictly before the session, divided by the CME
    conversion factor; price bp of par per yield bp). The alternative ``bp_per_point_fixed`` =
    ``1e4 / (D * price)`` uses the book ledger's fixed duration proxies
    (``ustalpha.book.mtm_sources.DURATION``: ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5, the
    EOM-1 table). Both are taken at the start of each return interval (entry side). Z3N and TWE
    have no DV01 convention in the library: their conversions are NaN (the engine refuses them).
    TN rows before 2016-01-11 are a different contract and are dropped.

Other CME roots (``settlement_marks``)
    Daily settlement of the contract held into trade date d (the ``rolls`` front of session d),
    from ``ref/v1/daily_stats`` (decoded ``norm/v1/statistics``). ``log_ret`` = log of that
    contract's settlement on d over the same contract's previous settlement (never two
    contracts). ``available_at`` = ``settle_at``, the receipt time of the stored settlement message
    (UTC). Measured publish times 2010-2022 (New York): preliminary settlements arrive on the trade
    date around 16:15-16:20 (ES, NQ), 14:30 (CL), 13:40 (GC), 13:15 (HG) and 15:00 (6E, 6J); the
    stored (usually final) settlement arrives at a median 19:08 New York, and about 22% of them
    the next morning (before 15:00). Index decisions that use settlements by ``available_at``.

STIR packs (``stir_pack_marks``)
    Settlements from ``features/v1/stir_strip``. The pack = quarterly contracts at
    ``forward_position`` ``first..last`` (reds = 5-8), equal weight, skipping a contract in its
    last trading session (``pack_legs``). GE through ``STIR_SWITCH``
    (2022-06-06, the strip report's cleared-volume crossover), SR3 after. The contracts held from
    d' to d are fixed at d' (batch 13: positions fixed at entry); ``change_bp`` is the mean of
    their rate changes (``(100 - px)`` in bp; positive = rates up), so it never differences two
    contracts. At each settlement the pack is re-formed when its contract set changes
    (``reform_fraction`` = share of legs replaced; 1.0 at the GE->SR3 switch). The strip's own
    ``available_at`` (a snapshot cutoff, usually 12:00-13:00 New York the next day) is returned for
    signal timing; the price is a 15:00 New York settlement (``mark_at``).
"""

from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from functools import cache
from typing import Final

import numpy as np
import pandas as pd

from ustalpha.book.mtm_sources import DURATION as FIXED_DURATION
from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.frames import utc_frame
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import USD_PER_BP, read_stir_strip
from ustalpha.risk.dv01 import FUTURES_ROOTS as DV01_ROOTS
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.windows import resolve_range, window

NY: Final = "America/New_York"
TREASURY_ROOTS: Final = ("ZT", "Z3N", "ZF", "ZN", "TN", "TWE", "ZB", "UB")
ROOT_START: Final[dict[str, date]] = {"TN": date(2016, 1, 11)}  # older TN rows: another contract
SETTLEMENT_ROOTS: Final = (
    "ES",
    "NQ",
    "CL",
    "GC",
    "HG",
    "6E",
    "6J",
)  # checked; any rolls root works
STIR_SWITCH: Final = date(2022, 6, 6)  # last GE session (research/data_reports/stir_strip.md)
STIR_USD_PER_BP: Final = 25.0  # GE and SR3, per contract
STIR_FEE_USD_RT: Final = 2.50  # tick-v1: per contract per round trip
MARK_HOUR: Final = 14  # bars starting 14:00-14:59 New York; the last one is the mark
INDEX_POINTS_PER_BP: Final = 0.01

_FRONT_SQL: Final = """
SELECT session_date, arg_max(instrument_id, ts) AS instrument_id, arg_max(symbol, ts) AS symbol,
    arg_max(close, ts) AS mark_px, max(ts) AS mark_ts, max(available_at) AS available_at,
    bool_or(roll_session) AS roll_session, count(DISTINCT instrument_id) AS n_contracts
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1 AND session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts)) = $hour
    AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
GROUP BY session_date ORDER BY session_date
"""

_ALL_CONTRACTS_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1 AND session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = $hour
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""

_SETTLE_SQL: Final = """
WITH fronts AS (
    SELECT CAST(session_date AS DATE) AS trade_date, CAST(front_id AS UINTEGER) AS instrument_id,
        front_symbol AS symbol
    FROM read_parquet($rolls) WHERE root = $root AND front_id IS NOT NULL
),
ids AS (SELECT DISTINCT instrument_id FROM fronts),
settles AS (
    SELECT s.instrument_id, s.trade_date, s.settle_px, s.settle_at, s.settle_final,
        s.prelim_settle_px, s.prelim_settle_at,
        lag(s.settle_px) OVER w AS prev_settle_px, lag(s.trade_date) OVER w AS prev_trade_date
    FROM read_parquet($stats) s JOIN ids USING (instrument_id)
    WHERE s.settle_px IS NOT NULL AND s.trade_date <= $d1
    WINDOW w AS (PARTITION BY s.instrument_id ORDER BY s.trade_date)
)
SELECT f.trade_date, f.instrument_id, f.symbol, s.settle_px, s.settle_at, s.settle_final,
    s.prelim_settle_px AS prelim_px, s.prelim_settle_at AS prelim_at,
    s.prev_trade_date, s.prev_settle_px
FROM fronts f JOIN settles s ON s.instrument_id = f.instrument_id AND s.trade_date = f.trade_date
WHERE f.trade_date BETWEEN $d0 AND $d1
ORDER BY f.trade_date
"""


def _mark_time(days: Iterable[date]) -> pd.DatetimeIndex:
    """15:00 New York on each date, as UTC timestamps."""
    local = pd.DatetimeIndex(pd.to_datetime(list(days))) + pd.Timedelta(hours=15)
    return local.tz_localize(NY).tz_convert("UTC")


# ------------------------------------------------------------------ Treasury futures


def held_contract_returns(front: pd.DataFrame, next_px: pd.Series) -> pd.DataFrame:
    """Add roll flags and same-contract previous prices to one root's front marks (pure).

    Args:
        front: one row per marked session, sorted, with ``session_date``, ``instrument_id``,
            ``symbol``, ``mark_px``.
        next_px: mark of other contracts keyed by ``(session_date, instrument_id)``.

    Returns:
        ``front`` plus ``roll_out`` (the next marked session holds another contract; False on the
        last row), ``next_instrument_id``, ``next_symbol``, ``next_px`` (the next contract's mark on
        a roll session, else NaN) and ``prev_px``: the previous marked session's price of the
        contract held into this session (``next_px`` after a roll), NaN when it is unknown.
    """
    f = front.reset_index(drop=True)
    if not f["session_date"].is_monotonic_increasing or f["session_date"].duplicated().any():
        msg = "front marks must have unique ascending session dates"
        raise ValueError(msg)
    nxt_id = f["instrument_id"].shift(-1)
    roll = nxt_id.notna() & nxt_id.ne(f["instrument_id"])
    keys = pd.MultiIndex.from_arrays([f["session_date"], nxt_id.fillna(-1).astype(np.int64)])
    lookup = next_px.copy()
    lookup.index = pd.MultiIndex.from_arrays(
        [lookup.index.get_level_values(0), lookup.index.get_level_values(1).astype(np.int64)]
    )
    lookup = lookup[~lookup.index.duplicated()]
    roll_px = pd.Series(lookup.reindex(keys).to_numpy(dtype=float), index=f.index)
    carried = f["mark_px"].astype(float).where(~roll, roll_px.where(roll))
    return f.assign(
        roll_out=roll.to_numpy(dtype=bool),
        next_instrument_id=nxt_id.where(roll),
        next_symbol=f["symbol"].shift(-1).where(roll),
        next_px=roll_px.where(roll),
        prev_px=carried.shift(1),
    )


@cache
def _treasury_root(root: str, end: date, panel_version: str) -> pd.DataFrame:
    """One root's marks from ``DATA_START``-ish to ``end`` (cached; ``end`` already guarded)."""
    start = ROOT_START.get(root, date(2010, 1, 1))
    params = {"y0": start.year, "y1": end.year, "d0": start, "d1": end, "hour": MARK_HOUR}
    panel = DATA_DIR / "panels" / "rates_1m" / panel_version / f"root={root}"
    if not any(panel.glob("**/*.parquet")):
        msg = f"no rates_1m {panel_version} panel for {root}"
        raise FileNotFoundError(msg)
    with connect_utc() as con:
        front = con.execute(_FRONT_SQL, {**params, "path": str(panel / "**" / "*.parquet")}).df()
        norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
        others = con.execute(
            _ALL_CONTRACTS_SQL, {**params, "path": str(norm / "**" / "*.parquet")}
        ).df()
    front = utc_frame(front)
    if front.empty:
        msg = f"{root}: no 14:00-14:59 New York bars in {start}..{end}"
        raise ValueError(msg)
    if int(front["n_contracts"].max()) > 1:
        msg = f"{root}: two contracts in one session's 14:00 hour of the front panel"
        raise ValueError(msg)
    others = utc_frame(others)
    next_px = pd.Series(
        others["px"].to_numpy(dtype=float),
        index=pd.MultiIndex.from_arrays([others["session_date"], others["instrument_id"]]),
    )
    out = held_contract_returns(front.drop(columns="n_contracts"), next_px)
    days = list(out["session_date"])
    if root in DV01_ROOTS:
        dv01 = futures_dv01_bp_series(root, days, curve=_gsw()).to_numpy(dtype=float)
    else:
        dv01 = np.full(len(out), np.nan)
    duration = FIXED_DURATION.get(root, np.nan)
    prev_dv01 = pd.Series(dv01).shift(1).to_numpy(dtype=float)
    out = out.assign(
        root=root,
        mark_at=_mark_time(days),
        dv01_bp=dv01,
        bp_per_point=100.0 / dv01,
        bp_per_point_fixed=1e4 / (duration * out["mark_px"].astype(float)),
    )
    # Long-futures P&L of one USD 3k DV01 unit, yield bp, from the previous mark to this one.
    gain = out["mark_px"].astype(float) - out["prev_px"]
    fixed_prev = 1e4 / (duration * out["prev_px"])
    return out.assign(
        long_ret_bp=gain * (100.0 / prev_dv01),
        long_ret_bp_fixed=gain * fixed_prev,
        dy_bp=-gain * (100.0 / prev_dv01),
    )


@cache
def _gsw() -> pd.DataFrame:
    return load_gsw_curve()


def treasury_marks(
    roots: Sequence[str] = TREASURY_ROOTS,
    start: date | str | None = None,
    end: date | str | None = None,
    *,
    sample: str,
) -> pd.DataFrame:
    """15:00 New York marks of CME Treasury futures, one row per (session, root).

    Args:
        roots: subset of ``TREASURY_ROOTS``.
        start: first session (default 2010-01-01; earlier than the window is fine).
        end: last session (default the sample's end; never past it).
        sample: ``"development"`` or ``"validation"`` (fixes the latest readable date).

    Returns:
        Columns ``session_date`` (date), ``root``, ``instrument_id``, ``symbol``, ``mark_px``
        (points), ``mark_ts`` (bar start, UTC), ``available_at`` (bar close, UTC, <= 15:00 New
        York), ``mark_at`` (15:00 New York of the session, UTC), ``roll_session`` (panel: the front
        changed at this session's open), ``roll_out`` (last mark of this contract: the position
        rolls into ``next_symbol`` at ``next_px`` here), ``prev_px`` (previous marked session's
        price of the contract held into this one), ``dv01_bp``, ``bp_per_point`` (GSW),
        ``bp_per_point_fixed``, ``long_ret_bp`` (yield-bp P&L of +1 USD 3k DV01 unit held from the
        previous mark, GSW DV01 at entry; NaN on the first row and after a roll gap),
        ``long_ret_bp_fixed`` and ``dy_bp`` (= ``-long_ret_bp``, yield change, positive = up).
        A value on session d is known at its ``available_at``.
    """
    s, e = resolve_range(start, end, sample)
    unknown = set(roots) - set(TREASURY_ROOTS)
    if unknown:
        msg = f"unknown Treasury roots {sorted(unknown)}; known {TREASURY_ROOTS}"
        raise ValueError(msg)
    version = store.latest_version("rates_1m", DATA_DIR)
    if version is None:
        msg = f"no rates_1m panel under {DATA_DIR / 'panels'}"
        raise FileNotFoundError(msg)
    parts = [_treasury_root(r, e, version) for r in roots]
    out = pd.concat(parts, ignore_index=True)
    out = out.loc[(out["session_date"] >= s) & (out["session_date"] <= e)]
    return out.sort_values(["session_date", "root"], kind="stable").reset_index(drop=True)


# ------------------------------------------------------------------ other CME settlements


@cache
def _settlement_root(root: str, end: date) -> pd.DataFrame:
    stats = DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}"
    if not any(stats.glob("*.parquet")):
        msg = f"no daily_stats for {root} under {stats.parent}"
        raise FileNotFoundError(msg)
    with connect_utc() as con:
        out = con.execute(
            _SETTLE_SQL,
            {
                "rolls": str(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"),
                "stats": str(stats / "*.parquet"),
                "root": root,
                "d0": date(2010, 1, 1),
                "d1": end,
            },
        ).df()
    out = utc_frame(out)
    if out.empty:
        msg = f"{root}: no front-contract settlements up to {end}"
        raise ValueError(msg)
    out["prev_trade_date"] = pd.to_datetime(out["prev_trade_date"]).dt.date
    roll = out["instrument_id"].ne(out["instrument_id"].shift(1))
    roll.iloc[0] = False
    return out.assign(
        root=root,
        available_at=out["settle_at"],
        roll=roll.to_numpy(dtype=bool),
        log_ret=np.log(out["settle_px"].astype(float) / out["prev_settle_px"].astype(float)),
    )


def settlement_marks(
    roots: Sequence[str] = SETTLEMENT_ROOTS,
    start: date | str | None = None,
    end: date | str | None = None,
    *,
    sample: str,
) -> pd.DataFrame:
    """Daily settlements of the front contract of other CME roots, one row per (date, root).

    Args:
        roots: any root of ``ref/v1/rolls_volume`` with ``ref/v1/daily_stats`` (checked: ES, NQ,
            CL, GC, HG, 6E, 6J).
        start: first trade date (default 2010-01-01).
        end: last trade date (default the sample's end; never past it).
        sample: ``"development"`` or ``"validation"``.

    Returns:
        ``trade_date``, ``root``, ``instrument_id``, ``symbol`` (the contract held into the date:
        the ``rolls`` front of that session), ``settle_px`` (native price), ``available_at``
        (= ``settle_at``, UTC receipt of the stored settlement), ``settle_final``, ``prelim_px``,
        ``prelim_at``, ``prev_trade_date`` and ``prev_settle_px`` (the same contract's previous
        settlement), ``log_ret`` (same-contract log return; never two contracts) and ``roll`` (the
        held contract changed since the previous row). Sessions without a settlement (Globex
        holiday sessions) have no row.
    """
    s, e = resolve_range(start, end, sample)
    out = pd.concat([_settlement_root(r, e) for r in roots], ignore_index=True)
    out = out.loc[(out["trade_date"] >= s) & (out["trade_date"] <= e)]
    return out.sort_values(["trade_date", "root"], kind="stable").reset_index(drop=True)


def log_returns(marks: pd.DataFrame) -> pd.DataFrame:
    """Wide same-contract log returns (index ``trade_date``, one column per root).

    The row of date d is known at ``known_at(marks)[d]``; use that time (not the date) as the
    decision time of a target that reads it.
    """
    return marks.pivot_table(
        index="trade_date", columns="root", values="log_ret", aggfunc="first", dropna=False
    ).sort_index()


def known_at(marks: pd.DataFrame) -> pd.Series:
    """Latest ``available_at`` per date (column ``trade_date`` or ``session_date``) over roots."""
    key = "trade_date" if "trade_date" in marks.columns else "session_date"
    return marks.groupby(key)["available_at"].max().sort_index()


# ------------------------------------------------------------------ STIR packs


def pack_legs(
    quarterlies: pd.DataFrame, first: int, last: int
) -> dict[tuple[str, date], tuple[str, ...]]:
    """Contract keys of the pack per (root, trade date), nearest first.

    Candidates are quarterly contracts with a ``forward_position`` (reference period not
    started) that are marked on the date and, when ``last_trade_date`` is given, still trade after
    the next session of the strip (a contract that expires by then cannot be held to the next
    15:00 settlement; GE stop trading at 11:00 London on their last day, often without a usable
    settlement), so the pack rolls past an expiring contract one session early. They are ranked by
    ``forward_position``; the pack is ranks ``first..last``. A date without a complete pack is
    absent.
    """
    q = quarterlies.loc[quarterlies["forward_position"].notna() & quarterlies["rate_pct"].notna()]
    if "last_trade_date" in q.columns:
        days = sorted(set(quarterlies["trade_date"]))
        nxt = dict(zip(days, [*days[1:], days[-1] + timedelta(days=1)], strict=True))
        following = q["trade_date"].map(nxt)
        q = q.loc[(q["last_trade_date"] > following).fillna(True).astype(bool)]
    q = q.sort_values(["root", "trade_date", "forward_position"])
    rank = q.groupby(["root", "trade_date"]).cumcount() + 1
    q = q.loc[(rank >= first) & (rank <= last)]
    width = last - first + 1
    out: dict[tuple[str, date], tuple[str, ...]] = {}
    for (root, day), g in q.groupby(["root", "trade_date"], sort=False):
        keys = tuple(str(k) for k in g["contract_key"])
        if len(keys) == width:
            out[(str(root), pd.Timestamp(str(day)).date())] = keys
    return out


def pack_series(
    quarterlies: pd.DataFrame, first: int, last: int, switch: date = STIR_SWITCH
) -> pd.DataFrame:
    """Pack level, same-contract change and re-formation per session (pure; see module doc).

    Args:
        quarterlies: quarterly strip rows of GE and/or SR3 with ``root``, ``trade_date``,
            ``contract_key``, ``forward_position``, ``rate_pct``, ``tick_px``, ``available_at``.
        first: first forward position of the pack.
        last: last forward position of the pack.
        switch: the GE -> SR3 switch session: returns through it are GE's; the pack is re-formed
            into SR3 at its settlement (``reform_fraction`` 1).

    Returns:
        One row per session where the chosen root's pack is complete: ``trade_date``, ``root``
        (the root of the legs held after that session: GE before ``switch``, SR3 from it),
        ``legs`` (comma-joined contract keys held after the session), ``level_bp`` (mean rate
        of those legs, rate bp), ``change_bp``
        (mean change of the legs held into the session, rate bp; NaN when a held leg has no
        settlement), ``long_ret_bp`` (= ``-change_bp``), ``reform_fraction`` (share of legs
        replaced at this session's settlement), ``tick_bp`` (mean tick of the legs held after
        the session, rate bp), ``available_at`` and ``mark_at`` (15:00 New York of the trade date).
    """
    rate = quarterlies.pivot_table(
        index="trade_date", columns="contract_key", values="rate_pct", aggfunc="first"
    ).sort_index()
    grid = rate.to_numpy(dtype=float)
    col = {str(k): i for i, k in enumerate(rate.columns)}
    ticks = quarterlies.groupby("contract_key")["tick_px"].median()
    avail = quarterlies.groupby("trade_date")["available_at"].max()
    legs = pack_legs(quarterlies, first, last)
    rows: list[tuple[date, str, str, float, float, float]] = []
    held: list[int] | None = None
    held_row = -1
    skipped = 0
    for i, raw_day in enumerate(rate.index):
        day = pd.Timestamp(str(raw_day)).date()
        root = "GE" if day < switch else "SR3"  # root of the legs held AFTER this session
        chosen = legs.get((root, day))
        if chosen is None:
            continue  # pack not complete here: the next marked session spans this one
        change = np.nan
        if held is not None:
            now = grid[i, held]
            if not np.isfinite(now).all():
                skipped += 1  # a held leg is unmarked: keep holding, measure at the next session
                if skipped > 5:
                    msg = f"held pack legs unmarked for more than 5 sessions at {day}"
                    raise ValueError(msg)
                continue
            change = float((now - grid[held_row, held]).mean() / INDEX_POINTS_PER_BP)
        skipped = 0
        cols = [col[k] for k in chosen]
        level = float(grid[i, cols].mean())
        tick_bp = float(ticks.reindex(list(chosen)).mean() / INDEX_POINTS_PER_BP)
        rows.append((day, root, ",".join(chosen), level / INDEX_POINTS_PER_BP, change, tick_bp))
        held, held_row = cols, i
    out = pd.DataFrame(
        rows, columns=["trade_date", "root", "legs", "level_bp", "change_bp", "tick_bp"]
    )
    after = out["legs"].str.split(",")
    held_into = after.shift(1)  # legs held into the session
    reform = [
        0.0 if not isinstance(b, list) else len(set(a) - set(b)) / len(a)
        for a, b in zip(after, held_into, strict=True)
    ]
    return out.assign(
        long_ret_bp=-out["change_bp"],
        reform_fraction=reform,
        available_at=pd.to_datetime(out["trade_date"].map(avail.to_dict()), utc=True).to_numpy(),
        mark_at=_mark_time(out["trade_date"]),
    )


@cache
def _stir_pack(first: int, last: int, end: date) -> pd.DataFrame:
    roots = ("GE",) if end <= STIR_SWITCH else ("GE", "SR3")
    parts = []
    for root in roots:
        lo = date(2010, 1, 1) if root == "GE" else date(2022, 1, 1)
        hi = min(end, STIR_SWITCH) if root == "GE" else end  # GE is read through the switch
        strip = read_stir_strip(root, lo, pd.Timestamp(hi) + pd.Timedelta(days=1))
        parts.append(strip.loc[strip["family"].eq("quarterly")])
    q = pd.concat(parts, ignore_index=True)
    q = q.loc[q["rate_pct"].notna()]  # unranked contracts (SR3 stub) still price held legs
    return pack_series(q, first, last)


def stir_pack_marks(
    pack: tuple[int, int] = (5, 8),
    start: date | str | None = None,
    end: date | str | None = None,
    *,
    sample: str,
) -> pd.DataFrame:
    """Daily GE/SR3 pack settlements (``pack_series`` columns), contracts fixed at entry.

    Args:
        pack: first and last ``forward_position`` (``(5, 8)`` = reds, ``(1, 4)`` = whites).
        start: first trade date (default 2010-01-01).
        end: last trade date (default the sample's end; never past it).
        sample: ``"development"`` or ``"validation"``.

    Returns:
        See ``pack_series``; rate bp, positive ``change_bp`` = rates up (long futures lose).
    """
    s, e = resolve_range(start, end, sample)
    first, last = pack
    if not 1 <= first <= last <= 16:
        msg = f"pack positions must satisfy 1 <= first <= last <= 16, got {pack}"
        raise ValueError(msg)
    out = _stir_pack(first, last, e)
    return out.loc[(out["trade_date"] >= s) & (out["trade_date"] <= e)].reset_index(drop=True)


def stir_order_cost_bp(tick_bp: float | np.ndarray) -> float | np.ndarray:
    """tick-v1 cost of one order side, rate bp per USD 3k DV01 unit.

    One tick plus USD 2.50 per contract per round trip, half per side; per contract the fee is
    ``2.50 / 25`` = 0.1 rate bp at USD 25 per bp, independent of the number of contracts.
    """
    return 0.5 * (np.asarray(tick_bp, dtype=float) + STIR_FEE_USD_RT / STIR_USD_PER_BP)


def stir_outright_order_cost_bp(root: str, tick_bp: float, *, tick_multiple: float = 1.0) -> float:
    """Return one side of tick-v1 (or its tick stress) in rate bp of the leg's own DV01.

    Use the dated outright's minimum increment in rate bp on the order date. The fixed USD
    fee per contract is shared equally between entry and exit and is independent of stress.
    """
    return 0.5 * (tick_multiple * tick_bp + STIR_FEE_USD_RT / USD_PER_BP[root])


# ------------------------------------------------------------------ session calendar


def session_calendar(
    sample: str, *, root: str = "ZN", start: date | str | None = None
) -> pd.DataFrame:
    """Sessions with a 15:00 Treasury mark of ``root`` inside the sample's window.

    Returns:
        Index ``session_date``; ``mark_at`` (15:00 New York, UTC), ``n_in_month`` (0 = first
        marked session of the calendar month), ``n_to_month_end`` (0 = last marked session of the
        month). The month ranks use the calendar of marked sessions, which is known in advance
        except for rare vendor gaps.
    """
    w = window(sample)
    s = w.start if start is None else pd.Timestamp(start).date()
    marks = treasury_marks([root], s, w.end, sample=sample)
    days = pd.Index(marks["session_date"], name="session_date")
    month = pd.Series([d.year * 12 + d.month for d in days], index=days)
    grouped = month.groupby(month)
    return pd.DataFrame(
        {
            "mark_at": marks["mark_at"].to_numpy(),
            "n_in_month": grouped.cumcount().to_numpy(),
            "n_to_month_end": grouped.cumcount(ascending=False).to_numpy(),
        },
        index=days,
    )
