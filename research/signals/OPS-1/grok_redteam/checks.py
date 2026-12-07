"""Red-team checks for OPS-1. Aggregates only; no price levels and no desk-cost parameters.

Run from the repo root::

    .venv/bin/python research/signals/OPS-1/grok_redteam/checks.py

Reads futures and operations through ``ustalpha.studies.ops1``. Published pair rows come from the
four study folders. The script does not re-decide the signal. It prices the published pairs again
only to test shared assumptions (duration, hedge basket, rolls, concentration, sleeve overlap,
bar quality, and the exit minute).
"""

import datetime as dt
import json
import math
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.studies import ops1

HERE = Path(__file__).resolve().parent
SIGNALS = HERE.parents[1]
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
MIN_MONTHS = {"ZT": 21, "ZF": 50, "ZN": 78, "TN": 113, "ZB": 180, "UB": 300}
# Basket ends, in months of remaining term. ZN stays at 10y through this sample: the upper end
# narrows from the September 2023 delivery (research/data_reports/gsw_curve.md). UB's listed
# rule is "at least 25 years"; 30y is the usual original-maturity cap.
BASKET_END_MONTHS = {"ZT": 24, "ZF": 63, "ZN": 120, "TN": 120, "ZB": 300, "UB": 360}
TN_START = dt.date(2016, 1, 11)
MIN_PAR = 100_000_000.0
MONTH_CODES = "FGHJKMNQUVXZ"
COUPON = {"Outright Coupon Purchase": 1, "Outright Coupon Sale": -1}
SAMPLE_END = dt.date(2022, 12, 31)
HEDGE_OVERLAP_DIRTY = 0.25
HEDGE_OVERLAP_CLEAN = 0.10


@dataclass(frozen=True, slots=True, kw_only=True)
class Pair:
    """One published H1 pair, without prices."""

    date: dt.date
    entry: dt.date
    window: str
    future: str
    hedge: str
    direction: int
    exit_hm: int
    gross_bp: float
    net_bp: float


def add_months(day: dt.date, months: int) -> dt.date:
    """Return ``day`` shifted by ``months`` calendar months. ``day`` is a first of month."""
    year, month0 = divmod(day.month - 1 + months, 12)
    return dt.date(day.year + year, month0 + 1, day.day)


def parse_hm(text: str) -> int:
    """Clock ``HH:MM`` or ``HH:MM:SS`` as minutes from midnight."""
    parts = text.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


def as_date(value: object) -> dt.date:
    """Parse a date from ISO text or a timestamp."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(str(value)[:10])


def _date_array(values: np.ndarray) -> np.ndarray:
    """Object array of ``datetime.date``. A ``.dt.date`` array is returned unchanged."""
    if len(values) == 0 or isinstance(values[0], dt.date):
        return values
    return np.array([as_date(value) for value in values], dtype=object)


def nw_t(values: np.ndarray) -> tuple[float, float, int]:
    """Mean, Newey-West t and lag. Lag is max(floor(4 (T/100)^(2/9)), 2).

    Returns:
        Mean, t statistic, and the lag. Empty or zero-variance samples return NaN t.
    """
    series = np.asarray(values, dtype=np.float64)
    count = int(series.size)
    if count < 3:
        return float("nan"), float("nan"), 0
    lag = max(math.floor(4 * (count / 100) ** (2 / 9)), 2)
    mean = float(series.mean())
    demeaned = series - mean
    gamma0 = float(np.dot(demeaned, demeaned) / count)
    variance = gamma0
    for k in range(1, lag + 1):
        gamma = float(np.dot(demeaned[k:], demeaned[:-k]) / count)
        variance += 2.0 * (1.0 - k / (lag + 1)) * gamma
    if variance <= 0.0:
        return mean, float("nan"), lag
    return mean, mean / math.sqrt(variance / count), lag


def ols(y: np.ndarray, x: np.ndarray) -> dict[str, float]:
    """OLS of ``y`` on ``x`` with an intercept. ``mean_left`` is mean(y - beta x)."""
    mask = np.isfinite(y) & np.isfinite(x)
    yy = np.asarray(y, dtype=np.float64)[mask]
    xx = np.asarray(x, dtype=np.float64)[mask]
    count = int(yy.size)
    empty = {
        "n": float(count),
        "alpha": math.nan,
        "beta": math.nan,
        "r2": math.nan,
        "mean_y": math.nan,
        "mean_left": math.nan,
        "mean_x": math.nan,
    }
    if count < 5:
        return empty
    design = np.column_stack((np.ones(count), xx))
    coef, *_ = np.linalg.lstsq(design, yy, rcond=None)
    fitted = design @ coef
    residual = yy - fitted
    total = float(np.sum((yy - yy.mean()) ** 2))
    r2 = float("nan") if total <= 0.0 else 1.0 - float(np.sum(residual**2)) / total
    return {
        "n": float(count),
        "alpha": float(coef[0]),
        "beta": float(coef[1]),
        "r2": r2,
        "mean_y": float(yy.mean()),
        "mean_left": float(coef[0]),
        "mean_x": float(xx.mean()),
    }


def mod_duration(ytm: float, maturity_years: float) -> float:
    """Modified duration, in years, of a semi-annual par bond.

    Closed form: Macaulay periods ``(1+y)/y * (1 - (1+y)^(-N))``, divided by the frequency
    and by ``1+y``. A central 1 bp bump of the same bond must agree within 0.05 years
    (the gap is convexity).
    """
    frequency = 2
    periodic = ytm / frequency
    periods = round(maturity_years * frequency)
    if periods < 1 or periodic <= 0.0:
        return float("nan")
    mac_periods = (1.0 + periodic) / periodic * (1.0 - (1.0 + periodic) ** (-periods))
    return (mac_periods / frequency) / (1.0 + periodic)


def assert_duration_formula() -> None:
    """Known-answer: 30-year 6% semi-annual par duration, and a 1 bp bump.

    Closed form: ``(1.03/0.03) * (1 - 1.03**(-60)) / 2 / 1.03`` = 13.837782 years.
    The 1 bp central price bump must agree within 1e-4 years (the gap is convexity).
    """
    analytical = mod_duration(0.06, 30.0)
    if not math.isclose(analytical, 13.837781833, rel_tol=0.0, abs_tol=1e-9):
        msg = f"par duration formula returned {analytical}"
        raise RuntimeError(msg)
    bump = 0.0001
    down = _par_price(0.06 - bump, 30.0)
    up = _par_price(0.06 + bump, 30.0)
    effective = (down - up) / (2.0 * bump) / 100.0
    if abs(effective - analytical) > 1e-4:
        msg = f"duration bump {effective} disagrees with {analytical}"
        raise RuntimeError(msg)


def _par_price(ytm: float, maturity_years: float) -> float:
    """Dirty price per 100 face of a semi-annual coupon bond struck at a 6% coupon."""
    frequency = 2
    coupon = 0.06 / frequency * 100.0
    periodic = ytm / frequency
    periods = round(maturity_years * frequency)
    discounts = (1.0 + periodic) ** (-np.arange(1, periods + 1))
    flows = np.full(periods, coupon)
    flows[-1] += 100.0
    return float(np.dot(flows, discounts))


def load_published() -> tuple[list[Pair], dict[str, object], dict[str, object]]:
    """Load the four studies' pair lists and compare their identities."""
    claude = json.loads((HERE.parent / "claude" / "results.json").read_text())
    grok = json.loads((HERE.parent / "grok" / "results.json").read_text())
    gemini = json.loads((HERE.parent / "gemini" / "results.json").read_text())
    codex = json.loads((HERE.parent / "codex" / "results.json").read_text())
    entry: dict[tuple[str, str, str, int], str] = {}
    claude_gross: dict[tuple[str, str, str, int], float] = {}
    for row in claude["pairs_table"]:
        key = (str(row["date"]), str(row["f"]), str(row["g"]), int(row["direction"]))
        entry[key] = str(row["entry_session"])
        claude_gross[key] = float(row["gross_bp"])
    gemini_entry: dict[tuple[str, str, str, int], str] = {}
    gemini_gross: dict[tuple[str, str, str, int], float] = {}
    for row in gemini["h1_pairs"]:
        key = (str(row["date"]), str(row["f_root"]), str(row["g_root"]), int(row["direction"]))
        gemini_entry[key] = str(row["prev_session"])
        gemini_gross[key] = float(row["gross_bp"])
    grok_rows = []
    for row in grok["pairs"]:
        key = (str(row["day"]), str(row["future"]), str(row["hedge"]), int(row["direction"]))
        grok_rows.append((key, row))
    codex_keys: set[tuple[str, str, str, int]] = set()
    for row in codex["h1"]["development"]["daily"] + codex["h1"]["validation"]["daily"]:
        for pos in row["positions"]:
            codex_keys.add(
                (
                    str(row["date"]),
                    str(pos["purchased_future"]),
                    str(pos["hedge_future"]),
                    int(pos["direction"]),
                )
            )
    grok_keys = {key for key, _ in grok_rows}
    identity = {
        "n_claude": len(entry),
        "n_grok": len(grok_keys),
        "n_gemini": len(gemini_entry),
        "n_codex_positions": len(codex_keys),
        "keys_only_grok": len(grok_keys - set(entry)),
        "keys_only_claude": len(set(entry) - grok_keys),
        "keys_only_gemini": len(set(gemini_entry) - grok_keys),
        "keys_only_codex": len(codex_keys - grok_keys),
        "entry_claude_vs_gemini": sum(
            1 for key, value in entry.items() if gemini_entry.get(key) != value
        ),
        "max_abs_gross_grok_vs_claude": _max_abs(grok_rows, claude_gross),
        "max_abs_gross_grok_vs_gemini": _max_abs(grok_rows, gemini_gross),
        "max_abs_overnight_grok_vs_claude": _max_abs_field(
            grok_rows,
            claude["pairs_table"],
            "overnight_gross_bp",
            "overnight_bp",
            other_f="f",
            other_g="g",
        ),
    }
    timing_rows: dict[str, list[tuple[float, float, float, float]]] = {
        "development": [],
        "validation": [],
    }
    for key, row in grok_rows:
        window = str(row["window"])
        if window not in timing_rows or key not in entry:
            continue
        timing_rows[window].append(
            (
                float(row["gross_bp"]),
                float(row["net_bp"]),
                float(row["overnight_gross_bp"]),
                float(row["intraday_gross_bp"]),
            )
        )
    pairs = [
        Pair(
            date=as_date(key[0]),
            entry=as_date(entry[key]),
            window=str(row["window"]),
            future=key[1],
            hedge=key[2],
            direction=int(key[3]),
            exit_hm=parse_hm(str(row["close"])),
            gross_bp=float(row["gross_bp"]),
            net_bp=float(row["net_bp"]),
        )
        for key, row in grok_rows
        if key in entry
    ]
    return pairs, identity, _timing_summary(timing_rows)


def _max_abs(
    grok_rows: list[tuple[tuple[str, str, str, int], dict[str, object]]],
    other: dict[tuple[str, str, str, int], float],
) -> float:
    gaps = [abs(float(row["gross_bp"]) - other[key]) for key, row in grok_rows if key in other]
    return float(max(gaps)) if gaps else float("nan")


def _max_abs_field(
    grok_rows: list[tuple[tuple[str, str, str, int], dict[str, object]]],
    other_rows: list[dict[str, object]],
    grok_field: str,
    other_field: str,
    *,
    other_f: str,
    other_g: str,
) -> float:
    """Max absolute gap on one shared field. Claude rounds; a few 1e-4 is that rounding."""
    other: dict[tuple[str, str, str, int], float] = {}
    for row in other_rows:
        key = (str(row["date"]), str(row[other_f]), str(row[other_g]), int(row["direction"]))
        other[key] = float(row[other_field])
    gaps = [abs(float(row[grok_field]) - other[key]) for key, row in grok_rows if key in other]
    return float(max(gaps)) if gaps else float("nan")


def _timing_summary(
    rows: dict[str, list[tuple[float, float, float, float]]],
) -> dict[str, object]:
    """Overnight and intraday gross on the pairs the studies share.

    Cost is charged entirely against the intraday part, which is the harder reading of a
    trade whose overnight leg the pre-registration said might be empty.
    """
    out: dict[str, object] = {}
    for window, block in rows.items():
        if not block:
            continue
        gross = np.array([item[0] for item in block])
        net = np.array([item[1] for item in block])
        overnight = np.array([item[2] for item in block])
        intraday = np.array([item[3] for item in block])
        cost = gross - net
        mean_gross = float(gross.mean())
        out[window] = {
            "n": len(block),
            "mean_gross_bp": mean_gross,
            "mean_net_bp": float(net.mean()),
            "mean_overnight_gross_bp": float(overnight.mean()),
            "mean_intraday_gross_bp": float(intraday.mean()),
            "mean_intraday_after_full_cost_bp": float((intraday - cost).mean()),
            "overnight_share_of_mean_gross": (
                float(overnight.mean() / mean_gross) if mean_gross != 0.0 else float("nan")
            ),
        }
    return out


def load_ops(windows: dict[str, tuple[dt.date, dt.date]]) -> tuple[pd.DataFrame, dict[str, object]]:
    """Coupon and non-coupon operation rows, plus a hygiene report. No amounts are returned."""
    raw = ops1.fed_tsy_ops()
    direction_field = raw["operationDirection"].map({"P": 1, "S": -1})
    type_direction = raw["operationType"].map(COUPON)
    disagree = int(((type_direction.notna()) & (type_direction != direction_field)).sum())
    dates = pd.to_datetime(raw["operationDate"], errors="coerce")
    starts = pd.to_datetime(raw["maturityRangeStart"], errors="coerce")
    ends = pd.to_datetime(raw["maturityRangeEnd"], errors="coerce")
    accepted = pd.to_numeric(raw["totalParAmtAccepted"], errors="coerce")
    submitted = pd.to_numeric(raw["totalParAmtSubmitted"], errors="coerce")
    coupon = type_direction.notna()
    hygiene: dict[str, object] = {
        "rows": len(raw),
        "duplicate_operation_id": int(raw["operationId"].duplicated().sum()),
        "direction_type_disagreements": disagree,
        "unparsed_operation_date": int(dates.isna().sum()),
        "unparsed_maturity": int((starts.isna() | ends.isna()).sum()),
        "maturity_start_after_end": int((starts > ends).sum()),
        "accepted_above_submitted": int((accepted > submitted + 1.0).sum()),
        "nonpositive_accepted": int((accepted <= 0).sum()),
        "types": {str(k): int(v) for k, v in raw["operationType"].value_counts().items()},
    }
    frame = pd.DataFrame(
        {
            "op_id": raw["operationId"].astype(str),
            "date": dates.dt.date,
            "start": starts.dt.date,
            "end": ends.dt.date,
            "accepted": accepted,
            "direction": type_direction,
            "close_hm": raw["closeTime"].map(lambda text: parse_hm(str(text))),
            "release": raw["releaseTime"].astype(str),
            "coupon": coupon.to_numpy(),
        }
    )
    weekday = dates.dt.day_of_week
    hygiene["weekend_rows"] = int(((weekday >= 5) & dates.notna()).sum())
    span_years = (ends - starts).dt.days / 365.25
    hygiene["range_shorter_than_30d"] = int((span_years < 30 / 365.25).fillna(False).sum())
    hygiene["range_longer_than_40y"] = int((span_years > 40).fillna(False).sum())
    start_lag = (starts - dates).dt.days / 365.25
    end_lag = (ends - dates).dt.days / 365.25
    hygiene["coupon_start_before_operation"] = int((coupon & (start_lag < 0)).sum())
    hygiene["coupon_end_beyond_40y"] = int((coupon & (end_lag > 40)).sum())
    close_ok = frame["close_hm"].between(7 * 60, 17 * 60)
    hygiene["close_outside_07_17"] = int((~close_ok).sum())
    release_class = _release_class(frame)
    hygiene["release_time_class"] = release_class
    in_sample = frame["date"].map(lambda day: _window_name(day, windows) is not None)
    eligible = frame["coupon"] & in_sample & (frame["accepted"] >= MIN_PAR)
    hygiene["eligible_coupon_rows"] = int(eligible.sum())
    hygiene["eligible_coupon_days"] = int(frame.loc[eligible, "date"].nunique())
    small = frame["coupon"] & in_sample & (frame["accepted"] < MIN_PAR)
    hygiene["in_sample_coupon_below_100m"] = int(small.sum())
    # Fable noted test-size operations that clear USD 100 million. Count only.
    test_band = frame["coupon"] & in_sample & frame["accepted"].between(MIN_PAR, 250_000_000.0)
    by_year = (
        frame.loc[test_band].groupby(frame.loc[test_band, "date"].map(lambda day: day.year)).size()
    )
    hygiene["coupon_rows_accepted_100m_to_250m_by_year"] = {
        str(k): int(v) for k, v in by_year.items()
    }
    kept = frame.loc[eligible].copy()
    return kept, hygiene


def _release_class(frame: pd.DataFrame) -> dict[str, int]:
    """Classify ``releaseTime`` as clock-only, date-prefixed, or blank. Counts only."""
    text = frame["release"].str.strip()
    clock = text.str.fullmatch(r"\d{2}:\d{2}(:\d{2})?")
    dated = text.str.contains(r"\d{4}-\d{2}-\d{2}", regex=True)
    return {
        "clock_only": int(clock.fillna(False).sum()),
        "contains_a_date": int(dated.fillna(False).sum()),
        "blank": int(text.eq("").sum() + text.eq("nan").sum()),
    }


def _window_name(day: dt.date, windows: dict[str, tuple[dt.date, dt.date]]) -> str | None:
    for name in ("development", "validation"):
        start, end = windows[name]
        if start <= day <= end:
            return name
    return None


def load_rolls_and_sessions() -> tuple[pd.DataFrame, list[dt.date], dict[str, object]]:
    """Front map, the session calendar, and session-boundary flags."""
    rolls = ops1.rolls()
    rolls = rolls[rolls["root"].isin(ROOTS) & rolls["front_id"].notna()].copy()
    rolls["session"] = pd.to_datetime(rolls["session_date"]).dt.date
    rolls["key"] = (
        rolls["front_symbol"].astype(str) + "#" + rolls["front_id"].map(lambda x: str(int(x)))
    )
    second = rolls["second_id"].notna()
    rolls["second_key"] = ""
    rolls.loc[second, "second_key"] = (
        rolls.loc[second, "second_symbol"].astype(str)
        + "#"
        + rolls.loc[second, "second_id"].map(lambda x: str(int(x)))
    )
    sessions = ops1.sessions()
    sessions["session"] = pd.to_datetime(sessions["session_date"]).dt.date
    last = pd.to_datetime(sessions["last_bar_ny"])
    sessions["last_hm"] = last.dt.hour * 60 + last.dt.minute
    calendar = sorted(sessions["session"].tolist())
    half = sessions[sessions["last_hm"] < 15 * 60]
    flags = {
        "sessions": len(calendar),
        "half_days_last_bar_before_15": len(half),
        "half_day_share": float(len(half) / len(calendar)) if calendar else float("nan"),
        "has_last_hour_false": int((~sessions["has_last_hour"].astype(bool)).sum()),
    }
    kept = sessions[
        (sessions["session"] >= dt.date(2010, 6, 1)) & (sessions["session"] <= SAMPLE_END)
    ]
    flags["sample_half_days"] = int((kept["last_hm"] < 15 * 60).sum())
    return rolls, calendar, flags


def load_contracts(
    rolls: pd.DataFrame,
) -> tuple[dict[str, dt.date], dict[str, float], dict[str, object]]:
    """Delivery month and tick by ``symbol#id``. Tick conflicts are counted, not printed."""
    instruments = ops1.instruments()
    instruments = instruments[
        instruments["root"].isin(ROOTS) & (instruments["instrument_class"] == "F")
    ]
    keys = set(rolls["key"]).union(set(rolls["second_key"]) - {""})
    delivery: dict[str, dt.date] = {}
    tick: dict[str, float] = {}
    conflicts = 0
    missing = 0
    month_mismatch = 0
    for key in keys:
        symbol, id_text = key.split("#")
        rows = instruments[
            (instruments["raw_symbol"] == symbol) & (instruments["instrument_id"] == int(id_text))
        ]
        if len(rows) == 0:
            missing += 1
            continue
        ticks = rows["min_price_increment"].astype(float).unique()
        if len(ticks) != 1:
            conflicts += 1
        expiry = pd.Timestamp(rows["expiration"].iloc[0])
        month = MONTH_CODES.index(symbol[-2]) + 1
        if int(expiry.month) != month:
            month_mismatch += 1
        delivery[key] = dt.date(int(expiry.year), month, 1)
        tick[key] = float(ticks[0])
    report = {
        "contracts": len(delivery),
        "missing_instrument_rows": missing,
        "tick_conflicts_same_id_symbol": conflicts,
        "expiration_month_vs_symbol": month_mismatch,
    }
    return delivery, tick, report


def sector_and_hedge(
    ops: pd.DataFrame,
    rolls: pd.DataFrame,
    delivery: dict[str, dt.date],
) -> tuple[pd.DataFrame, dict[dt.date, dict[str, float]]]:
    """Rebuild the registered map and the share of each basket inside that day's ranges."""
    front = {
        (str(root), day): key
        for root, day, key in zip(rolls["root"], rolls["session"], rolls["key"], strict=True)
    }
    by_day: dict[dt.date, list[tuple[dt.date, dt.date, int, int]]] = {}
    for row in ops.itertuples(index=False):
        by_day.setdefault(row.date, []).append(
            (row.start, row.end, int(row.direction), int(row.close_hm))
        )
    records: list[dict[str, object]] = []
    overlap: dict[dt.date, dict[str, float]] = {}
    for day, rows in by_day.items():
        sectors: dict[str, dt.date] = {}
        basket: dict[str, tuple[dt.date, dt.date]] = {}
        for root in ROOTS:
            if root == "TN" and day < TN_START:
                continue
            key = front.get((root, day))
            if key is None or key not in delivery:
                continue
            start = add_months(delivery[key], MIN_MONTHS[root])
            end = add_months(delivery[key], BASKET_END_MONTHS[root])
            sectors[root] = start
            basket[root] = (start, end)
        ranges = [(start, end) for start, end, _, _ in rows]
        overlap[day] = {root: _interval_share(basket[root], ranges) for root in basket}
        covered: dict[str, list[int]] = {}
        closes: dict[str, list[int]] = {}
        for start, end, direction, close_hm in rows:
            for root, maturity in sectors.items():
                if start <= maturity <= end:
                    covered.setdefault(root, []).append(direction)
                    closes.setdefault(root, []).append(close_hm)
        uncovered = [root for root in sectors if root not in covered]
        for root, directions in covered.items():
            if len(set(directions)) != 1:
                continue
            hedge = _nearest(root, uncovered)
            if hedge is None:
                continue
            records.append(
                {
                    "date": day,
                    "future": root,
                    "hedge": hedge,
                    "direction": directions[0],
                    "exit_hm": max(closes[root]),
                    "hedge_overlap": overlap[day][hedge],
                    "future_overlap": overlap[day][root],
                }
            )
    return pd.DataFrame.from_records(records), overlap


def _interval_share(
    basket: tuple[dt.date, dt.date], ranges: list[tuple[dt.date, dt.date]]
) -> float:
    """Share of the inclusive basket span that sits inside the union of ranges."""
    start, end = basket
    span = end.toordinal() - start.toordinal()
    if span <= 0:
        return float("nan")
    clipped: list[tuple[int, int]] = []
    for lo, hi in ranges:
        left = max(lo.toordinal(), start.toordinal())
        right = min(hi.toordinal(), end.toordinal())
        if left <= right:
            clipped.append((left, right))
    if not clipped:
        return 0.0
    clipped.sort()
    covered = 0
    cur_lo, cur_hi = clipped[0]
    for left, right in clipped[1:]:
        if left <= cur_hi + 1:
            cur_hi = max(cur_hi, right)
        else:
            covered += cur_hi - cur_lo + 1
            cur_lo, cur_hi = left, right
    covered += cur_hi - cur_lo + 1
    return covered / (span + 1)


def _nearest(root: str, candidates: list[str]) -> str | None:
    if not candidates:
        return None
    ordered = sorted(
        candidates,
        key=lambda other: (abs(MIN_MONTHS[other] - MIN_MONTHS[root]), MIN_MONTHS[other]),
    )
    return ordered[0]


def compare_map(pairs: list[Pair], rebuilt: pd.DataFrame) -> dict[str, object]:
    """Count published pairs the rebuilt map does not reproduce."""
    published = {(p.date, p.future, p.hedge, p.direction, p.exit_hm) for p in pairs}
    fresh = {
        (row.date, row.future, row.hedge, int(row.direction), int(row.exit_hm))
        for row in rebuilt.itertuples(index=False)
    }
    extra = sorted(fresh - published)
    missing = sorted(published - fresh)
    return {
        "published": len(published),
        "rebuilt": len(fresh),
        "only_published": len(missing),
        "only_rebuilt": len(extra),
        "only_rebuilt_keys": [_pair_key(item) for item in extra],
        "only_published_keys": [_pair_key(item) for item in missing],
    }


def _pair_key(item: tuple[dt.date, str, str, int, int]) -> dict[str, object]:
    """Date, roots, direction and exit clock. No prices."""
    day, future, hedge, direction, exit_hm = item
    hour, minute = divmod(exit_hm, 60)
    return {
        "date": day.isoformat(),
        "future": future,
        "hedge": hedge,
        "direction": direction,
        "exit": f"{hour:02d}:{minute:02d}",
    }


type BarBook = dict[tuple[str, dt.date], pd.DataFrame]


def _bar_book(frame: pd.DataFrame) -> BarBook:
    """Index daytime bars by contract and session so each trade is a small lookup."""
    book: BarBook = {}
    for (key, session), part in frame.groupby(["key", "session"], sort=False):
        book[(str(key), pd.Timestamp(session).date())] = part
    return book


def bar_caches(
    rolls: pd.DataFrame,
    tick: dict[str, float],
    sessions_needed: set[dt.date],
) -> tuple[pd.DataFrame, BarBook, dict[str, object]]:
    """Marks, exit-window bars, clock medians and bar-quality counts for the six roots."""
    mark_frames: list[pd.DataFrame] = []
    window_frames: list[pd.DataFrame] = []
    quality: dict[str, object] = {}
    medians: list[pd.DataFrame] = []
    for root in ROOTS:
        raw = ops1.bars_1m(root)
        quality[root] = _bar_quality(raw, rolls, root, tick)
        ny = raw["ts"].dt.tz_convert(NY)
        hm = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
        ny_date = _date_array(ny.dt.date.to_numpy())
        session = _date_array(pd.to_datetime(raw["session_date"]).dt.date.to_numpy())
        key = raw["symbol"].astype(str) + "#" + raw["instrument_id"].map(lambda x: str(int(x)))
        tick_s = key.map(tick).astype(float)
        daytime_mismatch = int(((hm >= 8 * 60) & (hm < 15 * 60) & (ny_date != session)).sum())
        quality[root]["daytime_ny_date_ne_session"] = daytime_mismatch
        front_mask = raw["is_front"].to_numpy(dtype=bool) & (hm >= 8 * 60) & (hm < 15 * 60)
        medians.append(
            _clock_median(
                hm[front_mask],
                raw["volume"].to_numpy()[front_mask],
                raw["high"].to_numpy()[front_mask],
                raw["low"].to_numpy()[front_mask],
                tick_s.to_numpy()[front_mask],
                root=root,
            )
        )
        keep_session = np.fromiter(
            (day in sessions_needed for day in session), dtype=bool, count=len(session)
        )
        mask = keep_session & (hm >= 8 * 60) & (hm < 15 * 60) & (ny_date == session)
        slim = pd.DataFrame(
            {
                "key": key.to_numpy()[mask],
                "session": session[mask],
                "hm": hm[mask],
                "close": raw["close"].to_numpy()[mask],
                "high": raw["high"].to_numpy()[mask],
                "low": raw["low"].to_numpy()[mask],
                "volume": raw["volume"].to_numpy()[mask],
                "root": root,
            }
        )
        mark = slim[(slim["hm"] >= 14 * 60) & (slim["hm"] < 15 * 60)]
        mark = mark.sort_values("hm").groupby(["key", "session"], as_index=False).tail(1)
        mark_frames.append(mark)
        window_frames.append(slim)
        del raw
    marks = pd.concat(mark_frames, ignore_index=True)
    windows = pd.concat(window_frames, ignore_index=True)
    clock = pd.concat(medians, ignore_index=True)
    return marks, _bar_book(windows), {"by_root": quality, "clock": clock}


def _bar_quality(
    raw: pd.DataFrame, rolls: pd.DataFrame, root: str, tick: dict[str, float]
) -> dict[str, int]:
    dup = int(raw.duplicated(["instrument_id", "symbol", "ts"]).sum())
    high_low = int((raw["high"] < raw["low"]).sum())
    outside = int(((raw["close"] > raw["high"]) | (raw["close"] < raw["low"])).sum())
    zero_vol = int((raw["volume"] <= 0).sum())
    front_ids = raw.loc[raw["is_front"], ["session_date", "instrument_id"]].drop_duplicates()
    front_ids = front_ids.assign(session_date=pd.to_datetime(front_ids["session_date"]).dt.date)
    per_session = front_ids.groupby("session_date").size()
    not_one = int((per_session != 1).sum())
    roll_root = rolls.loc[rolls["root"] == root, ["session", "front_id"]].drop_duplicates()
    roll_root = roll_root.rename(columns={"session": "session_date"})
    merged = front_ids.merge(roll_root, on="session_date", how="inner")
    id_mismatch = int((merged["instrument_id"] != merged["front_id"]).sum())
    missing_tick = int(
        (
            ~(
                raw["symbol"].astype(str) + "#" + raw["instrument_id"].map(lambda x: str(int(x)))
            ).isin(tick)
        ).sum()
    )
    return {
        "rows": len(raw),
        "duplicate_ts": dup,
        "high_below_low": high_low,
        "close_outside_high_low": outside,
        "nonpositive_volume": zero_vol,
        "sessions_not_exactly_one_front": not_one,
        "is_front_id_ne_rolls": id_mismatch,
        "bars_missing_tick": missing_tick,
    }


def _clock_median(
    hm: np.ndarray,
    volume: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    tick_s: np.ndarray,
    *,
    root: str,
) -> pd.DataFrame:
    finite = np.isfinite(tick_s) & (tick_s > 0)
    frame = pd.DataFrame(
        {
            "hm": hm[finite],
            "volume": volume[finite],
            "range_ticks": (high[finite] - low[finite]) / tick_s[finite],
        }
    )
    grouped = frame.groupby("hm", as_index=False).agg(
        volume_median=("volume", "median"),
        range_ticks_median=("range_ticks", "median"),
        n=("volume", "size"),
    )
    return grouped.assign(root=root)


def price_pairs(
    pairs: list[Pair],
    rolls: pd.DataFrame,
    marks: pd.DataFrame,
    windows: BarBook,
    tick: dict[str, float],
    *,
    clock: pd.DataFrame,
) -> pd.DataFrame:
    """Reprice published pairs and attach 10-year yield changes, minute range and volume."""
    front = {
        (str(root), day): key
        for root, day, key in zip(rolls["root"], rolls["session"], rolls["key"], strict=True)
    }
    second = {
        (str(root), day): key
        for root, day, key in zip(rolls["root"], rolls["session"], rolls["second_key"], strict=True)
        if key
    }
    rolled = {
        (str(root), day): bool(flag)
        for root, day, flag in zip(rolls["root"], rolls["session"], rolls["rolled"], strict=True)
    }
    rows: list[dict[str, object]] = []
    mark_ix = marks.set_index(["key", "session"])
    for pair in pairs:
        f_key = front.get((pair.future, pair.date))
        g_key = front.get((pair.hedge, pair.date))
        zn_key = front.get(("ZN", pair.date))
        if f_key is None or g_key is None or zn_key is None:
            continue
        f_entry = _mark(mark_ix, f_key, pair.entry)
        g_entry = _mark(mark_ix, g_key, pair.entry)
        zn_entry = _mark(mark_ix, zn_key, pair.entry)
        f_exit = _exit_bar(windows, f_key, pair.date, pair.exit_hm)
        g_exit = _exit_bar(windows, g_key, pair.date, pair.exit_hm)
        zn_exit = _exit_bar(windows, zn_key, pair.date, pair.exit_hm)
        if any(item is None for item in (f_entry, g_entry, zn_entry, f_exit, g_exit, zn_exit)):
            continue
        assert f_entry is not None
        assert g_entry is not None
        assert zn_entry is not None
        assert f_exit is not None
        assert g_exit is not None
        assert zn_exit is not None
        gross = pair.direction * (
            _yield_bp(f_entry.close, f_exit.close, pair.future)
            - _yield_bp(g_entry.close, g_exit.close, pair.hedge)
        )
        f_mean5 = _mean_close(windows, f_key, pair.date, pair.exit_hm - 5, pair.exit_hm - 1)
        g_mean5 = _mean_close(windows, g_key, pair.date, pair.exit_hm - 5, pair.exit_hm - 1)
        gross_mean5 = None
        if f_mean5 is not None and g_mean5 is not None:
            gross_mean5 = pair.direction * (
                _yield_bp(f_entry.close, f_mean5, pair.future)
                - _yield_bp(g_entry.close, g_mean5, pair.hedge)
            )
        f_prev = _close_at(windows, f_key, pair.date, f_exit.hm - 1)
        g_prev = _close_at(windows, g_key, pair.date, g_exit.hm - 1)
        gross_prev = None
        if f_prev is not None and g_prev is not None:
            gross_prev = pair.direction * (
                _yield_bp(f_entry.close, f_prev, pair.future)
                - _yield_bp(g_entry.close, g_prev, pair.hedge)
            )
        entry_was_front = front.get((pair.future, pair.entry)) == f_key
        entry_was_second = second.get((pair.future, pair.entry)) == f_key
        hedge_was_front = front.get((pair.hedge, pair.entry)) == g_key
        rows.append(
            {
                "date": pair.date,
                "entry": pair.entry,
                "window": pair.window,
                "future": pair.future,
                "hedge": pair.hedge,
                "direction": pair.direction,
                "exit_hm": pair.exit_hm,
                "published_gross_bp": pair.gross_bp,
                "published_net_bp": pair.net_bp,
                "gross_bp": gross,
                "leg_f_bp": pair.direction * _yield_bp(f_entry.close, f_exit.close, pair.future),
                "leg_g_bp": -pair.direction * _yield_bp(g_entry.close, g_exit.close, pair.hedge),
                "dy10_bp": -_yield_bp(zn_entry.close, zn_exit.close, "ZN"),
                "gross_exit_mean5_bp": gross_mean5,
                "gross_one_minute_earlier_bp": gross_prev,
                "exit_exact": f_exit.hm == pair.exit_hm - 1 and g_exit.hm == pair.exit_hm - 1,
                "exit_hm_f": f_exit.hm,
                "entry_hm_f": f_entry.hm,
                "entry_not_1459": f_entry.hm != 14 * 60 + 59 or g_entry.hm != 14 * 60 + 59,
                "front_switched": (not entry_was_front) or (not hedge_was_front),
                "entry_contract_was_second": entry_was_second
                or second.get((pair.hedge, pair.entry)) == g_key,
                "rolled_flag_f": rolled.get((pair.future, pair.date), False),
                "rolled_flag_g": rolled.get((pair.hedge, pair.date), False),
                "f_key": f_key,
                "g_key": g_key,
                "exit_volume_f": f_exit.volume,
                "exit_range_ticks_f": _ticks(f_exit.high, f_exit.low, tick.get(f_key)),
                "exit_volume_g": g_exit.volume,
                "exit_range_ticks_g": _ticks(g_exit.high, g_exit.low, tick.get(g_key)),
                "entry_volume_f": f_entry.volume,
                "entry_range_ticks_f": _ticks(f_entry.high, f_entry.low, tick.get(f_key)),
                "zero_volume_exit": f_exit.volume <= 0 or g_exit.volume <= 0,
                "flat_exit": (f_exit.high == f_exit.low and f_exit.volume <= 1)
                or (g_exit.high == g_exit.low and g_exit.volume <= 1),
            }
        )
    priced = pd.DataFrame.from_records(rows)
    return _attach_clock(priced, clock)


@dataclass(frozen=True, slots=True, kw_only=True)
class BarPoint:
    """One bar's close, range and volume. The close stays in this process and is not written out."""

    hm: int
    close: float
    high: float
    low: float
    volume: float


def _mark(index: pd.DataFrame, key: str, session: dt.date) -> BarPoint | None:
    try:
        row = index.loc[(key, session)]
    except KeyError:
        return None
    if isinstance(row, pd.DataFrame):
        row = row.iloc[-1]
    return BarPoint(
        hm=int(row["hm"]),
        close=float(row["close"]),
        high=float(row["high"]),
        low=float(row["low"]),
        volume=float(row["volume"]),
    )


def _slice(windows: BarBook, key: str, session: dt.date) -> pd.DataFrame:
    block = windows.get((key, session))
    if block is None:
        return pd.DataFrame(columns=["hm", "close", "high", "low", "volume"])
    return block


def _exit_bar(windows: BarBook, key: str, session: dt.date, exit_hm: int) -> BarPoint | None:
    """Close of the last bar starting in the 15 minutes before the operation close."""
    block = _slice(windows, key, session)
    block = block[(block["hm"] <= exit_hm - 1) & (block["hm"] >= exit_hm - 15)]
    if block.empty:
        return None
    row = block.sort_values("hm").iloc[-1]
    return BarPoint(
        hm=int(row["hm"]),
        close=float(row["close"]),
        high=float(row["high"]),
        low=float(row["low"]),
        volume=float(row["volume"]),
    )


def _close_at(windows: BarBook, key: str, session: dt.date, hm: int) -> float | None:
    block = _slice(windows, key, session)
    block = block[block["hm"] == hm]
    if block.empty:
        return None
    return float(block["close"].iloc[-1])


def _mean_close(windows: BarBook, key: str, session: dt.date, lo: int, hi: int) -> float | None:
    block = _slice(windows, key, session)
    block = block[(block["hm"] >= lo) & (block["hm"] <= hi)]
    if len(block) < 3:
        return None
    return float(block["close"].mean())


def _yield_bp(entry: float, exit_px: float, root: str) -> float:
    """Yield-bp P&L of one unit long, using the study's fixed duration."""
    return 1e4 * (exit_px - entry) / entry / DURATION[root]


def _ticks(high: float, low: float, tick: float | None) -> float:
    if tick is None or tick <= 0:
        return float("nan")
    return (high - low) / tick


def _attach_clock(priced: pd.DataFrame, clock: pd.DataFrame) -> pd.DataFrame:
    """Ratio of the traded minute's range and volume to that root's same-clock median."""
    if priced.empty:
        return priced
    lookup = clock.set_index(["root", "hm"])

    def ratio(root: str, hm: int, value: float, column: str) -> float:
        try:
            base = float(lookup.loc[(root, hm), column])
        except KeyError:
            return float("nan")
        if base <= 0 or not math.isfinite(value):
            return float("nan")
        return value / base

    priced = priced.copy()
    priced["exit_range_ratio_f"] = [
        ratio(str(root), int(hm), float(value), "range_ticks_median")
        for root, hm, value in zip(
            priced["future"], priced["exit_hm_f"], priced["exit_range_ticks_f"], strict=True
        )
    ]
    priced["exit_volume_ratio_f"] = [
        ratio(str(root), int(hm), float(value), "volume_median")
        for root, hm, value in zip(
            priced["future"], priced["exit_hm_f"], priced["exit_volume_f"], strict=True
        )
    ]
    priced["entry_range_ratio_f"] = [
        ratio(str(root), int(hm), float(value), "range_ticks_median")
        for root, hm, value in zip(
            priced["future"], priced["entry_hm_f"], priced["entry_range_ticks_f"], strict=True
        )
    ]
    priced["entry_volume_ratio_f"] = [
        ratio(str(root), int(hm), float(value), "volume_median")
        for root, hm, value in zip(
            priced["future"], priced["entry_hm_f"], priced["entry_volume_f"], strict=True
        )
    ]
    return priced


def load_gsw() -> pd.DataFrame:
    """GSW par yields by observation date.

    The row used for a session is the latest observation date strictly before it.
    """
    frame = ops1.gsw().copy()
    frame["day"] = pd.to_datetime(frame["date"]).dt.date
    return frame.sort_values("day")


def par_yield_at(row: pd.Series, years: float) -> float:
    """Linear interpolation of coupon-equivalent par yield, in decimal, at ``years``."""
    lo = min(max(math.floor(years), 1), 30)
    hi = min(max(math.ceil(years), 1), 30)
    y_lo = float(row[f"SVENPY{lo:02d}"])
    y_hi = float(row[f"SVENPY{hi:02d}"])
    if not math.isfinite(y_lo) or not math.isfinite(y_hi):
        return float("nan")
    if lo == hi:
        return y_lo / 100.0
    weight = years - math.floor(years)
    return (y_lo * (1.0 - weight) + y_hi * weight) / 100.0


def attach_duration(priced: pd.DataFrame, gsw: pd.DataFrame) -> pd.DataFrame:
    """Fixed-versus-par duration ratio on the curve date before the entry session."""
    days = list(gsw["day"])
    out = priced.copy()
    ratios_f: list[float] = []
    ratios_g: list[float] = []
    above_6 = 0
    missing = 0
    for entry, future, hedge in zip(out["entry"], out["future"], out["hedge"], strict=True):
        row = _curve_before(gsw, days, entry)
        if row is None:
            missing += 1
            ratios_f.append(float("nan"))
            ratios_g.append(float("nan"))
            continue
        for root, sink in ((str(future), ratios_f), (str(hedge), ratios_g)):
            years = MIN_MONTHS[root] / 12.0
            ytm = par_yield_at(row, years)
            if math.isfinite(ytm) and ytm >= 0.06:
                above_6 += 1
                years = BASKET_END_MONTHS[root] / 12.0
                ytm = par_yield_at(row, years)
            duration = mod_duration(ytm, years)
            sink.append(duration / DURATION[root] if math.isfinite(duration) else float("nan"))
    out["ratio_f"] = ratios_f
    out["ratio_g"] = ratios_g
    out["duration_gap"] = out["ratio_f"] - out["ratio_g"]
    # Pair yield-bp from a parallel shift equal to the 10y change, if each leg's true
    # percentage duration is the par duration and the study divides by the fixed duration.
    out["implied_level_bp"] = -out["direction"] * out["duration_gap"] * out["dy10_bp"]
    out.attrs["duration_yield_at_or_above_6pct"] = above_6
    out.attrs["duration_missing_curve"] = missing
    return out


def _curve_before(gsw: pd.DataFrame, days: list[dt.date], session: dt.date) -> pd.Series | None:
    # days is sorted. The last observation strictly before the entry session.
    lo = 0
    hi = len(days)
    while lo < hi:
        mid = (lo + hi) // 2
        if days[mid] < session:
            lo = mid + 1
        else:
            hi = mid
    if lo == 0:
        return None
    return gsw.iloc[lo - 1]


def root_costs(priced: pd.DataFrame) -> tuple[dict[str, float] | None, float]:
    """Recover additive per-leg desk costs from published gross minus net. Not written out."""
    cost = priced["published_gross_bp"] - priced["published_net_bp"]
    index = {root: i for i, root in enumerate(ROOTS)}
    design: list[np.ndarray] = []
    target: list[float] = []
    for future, hedge, value in zip(priced["future"], priced["hedge"], cost, strict=True):
        row = np.zeros(len(ROOTS))
        row[index[str(future)]] = 1.0
        row[index[str(hedge)]] = 1.0
        design.append(row)
        target.append(float(value))
    matrix = np.vstack(design)
    coef, *_ = np.linalg.lstsq(matrix, np.asarray(target), rcond=None)
    fitted = matrix @ coef
    worst = float(np.max(np.abs(fitted - np.asarray(target))))
    if worst > 1e-6:
        return None, worst
    return {root: float(coef[i]) for i, root in enumerate(ROOTS)}, worst


def counterfactual(
    priced: pd.DataFrame,
    rebuilt: pd.DataFrame,
    overlap: dict[dt.date, dict[str, float]],
    rolls: pd.DataFrame,
    marks: pd.DataFrame,
    *,
    windows: BarBook,
    calendar: list[dt.date],
    costs: dict[str, float] | None,
) -> dict[str, object]:
    """Replace a hedge whose basket overlap exceeds 25% with the nearest basket-clean future.

    A pair with no clean hedge, or no mark, stays at its published result. The book mean
    therefore moves only where a hedge was actually replaced.
    """
    overlap_by_key = {
        (row.date, row.future): (float(row.hedge_overlap), float(row.future_overlap))
        for row in rebuilt.itertuples(index=False)
    }
    front = {
        (str(root), day): key
        for root, day, key in zip(rolls["root"], rolls["session"], rolls["key"], strict=True)
    }
    mark_ix = marks.set_index(["key", "session"])
    index = {day: i for i, day in enumerate(calendar)}
    replaced = 0
    unchanged = 0
    dropped = 0
    entry_moved = 0
    records: list[dict[str, object]] = []
    replaced_rows: list[dict[str, object]] = []
    for row in priced.itertuples(index=False):
        shares = overlap.get(row.date, {})
        hedge_share = shares.get(
            str(row.hedge), overlap_by_key.get((row.date, row.future), (math.nan, math.nan))[0]
        )
        published = {
            "date": row.date,
            "window": row.window,
            "gross_bp": float(row.published_gross_bp),
            "net_bp": float(row.published_net_bp),
            "replaced": False,
        }
        if not math.isfinite(hedge_share) or hedge_share < HEDGE_OVERLAP_DIRTY:
            unchanged += 1
            records.append(published)
            continue
        clean = [
            root
            for root, share in shares.items()
            if root != row.future and math.isfinite(share) and share < HEDGE_OVERLAP_CLEAN
        ]
        hedge = _nearest(str(row.future), clean)
        entry = None
        gross = None
        if hedge is not None:
            entry = _joint_entry(
                mark_ix,
                front,
                calendar,
                index,
                row.date,
                future=str(row.future),
                hedge=hedge,
                future_key=str(row.f_key),
            )
        if hedge is not None and entry is not None:
            if entry != row.entry:
                entry_moved += 1
            gross = _pair_gross(
                mark_ix,
                windows,
                front,
                row.date,
                entry,
                future=str(row.future),
                hedge=hedge,
                direction=int(row.direction),
                exit_hm=int(row.exit_hm),
                future_key=str(row.f_key),
            )
        if hedge is None or entry is None or gross is None:
            dropped += 1
            records.append(published)
            continue
        net = None if costs is None else gross - costs[str(row.future)] - costs[hedge]
        replaced += 1
        records.append(
            {
                "date": row.date,
                "window": row.window,
                "gross_bp": gross,
                "net_bp": net,
                "replaced": True,
            }
        )
        replaced_rows.append(
            {
                "window": row.window,
                "old_gross": float(row.published_gross_bp),
                "new_gross": float(gross),
                "old_net": float(row.published_net_bp),
                "new_net": float("nan") if net is None else float(net),
            }
        )
    frame = pd.DataFrame.from_records(records)
    report: dict[str, object] = {
        "rule": (
            "if the recorded hedge's deliverable basket overlaps the day's ranges by "
            "25% or more, use the nearest future whose basket overlap is under 10%; "
            "otherwise keep the pair. Pairs with no clean hedge stay at the published result"
        ),
        "replaced": replaced,
        "unchanged": unchanged,
        "dropped_no_clean_hedge_or_mark": dropped,
        "entry_session_changed": entry_moved,
        "by_window": {},
    }
    for window in ("development", "validation"):
        block = frame[frame["window"] == window]
        base = priced[priced["window"] == window]
        rep = [item for item in replaced_rows if item["window"] == window]
        report["by_window"][window] = {
            "n": len(block),
            "n_replaced": len(rep),
            "mean_gross_bp": _mean(block["gross_bp"]),
            "published_mean_gross_bp_same_window": _mean(base["published_gross_bp"]),
            "mean_net_bp": None if costs is None else _mean(block["net_bp"]),
            "published_mean_net_bp": _mean(base["published_net_bp"]),
            "replaced_mean_published_gross_bp": _mean_values(
                [float(item["old_gross"]) for item in rep]
            ),
            "replaced_mean_new_gross_bp": _mean_values([float(item["new_gross"]) for item in rep]),
            "replaced_mean_published_net_bp": _mean_values(
                [float(item["old_net"]) for item in rep]
            ),
            "replaced_mean_new_net_bp": None
            if costs is None
            else _mean_values([float(item["new_net"]) for item in rep]),
        }
    return report


def _joint_entry(
    mark_ix: pd.DataFrame,
    front: dict[tuple[str, dt.date], str],
    calendar: list[dt.date],
    index: dict[dt.date, int],
    day: dt.date,
    *,
    future: str,
    hedge: str,
    future_key: str,
) -> dt.date | None:
    hedge_key = front.get((hedge, day))
    if hedge_key is None or day not in index:
        return None
    for session in reversed(calendar[: index[day]]):
        if (
            _mark(mark_ix, future_key, session) is not None
            and _mark(mark_ix, hedge_key, session) is not None
        ):
            return session
    return None


def _pair_gross(
    mark_ix: pd.DataFrame,
    windows: BarBook,
    front: dict[tuple[str, dt.date], str],
    day: dt.date,
    entry: dt.date,
    *,
    future: str,
    hedge: str,
    direction: int,
    exit_hm: int,
    future_key: str,
) -> float | None:
    hedge_key = front.get((hedge, day))
    if hedge_key is None:
        return None
    f_entry = _mark(mark_ix, future_key, entry)
    g_entry = _mark(mark_ix, hedge_key, entry)
    f_exit = _exit_bar(windows, future_key, day, exit_hm)
    g_exit = _exit_bar(windows, hedge_key, day, exit_hm)
    if any(item is None for item in (f_entry, g_entry, f_exit, g_exit)):
        return None
    assert f_entry is not None
    assert g_entry is not None
    assert f_exit is not None
    assert g_exit is not None
    return direction * (
        _yield_bp(f_entry.close, f_exit.close, future)
        - _yield_bp(g_entry.close, g_exit.close, hedge)
    )


def _mean(series: pd.Series) -> float:
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    return _mean_values([float(value) for value in values])


def _mean_values(values: list[float]) -> float:
    array = np.asarray(values, dtype=float)
    finite = array[np.isfinite(array)]
    if finite.size == 0:
        return float("nan")
    return float(finite.mean())


def concentration(priced: pd.DataFrame, eligible: dict[str, list[dt.date]]) -> dict[str, object]:
    """Best day, best five days, best year, leave-one-year-out, and without the best 1%."""
    report: dict[str, object] = {}
    for window, days in eligible.items():
        block = priced[priced["window"] == window]
        daily = block.groupby("date")["published_net_bp"].sum()
        series = np.array([float(daily.get(day, 0.0)) for day in days])
        total = float(series.sum())
        order = np.argsort(series)
        best = series[order[-1]]
        best5 = float(series[order[-5:]].sum()) if series.size >= 5 else float(series.sum())
        by_year: dict[int, float] = {}
        for day, value in zip(days, series, strict=True):
            by_year[day.year] = by_year.get(day.year, 0.0) + float(value)
        best_year = max(by_year, key=lambda year: by_year[year])
        pair_year = block["date"].map(lambda day: day.year)
        loyo = {}
        for year in sorted(by_year):
            kept = np.array(
                [value for day, value in zip(days, series, strict=True) if day.year != year]
            )
            mean, stat, _lag = nw_t(kept)
            loyo[str(year)] = {
                "mean_daily_net_bp": mean,
                "nw_t": stat,
                "mean_pair_net_bp": _mean(block.loc[pair_year != year, "published_net_bp"]),
            }
        nets = np.sort(block["published_net_bp"].to_numpy(dtype=float))
        drop_n = max(1, math.ceil(0.01 * len(nets)))
        trimmed = nets[:-drop_n]
        mean_all, stat_all, lag = nw_t(series)
        without_best = np.delete(series, int(order[-1]))
        without_five = series[order[:-5]] if series.size > 5 else np.array([])
        mean_ex_best, t_ex_best, _ = nw_t(without_best)
        mean_ex_five, t_ex_five, _ = nw_t(without_five)
        report[window] = {
            "eligible_days": len(days),
            "days_with_a_pair": int(block["date"].nunique()),
            "total_net_bp": total,
            "mean_daily_net_bp": mean_all,
            "nw_t": stat_all,
            "nw_lag": lag,
            "best_day_share_of_net": best / total if total else float("nan"),
            "best_five_days_share_of_net": best5 / total if total else float("nan"),
            "best_year": int(best_year),
            "best_year_share_of_net": by_year[best_year] / total if total else float("nan"),
            "mean_daily_without_best_day": mean_ex_best,
            "nw_t_without_best_day": t_ex_best,
            "mean_daily_without_best_five": mean_ex_five,
            "nw_t_without_best_five": t_ex_five,
            "mean_pair_net_bp": float(nets.mean()) if len(nets) else float("nan"),
            "mean_pair_net_without_best_1pct_bp": float(trimmed.mean())
            if len(trimmed)
            else float("nan"),
            "best_1pct_pairs_dropped": drop_n,
            "leave_one_year_out": loyo,
            "net_by_year_bp": {str(year): value for year, value in sorted(by_year.items())},
        }
    return report


def level_report(priced: pd.DataFrame, eligible: dict[str, list[dt.date]]) -> dict[str, object]:
    """Beta of pair net on the same-window 10-year yield change, and the mean left after it."""
    report: dict[str, object] = {
        "duration_ratio_by_root": _ratio_table(priced),
        "yield_at_or_above_6pct_leg_reads": int(
            priced.attrs.get("duration_yield_at_or_above_6pct", 0)
        ),
        "missing_curve_rows": int(priced.attrs.get("duration_missing_curve", 0)),
        "by_window": {},
    }
    for window, days in eligible.items():
        block = priced[priced["window"] == window]
        fit = ols(
            block["published_net_bp"].to_numpy(dtype=float), block["dy10_bp"].to_numpy(dtype=float)
        )
        beta = fit["beta"]
        left = block["published_net_bp"] - beta * block["dy10_bp"]
        daily_left = left.groupby(block["date"]).sum()
        series = np.array([float(daily_left.get(day, 0.0)) for day in days])
        mean, stat, lag = nw_t(series)
        implied = ols(
            block["published_gross_bp"].to_numpy(dtype=float),
            block["implied_level_bp"].to_numpy(dtype=float),
        )
        ub = block[(block["future"] == "UB") & (block["hedge"] == "ZB")]
        other = block[~((block["future"] == "UB") & (block["hedge"] == "ZB"))]
        report["by_window"][window] = {
            "pair_ols_net_on_dy10": fit,
            "mean_net_left_bp": fit["mean_left"],
            "level_component_beta_times_mean_dy_bp": fit["beta"] * fit["mean_x"],
            "daily_mean_of_residual_net_bp": mean,
            "daily_nw_t_of_residual": stat,
            "daily_nw_lag": lag,
            "mean_implied_level_bp": _mean(block["implied_level_bp"]),
            "mean_gross_minus_implied_bp": _mean(
                block["published_gross_bp"] - block["implied_level_bp"]
            ),
            "ols_gross_on_implied_level": implied,
            "mean_signed_residual_dv01_usd": _mean(
                block["direction"] * 3000.0 * block["duration_gap"]
            ),
            "mean_abs_residual_dv01_usd": _mean(
                (block["direction"] * 3000.0 * block["duration_gap"]).abs()
            ),
            "mean_leg_f_bp": _mean(block["leg_f_bp"]),
            "mean_leg_g_bp": _mean(block["leg_g_bp"]),
            "ub_zb": _subset_level(ub),
            "not_ub_zb": _subset_level(other),
        }
    return report


def _ratio_table(priced: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Mean true/fixed duration ratio by root and window. One row per leg appearance."""
    rows = []
    for window, future, hedge, ratio_f, ratio_g in zip(
        priced["window"],
        priced["future"],
        priced["hedge"],
        priced["ratio_f"],
        priced["ratio_g"],
        strict=True,
    ):
        rows.append((window, future, float(ratio_f)))
        rows.append((window, hedge, float(ratio_g)))
    frame = pd.DataFrame(rows, columns=["window", "root", "ratio"])
    out: dict[str, dict[str, float]] = {}
    for (window, root), block in frame.groupby(["window", "root"]):
        out.setdefault(str(window), {})[str(root)] = float(block["ratio"].mean())
    return out


def _subset_level(block: pd.DataFrame) -> dict[str, float]:
    fit = ols(
        block["published_net_bp"].to_numpy(dtype=float), block["dy10_bp"].to_numpy(dtype=float)
    )
    return {
        "n": float(len(block)),
        "mean_net_bp": _mean(block["published_net_bp"]),
        "beta_on_dy10": fit["beta"],
        "mean_left_bp": fit["mean_left"],
        "r2": fit["r2"],
        "mean_dy10_bp": fit["mean_x"],
        "mean_duration_gap": _mean(block["duration_gap"]),
        "mean_implied_level_bp": _mean(block["implied_level_bp"]),
        "mean_leg_f_bp": _mean(block["leg_f_bp"]),
        "mean_leg_g_bp": _mean(block["leg_g_bp"]),
    }


def boundary_report(
    priced: pd.DataFrame, calendar: list[dt.date], half_days: set[dt.date]
) -> dict[str, object]:
    """Rolls, skipped sessions, half-day marks and exit fallbacks."""
    index = {day: i for i, day in enumerate(calendar)}
    gaps = []
    for day, entry in zip(priced["date"], priced["entry"], strict=True):
        if day in index and entry in index:
            gaps.append(index[day] - index[entry])
        else:
            gaps.append(-1)
    gap_s = np.asarray(gaps)
    switched = priced["front_switched"].to_numpy(dtype=bool)
    half_entry = np.asarray([day in half_days for day in priced["entry"]], dtype=bool)
    report: dict[str, object] = {"by_window": {}}
    for window in ("development", "validation"):
        mask = (priced["window"] == window).to_numpy()
        net = priced["published_net_bp"].to_numpy(dtype=float)
        report["by_window"][window] = {
            "n": int(mask.sum()),
            "session_gap_gt_1": int((mask & (gap_s > 1)).sum()),
            "session_gap_missing": int((mask & (gap_s < 0)).sum()),
            "mean_net_gap_gt_1_bp": _mean_mask(net, mask & (gap_s > 1)),
            "mean_net_gap_eq_1_bp": _mean_mask(net, mask & (gap_s == 1)),
            "front_switched_vs_entry_session": int((mask & switched).sum()),
            "front_switched_and_gap_eq_1": int((mask & switched & (gap_s == 1)).sum()),
            "front_switched_and_gap_gt_1": int((mask & switched & (gap_s > 1)).sum()),
            "mean_net_front_switched_bp": _mean_mask(net, mask & switched),
            "mean_net_no_switch_bp": _mean_mask(net, mask & ~switched),
            "mean_net_excluding_gap_gt_1_bp": _mean_mask(net, mask & (gap_s <= 1)),
            "entry_contract_was_second": int(
                (mask & priced["entry_contract_was_second"].to_numpy(dtype=bool)).sum()
            ),
            "entry_mark_not_1459": int(
                (mask & priced["entry_not_1459"].to_numpy(dtype=bool)).sum()
            ),
            "entry_on_half_day": int((mask & half_entry).sum()),
            "exit_used_fallback": int((mask & ~priced["exit_exact"].to_numpy(dtype=bool)).sum()),
            "rolled_flag_on_operation_day": int(
                (
                    mask & (priced["rolled_flag_f"] | priced["rolled_flag_g"]).to_numpy(dtype=bool)
                ).sum()
            ),
            "zero_volume_exit": int((mask & priced["zero_volume_exit"].to_numpy(dtype=bool)).sum()),
            "flat_low_volume_exit": int((mask & priced["flat_exit"].to_numpy(dtype=bool)).sum()),
            "mean_gross_bp": _mean_mask(priced["gross_bp"].to_numpy(dtype=float), mask),
            "mean_published_gross_bp": _mean_mask(
                priced["published_gross_bp"].to_numpy(dtype=float), mask
            ),
            "max_abs_gross_error_bp": float(
                np.max(
                    np.abs(priced.loc[mask, "gross_bp"] - priced.loc[mask, "published_gross_bp"])
                )
            )
            if mask.any()
            else float("nan"),
            "mean_gross_exit_mean5_bp": _mean_mask(
                priced["gross_exit_mean5_bp"].to_numpy(dtype=float), mask
            ),
            "mean_gross_one_minute_earlier_bp": _mean_mask(
                priced["gross_one_minute_earlier_bp"].to_numpy(dtype=float), mask
            ),
        }
    return report


def _mean_mask(values: np.ndarray, mask: np.ndarray) -> float:
    kept = values[mask]
    kept = kept[np.isfinite(kept)]
    if kept.size == 0:
        return float("nan")
    return float(kept.mean())


def minute_report(priced: pd.DataFrame) -> dict[str, object]:
    """Is the entry or exit minute wide or thin versus that root's same-clock median?"""
    report: dict[str, object] = {}
    for window in ("development", "validation"):
        block = priced[priced["window"] == window]
        report[window] = {
            "exit_range_ratio_median": _median(block["exit_range_ratio_f"]),
            "exit_range_ratio_p90": _quantile(block["exit_range_ratio_f"], 0.9),
            "exit_volume_ratio_median": _median(block["exit_volume_ratio_f"]),
            "exit_volume_ratio_p10": _quantile(block["exit_volume_ratio_f"], 0.1),
            "share_exit_range_ratio_above_2": _share_above(block["exit_range_ratio_f"], 2.0),
            "share_exit_volume_ratio_below_half": _share_below(block["exit_volume_ratio_f"], 0.5),
            "entry_range_ratio_median": _median(block["entry_range_ratio_f"]),
            "entry_volume_ratio_median": _median(block["entry_volume_ratio_f"]),
            "share_entry_volume_ratio_below_half": _share_below(block["entry_volume_ratio_f"], 0.5),
            "by_exit_clock": _by_clock(block),
        }
    return report


def _median(series: pd.Series) -> float:
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return float("nan")
    return float(np.median(values))


def _quantile(series: pd.Series, q: float) -> float:
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return float("nan")
    return float(np.quantile(values, q))


def _share_above(series: pd.Series, level: float) -> float:
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return float("nan")
    return float(np.mean(values > level))


def _share_below(series: pd.Series, level: float) -> float:
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return float("nan")
    return float(np.mean(values < level))


def _by_clock(block: pd.DataFrame) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for hm, rows in block.groupby("exit_hm"):
        hour, minute = divmod(int(hm), 60)
        out[f"{hour:02d}:{minute:02d}"] = {
            "n": float(len(rows)),
            "exit_range_ratio_median": _median(rows["exit_range_ratio_f"]),
            "exit_volume_ratio_median": _median(rows["exit_volume_ratio_f"]),
        }
    return out


def overlap_report(
    priced: pd.DataFrame, calendar: list[dt.date], eligible: dict[str, list[dt.date]]
) -> dict[str, object]:
    """Days shared with FOMC-1, EOM-1 and EQS-1, and the correlation on the joint set."""
    sessions = [day for day in calendar if dt.date(2010, 1, 1) <= day <= SAMPLE_END]
    index = {day: i for i, day in enumerate(sessions)}
    fomc_days, fomc_meetings = _fomc_days(index, sessions)
    eom_days, eom_months = _eom_days(index, sessions)
    eqs_days, eqs_months = _eqs_days(sessions)
    daily = priced.groupby("date").agg(net=("published_net_bp", "sum"), window=("window", "first"))
    report: dict[str, object] = {}
    for window, days in eligible.items():
        mask_days = [day for day in days if day in set(daily.index)]
        # Eligible days with no pair stay in the drop tests via a zero.
        net_map = {day: float(daily["net"].get(day, 0.0)) for day in days}
        report[window] = {
            "fomc": _drop_and_corr(days, net_map, fomc_days, fomc_meetings, "meeting"),
            "eom": _drop_and_corr(days, net_map, eom_days, eom_months, "month"),
            "eqs": _drop_and_corr(days, net_map, eqs_days, eqs_months, "month"),
            "multi_pair_days": _multi_pair(priced[priced["window"] == window]),
            "n_operation_days_in_fomc_hold": int(sum(1 for day in mask_days if day in fomc_days)),
            "n_operation_days_in_eom_hold": int(sum(1 for day in mask_days if day in eom_days)),
            "n_operation_days_in_eqs_hold": int(sum(1 for day in mask_days if day in eqs_days)),
        }
    report["definitions"] = {
        "fomc": (
            "FOMC-1 H1 holds ZN from 15:00 on T-2 to 15:00 on T+1. An OPS pair overlaps "
            "that hold when the operation date is T-1, T or T+1."
        ),
        "eom": (
            "EOM-1 holds ZN from 15:00 on E-3 to 15:00 on the last session E. An OPS pair "
            "overlaps when the operation date is E-2, E-1 or E."
        ),
        "eqs": (
            "EQS-1's open tranche runs from the entry month-end 15:00 to the exit "
            "month-end 15:00. An OPS pair overlaps when the operation date is strictly "
            "after the entry and on or before the exit. Daily EQS P&L is not in the "
            "published book, so the correlation is of group sums against the event net."
        ),
        "ops_with_itself": (
            "Days with two or more OPS pairs. Correlation is between the two pair nets "
            "on days with exactly two."
        ),
    }
    return report


def _fomc_days(
    index: dict[dt.date, int], sessions: list[dt.date]
) -> tuple[set[dt.date], list[tuple[dt.date, float, set[dt.date]]]]:
    path = SIGNALS / "FOMC-1" / "claude" / "events_h1.csv"
    frame = pd.read_csv(path)
    frame = frame[frame["window"].isin(["development", "validation"])]
    days: set[dt.date] = set()
    meetings = []
    for row in frame.itertuples(index=False):
        meeting = as_date(row.date)
        if meeting > SAMPLE_END or meeting not in index:
            continue
        i = index[meeting]
        window = {sessions[j] for j in (i - 1, i, i + 1) if 0 <= j < len(sessions)}
        days |= window
        meetings.append((meeting, float(row.net_bp), window))
    return days, meetings


def _eom_days(
    index: dict[dt.date, int], sessions: list[dt.date]
) -> tuple[set[dt.date], list[tuple[str, float, set[dt.date]]]]:
    path = SIGNALS / "EOM-1" / "claude" / "events_zn.csv"
    frame = pd.read_csv(path)
    frame = frame[frame["window"].isin(["development", "validation"])]
    days: set[dt.date] = set()
    months = []
    for row in frame.itertuples(index=False):
        if not math.isfinite(float(row.net_bp)):
            continue
        end = as_date(row.month_end)
        if end > SAMPLE_END or end not in index:
            continue
        i = index[end]
        window = {sessions[j] for j in (i - 2, i - 1, i) if j >= 0}
        days |= window
        months.append((str(row.month), float(row.net_bp), window))
    return days, months


def _eqs_days(
    sessions: list[dt.date],
) -> tuple[set[dt.date], list[tuple[str, float, set[dt.date]]]]:
    path = SIGNALS / "EQS-1" / "claude" / "events.csv"
    frame = pd.read_csv(path)
    frame = frame[frame["window"].isin(["development", "validation"])]
    frame = frame[pd.to_numeric(frame["q_units"], errors="coerce").fillna(0.0) > 0]
    days: set[dt.date] = set()
    months: list[tuple[str, float, set[dt.date]]] = []
    for row in frame.itertuples(index=False):
        entry = as_date(row.entry_session)
        exit_day = min(as_date(row.exit_session), SAMPLE_END)
        window = {day for day in sessions if entry < day <= exit_day}
        days |= window
        months.append((str(row.month), float(row.net_bp), window))
    return days, months


def _drop_and_corr(
    eligible_days: list[dt.date],
    net_map: dict[dt.date, float],
    overlap_days: set[dt.date],
    groups: list[tuple[object, float, set[dt.date]]],
    label: str,
) -> dict[str, object]:
    series = np.array([net_map[day] for day in eligible_days])
    keep = np.array([day not in overlap_days for day in eligible_days])
    mean_all, t_all, _ = nw_t(series)
    mean_ex, t_ex, _ = nw_t(series[keep])
    joint_ops = []
    joint_other = []
    for _key, other_net, window in groups:
        ops_net = sum(net_map[day] for day in window if day in net_map)
        if ops_net == 0.0 and not any(day in net_map and net_map[day] != 0.0 for day in window):
            continue
        # Keep groups that contain an OPS operation day with a pair, or a zero eligible day inside.
        if any(day in net_map for day in window):
            traded = sum(1 for day in window if day in net_map and net_map[day] != 0.0)
            if traded == 0:
                continue
            joint_ops.append(ops_net)
            joint_other.append(other_net)
    corr = float("nan")
    if len(joint_ops) >= 5 and float(np.std(joint_ops)) > 0 and float(np.std(joint_other)) > 0:
        corr = float(np.corrcoef(joint_ops, joint_other)[0, 1])
    on = [net_map[day] for day in eligible_days if day in overlap_days and net_map[day] != 0.0]
    off = [net_map[day] for day in eligible_days if day not in overlap_days and net_map[day] != 0.0]
    return {
        "overlap_definition": label,
        "mean_daily_net_bp": mean_all,
        "nw_t": t_all,
        "mean_daily_net_without_overlap_days_bp": mean_ex,
        "nw_t_without_overlap_days": t_ex,
        "share_of_net_on_overlap_days": _share_on(eligible_days, net_map, overlap_days),
        "mean_pair_day_net_on_overlap_bp": float(np.mean(on)) if on else float("nan"),
        "mean_pair_day_net_off_overlap_bp": float(np.mean(off)) if off else float("nan"),
        "n_joint_groups": len(joint_ops),
        "corr_group_pnl": corr,
    }


def _share_on(
    days: list[dt.date], net_map: dict[dt.date, float], overlap_days: set[dt.date]
) -> float:
    total = sum(net_map.values())
    if total == 0.0:
        return float("nan")
    part = sum(value for day, value in net_map.items() if day in overlap_days)
    return part / total


def _multi_pair(block: pd.DataFrame) -> dict[str, object]:
    counts = block.groupby("date").size()
    multi = set(counts[counts >= 2].index)
    nets = block["published_net_bp"]
    total = float(nets.sum())
    on_multi = float(block.loc[block["date"].isin(multi), "published_net_bp"].sum())
    both = []
    for _day, rows in block.groupby("date"):
        if len(rows) == 2:
            both.append(
                (float(rows["published_net_bp"].iloc[0]), float(rows["published_net_bp"].iloc[1]))
            )
    corr = float("nan")
    if len(both) >= 5:
        left = np.array([a for a, _ in both])
        right = np.array([b for _, b in both])
        if float(left.std()) > 0 and float(right.std()) > 0:
            corr = float(np.corrcoef(left, right)[0, 1])
    return {
        "days_with_two_or_more_pairs": len(multi),
        "share_of_net": on_multi / total if total else float("nan"),
        "n_days_with_exactly_two": len(both),
        "corr_of_the_two_pair_nets": corr,
    }


def hedge_overlap_summary(rebuilt: pd.DataFrame, priced: pd.DataFrame) -> dict[str, object]:
    """How often the recorded hedge's basket sits inside the day's purchase ranges."""
    merged = priced.merge(
        rebuilt[["date", "future", "hedge_overlap", "future_overlap"]],
        on=["date", "future"],
        how="left",
    )
    report: dict[str, object] = {}
    for window in ("development", "validation"):
        block = merged[merged["window"] == window]
        ub = block[(block["future"] == "UB") & (block["hedge"] == "ZB")]
        report[window] = {
            "n": len(block),
            "median_hedge_basket_overlap": _median(block["hedge_overlap"]),
            "share_hedge_overlap_above_25pct": _share_above(
                block["hedge_overlap"], HEDGE_OVERLAP_DIRTY
            ),
            "share_hedge_overlap_above_50pct": _share_above(block["hedge_overlap"], 0.50),
            "median_purchased_basket_overlap": _median(block["future_overlap"]),
            "ub_zb_n": len(ub),
            "ub_zb_median_hedge_overlap": _median(ub["hedge_overlap"]),
            "ub_zb_median_purchased_overlap": _median(ub["future_overlap"]),
            "mean_net_hedge_overlap_above_25_bp": _mean(
                block.loc[block["hedge_overlap"] >= HEDGE_OVERLAP_DIRTY, "published_net_bp"]
            ),
            "mean_net_hedge_overlap_below_25_bp": _mean(
                block.loc[block["hedge_overlap"] < HEDGE_OVERLAP_DIRTY, "published_net_bp"]
            ),
        }
    return report


def eligible_days(
    ops: pd.DataFrame, windows: dict[str, tuple[dt.date, dt.date]]
) -> dict[str, list[dt.date]]:
    """Operation days of size, including days that mapped to no pair (they count as zero)."""
    out: dict[str, list[dt.date]] = {}
    for name in ("development", "validation"):
        start, end = windows[name]
        days = sorted({day for day in ops["date"] if start <= day <= end})
        out[name] = days
    return out


def windows_from_manifest() -> dict[str, tuple[dt.date, dt.date]]:
    """Development and validation bounds from the extract manifest."""
    manifest = ops1.manifest()
    raw = manifest["windows"]
    return {
        name: (as_date(raw[name][0]), as_date(raw[name][1]))
        for name in ("development", "validation")
    }


def half_day_set() -> set[dt.date]:
    """Sessions whose last bar is before 15:00 New York."""
    sessions = ops1.sessions()
    last = pd.to_datetime(sessions["last_bar_ny"])
    hm = last.dt.hour * 60 + last.dt.minute
    days = pd.to_datetime(sessions["session_date"]).dt.date
    return {
        day
        for day, minute, flag in zip(days, hm, sessions["has_last_hour"], strict=True)
        if minute < 15 * 60 or not bool(flag)
    }


def json_ready(value: object) -> object:
    """Replace NaN and numpy scalars so the aggregate file is strict JSON."""
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_ready(item) for item in value]
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return None if not math.isfinite(number) else number
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return value


def main() -> None:
    """Run every check and write ``results.json`` next to this file."""
    assert_duration_formula()
    pairs, identity, timing = load_published()
    windows = windows_from_manifest()
    ops, hygiene = load_ops(windows)
    rolls, calendar, session_flags = load_rolls_and_sessions()
    delivery, tick, contract_report = load_contracts(rolls)
    rebuilt, overlap = sector_and_hedge(ops, rolls, delivery)
    map_report = compare_map(pairs, rebuilt)
    needed = {pair.date for pair in pairs} | {pair.entry for pair in pairs}
    marks, bar_windows, quality = bar_caches(rolls, tick, needed)
    priced = price_pairs(pairs, rolls, marks, bar_windows, tick, clock=quality["clock"])
    priced = attach_duration(priced, load_gsw())
    costs, cost_fit = root_costs(priced)
    days = eligible_days(ops, windows)
    payload: dict[str, object] = {
        "study": "OPS-1",
        "role": "grok_redteam",
        "n_published_pairs_priced": len(priced),
        "identity": identity,
        "published_timing": timing,
        "map_reproduction": map_report,
        "operation_hygiene": hygiene,
        "contracts": contract_report,
        "sessions": session_flags,
        "bar_quality": quality["by_root"],
        "duration_and_level": level_report(priced, days),
        "hedge_basket_overlap": hedge_overlap_summary(rebuilt, priced),
        "basket_clean_hedge": counterfactual(
            priced,
            rebuilt,
            overlap,
            rolls,
            marks,
            windows=bar_windows,
            calendar=calendar,
            costs=costs,
        ),
        "desk_cost_additive_max_abs_error_bp": cost_fit,
        "boundaries": boundary_report(priced, calendar, half_day_set()),
        "concentration": concentration(priced, days),
        "sleeve_overlap": overlap_report(priced, calendar, days),
        "minute_liquidity": minute_report(priced),
        "notes": {
            "duration": (
                "Par modified duration at the shortest deliverable when the GSW par yield "
                "is below 6 percent, else the long end of the basket. Curve row is the last "
                "observation date strictly before the entry session. Percentage futures "
                "duration is taken as that par duration; conversion factor and delivery "
                "option are not in the extract."
            ),
            "zn_basket": (
                "ZN basket used here is 6y6m to 10y. research/data_reports/gsw_curve.md "
                "says the upper end narrows starting with the September 2023 delivery, "
                "after this sample."
            ),
            "holdout": (
                "No holdout window was read. Sleeve files were filtered to development "
                "and validation before the overlap statistics."
            ),
            "costs": (
                "Per-root desk costs were inferred from published gross minus net and "
                "were not written. The private table was not opened."
            ),
        },
    }
    text = json.dumps(json_ready(payload), indent=2) + "\n"
    (HERE / "results.json").write_text(text)
    print(
        f"pairs {len(priced)} map_only_published {map_report['only_published']} wrote results.json"
    )


if __name__ == "__main__":
    main()
