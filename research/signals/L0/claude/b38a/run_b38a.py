# ruff: noqa: PLR0915
"""L0 batch 38 screen A (Claude): DTSPAY-1, withheld-tax deposits as a payroll nowcast.

Binding: ``research/signals/L0/batch_2026-12-09_b38_dtspay.md`` (its own pass rule) and the common
rules of ``batch_2026-12-08_b31_clocks.md``. The numbered rulings are in ``REPORT.md`` (written
before any return was computed). Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b38a/run_b38a.py

Reads the DTS withheld-tax series (rows dated before 2025-01-01 only), the payroll dates, the
volume-front map and ZN / ZF 1-second bars of the needed sessions (partitions to 2024, filtered on
``session_date < 2025-01-01`` at read). Writes ``results.json`` and ``trials.jsonl`` next to this
file: aggregates only, no price level, no trade ledger, no cost parameter.
"""

import hashlib
import json
import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

NY: Final = ZoneInfo("America/New_York")
UTC: Final = ZoneInfo("UTC")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
NOTE: Final = "L0 batch 38 screen A (Claude); rulings in L0/claude/b38a/REPORT.md; DTSPAY-1"
SEAL: Final = date(2025, 1, 1)
SPLICE: Final = date(2023, 2, 14)
LAST_YEAR: Final = 2024
DECISION_K: Final = 3.0
DURATION: Final[dict[str, float]] = {"ZF": 4.5, "ZN": 6.3}
TICK: Final[dict[str, float]] = {"ZF": 1 / 128, "ZN": 1 / 64}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
NS: Final = 1_000_000_000
STALE_S: Final = 300
SUM_N: Final = 20
LAG_DAYS: Final = 364
MEAN_N: Final = 12
RANK_N: Final = 36
TERCILE_K: Final = 24
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
BEST_N: Final = 5
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
PANDEMIC: Final = (date(2020, 3, 1), date(2021, 12, 31))
SEALED_MAX: list[date] = []  # latest date of any row used (seal evidence; checked by a test)

ARMS: Final[dict[str, tuple[str, str, str]]] = {
    # candidate id -> (root, side column, exit clock)
    "DTSPAY-1/H1/zn-0835": ("ZN", "side_h1", "0835"),
    "DTSPAY-1/S1/zn-1500": ("ZN", "side_h1", "1500"),
    "DTSPAY-1/S2/zf-0835": ("ZF", "side_h1", "0835"),
    "DTSPAY-1/S3/zn-sign": ("ZN", "side_s3", "0835"),
}
INFO_ID: Final[dict[str, str]] = {"ZN": "DTSPAY-1/H1/zn-0835", "ZF": "DTSPAY-1/S2/zf-0835"}


def _seal(days: Sequence[date] | pd.Series) -> None:
    """Fail if any date is on or after the seal; record the latest date used."""
    v = list(days)
    if not v:
        return
    last = max(v)
    if last >= SEAL:
        msg = f"sealed data used: {last}"
        raise AssertionError(msg)
    SEALED_MAX.append(last)


# ---------------------------------------------------------------------------------------------
# DTS series and the signal (rulings 1-5)
# ---------------------------------------------------------------------------------------------


def withheld_from_frames(t4: pd.DataFrame, t2: pd.DataFrame) -> pd.Series:
    """Daily withheld deposits W (USD millions) indexed by DTS date, sorted (ruling 1).

    Args:
        t4: DTS table IV rows (``record_date`` str, ``tax_deposit_type``,
            ``tax_deposit_today_amt``).
        t2: DTS table II rows (``record_date``, ``transaction_type``, ``transaction_catg``,
            ``transaction_today_amt``).

    Returns:
        W per DTS date; table IV before 2023-02-14, table II from it; dates on or after the seal
        are dropped before anything else.

    Raises:
        ValueError: duplicate dates, overlapping sources or no rows.
    """
    a = t4.loc[t4["tax_deposit_type"].eq("Withheld Income and Employment Taxes")]
    a = a.assign(d=pd.to_datetime(a["record_date"]).dt.date)
    a = a.loc[(a["d"] < SEAL) & (a["d"] < SPLICE)]
    b = t2.loc[
        t2["transaction_type"].eq("Deposits")
        & t2["transaction_catg"].eq("Taxes - Withheld Individual/FICA")
    ]
    b = b.assign(d=pd.to_datetime(b["record_date"]).dt.date)
    b = b.loc[(b["d"] < SEAL) & (b["d"] >= SPLICE)]
    sa = pd.Series(a["tax_deposit_today_amt"].to_numpy(dtype=float), index=a["d"].to_numpy())
    sb = pd.Series(b["transaction_today_amt"].to_numpy(dtype=float), index=b["d"].to_numpy())
    if sa.index.duplicated().any() or sb.index.duplicated().any():
        msg = "withheld series: duplicate DTS date"
        raise ValueError(msg)
    if len(sa) and len(sb) and max(sa.index) >= min(sb.index):
        msg = "withheld series: table IV and table II overlap"
        raise ValueError(msg)
    w = pd.concat([sa, sb]).sort_index()
    if w.empty:
        msg = "withheld series: no rows"
        raise ValueError(msg)
    _seal(w.index)
    return w


def load_withheld() -> pd.Series:
    """Read both DTS files and build W (rows on or after 2025-01-01 dropped first)."""
    macro = DATA_DIR / "macro"
    t4 = pd.read_csv(macro / "dts_federal_tax_deposits.csv", comment="#", dtype=str)
    t2 = pd.read_csv(macro / "dts_deposits_withdrawals.csv", comment="#", dtype=str)
    t4 = t4.loc[pd.to_datetime(t4["record_date"]).dt.date < SEAL]
    t2 = t2.loc[pd.to_datetime(t2["record_date"]).dt.date < SEAL]
    return withheld_from_frames(t4, t2)


def payroll_dates() -> list[date]:
    """``empsit`` release dates before the seal, sorted."""
    e = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv", dtype=str)
    d = sorted(set(pd.to_datetime(e.loc[e["event"].eq("empsit"), "date"]).dt.date))
    out = [x for x in d if x < SEAL]
    _seal(out)
    return out


def tercile_side(s: float, hist: FloatArray) -> float:
    """H1 side from S and the previous 36 S (ruling 4): top -> -1 (short), bottom -> +1, else 0."""
    if not math.isfinite(s) or len(hist) != RANK_N or not np.isfinite(hist).all():
        return math.nan
    if int((hist < s).sum()) >= TERCILE_K:
        return -1.0
    if int((hist > s).sum()) >= TERCILE_K:
        return 1.0
    return 0.0


def signal_table(w: pd.Series, releases: Sequence[date]) -> pd.DataFrame:
    """One row per payroll release with N, Y, G, S and the sides (rulings 2-5).

    Args:
        w: daily withheld deposits indexed by DTS date (sorted).
        releases: payroll release dates P.

    Returns:
        Columns ``release``, ``p1`` (entry day), ``p3`` (last statement in hand), ``g``, ``s``,
        ``side_h1`` (NaN without 36 previous S), ``side_s3`` and ``straddle`` (the N and Y windows
        hold DTS dates on both sides of 2023-02-14). Value at P uses DTS dates <= P-3 only.
    """
    days = np.array(w.index, dtype="datetime64[D]")
    vals = w.to_numpy(dtype=float)
    rows: list[dict[str, Any]] = []
    for p in releases:
        i = int(np.searchsorted(days, np.datetime64(p, "D"), side="left"))  # first DTS date >= P
        row: dict[str, Any] = {"release": p, "p1": None, "p3": None, "g": math.nan}
        row["straddle"] = False
        if i >= 3:
            row["p1"] = pd.Timestamp(days[i - 1]).date()
            p3i = i - 3
            row["p3"] = pd.Timestamp(days[p3i]).date()
            lag = np.datetime64(row["p3"] - timedelta(days=LAG_DAYS), "D")
            yi = int(np.searchsorted(days, lag, side="right")) - 1  # last DTS date <= P-3 - 364
            if p3i - SUM_N + 1 >= 0 and yi - SUM_N + 1 >= 0:
                n_sum = float(vals[p3i - SUM_N + 1 : p3i + 1].sum())
                y_sum = float(vals[yi - SUM_N + 1 : yi + 1].sum())
                row["g"] = n_sum / y_sum - 1.0 if y_sum > 0 else math.nan
                span = np.concatenate(
                    [days[p3i - SUM_N + 1 : p3i + 1], days[yi - SUM_N + 1 : yi + 1]]
                )
                sp = np.datetime64(SPLICE, "D")
                row["straddle"] = bool((span < sp).any() and (span >= sp).any())
        rows.append(row)
    t = pd.DataFrame(rows)
    g = t["g"].to_numpy(dtype=float)
    s = np.full(len(t), np.nan)
    for k in range(MEAN_N, len(t)):
        prev = g[k - MEAN_N : k]
        if np.isfinite(prev).all() and math.isfinite(g[k]):
            s[k] = g[k] - float(prev.mean())
    side_h1 = np.full(len(t), np.nan)
    for k in range(RANK_N, len(t)):
        side_h1[k] = tercile_side(float(s[k]), s[k - RANK_N : k])
    side_s3 = np.where(np.isfinite(s), -np.sign(s), np.nan)
    return t.assign(s=s, side_h1=side_h1, side_s3=side_s3)


# ---------------------------------------------------------------------------------------------
# Bars (rulings 6-8)
# ---------------------------------------------------------------------------------------------


def ny_ns(d: date, clock: str) -> int:
    """UTC ns of New York wall clock ``clock`` (``HH:MM:SS``) on day ``d``."""
    t = datetime.combine(d, time.fromisoformat(clock), tzinfo=NY)
    return int(t.astimezone(UTC).timestamp()) * NS


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """1-second bars of the loaded sessions, keyed by (session, instrument id)."""

    bars: Mapping[tuple[date, int], tuple[IntArray, FloatArray]]  # sorted starts (ns), closes


def tape_from_frame(df: pd.DataFrame) -> Tape:
    """Group bars (``ts`` int ns UTC start, ``sess`` date, ``iid``, ``close``) by session x iid."""
    out: dict[tuple[date, int], tuple[IntArray, FloatArray]] = {}
    for (s, i), g in df.sort_values("ts", kind="stable").groupby(["sess", "iid"], sort=False):
        out[(s, int(i))] = (
            np.asarray(g["ts"].to_numpy(), dtype=np.int64),
            np.asarray(g["close"].to_numpy(), dtype=float),
        )
    return Tape(bars=out)


def px_at(tape: Tape, sess: date, iid: int, t_ns: int) -> float:
    """Close of the last bar of (sess, iid) starting before ``t_ns``, within 300 s, else NaN."""
    got = tape.bars.get((sess, iid))
    if got is None:
        return math.nan
    ts, cl = got
    k = int(np.searchsorted(ts, t_ns, side="left")) - 1
    if k < 0 or t_ns - int(ts[k]) > STALE_S * NS:
        return math.nan
    return float(cl[k])


def read_tape(root: str, sessions: set[date]) -> Tape:
    """1-second bars of ``root`` for ``sessions`` only (partitions to 2024, seal filtered)."""
    want = sorted(d for d in sessions if d < SEAL)
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}"
    files = [
        str(p)
        for y in sorted({d.year for d in want})
        if y <= LAST_YEAR
        for p in sorted((base / f"year={y}").glob("*.parquet"))
    ]
    if not files:
        msg = f"{root}: no 1-second partitions"
        raise FileNotFoundError(msg)
    sd = ds.field("session_date")
    tab = ds.dataset(files, format="parquet").to_table(
        columns=["ts_event", "instrument_id", "close", "session_date"],
        filter=(sd < pa.scalar(SEAL, pa.date32())) & sd.isin(pa.array(want, pa.date32())),
    )
    sess = pd.to_datetime(tab["session_date"].to_pandas()).dt.date
    _seal(sess)
    df = pd.DataFrame(
        {
            "ts": np.asarray(pc.cast(tab["ts_event"], pa.int64()).to_numpy(), dtype=np.int64),
            "sess": sess.to_numpy(),
            "iid": np.asarray(tab["instrument_id"].to_numpy(), dtype=np.int64),
            "close": np.asarray(tab["close"].to_numpy(), dtype=float),
        }
    )
    return tape_from_frame(df)


def front_map(root: str) -> dict[date, int]:
    """Session date -> volume front instrument id (rolls file, before the seal)."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", filters=[("root", "==", root)]
    )
    r = r.loc[(r["session_date"] < pd.Timestamp(SEAL)) & r["front_id"].notna()]
    out = {
        pd.Timestamp(s).date(): int(f)
        for s, f in zip(r["session_date"], r["front_id"], strict=True)
    }
    _seal(list(out))
    return out


def dq_excluded() -> frozenset[date]:
    """Dates with action ``exclude`` in ``configs/data_quality.csv`` (ruling 7)."""
    q = pd.read_csv(REPO_ROOT / "configs" / "data_quality.csv", dtype=str)
    q = q.loc[q["action"].eq("exclude")]
    out: set[date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        d = date.fromisoformat(a)
        while d <= date.fromisoformat(b):
            out.add(d)
            d += timedelta(days=1)
    return frozenset(out)


def event_prices(
    sig: pd.DataFrame, tape: Tape, fronts: Mapping[date, int], bad: frozenset[date]
) -> pd.DataFrame:
    """Clock prices per release (rulings 6-8); NaN plus a reason where an event cannot trade.

    Returns:
        Columns ``release``, ``entry`` (px 15:00 on P-1, P-1 front), ``x0835`` and ``x1500``
        (same contract, session P), ``pre`` and ``post`` (P front, 08:29:59 and 08:35:00) and
        ``why`` (None or the first drop reason of the trade legs).
    """
    rows: list[dict[str, Any]] = []
    for p, p1 in zip(sig["release"], sig["p1"], strict=True):
        r: dict[str, Any] = {"release": p, "why": None}
        r |= dict.fromkeys(("entry", "x0835", "x1500", "pre", "post"), math.nan)
        fp = fronts.get(p)
        if p in bad:
            r["why"] = "data_quality_exclude"
        elif fp is not None:
            r["pre"] = px_at(tape, p, fp, ny_ns(p, "08:29:59"))
            r["post"] = px_at(tape, p, fp, ny_ns(p, "08:35:00"))
        if r["why"] is None:
            f1 = fronts.get(p1) if p1 is not None else None
            if p1 is None or f1 is None or fp is None:
                r["why"] = "no_session"
            elif p1 in bad:
                r["why"] = "data_quality_exclude"
            elif f1 != fp:
                r["why"] = "roll"
            else:
                r["entry"] = px_at(tape, p1, f1, ny_ns(p1, "15:00:00"))
                r["x0835"] = px_at(tape, p, f1, ny_ns(p, "08:35:00"))
                r["x1500"] = px_at(tape, p, f1, ny_ns(p, "15:00:00"))
                if not math.isfinite(r["entry"]):
                    r["why"] = "stale_entry"
        rows.append(r)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------------------------
# Trades and statistics (rulings 9-15)
# ---------------------------------------------------------------------------------------------


def window_of(d: date) -> str | None:
    """Window name of a release date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def stress_bp(px: FloatArray, root: str) -> FloatArray:
    """One tick plus USD 1.25 per contract, each side, round trip, yield bp at the entry price."""
    tick = 2.0 * TICK[root] / px * 1e4 / DURATION[root]
    fee = 2.0 * FEE_USD_SIDE / (px * POINT_USD * DURATION[root] * 1e-4)
    return np.asarray(tick + fee, dtype=float)


def arm_trades(
    sig: pd.DataFrame, px: pd.DataFrame, root: str, *, side_col: str, exit_col: str, rt: float
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Trades of one arm (no prices kept) and the drop counts.

    Returns:
        Frame ``release``, ``window``, ``side``, ``gross``, ``cost``, ``stress``; gross = side x
        1e4 x (exit / entry - 1) / D in yield bp per USD 3k DV01 (ruling 9).
    """
    m = sig.merge(px, on="release", how="left", validate="one_to_one")
    side = m[side_col].to_numpy(dtype=float)
    entry = m["entry"].to_numpy(dtype=float)
    out_px = m[exit_col].to_numpy(dtype=float)
    win = np.array([window_of(d) for d in m["release"]], dtype=object)
    counts: dict[str, int] = {}
    keep = np.zeros(len(m), dtype=bool)
    for k in range(len(m)):
        if win[k] is None or not math.isfinite(side[k]) or side[k] == 0.0:
            continue
        raw = m["why"].iloc[k]
        why = raw if isinstance(raw, str) else None  # pandas stores a missing reason as NaN
        if why is None and not math.isfinite(out_px[k]):
            why = "stale_exit"
        if why is not None:
            counts[str(why)] = counts.get(str(why), 0) + 1
            continue
        keep[k] = True
    gross = side * 1e4 * (out_px / entry - 1.0) / DURATION[root]
    tr = pd.DataFrame(
        {
            "release": m["release"].to_numpy()[keep],
            "window": win[keep],
            "side": side[keep],
            "gross": gross[keep],
            "cost": np.full(int(keep.sum()), rt),
            "stress": stress_bp(entry[keep], root),
        }
    )
    return tr, counts


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    n = len(x)
    e = x - x.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """Mean / (sd / sqrt(n))."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if math.isfinite(float(x)) else math.nan


def stats(tr: pd.DataFrame, sessions: Sequence[date], rt: float) -> dict[str, Any]:
    """Per-window statistics of one arm (ruling 12); ``sessions`` are the window's ZN sessions."""
    n = len(tr)
    out: dict[str, Any] = {"events": n, "sessions": len(sessions)}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_event": math.nan}
    net = (tr["gross"] - tr["cost"]).to_numpy(dtype=float)
    nst = (tr["gross"] - tr["stress"]).to_numpy(dtype=float)
    g = tr["gross"].to_numpy(dtype=float)
    idx = pd.Index(sessions)
    by_day = pd.Series(net, index=tr["release"].to_numpy()).groupby(level=0).sum()
    missing = set(by_day.index) - set(idx)
    daily = by_day.reindex(idx.union(pd.Index(sorted(missing))), fill_value=0.0).to_numpy()
    total = float(net.sum())
    yrs = np.array([d.year for d in tr["release"]])
    by_year = {
        str(y): {
            "events": int((yrs == y).sum()),
            "net": r4(net[yrs == y].mean()),
            "sum_net": r4(net[yrs == y].sum()),
        }
        for y in sorted(set(yrs.tolist()))
    }
    side = tr["side"].to_numpy(dtype=float)
    return out | {
        "missing_sessions_added": len(missing),
        "gross": r4(g.mean()),
        "net": r4(net.mean()),
        "net_stress": r4(nst.mean()),
        "sum_net": r4(total),
        "t_event": r4(iid_t(net)),
        "t_event_gross": r4(iid_t(g)),
        "t_floored": r4(floored_t(daily)),
        "sd_net": r4(net.std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4(float((net > 0).mean())),
        "top5_share": r4(float(np.sort(net)[::-1][:BEST_N].sum()) / total)
        if total > 0
        else math.nan,
        "gross_over_rt": r4(float(g.mean()) / rt),
        "long": {"n": int((side > 0).sum()), "net": _mean(net[side > 0])},
        "short": {"n": int((side < 0).sum()), "net": _mean(net[side < 0])},
        "by_year": by_year,
    }


def _mean(v: FloatArray) -> float:
    """Rounded mean, NaN when empty."""
    return r4(float(v.mean())) if len(v) else math.nan


def info_test(s: FloatArray, dy: FloatArray) -> dict[str, Any]:
    """Pearson correlation of S and dy, OLS slope t with HC1 and HC3 SE (ruling 13)."""
    ok = np.isfinite(s) & np.isfinite(dy)
    x, y = s[ok], dy[ok]
    n = len(x)
    if n < 5 or float(x.std()) == 0.0:
        return {"n": n, "corr": math.nan, "t_hc1": math.nan, "t_hc3": math.nan}
    xm = np.column_stack([np.ones(n), x])
    xtx_inv = np.linalg.inv(xm.T @ xm)
    beta = xtx_inv @ xm.T @ y
    e = y - xm @ beta
    h = np.einsum("ij,jk,ik->i", xm, xtx_inv, xm)
    meat1 = xm.T @ (xm * (e**2)[:, None]) * n / (n - 2)
    meat3 = xm.T @ (xm * (e**2 / (1.0 - h) ** 2)[:, None])
    se1 = math.sqrt(float((xtx_inv @ meat1 @ xtx_inv)[1, 1]))
    se3 = math.sqrt(float((xtx_inv @ meat3 @ xtx_inv)[1, 1]))
    return {
        "n": n,
        "corr": r4(float(np.corrcoef(x, y)[0, 1])),
        "slope_bp_per_unit_s": r4(float(beta[1])),
        "t_hc1": r4(float(beta[1]) / se1),
        "t_hc3": r4(float(beta[1]) / se3),
        "mean_dy_bp": r4(float(y.mean())),
    }


def pass_rule(
    info_zn: Mapping[str, Mapping[str, Any]], h1: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """The batch's pass rule, items 1-3 (ruling 14)."""

    def pos(v: Any) -> bool:
        return v is not None and math.isfinite(float(v)) and float(v) > 0

    dev = info_zn["development"]
    i1 = {
        "dev_corr_gt_0": pos(dev.get("corr")),
        "dev_t_hc1_ge_2": bool(
            math.isfinite(dev.get("t_hc1", math.nan)) and dev["t_hc1"] >= T_GATE
        ),
        "val_corr_gt_0": pos(info_zn["validation"].get("corr")),
        "recent_corr_gt_0": pos(info_zn["recent"].get("corr")),
    }
    i2 = {f"{w}_net_gt_0": pos(h1[w].get("net")) for w in WINDOWS}
    ratio = h1["development"].get("gross_over_rt", math.nan)
    i3 = {"dev_gross_ge_3x_rt": bool(math.isfinite(ratio) and ratio >= GROSS_MULTIPLE)}
    items = {"item1": all(i1.values()), "item2": all(i2.values()), "item3": all(i3.values())}
    return {
        "item1_information": i1,
        "item2_h1_net": i2,
        "item3_gross_multiple": i3,
        "items": items,
        "to_l1": all(items.values()),
        "verdict": "to L1" if all(items.values()) else "reject",
    }


def cut_masks(sig: pd.DataFrame) -> dict[str, tuple[str, set[date]]]:
    """Reported cuts (ruling 15): name -> (parent window, release dates kept)."""
    rel = list(sig["release"])
    strad = dict(zip(sig["release"], sig["straddle"], strict=True))

    def in_w(d: date, w: str) -> bool:
        a, b = WINDOWS[w]
        return a <= d <= b

    pan = {d for d in rel if PANDEMIC[0] <= d <= PANDEMIC[1]}
    val = {d for d in rel if in_w(d, "validation")}
    dev = {d for d in rel if in_w(d, "development")}
    rec = {d for d in rel if in_w(d, "recent")}
    y18 = {d for d in rel if d.year == 2018}
    return {
        "pandemic_2020-03_2021-12": ("validation", pan),
        "validation_ex_pandemic": ("validation", val - pan),
        "year_2018": ("development", y18),
        "development_ex_2018": ("development", dev - y18),
        "recent_ex_splice_straddle": ("recent", {d for d in rec if not strad[d]}),
    }


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def desk_round_trips() -> dict[str, float]:
    """desk-v1 round trip at USD 3k DV01 per root (ruling 10); never written out."""
    t = desk_cost.parse((DATA_DIR / "studies" / "l0b30" / "desk_cost.toml").read_text())
    return {r: float(t[r].round_trip_bp(DECISION_K)) for r in DURATION}


def desk_v2_round_trip() -> float | None:
    """desk-v2 round trip (two orders) from the environment, or None; the value is never written."""
    v = os.environ.get("UST_DESK_V2_BP")
    return 2.0 * float(v) if v else None


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars and dates to Python / text."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, date):
        return x.isoformat()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def main() -> None:
    """Run every arm and the information test; write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rt = desk_round_trips()
    rt2 = desk_v2_round_trip()
    w = load_withheld()
    sig = signal_table(w, payroll_dates())
    bad = dq_excluded()
    need = set(sig["release"]) | {d for d in sig["p1"] if d is not None}
    fronts = {r: front_map(r) for r in DURATION}
    tapes = {r: read_tape(r, need) for r in DURATION}
    px = {r: event_prices(sig, tapes[r], fronts[r], bad) for r in DURATION}
    zn_sess = sorted(fronts["ZN"])
    sessions = {wn: [d for d in zn_sess if a <= d <= b] for wn, (a, b) in WINDOWS.items()}
    cuts = cut_masks(sig)

    # information test
    info: dict[str, Any] = {}
    for r in DURATION:
        m = sig.merge(px[r], on="release", how="left", validate="one_to_one")
        dy = -1e4 * (m["post"].to_numpy(dtype=float) / m["pre"].to_numpy(dtype=float) - 1.0)
        dy /= DURATION[r]
        s = m["s"].to_numpy(dtype=float)
        rel = list(m["release"])
        res: dict[str, Any] = {}
        for wn, (a, b) in WINDOWS.items():
            k = np.array([a <= d <= b for d in rel])
            res[wn] = info_test(s[k], dy[k])
        res["cuts"] = {}
        for cn, (_, keep) in cuts.items():
            k = np.array([d in keep for d in rel])
            res["cuts"][cn] = info_test(s[k], dy[k])
        info[r] = res

    # arms
    arms: dict[str, Any] = {}
    trial_stats: dict[str, dict[str, dict[str, Any]]] = {}
    for cid, (root, side_col, clock) in ARMS.items():
        tr, drops = arm_trades(
            sig, px[root], root, side_col=side_col, exit_col=f"x{clock}", rt=rt[root]
        )
        per_w = {wn: stats(tr.loc[tr["window"].eq(wn)], sessions[wn], rt[root]) for wn in WINDOWS}
        cut_st = {}
        for cn, (parent, keep) in cuts.items():
            sub = tr.loc[tr["release"].isin(keep)]
            a, b = (min(keep), max(keep)) if keep else (date(1, 1, 1), date(1, 1, 1))
            cut_st[cn] = stats(sub, [d for d in sessions[parent] if a <= d <= b], rt[root])
        v2: dict[str, Any] | str = "not reported (UST_DESK_V2_BP not set)"
        if rt2 is not None:
            v2 = {
                wn: _mean((tr.loc[tr["window"].eq(wn), "gross"] - rt2).to_numpy(dtype=float))
                for wn in WINDOWS
            }
        arms[cid] = {"windows": per_w, "cuts": cut_st, "drops": drops, "desk_v2_net": v2}
        trial_stats[cid] = per_w
        brief = {wn: (s["events"], s.get("net"), s.get("t_floored")) for wn, s in per_w.items()}
        print(cid, brief)

    verdict = pass_rule(info["ZN"], arms["DTSPAY-1/H1/zn-0835"]["windows"])
    sw = {}
    for wn, (a, b) in WINDOWS.items():
        k = sig["release"].map(lambda d, a=a, b=b: a <= d <= b)
        sub = sig.loc[k]
        sw[wn] = {
            "releases": len(sub),
            "with_s": int(sub["s"].notna().sum()),
            "with_h1_rank": int(sub["side_h1"].notna().sum()),
            "h1_short": int((sub["side_h1"] < 0).sum()),
            "h1_long": int((sub["side_h1"] > 0).sum()),
            "h1_flat": int((sub["side_h1"] == 0).sum()),
            "g_mean": r4(float(sub["g"].mean())),
            "g_sd": r4(float(sub["g"].std(ddof=1))),
            "s_sd": r4(float(sub["s"].std(ddof=1))),
            "splice_straddle": int(sub["straddle"].sum()),
        }
    first_h1 = sig.loc[sig["side_h1"].notna(), "release"].min()
    first_s = sig.loc[sig["s"].notna(), "release"].min()
    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "max_date_used": max(SEALED_MAX).isoformat(),
        "dts_days": len(w),
        "first_s_release": first_s,
        "first_h1_release": first_h1,
        "signal_by_window": sw,
        "information_test": info,
        "arms": arms,
        "pass_rule": verdict,
        "desk_v2": "not reported (UST_DESK_V2_BP not set)" if rt2 is None else "reported per arm",
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    write_trials(trial_stats, arms, info, verdict, code)
    print(json.dumps(clean({"pass": verdict["items"], "verdict": verdict["verdict"]})))


def write_trials(
    st: Mapping[str, Mapping[str, Mapping[str, Any]]],
    arms: Mapping[str, Mapping[str, Any]],
    info: Mapping[str, Mapping[str, Any]],
    verdict: Mapping[str, Any],
    code: str,
) -> None:
    """One row per arm x window x metric, the information test and the pass row (no nulls)."""
    rows: list[dict[str, Any]] = []

    def add(
        cid: str, sample: str, metric: str, value: Any, *, unit: str, n: int, note: str
    ) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": f"{NOTE}: {note}",
            }
        )

    metrics = (
        ("events", "count", "trades"),
        ("gross", "bp", "mean gross yield bp/trade at USD 3k DV01"),
        ("net", "bp", "mean net yield bp/trade, desk-v1 3k"),
        ("net_stress", "bp", "mean net yield bp/trade, one tick per side + fees"),
        ("t_event", "t", "per-trade iid t of net"),
        ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
        ("top5_share", "share", "best five trades / total net"),
        ("gross_over_rt", "ratio", "mean gross / desk-v1 round trip"),
    )
    for cid, by_w in st.items():
        for wn, s in by_w.items():
            for key, unit, note in metrics:
                add(cid, wn, key, s.get(key, math.nan), unit=unit, n=s["events"], note=note)
        for cn, (parent, _) in CUT_PARENT.items():
            c = arms[cid]["cuts"][cn]
            msg = f"reported cut {cn}: mean net"
            add(cid, parent, f"cut_{cn}_net", c.get("net"), unit="bp", n=c["events"], note=msg)
    for root, cid in INFO_ID.items():
        lo = root.lower()
        for wn in WINDOWS:
            it = info[root][wn]
            msg = f"information test: corr(S, {root} 08:29:59-08:35 yield bp)"
            add(cid, wn, f"info_corr_{lo}", it["corr"], unit="corr", n=it["n"], note=msg)
            msg = "information test: OLS slope HC1 t"
            add(cid, wn, f"info_t_hc1_{lo}", it["t_hc1"], unit="t", n=it["n"], note=msg)
    h1 = st["DTSPAY-1/H1/zn-0835"]["development"]
    msg = f"batch 38 pass rule items 1-3: {verdict['verdict']}"
    add(
        "DTSPAY-1/H1/zn-0835",
        "development",
        "l0_pass",
        float(verdict["to_l1"]),
        unit="pass",
        n=h1["events"],
        note=msg,
    )
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


CUT_PARENT: Final[dict[str, tuple[str, None]]] = {
    "pandemic_2020-03_2021-12": ("validation", None),
    "validation_ex_pandemic": ("validation", None),
    "year_2018": ("development", None),
    "development_ex_2018": ("development", None),
    "recent_ex_splice_straddle": ("recent", None),
}


if __name__ == "__main__":
    main()
