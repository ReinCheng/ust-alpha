"""L0 batch 38 screen B (Claude, second implementation): DTSPAY-1, withheld taxes and payrolls.

Binding rules: ``research/signals/L0/batch_2026-12-09_b38_dtspay.md`` (its own pass rule) and the
common rules of ``research/signals/L0/batch_2026-12-08_b31_clocks.md``. The numbered rulings are in
``REPORT.md`` (fixed before any return was computed) and ``RULINGS`` below. Run from the worktree
root::

    uv run --locked python research/signals/L0/claude/b38b/run_b38b.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level, no
trade ledger, no cost parameter). Nothing dated 2025-01-01 or later is read.
"""

import hashlib
import io
import json
import math
import os
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type FloatArray = np.ndarray[Any, np.dtype[np.float64]]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
SPLICE: Final = date(2023, 2, 14)
K_DV01: Final = 3.0
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
CUTS: Final[dict[str, tuple[str, date, date]]] = {
    "pandemic_2020_03_2021_12": ("validation", date(2020, 3, 1), date(2021, 12, 31)),
    "year_2018": ("development", date(2018, 1, 1), date(2018, 12, 31)),
}
EX_SPLICE: Final = "recent_ex_splice"
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "ZF": 4.5}
TICK: Final[dict[str, float]] = {"ZN": 1 / 64, "ZF": 1 / 128}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
SUM_DAYS: Final = 20
LAG_DAYS: Final = 364
MEAN_N: Final = 12
RANK_N: Final = 36
RANK_MIN_DIAG: Final = 12
STALE_S: Final = 300
NW_LAGS: Final = (10, 21)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
BEST_N: Final = 5
CLOCKS: Final[dict[str, time]] = {
    "pre": time(8, 29, 59),
    "post": time(8, 35, 0),
    "close": time(15, 0, 0),
}
TABLE_IV: Final = DATA_DIR / "macro" / "dts_federal_tax_deposits.csv"
TABLE_II: Final = DATA_DIR / "macro" / "dts_deposits_withdrawals.csv"
EVENTS: Final = REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv"
IV_LINE: Final = "Withheld Income and Employment Taxes"
II_LINE: Final = "Taxes - Withheld Individual/FICA"


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One registered arm: traded root, exit clock and side rule."""

    cid: str
    root: str
    exit_clock: str
    rule: str  # "tercile" (strict rank), "sign", or "tercile_diag" (rank on available history)


ARMS: Final = (
    Arm(cid="DTSPAY-1/H1/zn-0835", root="ZN", exit_clock="post", rule="tercile"),
    Arm(cid="DTSPAY-1/S1/zn-1500", root="ZN", exit_clock="close", rule="tercile"),
    Arm(cid="DTSPAY-1/S2/zf-0835", root="ZF", exit_clock="post", rule="tercile"),
    Arm(cid="DTSPAY-1/S3/zn-sign", root="ZN", exit_clock="post", rule="sign"),
)
DIAG_ARM: Final = Arm(cid="DTSPAY-1/H1/zn-0835", root="ZN", exit_clock="post", rule="tercile_diag")
H1_ID: Final = ARMS[0].cid
S2_ID: Final = ARMS[2].cid

RULINGS: Final = (
    "1 Seal: DTS files filtered on record_date < 2025-01-01 line by line before parsing; calendar "
    "filtered; 1-second partitions <= 2024 filtered on session_date and instrument; guard raises.",
    "2 W: table IV 'Withheld Income and Employment Taxes' to 2023-02-13, table II Deposits "
    "'Taxes - Withheld Individual/FICA' (TGA) from 2023-02-14; USD millions; one value per date.",
    "3 DTS business days = dates with a W record; P-k = k-th DTS day strictly before P; statement "
    "for d available 16:00 NY on the next DTS day, so at 15:00 on P-1 the latest is P-3.",
    "4 N = sum of W over 20 DTS days ending P-3; Y = same ending on the last DTS day <= P-3 minus "
    "364 calendar days; G = N/Y - 1.",
    "5 S = G minus the mean of G at the 12 previous calendar releases (all required); calendar "
    "starts 2009-12-04, so S first at the 13th release.",
    "6 Rank: p = (#prev36 < S + 0.5 #equal)/36; p > 2/3 short, p < 1/3 long, else flat; all 36 "
    "required (first rank at the 49th release). Diagnostic only: rank on available history "
    "(12..36).",
    "7 S3: -sign(S) at every release with S defined.",
    "8 Windows by release date P: dev 2010-06-07..2018-12-31, val 2019-2022, recent 2023-2024.",
    "9 Clock: last trade at or before T = close of the last 1-second bar with volume of the traded "
    "contract starting strictly before T on the session dated T's calendar day; older than 300 s "
    "-> missing, event not traded.",
    "10 Contract: front of session P-1 (rolls_volume); front(P) != front(P-1) -> not traded; "
    "information test on the front of session P.",
    "11 Units: gross = side 1e4 (exit/entry - 1)/D, D ZN 6.3, ZF 4.5; dy = -1e4 (p0835/p082959 "
    "- 1)/D.",
    "12 Costs: desk-v1 two orders at 3k DV01 (l0b30 extract); stress one tick per side plus USD "
    "1.25 per contract per side; desk-v2 only from the environment, never written.",
    "13 Daily ledger: P&L booked on exit session P over all sessions of the root in the window; "
    "floored t = mean / max(iid, NW10, NW21); event t = iid t of trade net.",
    "14 Information test: corr(S, dy) and OLS HC1 t of the slope, ZN decides, ZF reported.",
    "15 Top-5 share = five best net trades / total net (undefined if total <= 0); gross/round trip "
    "= mean gross / desk-v1 round trip.",
    "16 Cuts: P in 2020-03..2021-12; P in 2018; recent without releases whose N and Y days lie on "
    "both sides of 2023-02-14.",
    "17 Pass: ZN corr > 0 with HC1 t >= 2 in dev and > 0 in val and recent; H1 net > 0 in all "
    "three; H1 gross >= 3x round trip in dev.",
    "18 No FOMC, early-close or holiday exclusion beyond ruling 9.",
)

CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
LOADED: dict[str, date] = {}


# ---------------------------------------------------------------------------------------------
# Seal
# ---------------------------------------------------------------------------------------------


class SealError(AssertionError):
    """A read touched a date on or after the seal."""


def guard(days: Iterable[date], what: str) -> None:
    """Raise if any date is on or after the seal; record the latest date per input."""
    values = list(days)
    if not values:
        return
    last = max(values)
    if last >= SEAL:
        msg = f"{what}: a row dated {last} is sealed (>= {SEAL})"
        raise SealError(msg)
    LOADED[what] = max(LOADED.get(what, last), last)


# ---------------------------------------------------------------------------------------------
# DTS series and payroll calendar
# ---------------------------------------------------------------------------------------------


def read_sealed_csv(path: Path, date_col: str) -> pd.DataFrame:
    """A CSV whose first column is a date; '#' lines and rows dated >= seal dropped first."""
    lines = path.read_text().splitlines()
    body = [ln for ln in lines if ln and not ln.startswith("#")]
    header, rows = body[0], body[1:]
    if header.split(",")[0] != date_col:
        msg = f"{path.name}: first column is not {date_col}"
        raise ValueError(msg)
    seal = SEAL.isoformat()
    kept = [ln for ln in rows if ln[:10] < seal]
    frame = pd.read_csv(io.StringIO("\n".join([header, *kept])), dtype=str, keep_default_na=False)
    frame[date_col] = pd.to_datetime(frame[date_col], format="%Y-%m-%d").dt.date
    guard(frame[date_col], path.name)
    return frame


def _one_per_date(frame: pd.DataFrame, date_col: str, val_col: str) -> pd.Series:
    if frame[date_col].duplicated().any():
        msg = "more than one W value on a date"
        raise ValueError(msg)
    return pd.Series(frame[val_col].astype(float).to_numpy(), index=pd.Index(frame[date_col]))


def splice_series(table_iv: pd.DataFrame, table_ii: pd.DataFrame) -> pd.Series:
    """W by DTS business day: table IV before the splice, table II from it (ruling 2)."""
    iv = table_iv.loc[table_iv["tax_deposit_type"] == IV_LINE]
    iv = iv.loc[iv["record_date"] < SPLICE]
    ii = table_ii.loc[
        (table_ii["transaction_type"] == "Deposits") & (table_ii["transaction_catg"] == II_LINE)
    ]
    ii = ii.loc[ii["record_date"] >= SPLICE]
    w_iv = _one_per_date(iv, "record_date", "tax_deposit_today_amt")
    w_ii = _one_per_date(ii, "record_date", "transaction_today_amt")
    w = pd.concat([w_iv, w_ii]).sort_index()
    if w.index.duplicated().any() or not np.isfinite(w.to_numpy()).all():
        msg = "spliced W has duplicates or missing values"
        raise ValueError(msg)
    return w


def payroll_releases(events: pd.DataFrame) -> list[date]:
    """Employment Situation release days before the seal (ruling 1)."""
    emp = events.loc[events["event"] == "empsit"]
    if not (emp["time_et"] == "08:30").all():
        msg = "an empsit release is not at 08:30"
        raise ValueError(msg)
    days = sorted(set(emp["date"]))
    guard(days, "payroll calendar")
    return days


# ---------------------------------------------------------------------------------------------
# Signal arithmetic (pure)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Release:
    """One payroll release and its signal state."""

    p: date
    p1: date  # entry session (DTS business day before P)
    p3: date  # latest statement in hand at 15:00 on P-1
    g: float
    s: float
    side_tercile: int  # strict rank (ruling 6); 0 flat or undefined
    side_diag: int  # rank on available history (diagnostic)
    side_sign: int
    straddle: bool  # N and Y days lie on both sides of the splice


def window_sum(w: FloatArray, end_pos: int, n: int = SUM_DAYS) -> float:
    """Sum of ``w`` over ``n`` positions ending at ``end_pos`` inclusive (NaN without history)."""
    if end_pos - n + 1 < 0:
        return math.nan
    return float(w[end_pos - n + 1 : end_pos + 1].sum())


def growth_at(dts_days: Sequence[date], w: FloatArray, p: date) -> tuple[float, date, date, bool]:
    """G for release day ``p``: returns ``(g, p1, p3, straddle)`` (rulings 3-4)."""
    arr = np.array(dts_days, dtype="datetime64[D]")
    before = int(np.searchsorted(arr, np.datetime64(p, "D"), side="left"))  # DTS days < p
    if before < 3:
        msg = f"no DTS history before {p}"
        raise ValueError(msg)
    i3 = before - 3
    p1, p3 = dts_days[before - 1], dts_days[i3]
    # the statement for p3 is out at 16:00 on the next DTS day, which is before 15:00 on p1
    if not dts_days[i3 + 1] < p1:
        msg = "publication lag violated"
        raise AssertionError(msg)
    n_sum = window_sum(w, i3)
    anchor = p3 - timedelta(days=LAG_DAYS)
    j = int(np.searchsorted(arr, np.datetime64(anchor, "D"), side="right")) - 1
    y_sum = window_sum(w, j) if j >= 0 else math.nan
    g = n_sum / y_sum - 1.0 if np.isfinite(n_sum) and np.isfinite(y_sum) and y_sum > 0 else math.nan
    lo_n, lo_y = dts_days[max(i3 - SUM_DAYS + 1, 0)], dts_days[max(j - SUM_DAYS + 1, 0)]
    sides = {d >= SPLICE for d in (lo_n, p3, lo_y, dts_days[max(j, 0)])}
    return g, p1, p3, len(sides) > 1


def detrend(g: Sequence[float], n: int = MEAN_N) -> FloatArray:
    """S_i = G_i minus the mean of G at the ``n`` previous releases (all finite), else NaN."""
    gv = np.asarray(g, dtype=float)
    out = np.full(gv.size, np.nan)
    for i in range(n, gv.size):
        prev = gv[i - n : i]
        if np.isfinite(gv[i]) and np.isfinite(prev).all():
            out[i] = gv[i] - prev.mean()
    return out


def rank_p(s: Sequence[float], n: int = RANK_N, min_n: int = RANK_N) -> FloatArray:
    """Percentile of S_i among up to ``n`` previous finite S (ties half); NaN under ``min_n``."""
    sv = np.asarray(s, dtype=float)
    out = np.full(sv.size, np.nan)
    for i in range(sv.size):
        if not np.isfinite(sv[i]):
            continue
        prev = sv[max(0, i - n) : i]
        if min_n >= n and (prev.size < n or not np.isfinite(prev).all()):
            continue
        prev = prev[np.isfinite(prev)]
        if prev.size < min_n:
            continue
        c = float((prev < sv[i]).sum()) + 0.5 * float((prev == sv[i]).sum())
        out[i] = c / prev.size
    return out


def tercile_side(p: float) -> int:
    """Top tercile -> short (-1), bottom -> long (+1), middle or undefined -> flat (ruling 6)."""
    if not np.isfinite(p):
        return 0
    if p > 2.0 / 3.0:
        return -1
    if p < 1.0 / 3.0:
        return 1
    return 0


def sign_side(s: float) -> int:
    """S3: short when S > 0, long when S < 0 (ruling 7)."""
    if not np.isfinite(s) or s == 0:
        return 0
    return -1 if s > 0 else 1


def build_releases(dts_days: Sequence[date], w: FloatArray, days: Sequence[date]) -> list[Release]:
    """Signal state at every calendar release (rulings 3-7)."""
    parts = [growth_at(dts_days, w, p) for p in days]
    g = [x[0] for x in parts]
    s = detrend(g)
    strict = rank_p(s)
    diag = rank_p(s, RANK_N, RANK_MIN_DIAG)
    return [
        Release(
            p=p,
            p1=parts[i][1],
            p3=parts[i][2],
            g=g[i],
            s=float(s[i]),
            side_tercile=tercile_side(float(strict[i])),
            side_diag=tercile_side(float(diag[i])),
            side_sign=sign_side(float(s[i])),
            straddle=parts[i][3],
        )
        for i, p in enumerate(days)
    ]


def window_of(day: date) -> str | None:
    """Window name of a release day."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= day <= hi:
            return name
    return None


# ---------------------------------------------------------------------------------------------
# Bars
# ---------------------------------------------------------------------------------------------


def load_rolls(root: str) -> pd.DataFrame:
    """Front instrument per session date before the seal."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"] == root, ["session_date", "front_id"]].dropna()
    r = r.assign(session_date=pd.to_datetime(r["session_date"]).dt.date)
    r = r.loc[r["session_date"] < SEAL]
    guard(r["session_date"], f"rolls {root}")
    return pd.DataFrame(
        {"front": r["front_id"].astype(np.int64).to_numpy()},
        index=pd.Index(r["session_date"].to_numpy(), name="session"),
    )


def ny_ns(day: date, clock: time) -> int:
    """UTC epoch ns of a New York wall-clock time on ``day``."""
    return int(pd.Timestamp(datetime.combine(day, clock), tz=NY).tz_convert("UTC").value)


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """1-second bars with volume, grouped by (session, instrument), times ascending."""

    groups: Mapping[tuple[date, int], tuple[np.ndarray, FloatArray]]

    def last_before(self, session: date, iid: int, clock: time) -> float:
        """Close of the last bar starting strictly before T, within 300 s (ruling 9)."""
        got = self.groups.get((session, iid))
        if got is None:
            return math.nan
        ts, close = got
        t_ns = ny_ns(session, clock)
        k = int(np.searchsorted(ts, t_ns, side="left")) - 1
        if k < 0 or ts[k] < t_ns - STALE_S * 1_000_000_000:
            return math.nan
        return float(close[k])


def make_tape(frame: pd.DataFrame) -> Tape:
    """Tape from columns ``ts`` (int ns), ``iid``, ``close``, ``volume``, ``session``."""
    f = frame.loc[frame["volume"] > 0].sort_values("ts", kind="stable")
    groups = {
        (sess, int(iid)): (g["ts"].to_numpy(np.int64), g["close"].to_numpy(float))
        for (sess, iid), g in f.groupby(["session", "iid"], sort=False)
    }
    return Tape(groups=groups)


def read_bars(root: str, wanted: Mapping[date, set[int]]) -> Tape:
    """1-second bars of the wanted (session, instrument) pairs, sealed (ruling 1)."""
    frames = []
    for year in sorted({d.year for d in wanted}):
        if year >= SEAL.year:
            msg = f"partition year={year} is sealed"
            raise SealError(msg)
        days = [d for d in wanted if d.year == year]
        ids = sorted({i for d in days for i in wanted[d]})
        path = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}" / f"year={year}"
        flt = pc.field("session_date").isin(pa.array(days, pa.date32())) & pc.field(
            "instrument_id"
        ).isin(pa.array(ids, pa.uint32()))
        tbl = ds.dataset(path, format="parquet").to_table(
            columns=["ts_event", "instrument_id", "close", "volume", "session_date"], filter=flt
        )
        frames.append(
            pd.DataFrame(
                {
                    "ts": pc.cast(tbl["ts_event"], pa.int64()).to_numpy(),
                    "iid": tbl["instrument_id"].to_numpy().astype(np.int64),
                    "close": tbl["close"].to_numpy(),
                    "volume": tbl["volume"].to_numpy().astype(np.int64),
                    "session": tbl["session_date"].to_pandas().to_numpy(),
                }
            )
        )
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.assign(session=pd.to_datetime(frame["session"]).dt.date)
    guard(frame["session"], f"bars {root}")
    return make_tape(frame)


# ---------------------------------------------------------------------------------------------
# Trades and costs
# ---------------------------------------------------------------------------------------------


def yield_bp(p_from: float, p_to: float, dur: float) -> float:
    """Yield-bp P&L of a long from ``p_from`` to ``p_to`` per 3k DV01 (ruling 11)."""
    return (p_to / p_from - 1.0) * 1e4 / dur


def tick_stress_bp(root: str, px: float) -> float:
    """Round trip of one tick per side plus USD 1.25 per contract per side, bp (ruling 12)."""
    dur = DURATION[root]
    tick_bp = TICK[root] / px * 1e4 / dur
    fee_bp = FEE_USD_SIDE / (px * POINT_USD * dur * 1e-4)
    return 2.0 * (tick_bp + fee_bp)


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One booked trade (aggregated only; never written out)."""

    p: date
    side: int
    gross: float
    stress_rt: float
    straddle: bool


def side_of(rel: Release, rule: str) -> int:
    """Side of a release under an arm's rule."""
    match rule:
        case "tercile":
            return rel.side_tercile
        case "tercile_diag":
            return rel.side_diag
        case "sign":
            return rel.side_sign
        case _:
            msg = f"unknown rule {rule}"
            raise ValueError(msg)


def arm_trades(
    arm: Arm, releases: Sequence[Release], tape: Tape, rolls: pd.DataFrame
) -> tuple[list[Trade], list[tuple[date, str]]]:
    """Trades of one arm and the (release, reason) of every release not traded (rulings 9-11)."""
    out: list[Trade] = []
    skipped: list[tuple[date, str]] = []
    front = rolls["front"]
    for rel in releases:
        side = side_of(rel, arm.rule)
        if side == 0:
            skipped.append((rel.p, "flat_or_undefined"))
            continue
        if rel.p1 not in front.index or rel.p not in front.index:
            skipped.append((rel.p, "no_front"))
            continue
        iid = int(front.loc[rel.p1])
        if int(front.loc[rel.p]) != iid:
            skipped.append((rel.p, "roll"))
            continue
        entry = tape.last_before(rel.p1, iid, CLOCKS["close"])
        exit_ = tape.last_before(rel.p, iid, CLOCKS[arm.exit_clock])
        if not (np.isfinite(entry) and np.isfinite(exit_)):
            skipped.append((rel.p, "missing_bar"))
            continue
        out.append(
            Trade(
                p=rel.p,
                side=side,
                gross=side * yield_bp(entry, exit_, DURATION[arm.root]),
                stress_rt=tick_stress_bp(arm.root, entry),
                straddle=rel.straddle,
            )
        )
    return out, skipped


def info_moves(
    root: str, releases: Sequence[Release], tape: Tape, rolls: pd.DataFrame
) -> list[tuple[Release, float]]:
    """(release, dy_bp) for releases with S defined and both 08:30 marks (ruling 14)."""
    out = []
    front = rolls["front"]
    for rel in releases:
        if not np.isfinite(rel.s) or rel.p not in front.index:
            continue
        iid = int(front.loc[rel.p])
        pre = tape.last_before(rel.p, iid, CLOCKS["pre"])
        post = tape.last_before(rel.p, iid, CLOCKS["post"])
        if np.isfinite(pre) and np.isfinite(post):
            out.append((rel, -yield_bp(pre, post, DURATION[root])))
    return out


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = v.size
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean over max(iid, NW10, NW21) standard error (ruling 13)."""
    v = np.asarray(x, dtype=float)
    if v.size < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(v.size), *(nw_se(v, k) for k in NW_LAGS))
    return float(v.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """T of the mean with the iid standard error."""
    v = np.asarray(x, dtype=float)
    if v.size < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(v.size))) if sd > 0 else math.nan


def hc1_slope(y: FloatArray, x: FloatArray) -> tuple[float, float]:
    """OLS of y on x with an intercept: (slope, HC1 t of the slope)."""
    yv = np.asarray(y, dtype=float)
    xm = np.column_stack([np.ones(yv.size), np.asarray(x, dtype=float)])
    n, k = xm.shape
    if n <= k:
        return math.nan, math.nan
    inv = np.linalg.inv(xm.T @ xm)
    beta = inv @ xm.T @ yv
    u = yv - xm @ beta
    cov = inv @ ((xm * (u**2)[:, None]).T @ xm) @ inv * n / (n - k)
    se = math.sqrt(float(cov[1, 1]))
    return float(beta[1]), float(beta[1] / se) if se > 0 else math.nan


def top_share(net: FloatArray, k: int = BEST_N) -> float:
    """Share of total net from the ``k`` best trades (NaN when total net <= 0)."""
    v = np.asarray(net, dtype=float)
    tot = float(v.sum())
    return float(np.sort(v)[::-1][:k].sum() / tot) if tot > 0 else math.nan


def daily_ledger(
    trades: Sequence[Trade], sessions: Sequence[date], col: str, rt: float
) -> FloatArray:
    """Daily series over ``sessions``: each trade's P&L on its exit session (ruling 13)."""
    idx = {d: i for i, d in enumerate(sessions)}
    out = np.zeros(len(sessions))
    for t in trades:
        if t.p not in idx:
            msg = f"exit session {t.p} not in the ledger calendar"
            raise ValueError(msg)
        match col:
            case "gross":
                v = t.gross
            case "net":
                v = t.gross - rt
            case "stress":
                v = t.gross - t.stress_rt
            case _:
                v = t.gross - col_cost(col)
        out[idx[t.p]] += v
    return out


def col_cost(col: str) -> float:
    """desk-v2 round trip from the environment (never written)."""
    if col != "v2":
        msg = f"unknown ledger column {col}"
        raise ValueError(msg)
    return 2.0 * float(os.environ["UST_DESK_V2_BP"])


def fin(x: float) -> float | None:
    """JSON-safe float."""
    return round(float(x), 6) if x is not None and np.isfinite(x) else None


def trade_stats(trades: Sequence[Trade], sessions: Sequence[date], rt: float) -> dict[str, Any]:
    """Per-arm, per-window statistics (yield bp per USD 3k DV01)."""
    n = len(trades)
    out: dict[str, Any] = {"events": n}
    if n == 0:
        return out
    g = np.array([t.gross for t in trades])
    net = g - rt
    stress = g - np.array([t.stress_rt for t in trades])
    sides = np.array([t.side for t in trades])
    out |= {
        "gross_bp_per_event": fin(g.mean()),
        "net_bp_per_event": fin(net.mean()),
        "event_t_net": fin(iid_t(net)),
        "event_t_gross": fin(iid_t(g)),
        "daily_floored_t_net": fin(floored_t(daily_ledger(trades, sessions, "net", rt))),
        "daily_floored_t_gross": fin(floored_t(daily_ledger(trades, sessions, "gross", rt))),
        "ledger_sessions": len(sessions),
        "hit_rate_net": fin(float((net > 0).mean())),
        "top5_share": fin(top_share(net)),
        "gross_over_round_trip": fin(g.mean() / rt),
        "stress_net_bp_per_event": fin(stress.mean()),
        "stress_daily_floored_t": fin(floored_t(daily_ledger(trades, sessions, "stress", rt))),
        "long_events": int((sides > 0).sum()),
        "long_net_bp": fin(net[sides > 0].mean()) if (sides > 0).any() else None,
        "short_events": int((sides < 0).sum()),
        "short_net_bp": fin(net[sides < 0].mean()) if (sides < 0).any() else None,
    }
    by_year = pd.Series(net).groupby([t.p.year for t in trades])
    out["by_year"] = {
        str(y): {
            "events": int(v.size),
            "net_bp_per_event": fin(v.mean()),
            "net_bp_sum": fin(v.sum()),
        }
        for y, v in by_year
    }
    if os.environ.get("UST_DESK_V2_BP"):
        v2 = g - col_cost("v2")
        out["desk_v2_net_bp_per_event"] = fin(v2.mean())
        out["desk_v2_daily_floored_t"] = fin(floored_t(daily_ledger(trades, sessions, "v2", rt)))
    return out


def info_stats(moves: Sequence[tuple[Release, float]]) -> dict[str, Any]:
    """Correlation of S with the 08:30 yield move and the HC1 t of the slope."""
    if len(moves) < 3:
        return {"events": len(moves)}
    s = np.array([r.s for r, _ in moves])
    dy = np.array([m for _, m in moves])
    slope, t = hc1_slope(dy, s)
    return {
        "events": len(moves),
        "corr": fin(float(np.corrcoef(s, dy)[0, 1])),
        "slope_bp_per_unit_s": fin(slope),
        "hc1_t": fin(t),
        "s_mean": fin(float(s.mean())),
        "s_sd": fin(float(s.std(ddof=1))),
        "abs_dy_mean_bp": fin(float(np.abs(dy).mean())),
    }


# ---------------------------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------------------------


def in_range(d: date, lo: date, hi: date) -> bool:
    """Closed date interval test."""
    return lo <= d <= hi


def sessions_in(rolls: pd.DataFrame, lo: date, hi: date) -> list[date]:
    """Sessions of a root inside a closed interval."""
    return [d for d in rolls.index if lo <= d <= hi]


def by_sample(trades: Sequence[Trade], rolls: pd.DataFrame, rt: float) -> dict[str, dict[str, Any]]:
    """Window and cut statistics of one arm."""
    out = {}
    for name, (lo, hi) in WINDOWS.items():
        sub = [t for t in trades if in_range(t.p, lo, hi)]
        out[name] = trade_stats(sub, sessions_in(rolls, lo, hi), rt)
    for name, (_, lo, hi) in CUTS.items():
        sub = [t for t in trades if in_range(t.p, lo, hi)]
        out[name] = trade_stats(sub, sessions_in(rolls, lo, hi), rt)
    lo, hi = WINDOWS["recent"]
    sub = [t for t in trades if in_range(t.p, lo, hi) and not t.straddle]
    out[EX_SPLICE] = trade_stats(sub, sessions_in(rolls, lo, hi), rt)
    return out


def info_by_sample(moves: Sequence[tuple[Release, float]]) -> dict[str, dict[str, Any]]:
    """Information test per window and cut."""
    out = {
        name: info_stats([m for m in moves if in_range(m[0].p, lo, hi)])
        for name, (lo, hi) in WINDOWS.items()
    }
    for name, (_, lo, hi) in CUTS.items():
        out[name] = info_stats([m for m in moves if in_range(m[0].p, lo, hi)])
    lo, hi = WINDOWS["recent"]
    out[EX_SPLICE] = info_stats(
        [m for m in moves if in_range(m[0].p, lo, hi) and not m[0].straddle]
    )
    return out


def pass_rule(info_zn: Mapping[str, Any], h1: Mapping[str, Any]) -> dict[str, Any]:
    """The batch's pass rule, items 1-3 (ruling 17)."""

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    dev = info_zn["development"]
    item1 = (
        pos(dev.get("corr"))
        and dev.get("hc1_t") is not None
        and dev["hc1_t"] >= T_GATE
        and pos(info_zn["validation"].get("corr"))
        and pos(info_zn["recent"].get("corr"))
    )
    item2 = all(pos(h1[w].get("net_bp_per_event")) for w in WINDOWS)
    ratio = h1["development"].get("gross_over_round_trip")
    item3 = ratio is not None and ratio >= GROSS_MULTIPLE
    return {
        "item1_info_test": bool(item1),
        "item2_h1_net_positive_all_windows": bool(item2),
        "item3_h1_gross_3x_round_trip_dev": bool(item3),
        "moves_to_L1": bool(item1 and item2 and item3),
    }


def release_counts(releases: Sequence[Release]) -> dict[str, Any]:
    """Counts of releases, defined S and tercile signals per window."""
    out = {}
    for name, (lo, hi) in WINDOWS.items():
        rs = [r for r in releases if in_range(r.p, lo, hi)]
        out[name] = {
            "releases": len(rs),
            "s_defined": int(sum(bool(np.isfinite(r.s)) for r in rs)),
            "tercile_long": sum(r.side_tercile > 0 for r in rs),
            "tercile_short": sum(r.side_tercile < 0 for r in rs),
            "diag_long": sum(r.side_diag > 0 for r in rs),
            "diag_short": sum(r.side_diag < 0 for r in rs),
            "splice_straddle": sum(r.straddle for r in rs),
            "first_s": min((r.p for r in rs if np.isfinite(r.s)), default=None),
            "first_tercile_rank": min((r.p for r in rs if r.side_tercile != 0), default=None),
        }
    return out


def load_costs() -> dict[str, float]:
    """desk-v1 round trip at 3k DV01 per root (never printed)."""
    table = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    return {r: table[r].round_trip_bp(K_DV01) for r in DURATION}


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Rows for ``trials.jsonl`` (no nulls)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 38 screen B (Claude); rulings in L0/claude/b38b/REPORT.md; DTSPAY-1"

    def add(cid: str, sample: str, metric: str, value: Any, unit: str, *, n_obs: int) -> None:
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": CODE_HASH,
                "status": "ok",
                "note": note,
            }
        )

    metrics = (
        ("events", "count"),
        ("gross_bp_per_event", "bp"),
        ("net_bp_per_event", "bp"),
        ("event_t_net", "t"),
        ("daily_floored_t_net", "t"),
        ("top5_share", "share"),
        ("gross_over_round_trip", "ratio"),
        ("stress_net_bp_per_event", "bp"),
        ("stress_daily_floored_t", "t"),
    )
    sample_of = {w: w for w in WINDOWS} | {c: v[0] for c, v in CUTS.items()} | {EX_SPLICE: "recent"}
    for arm in ARMS:
        for key, st in res["arms"][arm.cid].items():
            suffix = "" if key in WINDOWS else f"_cut_{key}"
            for m, unit in metrics:
                add(arm.cid, sample_of[key], m + suffix, st.get(m), unit, n_obs=st["events"])
    for key, st in res["diagnostic_rank_available_history"].items():
        if key not in WINDOWS:
            continue
        for m, unit in metrics:
            add(H1_ID, key, m + "_diag_rank_min12", st.get(m), unit, n_obs=st["events"])
    for root, cid in (("ZN", H1_ID), ("ZF", S2_ID)):
        for key, st in res["information_test"][root].items():
            suffix = "" if key in WINDOWS else f"_cut_{key}"
            add(
                cid,
                sample_of[key],
                f"info_corr_{root.lower()}{suffix}",
                st.get("corr"),
                "corr",
                n_obs=st["events"],
            )
            add(
                cid,
                sample_of[key],
                f"info_hc1_t_{root.lower()}{suffix}",
                st.get("hc1_t"),
                "t",
                n_obs=st["events"],
            )
    n_dev = res["arms"][H1_ID]["development"]["events"]
    for item, ok in res["pass_rule"].items():
        add(H1_ID, "development", f"pass_{item}", 1.0 if ok else 0.0, "bool", n_obs=n_dev)
    return rows


def main() -> int:
    """Run the screen and write results.json and trials.jsonl."""
    iv = read_sealed_csv(TABLE_IV, "record_date")
    ii = read_sealed_csv(TABLE_II, "record_date")
    w = splice_series(iv, ii)
    all_dts = sorted(set(iv["record_date"]) | set(ii["record_date"]))
    if list(w.index) != all_dts:
        msg = "DTS business days differ from the W record dates"
        raise ValueError(msg)
    events = pd.read_csv(EVENTS, dtype=str)
    events = events.assign(date=pd.to_datetime(events["date"]).dt.date)
    events = events.loc[events["date"] < SEAL]
    days = payroll_releases(events)
    dts_days = list(w.index)
    releases = build_releases(dts_days, w.to_numpy(float), days)
    costs = load_costs()

    rolls = {r: load_rolls(r) for r in DURATION}
    tapes = {}
    for root in DURATION:
        wanted: dict[date, set[int]] = {}
        fr = rolls[root]["front"]
        for rel in releases:
            if window_of(rel.p) is None:
                continue
            for d in (rel.p1, rel.p):
                if d in fr.index:
                    wanted.setdefault(d, set()).add(int(fr.loc[d]))
        tapes[root] = read_bars(root, wanted)

    used = [r for r in releases if window_of(r.p) is not None]
    res: dict[str, Any] = {
        "batch": "L0 batch 38 (DTSPAY-1), screen B",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": CODE_HASH,
        "rulings": list(RULINGS),
        "units": "yield bp per USD 3k DV01 per event; desk-v1 two orders at 3k",
        "data_checks": {
            "dts_days": len(dts_days),
            "w_first": dts_days[0].isoformat(),
            "table_iv_last": max(d for d in dts_days if d < SPLICE).isoformat(),
            "table_ii_first": min(d for d in dts_days if d >= SPLICE).isoformat(),
            "payroll_releases_in_calendar": len(days),
            "calendar_first": days[0].isoformat(),
            "latest_loaded": {k: v.isoformat() for k, v in sorted(LOADED.items())},
        },
        "releases": release_counts(releases),
        "desk_v2": "reported" if os.environ.get("UST_DESK_V2_BP") else "not set; not reported",
        "arms": {},
        "exclusions": {},
    }
    for arm in ARMS:
        trades, skipped = arm_trades(arm, used, tapes[arm.root], rolls[arm.root])
        res["arms"][arm.cid] = by_sample(trades, rolls[arm.root], costs[arm.root])
        res["exclusions"][arm.cid] = {
            name: dict(Counter(why for p, why in skipped if in_range(p, lo, hi)))
            for name, (lo, hi) in WINDOWS.items()
        }
    diag_trades, _ = arm_trades(DIAG_ARM, used, tapes["ZN"], rolls["ZN"])
    res["diagnostic_rank_available_history"] = by_sample(diag_trades, rolls["ZN"], costs["ZN"])
    res["information_test"] = {
        root: info_by_sample(info_moves(root, used, tapes[root], rolls[root])) for root in DURATION
    }
    res["pass_rule"] = pass_rule(res["information_test"]["ZN"], res["arms"][H1_ID])
    for what, last in LOADED.items():
        if last >= SEAL:
            msg = f"{what} loaded {last}"
            raise SealError(msg)

    (OUT / "results.json").write_text(json.dumps(res, indent=2, default=str) + "\n")
    rows = trial_rows(res)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(json.dumps({"pass_rule": res["pass_rule"], "trial_rows": len(rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
