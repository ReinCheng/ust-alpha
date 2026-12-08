"""L0 batch 15 screen (Antigravity): Card L2 (SOMA-1) and Card L5 (OSKEW-1).

Pre-registration: ``research/signals/L0/batch_2026-12-07_b15_slow.md``.
Development decisions only (``2010-06-07..2018-12-31``). Nothing dated 2019 or later is read from
any dataset; every loader filters at read time and prints row counts and the last date read.

Run from the repository root::

    uv run --locked python research/signals/L0/agy/b15/screen_b15_agy.py

Writes ``results.json``, ``trials.jsonl``, ``fig1_impulse_paths.png`` and ``fig2_yearly_net.png``
next to this file. Never prints or writes desk-cost model parameters or raw price levels.
"""

import csv
import hashlib
import io
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc, sql_string_literal
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.ta.stats import nw_se, nw_t
from ustalpha.units import spec as futures_spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT_DIR: Final = Path(__file__).resolve().parent
RUN_ID: Final = "gemini-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
DECISION_K: Final = desk_cost.DECISION_K  # USD 3k DV01 per order
DV01_USD_PER_LEG: Final = 1000.0 * DECISION_K
FEE_USD_RT_PER_CONTRACT: Final = 2.50
NW_LAG: Final = 10
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0  # 2019-01-01..2022-12-31
MDE_Z: Final = 2.0
Z95: Final = NormalDist().inv_cdf(0.975)
NORMAL: Final = NormalDist()

SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
REGIMES: Final[dict[str, tuple[int, int]]] = {
    "2010-15": (2010, 2015),
    "2016-18": (2016, 2018),
}
PATH_OFFSETS: Final[tuple[int, ...]] = tuple(range(-5, 11))

# SOMA-1 constants
SOMA_FEE_FLOOR_BP: Final = 5.0
SOMA_MIN_SPREAD_BP: Final = 10.0
SOMA_LOOKBACK_OPS: Final = 60
ZF_MIN_REM_YEARS: Final = 4.0 + 2.0 / 12.0  # 4y2m
ZF_MAX_REM_YEARS: Final = 5.0 + 3.0 / 12.0  # 5y3m
ZN_MIN_REM_YEARS: Final = 6.5
ZN_MAX_REM_YEARS_PRE_2023: Final = 10.0  # CME SER-9102 narrowed TY from 10y to 7y9m in Sep 2023
ZN_MAX_REM_YEARS_POST_2023: Final = 8.0
ZB_MIN_REM_YEARS: Final = 15.0
ZB_MAX_REM_YEARS: Final = 25.0
ZB_CAP_EFFECTIVE_DATE: Final = date(2010, 12, 1)  # Front ZB rolls to March 2011 (25y cap)

# OSKEW-1 constants
OSKEW_DTE_MIN: Final = 15
OSKEW_DTE_MAX: Final = 45
OSKEW_SMOOTH_DAYS: Final = 5
OSKEW_Z_WEEKS: Final = 52
OSKEW_CALL_DELTA: Final = 0.25
OSKEW_PUT_DELTA: Final = -0.25


# ---------------------------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadAudit:
    """Row count and date bounds read from one local dataset (never > 2018-12-31)."""

    dataset: str
    rows: int
    first_date: str
    last_date: str


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkPanel:
    """Common 15:00 New York marks and causal GSW DV01 across Treasury futures roots."""

    dates: tuple[date, ...]
    mark_utc_ns: IntArray
    close: Mapping[str, FloatArray]
    iid: Mapping[str, IntArray]
    dv01_bp: Mapping[str, FloatArray]
    audits: tuple[ReadAudit, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """One causal trading decision prior to execution-clock alignment."""

    decision_date: date
    available_at_ns: int
    side: int  # +1 = long leg1 / short leg2; -1 = short leg1 / long leg2
    signal_value: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SimResult:
    """Trade table, daily MTM series, exit-booked series, impulse paths and skip counts."""

    trades: pd.DataFrame
    daily_gross_bp: FloatArray
    daily_net_bp: FloatArray
    daily_stress_net_bp: FloatArray
    daily_active: BoolArray
    booked_net_bp: FloatArray
    eligible_mask: BoolArray
    impulse_paths: FloatArray  # (n_trades, len(PATH_OFFSETS))
    counts: dict[str, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class VariantSpec:
    """Specification of one evaluated variant."""

    card: str
    key: str
    candidate_id: str
    label: str
    leg1: str
    leg2: str
    hold_sessions: int
    is_h1: bool
    in_holm: bool
    note: str = ""


# ---------------------------------------------------------------------------------------------
# Strict development-only readers (no 2019+ data ever read)
# ---------------------------------------------------------------------------------------------


def _assert_dev_max(max_day: date, label: str) -> None:
    if max_day > DEV_END:
        msg = f"{label}: read date {max_day} exceeds development end {DEV_END}"
        raise ValueError(msg)


def load_gsw_dev(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, ReadAudit]:
    """Read Federal Reserve GSW curve rows dated <= 2018-12-31 only."""
    path = data_dir / "curves" / "feds200628.csv"
    par_cols = [f"SVENPY{yr:02d}" for yr in range(1, 31)]
    keep_cols = ["DATE", *par_cols]
    lines: list[str] = []
    header: list[str] | None = None
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        for row in reader:
            if not row:
                continue
            if header is None:
                if row[0].strip().upper() == "DATE":
                    header = [c.strip().upper() for c in row]
                continue
            day_str = row[0].strip()
            if day_str <= DEV_END.isoformat():
                lines.append(",".join(row))
    if header is None or not lines:
        msg = f"no GSW rows <= {DEV_END} in {path}"
        raise ValueError(msg)
    buf = io.StringIO(",".join(header) + "\n" + "\n".join(lines) + "\n")
    frame = pd.read_csv(
        buf,
        usecols=keep_cols,
        dtype={**dict.fromkeys(par_cols, "float64"), "DATE": "str"},
    )
    frame["date"] = pd.to_datetime(frame["DATE"], format="%Y-%m-%d", utc=True)
    frame = frame.drop(columns=["DATE"]).sort_values("date", ignore_index=True)
    last_day = frame["date"].iloc[-1].date()
    _assert_dev_max(last_day, "GSW curve")
    audit = ReadAudit(
        dataset="curves/feds200628.csv (<=2018)",
        rows=len(frame),
        first_date=frame["date"].iloc[0].date().isoformat(),
        last_date=last_day.isoformat(),
    )
    return frame, audit


def _dev_year_files(base: Path, *, pattern: str = "*.parquet", min_year: int = 2010) -> list[str]:
    """Parquet paths strictly inside ``year=min_year..2018`` partitions."""
    out: list[str] = []
    for yr in range(min_year, DEV_END.year + 1):
        part_dir = base / f"year={yr}"
        if part_dir.is_dir():
            out.extend(sorted(str(p) for p in part_dir.glob(pattern)))
    if not out:
        msg = f"no development parquet files found under {base}"
        raise FileNotFoundError(msg)
    return out


def load_rates_marks_dev(
    roots: Sequence[str],
    gsw_dev: pd.DataFrame,
    data_dir: Path = DATA_DIR,
) -> MarkPanel:
    """Read 15:00 New York front-contract marks from ``rates_1m`` v2 for 2010-2018 only.

    Uses PROCESS 2b C1: last 1-minute bar closing in 14:01..15:00 New York on ``session_date``
    (skips early-close holiday half-sessions and phantom Sunday bars). Aligns on sessions common
    to all requested roots and attaches causal GSW DV01 per root.
    """
    con = connect_utc()
    frames: dict[str, pd.DataFrame] = {}
    audits: list[ReadAudit] = []
    for root in roots:
        files = _dev_year_files(data_dir / "panels" / "rates_1m" / "v2" / f"root={root}")
        file_list = ", ".join(sql_string_literal(Path(f)) for f in files)
        counts = con.execute(
            f"""
            SELECT count(*), min(session_date)::DATE, max(session_date)::DATE
            FROM read_parquet([{file_list}])
            WHERE session_date <= DATE '2018-12-31'
            """
        ).fetchone()
        if counts is None or counts[0] == 0:
            msg = f"rates_1m {root}: no development rows"
            raise ValueError(msg)
        n_raw, first_d, last_d = int(counts[0]), counts[1], counts[2]
        _assert_dev_max(last_d, f"rates_1m/{root}")
        audits.append(
            ReadAudit(
                dataset=f"rates_1m/v2/{root}",
                rows=n_raw,
                first_date=first_d.isoformat(),
                last_date=last_d.isoformat(),
            )
        )
        marks = con.execute(
            f"""
            WITH bars AS (
                SELECT session_date::DATE AS sd,
                       ts,
                       ts + INTERVAL 1 MINUTE AS bar_close_utc,
                       instrument_id,
                       close,
                       ((ts + INTERVAL 1 MINUTE) AT TIME ZONE 'America/New_York')::DATE AS ny_date,
                       EXTRACT(HOUR FROM (ts + INTERVAL 1 MINUTE) AT TIME ZONE 'America/New_York')
                           * 60
                       + EXTRACT(
                           MINUTE FROM (ts + INTERVAL 1 MINUTE) AT TIME ZONE 'America/New_York'
                       ) AS ny_min
                FROM read_parquet([{file_list}])
                WHERE session_date <= DATE '2018-12-31'
            )
            SELECT sd AS session_date,
                   arg_max(bar_close_utc, ts) AS mark_utc,
                   arg_max(instrument_id, ts) AS instrument_id,
                   arg_max(close, ts) AS close
            FROM bars
            WHERE ny_date = sd AND ny_min BETWEEN 841 AND 900
            GROUP BY sd
            ORDER BY sd
            """
        ).df()
        marks["session_date"] = pd.to_datetime(marks["session_date"]).dt.date
        marks["mark_utc"] = pd.to_datetime(marks["mark_utc"], utc=True)
        frames[root] = marks.set_index("session_date")
    con.close()

    common_dates = sorted(set.intersection(*(set(df.index) for df in frames.values())))
    if not common_dates:
        msg = "no common 15:00 sessions across requested roots"
        raise ValueError(msg)
    _assert_dev_max(common_dates[-1], "common marks")

    ref_root = roots[0]
    mark_utc = pd.DatetimeIndex(frames[ref_root].loc[common_dates, "mark_utc"]).as_unit("ns")
    close_map: dict[str, FloatArray] = {}
    iid_map: dict[str, IntArray] = {}
    dv01_map: dict[str, FloatArray] = {}
    for root in roots:
        aligned = frames[root].loc[common_dates]
        close_map[root] = aligned["close"].to_numpy(dtype=np.float64)
        iid_map[root] = aligned["instrument_id"].to_numpy(dtype=np.int64)
        dv01_series = futures_dv01_bp_series(root, common_dates, curve=gsw_dev)
        dv01_map[root] = dv01_series.to_numpy(dtype=np.float64)
    return MarkPanel(
        dates=tuple(common_dates),
        mark_utc_ns=mark_utc.asi8.astype(np.int64),
        close=close_map,
        iid=iid_map,
        dv01_bp=dv01_map,
        audits=tuple(audits),
    )


def load_seclending_dev(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, ReadAudit]:
    """Read 2010-2018 SOMA securities-lending details joined to Treasury security master.

    Reads ``year=2010..2018`` only so the 60-operation trailing window is populated by 2010-06-07
    while never touching 2019+. Excludes overnight extensions and the two `` 99`` test operations.
    """
    con = connect_utc()
    files = _dev_year_files(data_dir / "funding" / "nyfed_seclending" / "details")
    file_list = ", ".join(sql_string_literal(Path(f)) for f in files)
    sec_path = sql_string_literal(data_dir / "cash" / "securities" / "securities.parquet")
    raw_info = con.execute(
        f"""
        SELECT count(*), min(operation_date)::DATE, max(operation_date)::DATE
        FROM read_parquet([{file_list}])
        WHERE operation_date <= TIMESTAMPTZ '2018-12-31 23:59:59+00'
        """
    ).fetchone()
    if raw_info is None or raw_info[0] == 0:
        msg = "nyfed_seclending/details: no rows <= 2018-12-31"
        raise ValueError(msg)
    n_raw, first_d, last_d = int(raw_info[0]), raw_info[1], raw_info[2]
    _assert_dev_max(last_d, "nyfed_seclending")

    joined = con.execute(
        f"""
        SELECT det.operation_id,
               det.operation_date::DATE AS operation_date,
               det.available_at,
               det.cusip,
               det.par_accepted_usd,
               det.wavg_fee_bp,
               s.security_type,
               s.original_security_term,
               s.maturity::DATE AS maturity
        FROM read_parquet([{file_list}]) det
        LEFT JOIN read_parquet({sec_path}) s USING (cusip)
        WHERE det.operation_type = 'Securities Lending'
          AND det.operation_id NOT LIKE '% 99'
          AND det.operation_date <= TIMESTAMPTZ '2018-12-31 23:59:59+00'
        ORDER BY det.operation_date, det.operation_id, det.cusip
        """
    ).df()
    con.close()
    joined["operation_date"] = pd.to_datetime(joined["operation_date"]).dt.date
    joined["maturity"] = pd.to_datetime(joined["maturity"]).dt.date
    joined["available_at"] = pd.to_datetime(joined["available_at"], utc=True)
    max_avail = joined["available_at"].max().date()
    _assert_dev_max(max_avail, "nyfed_seclending available_at")
    audit = ReadAudit(
        dataset="funding/nyfed_seclending/details (2010-2018)",
        rows=n_raw,
        first_date=first_d.isoformat(),
        last_date=last_d.isoformat(),
    )
    return joined, audit


def load_option_chain_dev(
    roots: Sequence[str],
    data_dir: Path = DATA_DIR,
) -> tuple[dict[str, pd.DataFrame], tuple[ReadAudit, ...]]:
    """Read 2010-2018 monthly option chain rows (15-45 calendar DTE) for requested roots."""
    con = connect_utc()
    out: dict[str, pd.DataFrame] = {}
    audits: list[ReadAudit] = []
    for root in roots:
        files = _dev_year_files(data_dir / "features" / "v1" / "option_chain" / f"root={root}")
        file_list = ", ".join(sql_string_literal(Path(f)) for f in files)
        info = con.execute(
            f"""
            SELECT count(*), min(trade_date)::DATE, max(trade_date)::DATE
            FROM read_parquet([{file_list}])
            WHERE trade_date <= TIMESTAMPTZ '2018-12-31 23:59:59+00'
            """
        ).fetchone()
        if info is None or info[0] == 0:
            msg = f"option_chain/{root}: no rows <= 2018-12-31"
            raise ValueError(msg)
        n_raw, first_d, last_d = int(info[0]), info[1], info[2]
        _assert_dev_max(last_d, f"option_chain/{root}")
        audits.append(
            ReadAudit(
                dataset=f"features/v1/option_chain/{root}",
                rows=n_raw,
                first_date=first_d.isoformat(),
                last_date=last_d.isoformat(),
            )
        )
        df = con.execute(
            f"""
            SELECT trade_date::DATE AS trade_date,
                   expiry_date::DATE AS expiry_date,
                   calendar_dte,
                   available_at,
                   side,
                   strike_px,
                   iv_ann,
                   futures_delta,
                   delta_source,
                   settle_theoretical
            FROM read_parquet([{file_list}])
            WHERE trade_date >= TIMESTAMPTZ '2010-06-07 00:00:00+00'
              AND trade_date <= TIMESTAMPTZ '2018-12-31 23:59:59+00'
              AND family IN ('quarterly', 'serial_monthly')
              AND calendar_dte BETWEEN {OSKEW_DTE_MIN} AND {OSKEW_DTE_MAX}
            ORDER BY trade_date, calendar_dte, expiry_date, side, strike_px
            """
        ).df()
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        df["expiry_date"] = pd.to_datetime(df["expiry_date"]).dt.date
        df["available_at"] = pd.to_datetime(df["available_at"], utc=True)
        out[root] = df
    con.close()
    return out, tuple(audits)


def load_eom1_dev(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, ReadAudit]:
    """Read EOM-1 H1 development daily P&L series from ``data/book/v1/daily_streams.parquet``."""
    con = connect_utc()
    path = sql_string_literal(data_dir / "book" / "v1" / "daily_streams.parquet")
    df = con.execute(
        f"""
        SELECT session_date::DATE AS session_date, gross_bp, net_bp, active
        FROM read_parquet({path})
        WHERE "window" = 'development'
          AND sleeve = 'EOM-1'
          AND session_date <= DATE '2018-12-31'
        ORDER BY session_date
        """
    ).df()
    con.close()
    if df.empty:
        msg = "book/v1/daily_streams.parquet: no development rows for EOM-1"
        raise ValueError(msg)
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    last_d = df["session_date"].iloc[-1]
    _assert_dev_max(last_d, "book/v1 EOM-1")
    audit = ReadAudit(
        dataset="book/v1/daily_streams.parquet (EOM-1 dev)",
        rows=len(df),
        first_date=df["session_date"].iloc[0].isoformat(),
        last_date=last_d.isoformat(),
    )
    return df.set_index("session_date"), audit


def load_pair_round_trips(pairs: Sequence[tuple[str, str]]) -> dict[tuple[str, str], float]:
    """Total 2-leg desk-v1 round trip at USD 3k DV01 per order (never exposes parameters)."""
    table = desk_cost.load()
    return {
        (r1, r2): table[r1].round_trip_bp(DECISION_K) + table[r2].round_trip_bp(DECISION_K)
        for r1, r2 in pairs
    }


# ---------------------------------------------------------------------------------------------
# Pure signal and clock functions (unit-tested with known answers)
# ---------------------------------------------------------------------------------------------


def assign_soma_bucket(
    security_type: str | None,
    original_security_term: str | None,
    rem_years: float,
    op_date: date,
    *,
    zn_upper_years: float = ZN_MAX_REM_YEARS_PRE_2023,
) -> str | None:
    """Map one Treasury CUSIP to its CME delivery bucket on ``op_date`` (or ``None``).

    Buckets follow CME delivery rules in force on ``op_date``:
    - ``ZF``: original 5-year Treasury note with 4y2m-5y3m remaining.
    - ``ZN``: nominal Treasury note (original maturity <= 10y; excludes aged 30y bonds) with
      6.5y to ``zn_upper_years`` remaining (10.0y throughout 2010-2018; CME SER-9102 narrowed TY
      from 10y to 7y9m starting September 2023 delivery, not 2018).
    - ``ZB``: nominal Treasury bond with >= 15y remaining before the March 2011 roll
      (``2010-12-01``) and 15y <= rem < 25y from ``2010-12-01`` onward.
    """
    if not math.isfinite(rem_years) or security_type is None:
        return None
    if (
        security_type == "note"
        and original_security_term == "5-Year"
        and ZF_MIN_REM_YEARS <= rem_years <= ZF_MAX_REM_YEARS
    ):
        return "ZF"
    if security_type == "note" and ZN_MIN_REM_YEARS <= rem_years <= zn_upper_years:
        return "ZN"
    if security_type == "bond":
        if op_date < ZB_CAP_EFFECTIVE_DATE:
            return "ZB" if rem_years >= ZB_MIN_REM_YEARS else None
        return "ZB" if ZB_MIN_REM_YEARS <= rem_years < ZB_MAX_REM_YEARS else None
    return None


def compute_soma_daily_specialness(
    details: pd.DataFrame,
    *,
    zn_upper_years: float = ZN_MAX_REM_YEARS_PRE_2023,
) -> pd.DataFrame:
    """Compute par-weighted excess fee (bp above 5 bp floor) per daily operation and bucket.

    Empty buckets on an operation day receive 0.0 bp (no dealer paid above the 5 bp floor to
    borrow any CUSIP in that bucket from SOMA).
    """
    ops = (
        details[["operation_id", "operation_date", "available_at"]]
        .drop_duplicates("operation_id")
        .sort_values(["operation_date", "operation_id"], ignore_index=True)
    )
    lent = details.loc[
        details["par_accepted_usd"].gt(0)
        & details["wavg_fee_bp"].notna()
        & details["maturity"].notna()
    ].copy()
    rem_years = [
        (mat - op_d).days / 365.25
        for mat, op_d in zip(lent["maturity"], lent["operation_date"], strict=True)
    ]
    buckets = [
        assign_soma_bucket(st, ot, ry, op_d, zn_upper_years=zn_upper_years)
        for st, ot, ry, op_d in zip(
            lent["security_type"],
            lent["original_security_term"],
            rem_years,
            lent["operation_date"],
            strict=True,
        )
    ]
    lent = lent.assign(
        bucket=pd.Series(buckets, index=lent.index, dtype="object"),
        excess_bp=np.maximum(lent["wavg_fee_bp"].to_numpy(dtype=np.float64) - SOMA_FEE_FLOOR_BP, 0),
    )
    lent = lent.loc[lent["bucket"].notna()]
    lent = lent.assign(weighted=lent["par_accepted_usd"] * lent["excess_bp"])
    agg = lent.groupby(["operation_id", "bucket"], as_index=False).agg(
        par_sum=("par_accepted_usd", "sum"),
        weighted_sum=("weighted", "sum"),
        n_cusips=("cusip", "nunique"),
    )
    agg = agg.assign(spec_bp=agg["weighted_sum"] / agg["par_sum"])
    piv = agg.pivot_table(index="operation_id", columns="bucket", values="spec_bp", aggfunc="first")
    cnt = agg.pivot_table(
        index="operation_id", columns="bucket", values="n_cusips", aggfunc="first"
    )
    out = ops.set_index("operation_id")
    for bkt in ("ZF", "ZN", "ZB"):
        out[f"s_{bkt.lower()}_bp"] = piv[bkt].reindex(out.index).fillna(0.0) if bkt in piv else 0.0
        out[f"n_{bkt.lower()}"] = (
            cnt[bkt].reindex(out.index).fillna(0).astype(np.int64) if bkt in cnt else 0
        )
    return out.reset_index().sort_values(["operation_date", "operation_id"], ignore_index=True)


def soma_signal_frame(
    daily_spec: pd.DataFrame,
    *,
    leg1_col: str,
    leg2_col: str,
    lookback: int = SOMA_LOOKBACK_OPS,
    quantile: float = 0.90,
    min_spread_bp: float = SOMA_MIN_SPREAD_BP,
) -> pd.DataFrame:
    """Causal SOMA-1 signal series: compares D[i] against strictly prior ``lookback`` operations."""
    d_vals = daily_spec[leg1_col].to_numpy(dtype=np.float64) - daily_spec[leg2_col].to_numpy(
        dtype=np.float64
    )
    n = len(d_vals)
    hi_thr = np.full(n, np.nan)
    lo_thr = np.full(n, np.nan)
    side = np.zeros(n, dtype=np.int64)
    for i in range(lookback, n):
        win = d_vals[i - lookback : i]
        if not np.isfinite(d_vals[i]) or not np.all(np.isfinite(win)):
            continue
        hi = float(np.quantile(win, quantile, method="linear"))
        neg_hi = float(np.quantile(-win, quantile, method="linear"))
        hi_thr[i] = hi
        lo_thr[i] = -neg_hi
        if d_vals[i] > hi and d_vals[i] > min_spread_bp:
            side[i] = 1
        elif -d_vals[i] > neg_hi and -d_vals[i] > min_spread_bp:
            side[i] = -1
    return pd.DataFrame(
        {
            "operation_date": daily_spec["operation_date"].to_numpy(),
            "available_at": daily_spec["available_at"].to_numpy(),
            "d_bp": d_vals,
            "hi_thr_bp": hi_thr,
            "lo_thr_bp": lo_thr,
            "side": side,
        },
        index=daily_spec.index,
    )


def interpolate_25d_iv(
    deltas: npt.ArrayLike,
    ivs: npt.ArrayLike,
    target_delta: float,
) -> float:
    """Linearly interpolate implied volatility at ``target_delta`` inside strict brackets.

    Requires finite positive IVs and finite deltas bracketing ``target_delta`` (``min <= target <=
    max``). Duplicate deltas are averaged before bracketing. Never extrapolates; returns NaN if
    unbracketed.
    """
    d = np.asarray(deltas, dtype=np.float64)
    v = np.asarray(ivs, dtype=np.float64)
    ok = np.isfinite(d) & np.isfinite(v) & (v > 0.0)
    d, v = d[ok], v[ok]
    if len(d) == 0:
        return math.nan
    uniq_d, inv = np.unique(d, return_inverse=True)
    counts = np.bincount(inv)
    uniq_v = np.bincount(inv, weights=v) / counts
    if target_delta < uniq_d[0] or target_delta > uniq_d[-1]:
        return math.nan
    pos = int(np.searchsorted(uniq_d, target_delta, side="left"))
    if pos < len(uniq_d) and math.isclose(uniq_d[pos], target_delta, abs_tol=1e-12):
        return float(uniq_v[pos])
    d_lo, d_hi = float(uniq_d[pos - 1]), float(uniq_d[pos])
    v_lo, v_hi = float(uniq_v[pos - 1]), float(uniq_v[pos])
    weight = (target_delta - d_lo) / (d_hi - d_lo)
    return v_lo + weight * (v_hi - v_lo)


def compute_daily_rr25(chain: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Compute daily 25-delta risk reversal (IV_25C - IV_25P) for the nearest 15-45 DTE monthly."""
    valid_flag = (
        chain["delta_source"].eq("model")
        & chain["iv_ann"].gt(0.0)
        & chain["futures_delta"].notna()
        & ~chain["settle_theoretical"].fillna(False).astype(bool)
    )
    rows: list[dict[str, Any]] = []
    multi_expiry_days = 0
    unbracketed_days = 0
    for td, day_df in chain.groupby("trade_date", sort=True):
        expiries = sorted(
            set(zip(day_df["calendar_dte"].astype(int), day_df["expiry_date"], strict=True))
        )
        if len(expiries) > 1:
            multi_expiry_days += 1
        chosen_dte, chosen_exp = int(expiries[0][0]), expiries[0][1]
        exp_df = day_df.loc[day_df["expiry_date"].eq(chosen_exp)]
        avail = exp_df["available_at"].max()
        clean = exp_df.loc[valid_flag.loc[exp_df.index]]
        calls = clean.loc[clean["side"].eq("C") & clean["futures_delta"].between(0.0, 1.0)]
        puts = clean.loc[clean["side"].eq("P") & clean["futures_delta"].between(-1.0, 0.0)]
        iv_c = interpolate_25d_iv(calls["futures_delta"], calls["iv_ann"], OSKEW_CALL_DELTA)
        iv_p = interpolate_25d_iv(puts["futures_delta"], puts["iv_ann"], OSKEW_PUT_DELTA)
        rr25 = iv_c - iv_p if math.isfinite(iv_c) and math.isfinite(iv_p) else math.nan
        if not math.isfinite(rr25):
            unbracketed_days += 1
        rows.append(
            {
                "trade_date": td,
                "available_at": avail,
                "expiry_date": chosen_exp,
                "calendar_dte": chosen_dte,
                "iv_25c": iv_c,
                "iv_25p": iv_p,
                "rr25": rr25,
            }
        )
    frame = pd.DataFrame(rows).sort_values("trade_date", ignore_index=True)
    stats = {
        "settlement_days_15_45": len(frame),
        "multi_expiry_days": multi_expiry_days,
        "valid_rr25_days": int(frame["rr25"].notna().sum()),
        "unbracketed_days": unbracketed_days,
    }
    return frame, stats


def oskew_weekly_frame(
    panel_dates: Sequence[date],
    panel_mark_utc_ns: IntArray,
    rr1: pd.DataFrame,
    rr2: pd.DataFrame,
    *,
    smooth_days: int = OSKEW_SMOOTH_DAYS,
    z_weeks: int = OSKEW_Z_WEEKS,
    z_thresh: float = 1.0,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Build causal Friday OSKEW-1 signals from Thursday settled option marks.

    For each Friday 15:00 NY session in ``panel_dates``, uses only settlement days with
    ``available_at < friday_mark_utc``. Requires Thursday (``friday - 1 day``) to carry valid
    25-delta risk reversals on both roots, averages the last ``smooth_days`` available joint days
    ending on Thursday, and z-scores against the strictly prior ``z_weeks`` valid Fridays.
    """
    merged = (
        rr1[["trade_date", "available_at", "rr25"]]
        .rename(columns={"available_at": "avail1", "rr25": "rr1"})
        .merge(
            rr2[["trade_date", "available_at", "rr25"]].rename(
                columns={"available_at": "avail2", "rr25": "rr2"}
            ),
            on="trade_date",
            how="inner",
        )
        .sort_values("trade_date", ignore_index=True)
    )
    merged["available_at"] = merged[["avail1", "avail2"]].max(axis=1)
    merged["diff"] = merged["rr1"] - merged["rr2"]
    valid_daily = merged.loc[merged["diff"].notna()].reset_index(drop=True)
    daily_dates = valid_daily["trade_date"].to_numpy()
    daily_avail_ns = pd.DatetimeIndex(valid_daily["available_at"]).as_unit("ns").asi8
    daily_diff = valid_daily["diff"].to_numpy(dtype=np.float64)

    rows: list[dict[str, Any]] = []
    skipped_no_thursday = 0
    skipped_short_smooth = 0
    for fri_d, fri_ns in zip(panel_dates, panel_mark_utc_ns.tolist(), strict=True):
        if fri_d.isoweekday() != 5 or not (DEV_START <= fri_d <= DEV_END):
            continue
        thu_d = date.fromordinal(fri_d.toordinal() - 1)
        vis_idx = np.flatnonzero((daily_avail_ns < fri_ns) & (daily_dates <= thu_d))
        if len(vis_idx) == 0 or daily_dates[vis_idx[-1]] != thu_d:
            skipped_no_thursday += 1
            continue
        if len(vis_idx) < smooth_days:
            skipped_short_smooth += 1
            continue
        tail = vis_idx[-smooth_days:]
        smoothed = float(daily_diff[tail].mean())
        rows.append(
            {
                "friday_date": fri_d,
                "thursday_date": thu_d,
                "available_at_ns": int(daily_avail_ns[tail[-1]]),
                "smoothed_diff": smoothed,
            }
        )

    weekly = pd.DataFrame(rows)
    vals = weekly["smoothed_diff"].to_numpy(dtype=np.float64)
    z_scores = np.full(len(vals), np.nan)
    sides = np.zeros(len(vals), dtype=np.int64)
    for i in range(z_weeks, len(vals)):
        win = vals[i - z_weeks : i]
        sd = float(win.std(ddof=1))
        if sd > 0.0 and math.isfinite(vals[i]):
            z = (vals[i] - float(win.mean())) / sd
            z_scores[i] = z
            if z >= z_thresh:
                sides[i] = 1
            elif z <= -z_thresh:
                sides[i] = -1
    weekly = weekly.assign(z=z_scores, side=sides)
    diag = {
        "fridays_with_1500_mark": sum(
            1 for d in panel_dates if d.isoweekday() == 5 and DEV_START <= d <= DEV_END
        ),
        "fridays_with_valid_thursday": len(weekly),
        "skipped_no_thursday_mark": skipped_no_thursday,
        "skipped_short_smooth": skipped_short_smooth,
        "warmup_fridays": min(z_weeks, len(weekly)),
    }
    return weekly, diag


def first_entry_session_after(available_at_ns: int, mark_utc_ns: IntArray) -> int | None:
    """Index of the first 15:00 NY mark strictly after ``available_at_ns``, or ``None``."""
    pos = int(np.searchsorted(mark_utc_ns, available_at_ns, side="right"))
    return pos if pos < len(mark_utc_ns) else None


def pair_yield_pnl_bp(
    side: int,
    *,
    px1_start: float,
    px1_end: float,
    dv01_1_bp: float,
    px2_start: float,
    px2_end: float,
    dv01_2_bp: float,
) -> float:
    """Gross yield-bp P&L of a DV01-neutral pair trade (+1 = long leg1 / short leg2).

    Long futures earns ``+100 * (px_end - px_start) / dv01_bp`` (positive when price rises /
    yield falls). Short leg2 earns the opposite sign.
    """
    leg1_bp = side * 100.0 * (px1_end - px1_start) / dv01_1_bp
    leg2_bp = -side * 100.0 * (px2_end - px2_start) / dv01_2_bp
    return leg1_bp + leg2_bp


def leg_stress_rt_bp(root: str, dv01_bp: float) -> float:
    """Tick-v1 stress round trip in yield bp for one USD 100k Treasury future at USD 3k DV01."""
    sp = futures_spec(root)
    contract_dv01_usd = (sp.face_usd / 10_000.0) * dv01_bp
    return float((sp.tick_usd + FEE_USD_RT_PER_CONTRACT) / contract_dv01_usd)


def _resolve_exit(
    entry_idx: int,
    hold_sessions: int,
    iid1: IntArray,
    iid2: IntArray,
) -> tuple[int, bool, bool]:
    """Return ``(exit_idx, hit_roll, hit_eow)`` staying strictly inside both entry contracts."""
    n_sess = len(iid1)
    sched_exit = entry_idx + hold_sessions
    hit_eow = sched_exit >= n_sess
    cap_exit = min(sched_exit, n_sess - 1)
    c1, c2 = int(iid1[entry_idx]), int(iid2[entry_idx])
    exit_idx = entry_idx
    while exit_idx < cap_exit and iid1[exit_idx + 1] == c1 and iid2[exit_idx + 1] == c2:
        exit_idx += 1
    hit_roll = exit_idx < cap_exit
    return exit_idx, hit_roll, hit_eow


def _trade_impulse_path(
    side: int,
    entry_idx: int,
    panel: MarkPanel,
    *,
    leg1: str,
    leg2: str,
) -> FloatArray:
    """Cumulative gross yield-bp path for offsets ``-5..+10`` within the entry contracts."""
    px1, iid1, dv1 = panel.close[leg1], panel.iid[leg1], panel.dv01_bp[leg1]
    px2, iid2, dv2 = panel.close[leg2], panel.iid[leg2], panel.dv01_bp[leg2]
    n_sess = len(px1)
    c1, c2 = int(iid1[entry_idx]), int(iid2[entry_idx])
    d1, d2 = float(dv1[entry_idx]), float(dv2[entry_idx])
    path = np.full(len(PATH_OFFSETS), np.nan)
    for j, off in enumerate(PATH_OFFSETS):
        idx = entry_idx + off
        if 0 <= idx < n_sess and iid1[idx] == c1 and iid2[idx] == c2:
            path[j] = pair_yield_pnl_bp(
                side,
                px1_start=float(px1[entry_idx]),
                px1_end=float(px1[idx]),
                dv01_1_bp=d1,
                px2_start=float(px2[entry_idx]),
                px2_end=float(px2[idx]),
                dv01_2_bp=d2,
            )
    return path


def _book_trade_mtm(
    side: int,
    entry_idx: int,
    exit_idx: int,
    *,
    px1: FloatArray,
    px2: FloatArray,
    d1_entry: float,
    d2_entry: float,
    pair_rt_bp: float,
    stress_rt: float,
    daily_gross: FloatArray,
    daily_net: FloatArray,
    daily_stress: FloatArray,
    daily_active: BoolArray,
) -> float:
    """Accumulate daily MTM gross/net/stress P&L for one trade and return its total gross bp."""
    gross_sum = 0.0
    for k in range(entry_idx + 1, exit_idx + 1):
        step_bp = pair_yield_pnl_bp(
            side,
            px1_start=float(px1[k - 1]),
            px1_end=float(px1[k]),
            dv01_1_bp=d1_entry,
            px2_start=float(px2[k - 1]),
            px2_end=float(px2[k]),
            dv01_2_bp=d2_entry,
        )
        daily_gross[k] += step_bp
        daily_net[k] += step_bp
        daily_stress[k] += step_bp
        daily_active[k] = True
        gross_sum += step_bp
    daily_net[entry_idx] -= 0.5 * pair_rt_bp
    daily_net[exit_idx] -= 0.5 * pair_rt_bp
    daily_stress[entry_idx] -= 0.5 * stress_rt
    daily_stress[exit_idx] -= 0.5 * stress_rt
    return gross_sum


def simulate_pair_trades(
    decisions: Sequence[Decision],
    panel: MarkPanel,
    *,
    leg1: str,
    leg2: str,
    hold_sessions: int,
    pair_rt_bp: float,
    first_eligible_date: date,
) -> SimResult:
    """Simulate non-overlapping DV01-neutral pair trades with roll truncation and daily MTM.

    Every leg carries USD 3k DV01 fixed at entry. A trade whose scheduled exit crosses either
    leg's contract roll exits at the last 15:00 mark before the earlier roll; a trade whose exit
    would fall past 2018-12-31 exits at the last 2018 15:00 mark. One position at a time
    (``entry_idx >= prev_exit_idx``).
    """
    n_sess = len(panel.dates)
    px1, iid1, dv1 = panel.close[leg1], panel.iid[leg1], panel.dv01_bp[leg1]
    px2, iid2, dv2 = panel.close[leg2], panel.iid[leg2], panel.dv01_bp[leg2]
    px_zn, iid_zn, dv_zn = panel.close["ZN"], panel.iid["ZN"], panel.dv01_bp["ZN"]

    daily_gross = np.zeros(n_sess, dtype=np.float64)
    daily_net = np.zeros(n_sess, dtype=np.float64)
    daily_stress = np.zeros(n_sess, dtype=np.float64)
    daily_active = np.zeros(n_sess, dtype=bool)
    booked_net = np.zeros(n_sess, dtype=np.float64)

    trade_rows: list[dict[str, Any]] = []
    paths: list[FloatArray] = []
    prev_exit = -1
    counts = dict.fromkeys(
        (
            "signals_fired",
            "trades_executed",
            "skipped_after_dev_end",
            "skipped_overlap",
            "skipped_roll_at_entry",
            "roll_truncated",
            "eow_truncated",
        ),
        0,
    )

    for dec in decisions:
        if dec.side == 0 or not (DEV_START <= dec.decision_date <= DEV_END):
            continue
        counts["signals_fired"] += 1
        entry_idx = first_entry_session_after(dec.available_at_ns, panel.mark_utc_ns)
        if entry_idx is None:
            counts["skipped_after_dev_end"] += 1
            continue
        if entry_idx < prev_exit:
            counts["skipped_overlap"] += 1
            continue
        exit_idx, hit_roll, hit_eow = _resolve_exit(entry_idx, hold_sessions, iid1, iid2)
        if exit_idx <= entry_idx:
            counts["skipped_roll_at_entry"] += 1
            continue
        counts["roll_truncated"] += int(hit_roll)
        counts["eow_truncated"] += int(hit_eow and not hit_roll)

        d1_entry, d2_entry = float(dv1[entry_idx]), float(dv2[entry_idx])
        stress_rt = leg_stress_rt_bp(leg1, d1_entry) + leg_stress_rt_bp(leg2, d2_entry)
        gross_sum = _book_trade_mtm(
            dec.side,
            entry_idx,
            exit_idx,
            px1=px1,
            px2=px2,
            d1_entry=d1_entry,
            d2_entry=d2_entry,
            pair_rt_bp=pair_rt_bp,
            stress_rt=stress_rt,
            daily_gross=daily_gross,
            daily_net=daily_net,
            daily_stress=daily_stress,
            daily_active=daily_active,
        )
        net_bp = gross_sum - pair_rt_bp
        booked_net[exit_idx] += net_bp
        zn_dy_bp = (
            -100.0 * (float(px_zn[exit_idx]) - float(px_zn[entry_idx])) / float(dv_zn[entry_idx])
            if iid_zn[exit_idx] == iid_zn[entry_idx]
            else math.nan
        )
        paths.append(_trade_impulse_path(dec.side, entry_idx, panel, leg1=leg1, leg2=leg2))
        trade_rows.append(
            {
                "decision_date": dec.decision_date,
                "entry_date": panel.dates[entry_idx],
                "exit_date": panel.dates[exit_idx],
                "side": dec.side,
                "signal_value": dec.signal_value,
                "hold_actual": exit_idx - entry_idx,
                "roll_truncated": hit_roll,
                "eow_truncated": hit_eow,
                "gross_bp": gross_sum,
                "cost_bp": pair_rt_bp,
                "net_bp": net_bp,
                "stress_cost_bp": stress_rt,
                "stress_net_bp": gross_sum - stress_rt,
                "zn_dy_bp": zn_dy_bp,
            }
        )
        prev_exit = exit_idx

    trades = pd.DataFrame(trade_rows)
    counts["trades_executed"] = len(trades)
    if not trades.empty:
        g_ok = math.isclose(float(daily_gross.sum()), float(trades["gross_bp"].sum()), abs_tol=1e-9)
        n_ok = math.isclose(float(daily_net.sum()), float(trades["net_bp"].sum()), abs_tol=1e-9)
        if not (g_ok and n_ok):
            msg = "daily MTM sum does not reconcile to trade sum"
            raise AssertionError(msg)

    eligible = np.asarray([d >= first_eligible_date for d in panel.dates], dtype=bool)
    path_arr = np.vstack(paths) if paths else np.empty((0, len(PATH_OFFSETS)), dtype=np.float64)
    return SimResult(
        trades=trades,
        daily_gross_bp=daily_gross,
        daily_net_bp=daily_net,
        daily_stress_net_bp=daily_stress,
        daily_active=daily_active,
        booked_net_bp=booked_net,
        eligible_mask=eligible,
        impulse_paths=path_arr,
        counts=counts,
    )


# ---------------------------------------------------------------------------------------------
# Statistics, Holm correction, EOM-1 correlation, reporting helpers
# ---------------------------------------------------------------------------------------------


def _clean_float(val: float) -> float | None:
    return round(float(val), 6) if math.isfinite(val) else None


def holm_adjust(p_values: Sequence[float | None]) -> list[float | None]:
    """Holm-Bonferroni step-down adjusted p-values (NaN/None stay None and are uncounted)."""
    valid = [(i, p) for i, p in enumerate(p_values) if p is not None and math.isfinite(p)]
    out: list[float | None] = [None] * len(p_values)
    m = len(valid)
    if m == 0:
        return out
    ordered = sorted(valid, key=lambda item: item[1])
    running = 0.0
    for rank, (orig_idx, pval) in enumerate(ordered):
        adj = min(1.0, (m - rank) * pval)
        running = max(running, adj)
        out[orig_idx] = running
    return out


def _one_sided_p(t_stat: float) -> float | None:
    return 1.0 - NORMAL.cdf(t_stat) if math.isfinite(t_stat) else None


def _eom1_correlation(
    dates: Sequence[date],
    series: FloatArray,
    active: BoolArray,
    eligible: BoolArray,
    eom1: pd.DataFrame,
) -> dict[str, Any]:
    elig_dates = [d for d, ok in zip(dates, eligible, strict=True) if ok]
    s_net = pd.Series(series[eligible], index=elig_dates)
    s_act = pd.Series(active[eligible], index=s_net.index)
    joined = pd.DataFrame({"sig": s_net, "sig_act": s_act}).join(
        eom1[["net_bp", "active"]].rename(columns={"net_bp": "eom", "active": "eom_act"}),
        how="inner",
    )
    n_shared = len(joined)
    full_corr = (
        float(joined["sig"].corr(joined["eom"]))
        if n_shared >= 10 and joined["sig"].std(ddof=1) > 0 and joined["eom"].std(ddof=1) > 0
        else math.nan
    )
    joint = joined.loc[joined["sig_act"] & joined["eom_act"].astype(bool)]
    joint_corr = (
        float(joint["sig"].corr(joint["eom"]))
        if len(joint) >= 5 and joint["sig"].std(ddof=1) > 0 and joint["eom"].std(ddof=1) > 0
        else math.nan
    )
    return {
        "n_shared_days": n_shared,
        "full_corr": _clean_float(full_corr),
        "n_joint_active_days": len(joint),
        "joint_active_corr": _clean_float(joint_corr),
    }


def _side_summary(trades: pd.DataFrame, side_val: int) -> dict[str, Any]:
    sub = trades.loc[trades["side"].eq(side_val)] if not trades.empty else trades
    n = len(sub)
    if n == 0:
        return {"n": 0, "gross_bp": None, "net_bp": None, "hit_rate_net": None, "nw_t_trade": None}
    gross = sub["gross_bp"].to_numpy(dtype=np.float64)
    net = sub["net_bp"].to_numpy(dtype=np.float64)
    return {
        "n": n,
        "gross_bp": _clean_float(float(gross.mean())),
        "net_bp": _clean_float(float(net.mean())),
        "hit_rate_net": _clean_float(float((net > 0.0).mean())),
        "nw_t_trade": _clean_float(nw_t(net, lag=min(5, max(1, n - 1)))),
    }


def _level_exposure(trades: pd.DataFrame) -> dict[str, Any]:
    if trades.empty:
        return {"n": 0, "beta_zn_yield": None, "residual_mean_net_bp": None, "residual_t": None}
    sub = trades.dropna(subset=["net_bp", "zn_dy_bp"])
    empty = {"n": len(sub), "beta_zn_yield": None, "residual_mean_net_bp": None, "residual_t": None}
    if len(sub) < 5:
        return empty
    x = sub["zn_dy_bp"].to_numpy(dtype=np.float64)
    y = sub["net_bp"].to_numpy(dtype=np.float64)
    xc = x - x.mean()
    denom = float(xc @ xc)
    if denom <= 0.0:
        return empty
    beta = float((xc @ (y - y.mean())) / denom)
    resid = y - beta * x
    return {
        "n": len(sub),
        "beta_zn_yield": _clean_float(beta),
        "residual_mean_net_bp": _clean_float(float(resid.mean())),
        "residual_t": _clean_float(nw_t(resid, lag=min(5, max(1, len(resid) - 1)))),
    }


def _impulse_summary(paths: FloatArray) -> dict[str, dict[str, float | int | None]]:
    out: dict[str, dict[str, float | int | None]] = {}
    for j, off in enumerate(PATH_OFFSETS):
        col = paths[:, j] if paths.size else np.array([], dtype=np.float64)
        ok = col[np.isfinite(col)]
        n = len(ok)
        if n >= 2:
            mean = float(ok.mean())
            se = float(ok.std(ddof=1)) / math.sqrt(n)
            out[f"s{off:+d}"] = {
                "n": n,
                "mean_bp": _clean_float(mean),
                "lo95_bp": _clean_float(mean - Z95 * se),
                "hi95_bp": _clean_float(mean + Z95 * se),
            }
        else:
            out[f"s{off:+d}"] = {"n": n, "mean_bp": None, "lo95_bp": None, "hi95_bp": None}
    return out


def _period_tables(
    *,
    years_elig: IntArray,
    trade_years: IntArray,
    dg: FloatArray,
    dn: FloatArray,
    t_gross: FloatArray,
    t_net: FloatArray,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]], int]:
    """Compute sub-period, regime, and calendar-year summaries plus positive sub-period count."""
    sub_out: dict[str, dict[str, Any]] = {}
    pos_subs = 0
    for name, (y0, y1) in SUBPERIODS.items():
        d_sel = (years_elig >= y0) & (years_elig <= y1)
        t_sel = (trade_years >= y0) & (trade_years <= y1)
        sub_mean_net = float(t_net[t_sel].mean()) if t_sel.any() else math.nan
        if math.isfinite(sub_mean_net) and sub_mean_net > 0.0:
            pos_subs += 1
        sub_out[name] = {
            "days": int(d_sel.sum()),
            "trades": int(t_sel.sum()),
            "gross_bp_per_trade": _clean_float(float(t_gross[t_sel].mean()))
            if t_sel.any()
            else None,
            "net_bp_per_trade": _clean_float(sub_mean_net),
            "daily_total_gross_bp": _clean_float(float(dg[d_sel].sum())),
            "daily_total_net_bp": _clean_float(float(dn[d_sel].sum())),
            "daily_net_nw_t": _clean_float(nw_t(dn[d_sel], lag=NW_LAG)),
        }
    reg_out = {
        name: {
            "days": int(((years_elig >= y0) & (years_elig <= y1)).sum()),
            "trades": int(((trade_years >= y0) & (trade_years <= y1)).sum()),
            "net_bp_per_trade": _clean_float(
                float(t_net[(trade_years >= y0) & (trade_years <= y1)].mean())
            )
            if ((trade_years >= y0) & (trade_years <= y1)).any()
            else None,
            "daily_total_net_bp": _clean_float(
                float(dn[(years_elig >= y0) & (years_elig <= y1)].sum())
            ),
            "daily_net_nw_t": _clean_float(
                nw_t(dn[(years_elig >= y0) & (years_elig <= y1)], lag=NW_LAG)
            ),
        }
        for name, (y0, y1) in REGIMES.items()
    }
    by_year = {
        str(yr): {
            "days": int((years_elig == yr).sum()),
            "trades": int((trade_years == yr).sum()),
            "gross_total_bp": _clean_float(float(dg[years_elig == yr].sum())),
            "net_total_bp": _clean_float(float(dn[years_elig == yr].sum())),
            "net_bp_per_trade": _clean_float(float(t_net[trade_years == yr].mean()))
            if (trade_years == yr).any()
            else None,
            "daily_net_nw_t": _clean_float(nw_t(dn[years_elig == yr], lag=NW_LAG)),
        }
        for yr in range(2010, 2019)
    }
    return sub_out, reg_out, by_year, pos_subs


def _concentration_summary(
    years_elig: IntArray,
    dn: FloatArray,
    t_net: FloatArray,
    by_year: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Compute PROCESS 2c concentration metrics and leave-one-year-out statistics."""
    n_trades = len(t_net)
    total_net = float(dn.sum())
    sorted_t = np.sort(t_net)[::-1] if n_trades else np.array([], dtype=np.float64)
    best5_sum = float(sorted_t[:5].sum()) if n_trades else 0.0
    best1_trade = float(sorted_t[0]) if n_trades else 0.0
    best1_day = float(dn.max()) if len(dn) else 0.0
    remove_1pct = math.ceil(0.01 * n_trades) if n_trades else 0
    ex_1pct = sorted_t[remove_1pct:] if n_trades > remove_1pct else np.array([], dtype=np.float64)
    loyo = {
        str(yr): {
            "net_total_bp": _clean_float(float(dn[years_elig != yr].sum())),
            "daily_net_nw_t": _clean_float(nw_t(dn[years_elig != yr], lag=NW_LAG)),
        }
        for yr in sorted(set(years_elig.tolist()))
    }
    best_yr = max(by_year, key=lambda y: float(by_year[y]["net_total_bp"] or -1e18))
    loyo_ts = [v["daily_net_nw_t"] for v in loyo.values() if v["daily_net_nw_t"] is not None]
    return {
        "best5_trades_net_bp": _clean_float(best5_sum),
        "best5_trades_share_of_net": _clean_float(best5_sum / total_net) if total_net > 0 else None,
        "best1_trade_net_bp": _clean_float(best1_trade),
        "best1_trade_share_of_net": _clean_float(best1_trade / total_net)
        if total_net > 0
        else None,
        "best1_day_net_bp": _clean_float(best1_day),
        "best1_day_share_of_net": _clean_float(best1_day / total_net) if total_net > 0 else None,
        "without_best_1pct_n_removed": remove_1pct,
        "without_best_1pct_mean_net_bp": _clean_float(float(ex_1pct.mean()))
        if len(ex_1pct)
        else None,
        "best_year": best_yr,
        "without_best_year_net_total_bp": loyo[best_yr]["net_total_bp"],
        "without_best_year_nw_t": loyo[best_yr]["daily_net_nw_t"],
        "min_loyo_nw_t": _clean_float(min(loyo_ts)) if loyo_ts else None,
        "loyo": loyo,
    }


def summarize_variant(
    spec: VariantSpec,
    sim: SimResult,
    panel: MarkPanel,
    eom1: pd.DataFrame,
    pair_rt_bp: float,
) -> dict[str, Any]:
    """Compute every gate, sub-period, yearly, concentration, turnover and EOM-1 metric."""
    elig = sim.eligible_mask
    elig_dates = [d for d, ok in zip(panel.dates, elig, strict=True) if ok]
    years_elig = np.array([d.year for d in elig_dates], dtype=np.int64)
    dev_years = (
        ((elig_dates[-1] - elig_dates[0]).days + 1) / 365.25 if len(elig_dates) >= 2 else 0.0
    )

    dg = sim.daily_gross_bp[elig]
    dn = sim.daily_net_bp[elig]
    ds = sim.daily_stress_net_bp[elig]
    trades = sim.trades
    n_trades = len(trades)

    daily_gross_t = nw_t(dg, lag=NW_LAG)
    daily_net_t = nw_t(dn, lag=NW_LAG)
    daily_stress_t = nw_t(ds, lag=NW_LAG)
    full_2142_net_t = nw_t(sim.daily_net_bp, lag=NW_LAG)
    daily_sd = float(dn.std(ddof=1)) if len(dn) > 1 else math.nan
    daily_sharpe = (float(dn.mean()) / daily_sd) * math.sqrt(252.0) if daily_sd > 0 else math.nan

    t_gross = trades["gross_bp"].to_numpy(dtype=np.float64) if n_trades else np.array([], float)
    t_net = trades["net_bp"].to_numpy(dtype=np.float64) if n_trades else np.array([], float)
    t_stress = (
        trades["stress_net_bp"].to_numpy(dtype=np.float64) if n_trades else np.array([], float)
    )
    trade_years = (
        np.array([d.year for d in trades["entry_date"]], dtype=np.int64)
        if n_trades
        else np.array([], dtype=np.int64)
    )
    mean_gross = float(t_gross.mean()) if n_trades else math.nan
    mean_net = float(t_net.mean()) if n_trades else math.nan
    mean_stress = float(t_stress.mean()) if n_trades else math.nan
    sd_trade_net = float(t_net.std(ddof=1)) if n_trades > 1 else math.nan
    hit_net = float((t_net > 0.0).mean()) if n_trades else math.nan
    gross_over_rt = mean_gross / pair_rt_bp if n_trades and pair_rt_bp > 0 else math.nan
    trades_per_year = n_trades / dev_years if n_trades and dev_years > 0 else math.nan
    exp_val_trades = (
        trades_per_year * VALIDATION_YEARS if math.isfinite(trades_per_year) else math.nan
    )
    val_mde_trade = (
        MDE_Z * sd_trade_net / math.sqrt(exp_val_trades)
        if math.isfinite(sd_trade_net) and math.isfinite(exp_val_trades) and exp_val_trades > 0
        else math.nan
    )
    usd_per_trade = mean_net * DV01_USD_PER_LEG if n_trades else math.nan

    sub_out, reg_out, by_year, pos_subs = _period_tables(
        years_elig=years_elig,
        trade_years=trade_years,
        dg=dg,
        dn=dn,
        t_gross=t_gross,
        t_net=t_net,
    )
    conc = _concentration_summary(years_elig, dn, t_net, by_year)

    sub_1618_net = sub_out["2016-18"]["net_bp_per_trade"]
    gate_t = bool(math.isfinite(daily_net_t) and daily_net_t >= T_GATE)
    gate_sub = bool(pos_subs >= 2 and sub_1618_net is not None and sub_1618_net > 0.0)
    gate_gross = bool(math.isfinite(gross_over_rt) and gross_over_rt >= GROSS_MULTIPLE)
    gate_mde = bool(
        math.isfinite(mean_net) and math.isfinite(val_mde_trade) and mean_net >= val_mde_trade
    )
    daily_se = nw_se(dn, lag=NW_LAG)
    daily_val_mde = (
        MDE_Z * daily_se * math.sqrt(dev_years / VALIDATION_YEARS)
        if math.isfinite(daily_se) and dev_years > 0
        else math.nan
    )

    return {
        "card": spec.card,
        "key": spec.key,
        "candidate_id": spec.candidate_id,
        "label": spec.label,
        "legs": [spec.leg1, spec.leg2],
        "hold_sessions": spec.hold_sessions,
        "is_h1": spec.is_h1,
        "in_holm": spec.in_holm,
        "note": spec.note,
        "round_trip_bp": _clean_float(pair_rt_bp),
        "eligible_days": len(elig_dates),
        "dev_years": _clean_float(dev_years),
        "counts": sim.counts,
        "trades": n_trades,
        "trades_per_year": _clean_float(trades_per_year),
        "one_way_leg_orders_per_year": _clean_float(4.0 * trades_per_year),
        "active_day_share": _clean_float(float(sim.daily_active[elig].mean())),
        "gross_total_bp": _clean_float(float(dg.sum())),
        "net_total_bp": _clean_float(float(dn.sum())),
        "stress_total_bp": _clean_float(float(ds.sum())),
        "gross_bp_per_trade": _clean_float(mean_gross),
        "net_bp_per_trade": _clean_float(mean_net),
        "stress_net_bp_per_trade": _clean_float(mean_stress),
        "sd_trade_net_bp": _clean_float(sd_trade_net),
        "daily_mean_net_bp": _clean_float(float(dn.mean())),
        "daily_sd_net_bp": _clean_float(daily_sd),
        "daily_sharpe_net": _clean_float(daily_sharpe),
        "gross_nw_t_daily": _clean_float(daily_gross_t),
        "net_nw_t_daily": _clean_float(daily_net_t),
        "net_nw_t_daily_all2142": _clean_float(full_2142_net_t),
        "stress_net_nw_t_daily": _clean_float(daily_stress_t),
        "one_sided_p": _clean_float(_one_sided_p(daily_net_t) or math.nan),
        "holm_p": None,
        "hit_rate_net": _clean_float(hit_net),
        "gross_over_round_trip": _clean_float(gross_over_rt),
        "usd_per_trade_net": _clean_float(usd_per_trade),
        "expected_val_trades": _clean_float(exp_val_trades),
        "validation_mde_trade_bp": _clean_float(val_mde_trade),
        "validation_mde_daily_bp": _clean_float(daily_val_mde),
        "long_leg1_short_leg2": _side_summary(trades, 1),
        "short_leg1_long_leg2": _side_summary(trades, -1),
        "subperiods": sub_out,
        "regimes": reg_out,
        "by_year": by_year,
        "concentration": conc,
        "eom1_corr_mtm": _eom1_correlation(
            panel.dates, sim.daily_net_bp, sim.daily_active, elig, eom1
        ),
        "eom1_corr_booked": _eom1_correlation(
            panel.dates, sim.booked_net_bp, sim.daily_active, elig, eom1
        ),
        "level_exposure": _level_exposure(trades),
        "impulse_path": _impulse_summary(sim.impulse_paths),
        "gates": {
            "net_t_ge_2": gate_t,
            "subperiod_sign_2of3_and_2016_18_pos": gate_sub,
            "subperiods_positive_count": pos_subs,
            "gross_ge_3x_round_trip": gate_gross,
            "validation_mde_le_dev_mean": gate_mde,
            "all_pass": gate_t and gate_sub and gate_gross and gate_mde,
        },
    }


def apply_card_holm(variants: list[dict[str, Any]]) -> None:
    """Populate ``holm_p`` across the registered secondaries inside one card."""
    sec_indices = [i for i, v in enumerate(variants) if v["in_holm"]]
    raw_ps = [variants[i]["one_sided_p"] for i in sec_indices]
    adj_ps = holm_adjust(raw_ps)
    for idx, hp in zip(sec_indices, adj_ps, strict=True):
        variants[idx]["holm_p"] = _clean_float(hp) if hp is not None else None


def build_trial_rows(variant: dict[str, Any], code_hash: str) -> list[dict[str, Any]]:
    """Convert one variant summary into structured ``trials.jsonl`` records."""
    cid = str(variant["candidate_id"])
    n_obs = int(variant["trades"])
    note = str(variant.get("note", ""))
    metrics: list[tuple[str, float | None, str, int, str]] = [
        ("trades", float(n_obs), "count", n_obs, note),
        ("trades_per_year", variant["trades_per_year"], "count", n_obs, note),
        ("round_trip_bp", variant["round_trip_bp"], "bp", n_obs, note),
        ("gross_bp_per_trade", variant["gross_bp_per_trade"], "bp", n_obs, note),
        ("net_bp_per_trade", variant["net_bp_per_trade"], "bp", n_obs, note),
        ("stress_net_bp_per_trade", variant["stress_net_bp_per_trade"], "bp", n_obs, note),
        ("sd_trade_net_bp", variant["sd_trade_net_bp"], "bp", n_obs, note),
        ("gross_nw_t", variant["gross_nw_t_daily"], "t", int(variant["eligible_days"]), note),
        ("nw_t", variant["net_nw_t_daily"], "t", int(variant["eligible_days"]), note),
        ("one_sided_p", variant["one_sided_p"], "p", int(variant["eligible_days"]), note),
        ("hit_rate_net", variant["hit_rate_net"], "share", n_obs, note),
        ("gross_over_round_trip", variant["gross_over_round_trip"], "ratio", n_obs, note),
        ("usd_per_trade_net", variant["usd_per_trade_net"], "USD", n_obs, note),
        ("validation_mde_bp", variant["validation_mde_trade_bp"], "bp", n_obs, note),
        (
            "top5_share_of_net",
            variant["concentration"]["best5_trades_share_of_net"],
            "share",
            n_obs,
            note,
        ),
        (
            "eom1_corr_mtm",
            variant["eom1_corr_mtm"]["full_corr"],
            "corr",
            int(variant["eom1_corr_mtm"]["n_shared_days"]),
            note,
        ),
        (
            "rule_all_pass",
            1.0 if variant["gates"]["all_pass"] else 0.0,
            "pass",
            n_obs,
            note,
        ),
    ]
    if variant["in_holm"]:
        metrics.append(("holm_p", variant["holm_p"], "p", int(variant["eligible_days"]), note))
    for sub_name, sub_vals in variant["subperiods"].items():
        sub_n = int(sub_vals["trades"])
        metrics.append(
            (
                f"sub_{sub_name}_gross_bp_per_trade",
                sub_vals["gross_bp_per_trade"],
                "bp",
                sub_n,
                note,
            )
        )
        metrics.append(
            (f"sub_{sub_name}_net_bp_per_trade", sub_vals["net_bp_per_trade"], "bp", sub_n, note)
        )
    out: list[dict[str, Any]] = []
    for metric_name, val, unit, obs, rec_note in metrics:
        ok = val is not None and math.isfinite(val)
        out.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric_name,
                "value": float(val) if ok and val is not None else None,
                "unit": unit,
                "n_obs": obs,
                "cost_id": COST_ID,
                "code": code_hash,
                "status": "ok" if ok else "failed",
                "note": rec_note if ok else (f"undefined value; {rec_note}".strip("; ")),
            }
        )
    return out


# ---------------------------------------------------------------------------------------------
# Aggregate figures (never plot raw prices or per-row price levels)
# ---------------------------------------------------------------------------------------------


def plot_impulse_paths(soma_h1: dict[str, Any], oskew_h1: dict[str, Any], path: Path) -> None:
    """Save event-time cumulative gross yield-bp impulse paths (-5..+10 sessions) for both H1s."""
    fig = Figure(figsize=(10.5, 4.2), dpi=150)
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2, sharey=False)
    for ax, card_data, title in zip(
        axes,
        (soma_h1, oskew_h1),
        ("L2 SOMA-1 H1 (ZN vs ZF, 5-session hold)", "L5 OSKEW-1 H1 (ZF vs ZB, 5-session hold)"),
        strict=True,
    ):
        xs = list(PATH_OFFSETS)
        means = [card_data["impulse_path"][f"s{k:+d}"]["mean_bp"] for k in xs]
        los = [card_data["impulse_path"][f"s{k:+d}"]["lo95_bp"] for k in xs]
        his = [card_data["impulse_path"][f"s{k:+d}"]["hi95_bp"] for k in xs]
        m_arr = np.array([np.nan if v is None else v for v in means], dtype=float)
        lo_arr = np.array([np.nan if v is None else v for v in los], dtype=float)
        hi_arr = np.array([np.nan if v is None else v for v in his], dtype=float)
        ax.axhline(0.0, color="#666666", lw=0.8, ls="--")
        ax.axvline(0, color="#333333", lw=0.9, ls=":")
        ax.axvline(5, color="#1b5e20", lw=0.9, ls=":")
        ax.fill_between(xs, lo_arr, hi_arr, color="#1f77b4", alpha=0.18, label="95% CI")
        ax.plot(xs, m_arr, marker="o", ms=3.5, lw=1.6, color="#1f77b4", label="Mean gross (bp)")
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Sessions relative to entry (15:00 NY)")
        ax.set_ylabel("Cumulative gross P&L (yield bp)")
        ax.grid(True, alpha=0.25)
        ax.legend(loc="best", fontsize=8)
    fig.suptitle("Batch 15 L0 Development Impulse Paths (2010-2018, USD 3k DV01/leg)", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")


def plot_yearly_net(soma_h1: dict[str, Any], oskew_h1: dict[str, Any], path: Path) -> None:
    """Save annual total net P&L (yield bp) bar charts for SOMA-1 H1 and OSKEW-1 H1."""
    fig = Figure(figsize=(10.5, 4.0), dpi=150)
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2, sharey=False)
    years = [str(y) for y in range(2010, 2019)]
    for ax, card_data, title in zip(
        axes,
        (soma_h1, oskew_h1),
        ("L2 SOMA-1 H1: Annual Net P&L", "L5 OSKEW-1 H1: Annual Net P&L"),
        strict=True,
    ):
        vals = [float(card_data["by_year"][y]["net_total_bp"] or 0.0) for y in years]
        colors = ["#2e7d32" if v >= 0 else "#c62828" for v in vals]
        ax.bar(years, vals, color=colors, width=0.65)
        ax.axhline(0.0, color="#333333", lw=0.8)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Calendar year (development)")
        ax.set_ylabel("Total net P&L (yield bp)")
        ax.grid(True, axis="y", alpha=0.25)
    fig.suptitle("Batch 15 L0 Annual Net P&L at desk-v1 (USD 3k DV01/leg)", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")


# ---------------------------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------------------------


def _run_soma_card(
    panel: MarkPanel,
    seclending: pd.DataFrame,
    eom1: pd.DataFrame,
    round_trips: Mapping[tuple[str, str], float],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    daily_cme = compute_soma_daily_specialness(seclending, zn_upper_years=ZN_MAX_REM_YEARS_PRE_2023)
    daily_narrow = compute_soma_daily_specialness(
        seclending, zn_upper_years=ZN_MAX_REM_YEARS_POST_2023
    )

    specs: list[tuple[VariantSpec, pd.DataFrame, str, str, float]] = [
        (
            VariantSpec(
                card="SOMA-1",
                key="H1",
                candidate_id="SOMA-1/H1/znzf",
                label="H1: ZN vs ZF, 60-op p90 & >10bp, 5-session hold (CME 6.5-10y ZN)",
                leg1="ZN",
                leg2="ZF",
                hold_sessions=5,
                is_h1=True,
                in_holm=False,
            ),
            daily_cme,
            "s_zn_bp",
            "s_zf_bp",
            0.90,
        ),
        (
            VariantSpec(
                card="SOMA-1",
                key="Sa",
                candidate_id="SOMA-1/Sa/znzb",
                label="Sa: ZN vs ZB bond bucket, 60-op p90 & >10bp, 5-session hold",
                leg1="ZN",
                leg2="ZB",
                hold_sessions=5,
                is_h1=False,
                in_holm=True,
            ),
            daily_cme,
            "s_zn_bp",
            "s_zb_bp",
            0.90,
        ),
        (
            VariantSpec(
                card="SOMA-1",
                key="Sb",
                candidate_id="SOMA-1/Sb/hold10",
                label="Sb: ZN vs ZF, 10-session hold",
                leg1="ZN",
                leg2="ZF",
                hold_sessions=10,
                is_h1=False,
                in_holm=True,
            ),
            daily_cme,
            "s_zn_bp",
            "s_zf_bp",
            0.90,
        ),
        (
            VariantSpec(
                card="SOMA-1",
                key="Sc",
                candidate_id="SOMA-1/Sc/p95",
                label="Sc: ZN vs ZF, 60-op p95 & >10bp, 5-session hold",
                leg1="ZN",
                leg2="ZF",
                hold_sessions=5,
                is_h1=False,
                in_holm=True,
            ),
            daily_cme,
            "s_zn_bp",
            "s_zf_bp",
            0.95,
        ),
        (
            VariantSpec(
                card="SOMA-1",
                key="D1_zn65to80",
                candidate_id="SOMA-1/D1/zn65to80",
                label="Diagnostic sensitivity: literal 6.5-8y ZN bucket (outside H1/Holm)",
                leg1="ZN",
                leg2="ZF",
                hold_sessions=5,
                is_h1=False,
                in_holm=False,
                note="diagnostic sensitivity to ZN 6.5-8y bucket reading",
            ),
            daily_narrow,
            "s_zn_bp",
            "s_zf_bp",
            0.90,
        ),
    ]

    results: list[dict[str, Any]] = []
    for spec, spec_df, col1, col2, q in specs:
        sig_df = soma_signal_frame(
            spec_df, leg1_col=col1, leg2_col=col2, lookback=SOMA_LOOKBACK_OPS, quantile=q
        )
        avail_ns = pd.DatetimeIndex(sig_df["available_at"]).as_unit("ns").asi8
        decisions = [
            Decision(
                decision_date=op_d,
                available_at_ns=int(av),
                side=int(sd),
                signal_value=float(dv),
            )
            for op_d, av, sd, dv in zip(
                sig_df["operation_date"], avail_ns, sig_df["side"], sig_df["d_bp"], strict=True
            )
        ]
        sim = simulate_pair_trades(
            decisions,
            panel,
            leg1=spec.leg1,
            leg2=spec.leg2,
            hold_sessions=spec.hold_sessions,
            pair_rt_bp=round_trips[(spec.leg1, spec.leg2)],
            first_eligible_date=panel.dates[0],
        )
        results.append(
            summarize_variant(spec, sim, panel, eom1, round_trips[(spec.leg1, spec.leg2)])
        )
    apply_card_holm(results)

    dev_ops = daily_cme.loc[
        (daily_cme["operation_date"] >= DEV_START) & (daily_cme["operation_date"] <= DEV_END)
    ]
    data_diag = {
        "total_ops_2010_2018": len(daily_cme),
        "dev_ops_2010_06_07_to_2018": len(dev_ops),
        "dev_ops_with_zf_cusips": int(dev_ops["n_zf"].gt(0).sum()),
        "dev_ops_with_zn_65_100_cusips": int(dev_ops["n_zn"].gt(0).sum()),
        "dev_ops_with_zb_cusips": int(dev_ops["n_zb"].gt(0).sum()),
        "dev_ops_with_zn_65_80_cusips": int(
            daily_narrow.loc[
                (daily_narrow["operation_date"] >= DEV_START)
                & (daily_narrow["operation_date"] <= DEV_END),
                "n_zn",
            ]
            .gt(0)
            .sum()
        ),
        "late_post_1500_ops_in_dev": int(
            sum(
                1
                for ts in dev_ops["available_at"]
                if ts.tz_convert(NY).hour > 15
                or (ts.tz_convert(NY).hour == 15 and ts.tz_convert(NY).minute >= 0)
            )
        ),
    }
    return results, data_diag


def _run_oskew_card(
    panel: MarkPanel,
    chains: Mapping[str, pd.DataFrame],
    eom1: pd.DataFrame,
    round_trips: Mapping[tuple[str, str], float],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rr_tables: dict[str, pd.DataFrame] = {}
    chain_diag: dict[str, dict[str, int]] = {}
    for root in ("ZF", "ZN", "ZB"):
        rr_tables[root], chain_diag[root] = compute_daily_rr25(chains[root])

    specs: list[tuple[VariantSpec, int, float]] = [
        (
            VariantSpec(
                card="OSKEW-1",
                key="H1",
                candidate_id="OSKEW-1/H1/zfzb",
                label="H1: ZF vs ZB, 5d smooth RR25, 52w |z|>=1.0, Friday 15:00, 5-session hold",
                leg1="ZF",
                leg2="ZB",
                hold_sessions=5,
                is_h1=True,
                in_holm=False,
            ),
            OSKEW_SMOOTH_DAYS,
            1.0,
        ),
        (
            VariantSpec(
                card="OSKEW-1",
                key="Sa",
                candidate_id="OSKEW-1/Sa/z1p5",
                label="Sa: ZF vs ZB, threshold |z|>=1.5",
                leg1="ZF",
                leg2="ZB",
                hold_sessions=5,
                is_h1=False,
                in_holm=True,
            ),
            OSKEW_SMOOTH_DAYS,
            1.5,
        ),
        (
            VariantSpec(
                card="OSKEW-1",
                key="Sb",
                candidate_id="OSKEW-1/Sb/znzb",
                label="Sb: ZN vs ZB, 5d smooth RR25, |z|>=1.0",
                leg1="ZN",
                leg2="ZB",
                hold_sessions=5,
                is_h1=False,
                in_holm=True,
            ),
            OSKEW_SMOOTH_DAYS,
            1.0,
        ),
        (
            VariantSpec(
                card="OSKEW-1",
                key="Sc",
                candidate_id="OSKEW-1/Sc/nosmooth",
                label="Sc: ZF vs ZB, unsmoothed Thursday RR25, |z|>=1.0",
                leg1="ZF",
                leg2="ZB",
                hold_sessions=5,
                is_h1=False,
                in_holm=True,
            ),
            1,
            1.0,
        ),
    ]

    results: list[dict[str, Any]] = []
    weekly_diags: dict[str, dict[str, int]] = {}
    for spec, smooth, z_thr in specs:
        weekly, wdiag = oskew_weekly_frame(
            panel.dates,
            panel.mark_utc_ns,
            rr_tables[spec.leg1],
            rr_tables[spec.leg2],
            smooth_days=smooth,
            z_weeks=OSKEW_Z_WEEKS,
            z_thresh=z_thr,
        )
        weekly_diags[spec.key] = wdiag
        first_valid = weekly.loc[weekly["z"].notna(), "friday_date"]
        first_elig = first_valid.iloc[0] if not first_valid.empty else DEV_END
        decisions = [
            Decision(
                decision_date=fri_d,
                available_at_ns=int(av),
                side=int(sd),
                signal_value=float(zv) if math.isfinite(zv) else math.nan,
            )
            for fri_d, av, sd, zv in zip(
                weekly["friday_date"],
                weekly["available_at_ns"],
                weekly["side"],
                weekly["z"],
                strict=True,
            )
        ]
        sim = simulate_pair_trades(
            decisions,
            panel,
            leg1=spec.leg1,
            leg2=spec.leg2,
            hold_sessions=spec.hold_sessions,
            pair_rt_bp=round_trips[(spec.leg1, spec.leg2)],
            first_eligible_date=first_elig,
        )
        results.append(
            summarize_variant(spec, sim, panel, eom1, round_trips[(spec.leg1, spec.leg2)])
        )
    apply_card_holm(results)
    return results, {"chain_25d_coverage": chain_diag, "weekly_clock": weekly_diags}


def main() -> None:
    """Execute batch 15 L2 (SOMA-1) and L5 (OSKEW-1) development screens and write outputs."""
    code_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    # Load card round trips first and print before reading any mean (per batch 15 rule)
    pairs = (("ZN", "ZF"), ("ZN", "ZB"), ("ZF", "ZB"))
    round_trips = load_pair_round_trips(pairs)
    print("Card round trips at desk-v1 (USD 3k DV01 per leg, 4 orders total):")
    for (r1, r2), rt in round_trips.items():
        print(f"  {r1}/{r2}: {rt:.6f} bp")

    gsw_dev, gsw_audit = load_gsw_dev()
    panel = load_rates_marks_dev(("ZF", "ZN", "ZB"), gsw_dev)
    seclending, sec_audit = load_seclending_dev()
    chains, opt_audits = load_option_chain_dev(("ZF", "ZN", "ZB"))
    eom1, eom1_audit = load_eom1_dev()

    all_audits = [gsw_audit, *panel.audits, sec_audit, *opt_audits, eom1_audit]
    print("\nData read audit (development only, nothing dated 2019+ read):")
    for a in all_audits:
        print(f"  {a.dataset}: rows={a.rows:,}, dates={a.first_date}..{a.last_date}")
    print(f"Last date read across all datasets: {max(a.last_date for a in all_audits)}")

    soma_variants, soma_diag = _run_soma_card(panel, seclending, eom1, round_trips)
    oskew_variants, oskew_diag = _run_oskew_card(panel, chains, eom1, round_trips)

    payload = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "cost_id": COST_ID,
        "decision_dv01_usd_per_leg": DV01_USD_PER_LEG,
        "code_sha256": code_hash,
        "window": {"start": DEV_START.isoformat(), "end": DEV_END.isoformat()},
        "last_date_read": max(a.last_date for a in all_audits),
        "common_1500_sessions": len(panel.dates),
        "data_audit": [
            {
                "dataset": a.dataset,
                "rows": a.rows,
                "first_date": a.first_date,
                "last_date": a.last_date,
            }
            for a in all_audits
        ],
        "card_round_trips_bp": {
            f"{r1}_{r2}": _clean_float(rt) for (r1, r2), rt in round_trips.items()
        },
        "cards": {
            "SOMA-1": {
                "verdict": "pass_to_L1" if soma_variants[0]["gates"]["all_pass"] else "fail_at_L0",
                "h1_gates": soma_variants[0]["gates"],
                "data_diagnostics": soma_diag,
                "variants": soma_variants,
            },
            "OSKEW-1": {
                "verdict": "pass_to_L1" if oskew_variants[0]["gates"]["all_pass"] else "fail_at_L0",
                "h1_gates": oskew_variants[0]["gates"],
                "data_diagnostics": oskew_diag,
                "variants": oskew_variants,
            },
        },
    }

    (OUT_DIR / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    trial_lines: list[str] = []
    for var in [*soma_variants, *oskew_variants]:
        trial_lines.extend(json.dumps(row) for row in build_trial_rows(var, code_hash))
    (OUT_DIR / "trials.jsonl").write_text("\n".join(trial_lines) + "\n", encoding="utf-8")

    plot_impulse_paths(soma_variants[0], oskew_variants[0], OUT_DIR / "fig1_impulse_paths.png")
    plot_yearly_net(soma_variants[0], oskew_variants[0], OUT_DIR / "fig2_yearly_net.png")

    print("\nSummary:")
    for card_name, card_obj in payload["cards"].items():
        h1 = card_obj["variants"][0]
        print(
            f"  {card_name} [{card_obj['verdict']}]: trades={h1['trades']}, "
            f"gross={h1['gross_bp_per_trade']} bp, net={h1['net_bp_per_trade']} bp, "
            f"daily_NW_t={h1['net_nw_t_daily']}, gross/RT={h1['gross_over_round_trip']}x, "
            f"val_MDE={h1['validation_mde_trade_bp']} bp, "
            f"EOM1_corr={h1['eom1_corr_mtm']['full_corr']}"
        )


if __name__ == "__main__":
    main()
