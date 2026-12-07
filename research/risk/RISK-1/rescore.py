"""Reproduce the RISK-1 duration comparison and the four saved-P&L risk diagnostics."""

import argparse
import json
import runpy
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from typing import NotRequired, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from ustalpha.config import REPO_ROOT
from ustalpha.data import store
from ustalpha.data.gsw import GSW_PATH, load_gsw_curve
from ustalpha.risk.dv01 import (
    futures_dv01_bp_series,
    futures_yield_change_bp,
    quote_relative_duration,
)
from ustalpha.risk.exposure import rolling_exposure
from ustalpha.risk.pca import (
    CurvePCA,
    daily_yield_changes_bp,
    factor_returns,
    position_exposures,
    rolling_pca,
)

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
FIXED = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
WINDOWS = ("development", "validation", "combined")
NET_COLUMNS = ["net_bp", "net_ex_pc1_bp", "net_ex_pc12_bp"]
BETA_COLUMNS = ["beta_pc1_only", "beta_pc1", "beta_pc2"]
POSITION_COLUMNS = ["position_pc1", "position_pc2"]
SOURCES = REPO_ROOT / "research/signals"
RUN_ID = "codex-risk1-20261206"
QAR = runpy.run_path(str(REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"))

# Record the actual bar close at or before the requested mark. Match dated instrument
# IDs and symbols, including the deferred outright for a same-contract roll step.
MARK_SQL = """
WITH dated_rolls AS (
    SELECT root, CAST(session_date AS DATE) AS day,
        front_id, front_symbol, second_id, second_symbol
    FROM rolls
    WHERE root = ANY(?) AND session_date >= DATE '2010-06-07' AND session_date < DATE '2023-01-01'
), deadlines AS (
    SELECT DISTINCT day, (day + TIME '15:00') AT TIME ZONE 'America/New_York' AS mark_at,
        true AS daily
    FROM dated_rolls
    UNION ALL
    SELECT CAST(mark_at AT TIME ZONE 'America/New_York' AS DATE), mark_at, false
    FROM ops_deadlines
), wanted AS (
    SELECT r.root, day, mark_at, daily, instrument_id, symbol, is_front
    FROM deadlines JOIN dated_rolls r USING (day)
    CROSS JOIN LATERAL (
        VALUES (r.front_id, r.front_symbol, true), (r.second_id, r.second_symbol, false)
    ) AS contracts(instrument_id, symbol, is_front)
    WHERE instrument_id IS NOT NULL AND (daily OR is_front)
)
SELECT w.root, w.mark_at, w.daily, w.is_front,
    concat(w.symbol, ':', CAST(w.instrument_id AS UBIGINT)) AS contract,
    arg_max(b.close, b.ts_event) AS close_px
FROM wanted w
JOIN norm_ohlcv_1m b ON b.root = w.root AND b.session_date = w.day
    AND b.instrument_id = w.instrument_id AND b.symbol = w.symbol
    AND b.ts_event >= w.mark_at - INTERVAL '1 minute' * (CASE WHEN daily THEN 60 ELSE 15 END)
    AND b.ts_event + INTERVAL '1 minute' <= w.mark_at
WHERE b.root = ANY(?) AND b.year BETWEEN 2010 AND 2022
    AND b.session_date >= DATE '2010-06-07' AND b.session_date < DATE '2023-01-01'
GROUP BY ALL ORDER BY mark_at, root, contract
"""
QUOTE_SQL = """
SELECT root, session_date, arg_max(close, ts) AS close_px
FROM rates_1m
WHERE root = ANY(?) AND year BETWEEN 2010 AND 2026
    AND session_date BETWEEN DATE '2010-01-01' AND DATE '2026-11-27'
    AND (root <> 'TN' OR session_date >= DATE '2016-01-11')
    AND hour(ts AT TIME ZONE 'America/New_York') = 14
    AND available_at <= (session_date + TIME '15:00') AT TIME ZONE 'America/New_York'
GROUP BY root, session_date ORDER BY root, session_date
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Study:
    source: Path
    holds: pd.DataFrame
    window: int
    minimum: int
    active_days: bool = False


class _Stats(TypedDict):
    n: int
    mean_bp: float | None
    nw_t: float | None
    nw_lag: int


class _PositionProjection(TypedDict):
    n: int
    mean: dict[str, float | None]
    mean_abs: dict[str, float | None]


class _Summary(TypedDict):
    saved_holds: int
    holds_with_matched_marks: int
    holds_with_factors: int
    holds_scored: int
    beta_mean: dict[str, float | None]
    beta_abs_mean: dict[str, float | None]
    variance_reduction: dict[str, float | None]
    raw_all: _Stats
    raw_matched: _Stats
    ex_pc1: _Stats
    ex_pc1_pc2: _Stats
    position_projection: NotRequired[_PositionProjection]


class _StudyResult(TypedDict):
    source: str
    source_sha256: str
    beta_window: int
    beta_minimum: int
    pnl_period: str
    h1: dict[str, _Summary]
    ordered_pairs: dict[str, dict[str, _Summary]]


def _at(dates: pd.Series, minutes: int | pd.Series = 900) -> pd.DatetimeIndex:
    local = pd.DatetimeIndex(pd.to_datetime(dates) + pd.to_timedelta(minutes, unit="min"))
    return local.tz_localize(NY).tz_convert("UTC")


def _holds(
    raw: pd.DataFrame, entry: str, exit_date: str, pnl: str, *, minutes: int | pd.Series = 900
) -> pd.DataFrame:
    holds = (
        raw.assign(entry_at=_at(raw[entry]), exit_at=_at(raw[exit_date], minutes))
        .loc[raw["window"].isin(WINDOWS[:2])]
        .rename(columns={pnl: "net_bp"})
        .set_index("exit_at")
        .sort_index(kind="stable")
    )
    if holds.empty or not np.isfinite(holds["net_bp"]).all():
        msg = f"Missing saved development or validation P&L for {pnl}"
        raise ValueError(msg)
    return holds


def _load_studies() -> dict[str, _Study]:
    fly = SOURCES / "FLY-1/claude/weeks.csv"
    ops = SOURCES / "OPS-1/gemini/results.json"
    pol = SOURCES / "POL-1/codex/results.json"
    mmom = SOURCES / "MMOM-1/codex/months.csv"
    weeks = pd.read_csv(
        fly, usecols=["window", "decision_date", "next_decision_date", "h1_net_bp", "h1_weight"]
    )
    pairs = pd.DataFrame(json.loads(ops.read_text(encoding="utf-8"))["h1_pairs"])
    hour = pd.to_timedelta(pairs["exit_time"] + ":00")
    periods = json.loads(pol.read_text(encoding="utf-8"))["H1_monthly"]
    pol_months = pd.DataFrame(
        [{**row, "window": key} for key in WINDOWS[:2] for row in periods[key]]
    )
    mmom_months = pd.read_csv(
        mmom,
        usecols=[
            "status",
            "window",
            "decision_session",
            "exit_session",
            "net_bp",
            *(f"{root}_weight" for root in ROOTS),
        ],
    )
    return {
        "FLY-1": _Study(
            source=fly,
            holds=_holds(weeks, "decision_date", "next_decision_date", "h1_net_bp"),
            window=104,
            minimum=26,
        ),
        "OPS-1": _Study(
            source=ops,
            holds=_holds(
                pairs.assign(pair=pairs["f_root"] + "/" + pairs["g_root"]),
                "prev_session",
                "date",
                "net_bp",
                minutes=hour.dt.total_seconds() / 60,
            ),
            window=120,
            minimum=24,
            active_days=True,
        ),
        "POL-1": _Study(
            source=pol,
            holds=_holds(pol_months, "entry_date", "exit_date", "desk_net_bp"),
            window=36,
            minimum=18,
        ),
        "MMOM-1": _Study(
            source=mmom,
            holds=_holds(
                mmom_months.loc[mmom_months["status"].eq("scored")],
                "decision_session",
                "exit_session",
                "net_bp",
            ),
            window=36,
            minimum=18,
        ),
    }


def _read_marks(ops_holds: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    requests = ops_holds.index.unique().to_frame(index=False, name="mark_at")
    with store.connect(panel_version="v2") as con:
        con.register("ops_deadlines", requests)
        marks = con.execute(MARK_SQL, [list(ROOTS), list(ROOTS)]).df()
        quotes = con.execute(QUOTE_SQL, [list(FIXED)]).df()
    return (
        marks.assign(mark_at=pd.to_datetime(marks["mark_at"], utc=True)).set_index("mark_at"),
        quotes.assign(session_date=pd.to_datetime(quotes["session_date"], utc=True)),
    )


def _close_windows(holds: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    rows = [
        daily.loc[(daily.index > start) & (daily.index <= end)].sum(skipna=False)
        if start in daily.index and end in daily.index
        else None
        for start, end in zip(holds["entry_at"], holds.index, strict=True)
    ]
    return pd.DataFrame(
        [row.to_numpy(float) if row is not None else np.full(len(ROOTS), np.nan) for row in rows],
        index=holds.index,
        columns=list(ROOTS),
    )


def _ops_windows(holds: pd.DataFrame, marks: pd.DataFrame, curve: pd.DataFrame) -> pd.DataFrame:
    entries = pd.DatetimeIndex(holds["entry_at"])
    entry_days = list(entries.tz_convert(NY).date)
    steps: dict[str, np.ndarray] = {}
    for root in ROOTS:
        tape = marks.loc[marks["root"].eq(root)]
        exit_rows = tape.loc[~tape["daily"]].reindex(holds.index)
        keys = pd.MultiIndex.from_arrays([entries, exit_rows["contract"]])
        initial_px = (
            tape.loc[tape["daily"]].set_index("contract", append=True)["close_px"].reindex(keys)
        )
        dv01 = futures_dv01_bp_series(root, entry_days, curve=curve)
        steps[root] = futures_yield_change_bp(initial_px, exit_rows["close_px"], dv01)
    return pd.DataFrame(steps, index=holds.index)


def _position_betas(
    name: str, holds: pd.DataFrame, tape: pd.DataFrame, curve: pd.DataFrame, pca: CurvePCA
) -> pd.DataFrame:
    entries = pd.DatetimeIndex(holds["entry_at"])
    entry_days = list(entries.tz_convert(NY).date)
    quotes = tape.reindex(entries)
    match name:
        case "FLY-1":
            weights = {
                "ZT": -holds["h1_weight"],
                "ZF": 2 * holds["h1_weight"],
                "ZN": -holds["h1_weight"],
            }
        case "POL-1":
            weights = {"ZT": -holds["w"], "ZN": holds["w"]}
        case "MMOM-1":
            weights = {root: holds[f"{root}_weight"] for root in ROOTS}
        case _:
            msg = f"No saved-position mapping for {name}"
            raise ValueError(msg)

    effective: dict[str, np.ndarray] = {root: np.zeros(len(entries)) for root in ROOTS}
    for root, weight in weights.items():
        dv01 = futures_dv01_bp_series(root, entry_days, curve=curve)
        scale = quote_relative_duration(quotes[root], dv01) / FIXED[root]
        effective[root] = np.where(weight.eq(0), 0, weight * scale)
    modeled = position_exposures(pd.DataFrame(effective, index=entries), pca)
    return modeled.set_axis(holds.index)


def _fit(holds: pd.DataFrame, study: _Study) -> pd.DataFrame:
    estimates = rolling_exposure(holds, window=study.window, min_observations=study.minimum)
    return pd.concat([holds, estimates], axis=1)


def _pnl_series(frame: pd.DataFrame, columns: list[str], daily: bool) -> pd.DataFrame:
    values = frame[columns]
    if daily:
        days = pd.DatetimeIndex(values.index).tz_convert(NY).date
        values = values.groupby(pd.to_datetime(days, utc=True)).sum()
    return values


def _finite(value: float) -> float | None:
    return float(value) if np.isfinite(value) else None


def _stats(series: pd.Series, *, daily: bool) -> _Stats:
    n = len(series)
    lag = max(int(QAR["nw_lags"](n)), 0 if daily else 2)
    return {
        "n": n,
        "mean_bp": _finite(float(series.mean())) if n else None,
        "nw_t": _finite(QAR["nw_t_mean"](series.to_numpy(float), lags=lag)),
        "nw_lag": lag,
    }


def _summarize(fit: pd.DataFrame, *, daily: bool) -> _Summary:
    scored = fit.dropna(subset=NET_COLUMNS)
    raw_all = _pnl_series(fit, ["net_bp"], daily)
    pnl = _pnl_series(scored, NET_COLUMNS, daily)
    variance = pnl.var()
    beta = scored[BETA_COLUMNS]
    variance_reduction = {
        key: _finite(1 - float(variance[column]) / float(variance["net_bp"]))
        if variance["net_bp"] > 0
        else None
        for key, column in zip(("pc1", "pc1_pc2"), NET_COLUMNS[1:], strict=True)
    }
    result: _Summary = {
        "saved_holds": len(fit),
        "holds_with_matched_marks": int(fit["matched_marks"].sum()),
        "holds_with_factors": int(fit[["pc1_bp", "pc2_bp"]].notna().all(axis=1).sum()),
        "holds_scored": len(scored),
        "beta_mean": {col: _finite(float(beta[col].mean())) for col in BETA_COLUMNS},
        "beta_abs_mean": {col: _finite(float(beta[col].abs().mean())) for col in BETA_COLUMNS},
        "variance_reduction": variance_reduction,
        "raw_all": _stats(raw_all["net_bp"], daily=daily),
        "raw_matched": _stats(pnl["net_bp"], daily=daily),
        "ex_pc1": _stats(pnl["net_ex_pc1_bp"], daily=daily),
        "ex_pc1_pc2": _stats(pnl["net_ex_pc12_bp"], daily=daily),
    }
    if "position_pc1" in fit:
        positioned = fit[POSITION_COLUMNS].dropna()
        result["position_projection"] = {
            "n": len(positioned),
            "mean": {key: _finite(float(positioned[key].mean())) for key in POSITION_COLUMNS},
            "mean_abs": {
                key: _finite(float(positioned[key].abs().mean())) for key in POSITION_COLUMNS
            },
        }
    return result


def _by_window(fit: pd.DataFrame, study: _Study) -> dict[str, _Summary]:
    return {
        win: _summarize(
            fit if win == "combined" else fit.loc[fit["window"].eq(win)], daily=study.active_days
        )
        for win in WINDOWS
    }


def _plot(name: str, fit: pd.DataFrame, study: _Study) -> None:
    scored = fit.dropna(subset=NET_COLUMNS)
    pnl = _pnl_series(scored, NET_COLUMNS, study.active_days).cumsum()
    beta = scored[BETA_COLUMNS[1:]].groupby(pd.DatetimeIndex(scored.index).normalize()).mean()
    fig = Figure(figsize=(9, 6), layout="constrained", facecolor="white")
    top, bottom = fig.subplots(2, 1, sharex=True, height_ratios=[1.3, 1.0])
    fig.suptitle(f"{name}  |  Curve exposure of saved H1 P&L", fontsize=15, x=0.055, ha="left")
    colors = ("#28394e", "#b65c33", "#007875")
    for col, color, label in zip(
        NET_COLUMNS, colors, ("Saved net", "Ex level", "Ex level and slope"), strict=True
    ):
        top.step(pnl.index, pnl[col], where="post", color=color, linewidth=1.5, label=label)
    for col, color, label in zip(
        BETA_COLUMNS[1:], colors[1:], ("PC1 level", "PC2 slope"), strict=True
    ):
        if study.active_days:
            bottom.scatter(beta.index, beta[col], color=color, s=7, alpha=0.73, label=label)
        else:
            bottom.plot(beta.index, beta[col], color=color, linewidth=1.25, label=label)
    top.set_ylabel("Cumulative net P&L (bp)")
    bottom.set_ylabel("Beta (P&L bp / factor bp)")
    bottom.set_xlabel("Exit date")
    for ax in (top, bottom):
        ax.axhline(0, color="#8d9aa3", lw=0.7)
        ax.grid(axis="y", color="#e1e6e8", linewidth=0.7)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False, loc="best", ncols=3, fontsize=9)
    fig.savefig(HERE / f"{name.lower()}_exposure.png", dpi=145)


def _duration_summary(curve: pd.DataFrame) -> dict[str, object]:
    dates = pd.DatetimeIndex(curve.loc[curve["SVENPY30"].notna(), "date"])
    days = dates[(dates.year >= 2010) & (dates <= pd.Timestamp("2026-11-27", tz="UTC"))]
    dv01 = pd.DataFrame({root: futures_dv01_bp_series(root, days, curve=curve) for root in FIXED})
    annual = dv01.groupby(days.year).agg(["mean", "min", "max"])
    return {
        "first_session": str(days[0].date()),
        "last_session": str(days[-1].date()),
        "fixed_duration": FIXED,
        "mean_ratio_all_sessions": (dv01.mean() / pd.Series(FIXED)).to_dict(),
        "by_year": {
            str(year): {
                "sessions": int((days.year == year).sum()),
                "roots": {
                    root: {
                        "mean": float(annual.loc[year, (root, "mean")]),
                        "ratio_to_fixed": float(annual.loc[year, (root, "mean")] / FIXED[root]),
                        "min": float(annual.loc[year, (root, "min")]),
                        "max": float(annual.loc[year, (root, "max")]),
                    }
                    for root in FIXED
                },
            }
            for year in annual.index
        },
    }


def _relative_duration_summary(quotes: pd.DataFrame, curve: pd.DataFrame) -> dict[str, object]:
    if set(quotes["root"]) != set(FIXED):
        msg = "Missing Treasury roots in rates_1m/v2"
        raise ValueError(msg)
    roots = {}
    for root, tape in quotes.groupby("root", sort=False):
        dates = pd.DatetimeIndex(tape["session_date"])
        dv01 = futures_dv01_bp_series(root, dates, curve=curve)
        relative = pd.Series(quote_relative_duration(tape["close_px"], dv01), index=dates)
        annual = relative.groupby(dates.year).agg(["size", "mean", "min", "max"])
        roots[root] = {
            "first_session": str(dates[0].date()),
            "last_session": str(dates[-1].date()),
            "mean_ratio_all_sessions": float(relative.mean()) / FIXED[root],
            "by_year": {
                str(year): {
                    "sessions": int(row["size"]),
                    "mean": float(row["mean"]),
                    "ratio_to_fixed": float(row["mean"]) / FIXED[root],
                    "min": float(row["min"]),
                    "max": float(row["max"]),
                }
                for year, row in annual.to_dict("index").items()
            },
        }
    return roots


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _score_studies(
    studies: dict[str, _Study], marks: pd.DataFrame, curve: pd.DataFrame
) -> tuple[dict[str, object], dict[str, _StudyResult]]:
    daily = daily_yield_changes_bp(marks.loc[marks["daily"]], ROOTS, curve=curve)
    pca = rolling_pca(daily)
    usable = pca.variance_share.dropna()
    basis: dict[str, object] = {
        "roots": ROOTS,
        "joint_mark_sessions": len(daily),
        "complete_daily_yield_changes": len(daily.dropna()),
        "first_usable_basis": usable.index[0].isoformat(),
        "last_usable_basis": usable.index[-1].isoformat(),
        "sessions_with_basis": len(usable),
        "mean_training_variance_share": usable.mean().to_dict(),
    }
    entry_quotes = marks.loc[marks["daily"] & marks["is_front"]].pivot_table(
        index=marks.index.name, columns="root", values="close_px", aggfunc="first"
    )
    results: dict[str, _StudyResult] = {}
    for name, study in studies.items():
        holds = study.holds
        changes = (
            _ops_windows(holds, marks, curve) if study.active_days else _close_windows(holds, daily)
        )
        factors = factor_returns(changes, pca, entered_at=pd.DatetimeIndex(holds["entry_at"]))
        aligned = pd.concat([holds, factors], axis=1).assign(
            matched_marks=changes.notna().all(axis=1)
        )
        if not study.active_days:
            positions = _position_betas(name, holds, entry_quotes, curve, pca)
            aligned = pd.concat([aligned, positions], axis=1)
        scored = _fit(aligned, study)
        _plot(name, scored, study)
        pairs = (
            {
                pair: _by_window(_fit(rows, study), study)
                for pair, rows in aligned.groupby("pair", sort=True)
            }
            if study.active_days
            else {}
        )
        results[name] = {
            "source": study.source.relative_to(REPO_ROOT).as_posix(),
            "source_sha256": _sha(study.source),
            "beta_window": study.window,
            "beta_minimum": study.minimum,
            "pnl_period": "active operation day"
            if study.active_days
            else ("week" if name == "FLY-1" else "month"),
            "h1": _by_window(scored, study),
            "ordered_pairs": pairs,
        }
    return basis, results


def _write_trials(results: dict[str, _StudyResult]) -> None:
    records = []
    code = _sha(Path(__file__))
    for name, study in results.items():
        books = {"H1": study["h1"], **study["ordered_pairs"]}
        for book, windows in books.items():
            for sample in WINDOWS[:2]:
                summary = windows[sample]
                stats_by_method = {
                    "raw_matched": summary["raw_matched"],
                    "ex_pc1": summary["ex_pc1"],
                    "ex_pc1_pc2": summary["ex_pc1_pc2"],
                }
                for method, stats in stats_by_method.items():
                    records.append(
                        {
                            "candidate_id": f"RISK-1/{name}/{book}/{method}",
                            "run_id": RUN_ID,
                            "sample": sample,
                            "metric": "mean_net_bp",
                            "value": stats["mean_bp"],
                            "unit": f"bp per {study['pnl_period']}",
                            "n_obs": stats["n"],
                            "nw_t": stats["nw_t"],
                            "cost_id": "desk-v1",
                            "code": code,
                            "status": "ok" if stats["n"] else "failed",
                            "note": "Saved H1 P&L"
                            if stats["n"]
                            else "No causally estimable observations",
                        }
                    )
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in records), encoding="utf-8"
    )


def main() -> None:
    """Read local market data and saved P&L. Write aggregate JSON and four figures."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    studies = _load_studies()
    marks, quotes = _read_marks(studies["OPS-1"].holds)
    curve = load_gsw_curve()
    basis, results = _score_studies(studies, marks, curve)
    payload = {
        "diagnostic": "RISK-1",
        "gsw_sha256": _sha(GSW_PATH),
        "market_source": "ustalpha.data.store norm_ohlcv_1m and rolls through 2022-12-31",
        "quote_duration_source": "ustalpha.data.store rates_1m/v2 through 2026-11-27",
        "pca": basis,
        "dv01": _duration_summary(curve),
        "quote_relative_duration": _relative_duration_summary(quotes, curve),
        "studies": results,
    }
    (HERE / "results.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    _write_trials(results)


if __name__ == "__main__":
    main()
