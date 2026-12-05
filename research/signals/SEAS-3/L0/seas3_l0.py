"""SEAS-3 L0: the autumn-minus-spring Treasury cycle on the GSW curve, 1972-2009.

Pre-registration: ``research/signals/SEAS-3/L0/README.md`` (rule, samples and pass rule fixed
before this script ran). Reads ``feds200628.csv`` row by row and stops at the first row dated
2010-01-01 or later: no later curve row is ever parsed. Writes ``results.json`` beside this file.

Usage: uv run --locked python research/signals/SEAS-3/L0/seas3_l0.py [--curve PATH]
"""

import argparse
import csv
import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.gsw import zero_yield
from ustalpha.eval.desk_cost import nw_t

HERE = Path(__file__).resolve().parent
STOP = date(2010, 1, 1)  # no curve row on or after this date is parsed
FIRST_MONTH, LAST_MONTH = pd.Period("1972-01", "M"), pd.Period("2009-12", "M")
PARAMS = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")
KEEP = (*PARAMS, "SVENY07", "SVENY10", "SVENPY10")
DAYS_PER_YEAR = 365.25
BP = 1e4
SAMPLES = {
    "1972-2009": (1972, 2009),
    "1972-2003": (1972, 2003),
    "2004-2009": (2004, 2009),
    "2005-2009": (2005, 2009),
}
DECADES = {"1972-1979": (1972, 1979), "1980-1989": (1980, 1989), "1990-1999": (1990, 1999),
           "2000-2009": (2000, 2009)}  # fmt: skip


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """Long and short calendar months of a seasonal rule."""

    long: frozenset[int]
    short: frozenset[int]


RULES = {
    "H1 long Sep-Nov, short Mar-May": Rule(long=frozenset({9, 10, 11}), short=frozenset({3, 4, 5})),
    "shift earlier: long Aug-Oct, short Feb-Apr": Rule(
        long=frozenset({8, 9, 10}), short=frozenset({2, 3, 4})
    ),
    "placebo +3 months: long Dec-Feb, short Jun-Aug": Rule(
        long=frozenset({12, 1, 2}), short=frozenset({6, 7, 8})
    ),
}


def read_curve(path: Path) -> pd.DataFrame:
    """Parse curve rows dated before ``STOP``; stop reading at the first later row.

    Raises:
        ValueError: the header is missing a needed column or dates do not rise.
    """
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        header = next((r for r in reader if r and r[0].strip().upper() == "DATE"), None)
        if header is None:
            msg = f"no Date header in {path}"
            raise ValueError(msg)
        cols = {name.strip().upper(): i for i, name in enumerate(header)}
        if missing := set(KEEP) - set(cols):
            msg = f"missing columns {sorted(missing)}"
            raise ValueError(msg)
        last: date | None = None
        for raw in reader:
            day = date.fromisoformat(raw[0])
            if day >= STOP:
                break
            if last is not None and day <= last:
                msg = f"dates do not rise at {day}"
                raise ValueError(msg)
            last = day
            rows.append({"date": day} | {k: _num(raw[cols[k]]) for k in KEEP})
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    return frame


def _num(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return math.nan


def valid_days(curve: pd.DataFrame) -> pd.DataFrame:
    """Rows with all Svensson parameters (TAU2 may be absent when BETA3 is 0) and SVENY10."""
    p = curve.loc[:, list(PARAMS)]
    tau2_ok = p["TAU2"].notna() | (p["BETA3"] == 0)
    ok = p.drop(columns="TAU2").notna().all(axis=1) & tau2_ok & curve["SVENY10"].notna()
    out = curve.loc[ok].reset_index(drop=True)
    return out.assign(month=out["date"].dt.to_period("M"))


def y(row: pd.DataFrame, maturity: float) -> float:
    """Svensson zero yield (continuously compounded percent) of a one-row curve frame."""
    return float(zero_yield(row, maturity).iloc[0])


def par_bond_log_return(a: pd.DataFrame, b: pd.DataFrame, tau: float) -> float:
    """Log return of a 10-year semiannual par bond bought at curve ``a``, priced at curve ``b``."""
    coupon = float(a["SVENPY10"].iloc[0]) / 100
    times = np.arange(1, 21) / 2
    flows = np.full(20, coupon / 2)
    flows[-1] += 1
    price_a = sum(f * math.exp(-t * y(a, t) / 100) for t, f in zip(times, flows, strict=True))
    price_b = sum(
        f * math.exp(-(t - tau) * y(b, t - tau) / 100)
        for t, f in zip(times, flows, strict=True)
        if t > tau
    )
    return math.log(price_b / price_a)


def monthly_returns(days: pd.DataFrame, *, flat_last: int) -> pd.DataFrame:
    """One row per holding month: excess and raw log returns in bp of price.

    The hold of month m runs from the last valid day of m-1 to the last valid day of m, or, with
    ``flat_last`` = k > 0, to the (k+1)-th-to-last valid day of m (the last k days flat).
    """
    by_month = days.groupby("month", sort=True)
    last = by_month.tail(1).set_index("month")
    exit_rows = by_month.nth(-(flat_last + 1)).set_index("month") if flat_last else last
    out = []
    for month in pd.period_range(FIRST_MONTH, LAST_MONTH, freq="M"):
        a = last.loc[[month - 1]].reset_index()
        b = exit_rows.loc[[month]].reset_index()
        tau = (b["date"].iloc[0] - a["date"].iloc[0]).days / DAYS_PER_YEAR
        fin = tau * y(a, tau) / 100
        rec: dict[str, Any] = {
            "month": month,
            "entry": a["date"].iloc[0],
            "exit": b["date"].iloc[0],
            "tau": tau,
            "fin_bp": fin * BP,
        }
        for n in (10, 7):
            r = (n * y(a, n) - (n - tau) * y(b, n - tau)) / 100
            rec[f"raw{n}_bp"] = r * BP
            rec[f"xr{n}_bp"] = (r - fin) * BP
        rec["xpar10_bp"] = (par_bond_log_return(a, b, tau) - fin) * BP
        out.append(rec)
    frame = pd.DataFrame(out)
    return frame.assign(year=frame["month"].dt.year, cal=frame["month"].dt.month)


def strategy(frame: pd.DataFrame, col: str, rule: Rule) -> pd.DataFrame:
    """Monthly strategy return and the calendar-year contrast A_y (bp of price)."""
    sign = np.select(
        [frame["cal"].isin(rule.long), frame["cal"].isin(rule.short)], [1.0, -1.0], 0.0
    )
    return frame.assign(pos=sign, pnl=sign * frame[col])


def sample_stats(strat: pd.DataFrame, years: tuple[int, int]) -> dict[str, Any]:
    """Annual-contrast mean, t over years, per-active-month mean and NW t of the monthly series."""
    s = strat[strat["year"].between(*years)]
    annual = s.groupby("year")["pnl"].sum()
    active = s.loc[s["pos"] != 0, "pnl"]
    n = len(annual)
    sd = float(annual.std(ddof=1)) if n > 1 else math.nan
    long_leg = s.loc[s["pos"] > 0]
    short_leg = s.loc[s["pos"] < 0]
    return {
        "years": n,
        "active_months": len(active),
        "mean_annual_contrast_pbps": float(annual.mean()),
        "sd_annual_contrast_pbps": sd,
        "t_years": float(annual.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0 else math.nan,
        "mean_per_active_month_pbps": float(active.mean()),
        "nw_t_monthly": nw_t(s["pnl"].to_numpy()),
        "hit_rate_years": float((annual > 0).mean()),
        "long_months_mean_xr_pbps": float(long_leg["pnl"].mean()),
        "short_months_mean_xr_pbps": float(-short_leg["pnl"].mean()),
        "by_year_pbps": {int(k): round(float(v), 1) for k, v in annual.items()},
    }


def by_calendar_month(frame: pd.DataFrame, col: str, years: tuple[int, int]) -> dict[str, Any]:
    """Mean excess return by calendar month with its t over years."""
    s = frame[frame["year"].between(*years)]
    out: dict[str, Any] = {}
    for cal, g in s.groupby("cal"):
        v = g[col]
        out[f"{int(cal):02d}"] = {
            "mean_pbps": round(float(v.mean()), 1),
            "t": round(float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))), 2),
        }
    return out


def loo_t_range(strat: pd.DataFrame, years: tuple[int, int]) -> list[float]:
    """Smallest and largest t over years when each year is left out once."""
    annual = strat[strat["year"].between(*years)].groupby("year")["pnl"].sum()
    ts = []
    for yr in annual.index:
        v = annual.drop(yr)
        ts.append(float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))))
    return [round(min(ts), 2), round(max(ts), 2)]


def gate(primary: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The pre-registered pass rule (README section 3)."""
    p1 = (primary["1972-2003"]["mean_annual_contrast_pbps"] > 0
          and primary["1972-2003"]["t_years"] >= 1.5)  # fmt: skip
    p2 = primary["2004-2009"]["mean_annual_contrast_pbps"] > 0
    p3 = primary["2005-2009"]["mean_annual_contrast_pbps"] > 0
    return {"P1_1972_2003_mean_pos_and_t_ge_1p5": p1, "P2_2004_2009_mean_pos": p2,
            "P3_2005_2009_mean_pos": p3, "pass": p1 and p2 and p3}  # fmt: skip


def rounded(obj: Any) -> Any:
    """Round floats for the JSON file."""
    if isinstance(obj, float):
        return round(obj, 3)
    if isinstance(obj, dict):
        return {k: rounded(v) for k, v in obj.items()}
    if isinstance(obj, Iterable) and not isinstance(obj, str):
        return [rounded(v) for v in obj]
    return obj


def main(argv: list[str] | None = None) -> int:
    """Compute the L0 statistics and write ``results.json``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curve", type=Path, default=DATA_DIR / "curves" / "feds200628.csv")
    args = parser.parse_args(argv)
    curve = read_curve(args.curve)
    days = valid_days(curve)
    base = monthly_returns(days, flat_last=0)
    flat = monthly_returns(days, flat_last=3)
    marks = days.groupby("month").tail(1)
    marks = marks[marks["month"].between(FIRST_MONTH - 1, LAST_MONTH)]
    check = [
        abs(y(marks.iloc[[i]], 10) - float(marks["SVENY10"].iloc[i])) for i in range(len(marks))
    ]
    h1 = RULES["H1 long Sep-Nov, short Mar-May"]
    primary_strat = strategy(base, "xr10_bp", h1)
    primary = {k: sample_stats(primary_strat, v) for k, v in SAMPLES.items()}
    variants: dict[str, Any] = {}
    for name, frame, col in (
        ("month-end flat (last 3 valid days)", flat, "xr10_bp"),
        ("raw 10-year zero (no financing)", base, "raw10_bp"),
        ("7-year zero", base, "xr7_bp"),
        ("10-year par bond", base, "xpar10_bp"),
    ):
        st = strategy(frame, col, h1)
        variants[name] = {k: sample_stats(st, v) for k, v in SAMPLES.items()}
    for name, rule in RULES.items():
        if rule is not h1:
            st = strategy(base, "xr10_bp", rule)
            variants[name] = {k: sample_stats(st, v) for k, v in SAMPLES.items()}
    for v in variants.values():
        for s in v.values():
            s.pop("by_year_pbps")
    results = {
        "study": "SEAS-3 L0",
        "pre_registration": "research/signals/SEAS-3/L0/README.md",
        "units": "bp of price (log return x 1e4); 1 bp of yield ~ 10 bp of price (10-year zero)",
        "data": {
            "source": "Federal Reserve GSW curve (feds200628.csv), rows dated before 2010-01-01",
            "curve_rows_parsed": len(curve),
            "last_row_parsed": str(curve["date"].max().date()),
            "valid_days": len(days),
            "holding_months": len(base),
            "max_abs_diff_zero_yield10_vs_SVENY10_pct": max(check),
        },
        "primary_10y_zero_excess": primary,
        "gate": gate(primary),
        "by_calendar_month_xr10": {
            k: by_calendar_month(base, "xr10_bp", v) for k, v in SAMPLES.items()
        },
        "by_decade": {k: sample_stats(primary_strat, v) for k, v in DECADES.items()},
        "loo_t_range_1972_2003": loo_t_range(primary_strat, SAMPLES["1972-2003"]),
        "variants": variants,
        "monthly_sd_xr10_pbps": float(base["xr10_bp"].std(ddof=1)),
    }
    for s in results["by_decade"].values():
        s.pop("by_year_pbps")
    (HERE / "results.json").write_text(json.dumps(rounded(results), indent=1) + "\n")
    print(json.dumps(rounded({"primary": primary, "gate": results["gate"]}), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
