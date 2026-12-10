"""CLOCKMIN-1 screen S: the frozen CLOCKWF-1 machine on intraday minute windows (batch 47).

Binding text: card CLOCKMIN-1 of ``research/signals/L0/batch_2026-12-10_b47_clockplus.md``; the
rulings are in ``REPORT.md`` in this folder. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (its sha256 is
checked) for calendars, selection, sizing, costs, netting, the OPS-1 footprint, statistics and the
placebo calendars. New here: the five minute windows M1-M5 of the 18 timed clocks, their one-minute
bar prices, and the ledger branch for intraday windows. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b47s/run_b47s.py

Test years 2013-2024 only; nothing dated 2025-01-01 or later is read. Outputs (aggregates only, no
price level, no cost parameter): ``results.json`` and ``trials.jsonl``.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def _load_frozen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b47s", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = _load_frozen()

CARD: Final = "CLOCKMIN-1"
CANDIDATE: Final = "CLOCKMIN-1/H1/b47s"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLE_OF: Final = {"2013-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
INFO: Final = "2013-2018"
PASS_CORR: Final = 0.5
KIND_INTRA: Final = 3
LOOKBACK: Final = 15  # backward price: last bar starting in [tau - 15, tau - 1]
FORWARD: Final = 5  # M3 entry: first bar starting in [T, T + 4]
M5_SPAN: Final = 180
MARK_MIN: Final = F.MARK_MIN
DAY: Final = F.DAY

TIMED: Final = tuple(c for c in F.CLOCKS if c not in {"month_end", "quarter_end", "coupon15"})
# window -> (entry point, exit point, entry offset, exit offset; None = the M5 end E)
WINDOWS: Final[dict[str, tuple[str, str, int, int | None]]] = {
    "M1": ("m60", "m1", -60, -1),
    "M2": ("m15", "m1", -15, -1),
    "M3": ("p1", "p15", 1, 15),
    "M4": ("p15", "p60", 15, 60),
    "M5": ("p60", "end", 60, None),
}
POINTS: Final = ("m60", "m15", "m1", "p1", "p15", "p60", "end")


def m5_end(t: int) -> int | None:
    """End minute of M5 for release minute ``t`` (None when T+60 is at or after 15:00)."""
    return min(t + M5_SPAN, MARK_MIN) if t + 60 < MARK_MIN else None


def price_points(t: int) -> list[tuple[str, int, int, bool]]:
    """(point, first bar start, last bar start, forward) of the window prices of release ``t``.

    A backward point at minute tau takes the last close of bars starting in [tau-15, tau-1], never
    before the release-minute bar for prices after the release; the forward point (M3 entry,
    T+1) takes the first close of bars starting in [T, T+4].
    """
    pts = [
        ("m60", t - 60 - LOOKBACK, t - 61, False),
        ("m15", t - 15 - LOOKBACK, t - 16, False),
        ("m1", t - 1 - LOOKBACK, t - 2, False),
        ("p1", t, t + FORWARD - 1, True),
        ("p15", max(t + 15 - LOOKBACK, t), t + 14, False),
        ("p60", max(t + 60 - LOOKBACK, t), t + 59, False),
    ]
    e = m5_end(t)
    if e is not None:
        pts.append(("end", max(e - LOOKBACK, t), e - 1, False))
    return pts


def window_minutes(window: str, t: int) -> tuple[int, int] | None:
    """Entry and exit minute (New York) of ``window`` for release ``t``; None if undefined."""
    _, _, a, b = WINDOWS[window]
    if b is None:
        e = m5_end(t)
        return None if e is None else (t + a, e)
    return t + a, t + b


# ------------------------------------------------------------------ minute prices


_POINT_SQL: Final = """
WITH bars AS (
    SELECT session_date, instrument_id, {ts} AS ts, close,
        60 * hour(timezone('America/New_York', {ts}))
            + minute(timezone('America/New_York', {ts})) AS m
    FROM read_parquet($path, hive_partitioning = true) {join}
    WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
        AND CAST(timezone('America/New_York', {ts}) AS DATE) = session_date
        AND hour(timezone('America/New_York', {ts})) BETWEEN $h0 AND $h1
)
SELECT b.session_date, b.instrument_id, p.slot, p.pid,
    arg_max(b.close, b.ts) AS last_px, arg_min(b.close, b.ts) AS first_px, any_value(p.fwd) AS fwd
FROM bars b JOIN pts p ON b.m BETWEEN p.lo AND p.hi
GROUP BY b.session_date, b.instrument_id, p.slot, p.pid
"""


def point_table(minutes: Sequence[int]) -> pd.DataFrame:
    """Every price point of every release minute."""
    rows = [(t, *p) for t in minutes for p in price_points(t)]
    return pd.DataFrame(rows, columns=["slot", "pid", "lo", "hi", "fwd"])


def point_prices(
    path: Path, ts_col: str, minutes: Sequence[int], end: date, need: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Window prices per (session, contract, release minute, point), read through ``end`` only."""
    if end > SEAL_END:
        msg = f"minute bars after {SEAL_END} are sealed; got {end}"
        raise F.SealError(msg)
    pts = point_table(minutes)
    params = {
        "path": str(path / "**" / "*.parquet"),
        "y1": end.year,
        "end": end,
        "h0": int(pts["lo"].min()) // 60,
        "h1": int(pts["hi"].max()) // 60,
    }
    join = ""
    with F._connect() as con:
        con.register("pts", pts)
        if need is not None:
            con.register("need", need)
            join = "SEMI JOIN need USING (session_date, instrument_id)"
        out = con.execute(_POINT_SQL.format(ts=ts_col, join=join), params).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    F.guard(f"minute:{path.name}", out["session_date"], end)
    out["px"] = np.where(out["fwd"].astype(bool), out["first_px"], out["last_px"])
    return out.drop(columns=["last_px", "first_px", "fwd"])


def _wide(px: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    wide = px.pivot_table(index=[*keys, "slot"], columns="pid", values="px", aggfunc="first")
    return wide.reindex(columns=list(POINTS)).reset_index()


def _matrices(
    wide: pd.DataFrame, ret: Mapping[str, pd.Series], cal: Any, slots: Any
) -> dict[str, FloatArray]:
    out: dict[str, FloatArray] = {}
    i = wide["session_date"].map(cal.pos)
    ok = i.notna().to_numpy()
    ii = i.to_numpy()[ok].astype(np.int64)
    ss = wide["slot"].map(slots.index).to_numpy()[ok].astype(np.int64)
    for w, r in ret.items():
        mat = np.full((len(slots.minutes), cal.n), np.nan)
        mat[ss, ii] = r.to_numpy(dtype=float)[ok]
        out[w] = mat
    return out


def window_returns(wide: pd.DataFrame, scale: pd.Series) -> dict[str, pd.Series]:
    """Long return of each window = (exit price - entry price) x ``scale``."""
    return {w: (wide[b] - wide[a]) * scale for w, (a, b, _, _) in WINDOWS.items()}


@dataclass(frozen=True, slots=True, kw_only=True)
class MinBase:
    """One base instrument's minute-window returns (window -> (slots, n)), costs and contracts."""

    name: str
    has_mark: BoolArray
    side: FloatArray
    into: IntArray
    ret: dict[str, FloatArray]


def treasury_min_base(
    root: str, tm: pd.DataFrame, px: pd.DataFrame, *, cal: Any, slots: Any, base: Any
) -> MinBase:
    """Window returns of one root: bars of the contract held into the mark, prior-mark DV01."""
    rows = tm.loc[tm["root"].eq(root)].sort_values("session_date").reset_index(drop=True)
    rows = rows.assign(prev_dv01=rows["dv01_bp"].shift(1))
    wide = _wide(px, ["session_date", "instrument_id"])
    wide = wide.merge(
        rows[["session_date", "instrument_id", "prev_dv01"]],
        on=["session_date", "instrument_id"],
        how="inner",
    )
    ret = window_returns(wide, 100.0 / wide["prev_dv01"])
    return MinBase(
        name=root,
        has_mark=base.has_mark,
        side=base.side,
        into=base.into,
        ret=_matrices(wide, ret, cal, slots),
    )


def pack_min_base(
    px: pd.DataFrame, legs: pd.DataFrame, *, cal: Any, slots: Any, base: Any, width: int
) -> MinBase:
    """Red pack: mean over the legs held into the session of (exit - entry) / 0.01; all legs."""
    wide = _wide(px, ["session_date", "instrument_id"])
    per_leg = window_returns(wide, pd.Series(1.0 / 0.01, index=wide.index))
    frame = wide[["session_date", "instrument_id", "slot"]].assign(**per_leg)
    n_legs = legs.groupby("session_date")["instrument_id"].nunique()
    agg = frame.groupby(["session_date", "slot"]).agg(
        **{w: (w, "mean") for w in WINDOWS}, **{f"{w}_n": (w, "count") for w in WINDOWS}
    )
    agg = agg.reset_index()
    full = agg["session_date"].map(n_legs).eq(width)
    ret = {w: agg[w].where(full & agg[f"{w}_n"].eq(width)) for w in WINDOWS}
    return MinBase(
        name="PACK",
        has_mark=base.has_mark,
        side=base.side,
        into=base.into,
        ret=_matrices(agg, ret, cal, slots),
    )


# ------------------------------------------------------------------ cells and the ledger


def min_spans(clock: Any, window: str, n: int, slots: Any) -> Any:
    """Frozen ``Spans`` of one clock's events in a minute window (a = b = d, the event session)."""
    d = clock.d
    t = slots.array[np.clip(clock.slot, 0, None)]
    mins = [window_minutes(window, int(x)) for x in t]
    defined = np.array([m is not None for m in mins], dtype=bool)
    entry = np.array([m[0] if m else 0 for m in mins], dtype=np.int64)
    exit_ = np.array([m[1] if m else 0 for m in mins], dtype=np.int64)
    ok = defined & (clock.slot >= 0) & (d >= 0) & (d < n)
    return F.Spans(
        kind=KIND_INTRA,
        a=d.copy(),
        b=d.copy(),
        d=d.copy(),
        slot=clock.slot.copy(),
        ok=ok,
        entry_t=d * DAY + entry,
        exit_t=d * DAY + exit_,
    )


def build_min_cells(
    clocks: Mapping[str, Any], bases: Mapping[str, MinBase], n: int, slots: Any
) -> list[Any]:
    """Every (timed clock, minute window, instrument) cell as a frozen ``Cell``."""
    cells: list[Any] = []
    for name in TIMED:
        clock = clocks[name]
        for w in WINDOWS:
            sp = min_spans(clock, w, n, slots)
            d = np.clip(sp.d, 0, n - 1)
            s = np.clip(sp.slot, 0, None)
            per: dict[str, tuple[FloatArray, FloatArray, BoolArray]] = {}
            for b in F.BASES:
                mb = bases[b]
                g = mb.ret[w][s, d] if len(d) else np.zeros(0)
                c = 2.0 * mb.side[d]
                per[b] = (g, c, sp.ok & mb.has_mark[d] & np.isfinite(g) & np.isfinite(c))
            for inst, legs in F.INSTRUMENTS.items():
                gross = np.zeros(len(d))
                cost = np.zeros(len(d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                cells.append(
                    F.Cell(
                        clock=name,
                        window=w,
                        instrument=inst,
                        sp=sp,
                        gross=gross,
                        cost=cost,
                        valid=valid,
                    )
                )
    return cells


def min_ledger(
    bases: Sequence[MinBase], held: Sequence[Any], n: int
) -> tuple[FloatArray, FloatArray]:
    """Daily gross and netted cost of the held cells' intraday events (frozen netting rule)."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    for h in held:
        m = h.test
        if not m.any():
            continue
        sp, w = h.cell.sp, h.cell.window
        d, sl = sp.d[m], sp.slot[m]
        for b, f in F.INSTRUMENTS[h.cell.instrument]:
            bi = F.BASE_INDEX[b]
            base = bases[bi]
            s = np.full(len(d), h.sign * h.weight * f)
            np.add.at(gross, d, s * base.ret[w][sl, d])
            contracts = base.into[d]
            width = contracts.shape[1]
            for time, qty in ((sp.entry_t[m], s), (sp.exit_t[m], -s)):
                for j in range(width):
                    tb.append(np.full(len(d), bi, dtype=np.int64))
                    tc.append(contracts[:, j])
                    tt.append(time)
                    tq.append(qty / width)
    if tb:
        trades = pd.DataFrame(
            {
                "base": np.concatenate(tb),
                "contract": np.concatenate(tc),
                "time": np.concatenate(tt),
                "qty": np.concatenate(tq),
            }
        )
        net = trades.groupby(["base", "contract", "time"], sort=False)["qty"].sum().reset_index()
        q = net["qty"].abs().to_numpy()
        sess = (net["time"].to_numpy() // DAY).astype(np.int64)
        bidx = net["base"].to_numpy()
        side = np.empty(len(net))
        for bi, base in enumerate(bases):
            sel = bidx == bi
            side[sel] = base.side[sess[sel]]
        np.add.at(cost, sess, np.where(q > 1e-12, q * side, 0.0))
    return gross, cost


@dataclass(frozen=True, slots=True, kw_only=True)
class MinMachine:
    """One run of the minute machine: cells held per test year and the daily net book."""

    held: dict[int, list[Any]]
    net: FloatArray


def run_min_machine(
    clocks: Mapping[str, Any],
    bases: Mapping[str, MinBase],
    cal: Any,
    *,
    slots: Any,
    years: Sequence[int],
    lag: Any,
    footprints: Sequence[tuple[int, int]],
) -> MinMachine:
    """Cells, the frozen walk-forward selection and sizing, and the netted daily book."""
    cells = build_min_cells(clocks, bases, cal.n, slots)
    held = {y: F.select_year(cells, cal, y, lag, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    gross, cost = min_ledger([bases[b] for b in F.BASES], every, cal.n)
    return MinMachine(held=held, net=gross - cost)


# ------------------------------------------------------------------ loading


@dataclass(frozen=True, slots=True, kw_only=True)
class MinInputs:
    """Frozen inputs (calendar, clocks, bases, footprint) and the minute-window bases."""

    frozen: Any
    bases: dict[str, MinBase]


def make_config(test_years: Sequence[int] = TEST_YEARS) -> Any:
    """Frozen run config; any test year after 2024 is refused before anything is read."""
    years = tuple(sorted(set(test_years)))
    if not years or years[-1] > F.LAST_SEALED_YEAR:
        msg = f"test years must lie in 2013-2024 (sealed after); got {years}"
        raise ValueError(msg)
    return F.make_config(years, post_pass=False)


def load_min_inputs(cfg: Any) -> MinInputs:
    """Frozen inputs plus the minute prices of the six roots and the red pack's legs."""
    if cfg.post_pass or cfg.data_end > SEAL_END:
        msg = "CLOCKMIN-1 reads nothing after 2024-12-31"
        raise F.SealError(msg)
    captured: dict[str, pd.DataFrame] = {}
    orig = F.slot_prices

    def record(
        path: Path, ts_col: str, slots: Any, end: date, need: pd.DataFrame | None = None
    ) -> pd.DataFrame:
        if need is not None:
            captured[path.name] = need.copy()
        return orig(path, ts_col, slots, end, need)

    F.slot_prices = record
    try:
        inp = F.load_inputs(cfg)
    finally:
        F.slot_prices = orig
    tm = F.load_treasury_marks(cfg)
    cal, slots = inp.cal, inp.slots
    minutes = list(slots.minutes)
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    bases: dict[str, MinBase] = {}
    for root in F.TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        px = point_prices(panel, "ts", minutes, cfg.data_end)
        bases[root] = treasury_min_base(root, tm, px, cal=cal, slots=slots, base=inp.bases[root])
    legs = captured["root=GE"]
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    px = pd.concat(
        [
            point_prices(norm / f"root={rt}", "ts_event", minutes, cfg.data_end, legs)
            for rt in ("GE", "SR3")
        ],
        ignore_index=True,
    )
    px = px.assign(instrument_id=px["instrument_id"].astype(np.int64))
    legs = legs.assign(session_date=pd.to_datetime(legs["session_date"]).dt.date)
    width = F.PACK_POSITIONS[1] - F.PACK_POSITIONS[0] + 1
    bases["PACK"] = pack_min_base(
        px, legs, cal=cal, slots=slots, base=inp.bases["PACK"], width=width
    )
    if max(F.LOADED.values()) > SEAL_END.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    return MinInputs(frozen=inp, bases=bases)


# ------------------------------------------------------------------ statistics and outputs


def _pct(values: FloatArray, x: float) -> float:
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def _round(x: float, k: int = 4) -> float:
    return round(float(x), k) if math.isfinite(x) else 0.0


def held_counts(held: Mapping[int, Sequence[Any]], years: Sequence[int]) -> dict[str, Any]:
    """Cells, windows, instruments and clocks held most often over ``years`` (clock-years)."""
    hs = [h for y in years for h in held[y]]
    return {
        "clock_years": len(hs),
        "cells": dict(Counter(h.cell.key for h in hs).most_common(15)),
        "windows": dict(Counter(h.cell.window for h in hs).most_common()),
        "instruments": dict(Counter(h.cell.instrument for h in hs).most_common()),
        "clocks": dict(Counter(h.cell.clock for h in hs).most_common()),
        "direction_long": sum(h.sign > 0 for h in hs),
    }


def combined(a: FloatArray, b: FloatArray, sd_a: float, sd_b: float) -> FloatArray:
    """Equal-risk sum of two daily books, each divided by the given sd."""
    return a / sd_a + b / sd_b


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def run(n_placebo: int = F.N_PLACEBO) -> dict[str, Any]:
    """Run the screen: real book, lag-10 variant, CLOCKWF-1 comparison and the placebo."""
    if F.code_hash() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    cfg = make_config(TEST_YEARS)
    mi = load_min_inputs(cfg)
    inp, bases = mi.frozen, mi.bases
    cal, slots = inp.cal, inp.slots
    common = {"slots": slots, "years": TEST_YEARS, "footprints": inp.footprints}
    clocks = {c: inp.clocks[c] for c in TIMED}
    real = run_min_machine(clocks, bases, cal, lag=F.PRIMARY_LAG, **common)
    variant = run_min_machine(clocks, bases, cal, lag=F.VARIANT_LAG, **common)
    full_book = {"full": frozenset()}
    wf_dec = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=slots,
        years=PERIODS[DECISION],
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books=full_book,
    ).net["full"]
    wf_info = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=slots,
        years=PERIODS[INFO],
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books=full_book,
    ).net["full"]
    pl: dict[str, list[float]] = {p: [] for p in PERIODS}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = F.placebo_clocks(inp.clocks, cal, np.random.default_rng(F.SEED + k))
        shortfall += sf
        m = run_min_machine({c: fake[c] for c in TIMED}, bases, cal, lag=F.PRIMARY_LAG, **common)
        for p, ys in PERIODS.items():
            pl[p].append(F.sharpe(m.net[np.isin(cal.year, ys)]))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)

    periods: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        st = F.period_stats(real.net, cal, ys)
        st["variant_lag10"] = F.period_stats(variant.net, cal, ys)
        if n_placebo:
            v = np.array(pl[p])
            st["placebo"] = {
                "n": n_placebo,
                "percentile": _round(_pct(v, F.sharpe(real.net[np.isin(cal.year, ys)])), 2),
                "p50": _round(float(np.percentile(v, 50))),
                "p95": _round(float(np.percentile(v, 95))),
                "p99": _round(float(np.percentile(v, 99))),
            }
        periods[p] = st

    dec = np.isin(cal.year, PERIODS[DECISION])
    info = np.isin(cal.year, PERIODS[INFO])
    x, y = real.net[dec], wf_dec[dec]
    corr = float(np.corrcoef(x, y)[0, 1])
    wf_sharpe = F.sharpe(y)
    sum_in = combined(x, y, float(x.std(ddof=1)), float(y.std(ddof=1)))
    sum_past = combined(x, y, float(real.net[info].std(ddof=1)), float(wf_info[info].std(ddof=1)))
    comparison = {
        "clockwf1_sharpe_2019_2024": _round(wf_sharpe),
        "clockwf1_nw_t_lag10_2019_2024": F.period_stats(wf_dec, cal, PERIODS[DECISION])[
            "nw_t_lag10"
        ],
        "daily_corr_2019_2024": _round(corr),
        "equal_risk_sum_sharpe_2019_2024": _round(F.sharpe(sum_in)),
        "equal_risk_sum_nw_t_lag10": _round(F.newey_west_t(sum_in, F.BOOK_NW_LAG)),
        "past_weights_sum_sharpe_2019_2024": _round(F.sharpe(sum_past)),
        "daily_corr_2013_2018": _round(float(np.corrcoef(real.net[info], wf_info[info])[0, 1])),
        "equal_risk_sum_sharpe_2013_2018": _round(
            F.sharpe(
                combined(
                    real.net[info],
                    wf_info[info],
                    float(real.net[info].std(ddof=1)),
                    float(wf_info[info].std(ddof=1)),
                )
            )
        ),
        "clockwf1_sharpe_2013_2018": _round(F.sharpe(wf_info[info])),
    }
    d = periods[DECISION]
    gates = {
        "sharpe_ge_0.7": d["sharpe"] >= F.PASS_SHARPE,
        "nw_t_ge_2": d["nw_t_lag10"] >= F.PASS_T,
        "years_positive_ge_4": d["years_positive"] >= F.PASS_YEARS,
        "above_placebo_p95": bool(n_placebo) and d["placebo"]["percentile"] > F.PASS_PLACEBO_PCT,
        "corr_with_clockwf1_lt_0.5": corr < PASS_CORR,
        "equal_risk_sum_above_clockwf1": F.sharpe(sum_in) > wf_sharpe,
    }
    years_out = {
        str(yr): {
            "sharpe": _round(F.sharpe(real.net[cal.year == yr]), 3),
            "net_bp": _round(float(real.net[cal.year == yr].sum()), 2),
            "n_cells": len(real.held[yr]),
            "cells_held": [
                {
                    "cell": h.cell.key,
                    "sign": h.sign,
                    "train_t": _round(h.t, 3),
                    "train_n": h.n_train,
                    "relative_weight": _round(h.weight),
                    "test_events": int(h.test.sum()),
                }
                for h in real.held[yr]
            ],
        }
        for yr in TEST_YEARS
    }
    cells = build_min_cells(clocks, bases, cal.n, slots)
    valid_by_window = {
        w: int(sum(int(c.valid.sum()) for c in cells if c.window == w and c.instrument == "ZN"))
        for w in WINDOWS
    }
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA,
        "config": {
            "test_years": list(TEST_YEARS),
            "decision": DECISION,
            "data_end": cfg.data_end.isoformat(),
            "primary_training_lag": F.PRIMARY_LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
            "n_placebo": n_placebo,
            "placebo_seed": F.SEED,
            "fake_dates_off_weekday": shortfall,
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": SEAL_END.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "release_minutes": list(slots.minutes),
            "timed_clocks": list(TIMED),
            "cells_defined": len(cells),
            "cells_with_events": sum(bool(c.valid.any()) for c in cells),
            "zn_valid_events_by_window": valid_by_window,
            "events_per_clock": {c: len(clocks[c].d) for c in TIMED},
        },
        "periods": periods,
        "years": years_out,
        "held_2013_2024": held_counts(real.held, TEST_YEARS),
        "held_2019_2024": held_counts(real.held, PERIODS[DECISION]),
        "comparison_clockwf1": comparison,
        "verdict": {
            "gates": gates,
            "pass_this_build": all(gates.values()),
            "both_builds_agree": "pending reconciliation with screen R",
        },
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    write_trials(results)
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 47 screen S (Claude), CLOCKMIN-1; rulings in L0/claude/b47s/REPORT.md"
    comp = res["comparison_clockwf1"]
    for p, sample in SAMPLE_OF.items():
        st = res["periods"][p]
        n = st["sessions"]
        metrics: list[tuple[str, float, str]] = [
            ("sharpe", st["sharpe"], "ratio"),
            ("nw_t_lag10", st["nw_t_lag10"], "t"),
            ("mean_bp_per_session", st["mean_daily_net_bp"], "bp"),
            ("years_positive", st["years_positive"], "count"),
            ("sharpe_lag10_variant", st["variant_lag10"]["sharpe"], "ratio"),
        ]
        if "placebo" in st:
            metrics.append(("placebo_percentile", st["placebo"]["percentile"], "pct"))
        if p == DECISION:
            metrics += [
                ("corr_clockwf1_daily", comp["daily_corr_2019_2024"], "ratio"),
                ("equal_risk_sum_sharpe", comp["equal_risk_sum_sharpe_2019_2024"], "ratio"),
                ("clockwf1_sharpe", comp["clockwf1_sharpe_2019_2024"], "ratio"),
                ("l0_pass", float(res["verdict"]["pass_this_build"]), "bool"),
            ]
        else:
            metrics += [
                ("corr_clockwf1_daily", comp["daily_corr_2013_2018"], "ratio"),
                ("equal_risk_sum_sharpe", comp["equal_risk_sum_sharpe_2013_2018"], "ratio"),
            ]
        for metric, value, unit in metrics:
            v = float(value)
            if not math.isfinite(v):
                msg = f"non-finite trial value {metric}"
                raise ValueError(msg)
            rows.append(
                {
                    "candidate_id": CANDIDATE,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": v,
                    "unit": unit,
                    "n_obs": int(n),
                    "cost_id": COST_ID,
                    "code": res["code_sha256"],
                    "status": "ok",
                    "note": note,
                }
            )
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    text = "".join(json.dumps(r) + "\n" for r in trial_rows(res))
    (HERE / "trials.jsonl").write_text(text)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=F.N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(args.placebo)
    show = {
        "periods": {
            p: {k: v for k, v in st.items() if k != "variant_lag10"}
            for p, st in res["periods"].items()
        },
        "comparison_clockwf1": res["comparison_clockwf1"],
        "verdict": res["verdict"],
        "latest_date_loaded": max(F.LOADED.values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
