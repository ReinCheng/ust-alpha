#!/usr/bin/env python3
"""Build the COMBO-1 P&L panel from frozen rules and permitted study extracts.

Run with USTALPHA_DATA_DIR set to the read-only study bundle. The output goes in this worktree:
    uv run --locked python scripts/build_combo1_panel.py
"""

import json
import math
import os
import runpy
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.combo.panel import PANEL_COLUMNS, PANEL_FILE, align_trades, cme_sessions, desk_net_pnl
from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.studies import eom1, fomc1, gk112, ofi1, seas1, seas2

SIGNALS = REPO_ROOT / "research" / "signals"
WINDOWS = ("development", "validation", "holdout")
FIRST_EXTRACT_SESSION = date(2010, 6, 8)
ZN_DURATION = 6.3  # Fixed CTD duration proxy in the published FOMC-1 and EOM-1 desk views.
TRADE_COLUMNS = ["entry_day", "exit_day", "gross_bp", "desk_net_bp"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    name: str
    registry_id: str
    window_key: str


RULES = (
    Rule(name="FOMC-1 H1", registry_id="FOMC-1", window_key="fomc1"),
    Rule(name="EOM-1", registry_id="EOM-1", window_key="eom1"),
    Rule(name="OFI-1b", registry_id="OFI-1", window_key="ofi1"),
    Rule(name="AUC-1", registry_id="AUC-1", window_key="auc1"),
    Rule(name="GK-112C", registry_id="GK-112C", window_key="gk112"),
    Rule(name="SEAS-1b", registry_id="SEAS-1", window_key="seas1"),
    Rule(name="SEAS-2c", registry_id="SEAS-2", window_key="seas2"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeSource:
    trades: pd.DataFrame
    windows: tuple[str, ...]
    unavailable: frozenset[date] = frozenset()
    available: frozenset[date] | None = None


def _read_csv(name: str, dates: tuple[str, ...], *fields: str) -> pd.DataFrame:
    rows = pd.read_csv(SIGNALS / name, usecols=[*dates, *fields])
    return rows.assign(
        **{key: pd.to_datetime(rows[key], format="%Y-%m-%d").dt.date for key in dates}
    )


def _add_endpoints(
    rows: pd.DataFrame, anchor: str, sessions: pd.DataFrame, *, entry_offset: int, exit_offset: int
) -> pd.DataFrame:
    # The source studies use a calendar that requires a minimum number of bars and a 13:00 close.
    good = sessions["regular"] & sessions["last_hm_own_date"].ge("13:00")
    days = pd.Index(sorted(pd.to_datetime(sessions.loc[good, "session_date"]).dt.date))
    ix = days.get_indexer(pd.Index(rows[anchor]))
    if (ix < 0).any() or (ix + entry_offset < 0).any() or (ix + exit_offset >= len(days)).any():
        msg = f"committed {anchor} has no complete holding interval on its study calendar"
        raise ValueError(msg)
    return rows.assign(entry_day=days.take(ix + entry_offset), exit_day=days.take(ix + exit_offset))


def _zn_trades(rows: pd.DataFrame, costs: Mapping[str, desk_cost.DeskCost]) -> pd.DataFrame:
    gross = rows["gross_pbps"] / ZN_DURATION
    weights = pd.DataFrame({"ZN": 1.0}, index=rows.index)
    return rows.assign(gross_bp=gross, desk_net_bp=desk_net_pnl(gross, weights, costs)).loc[
        :, TRADE_COLUMNS
    ]


def _fomc_source(costs: Mapping[str, desk_cost.DeskCost]) -> TradeSource:
    dev_val = _read_csv("FOMC-1/claude/events_h1.csv", ("date",), "gross_pbps")
    dev_val = _add_endpoints(dev_val, "date", fomc1.sessions(), entry_offset=-2, exit_offset=1)
    holdout = _read_csv("FOMC-1/holdout_fomc1_events.csv", ("entry_day", "exit_day"), "gross_pbps")
    return TradeSource(
        trades=_zn_trades(pd.concat([dev_val, holdout], ignore_index=True), costs), windows=WINDOWS
    )


def _eom_source(sessions: pd.Index[date], costs: Mapping[str, desk_cost.DeskCost]) -> TradeSource:
    dev_val = _read_csv("EOM-1/claude/events_zn.csv", ("month_end",), "gross_pbps")
    dev_val = _add_endpoints(dev_val, "month_end", eom1.sessions(), entry_offset=-3, exit_offset=0)
    holdout = _read_csv(
        "EOM-1/holdout_eom1_months_ZN.csv", ("entry_day", "month_end"), "gross_pbps"
    )
    rows = pd.concat(
        [dev_val, holdout.rename(columns={"month_end": "exit_day"})], ignore_index=True
    )
    missing = rows["gross_pbps"].isna()
    unavailable = frozenset(
        day
        for start, end in rows.loc[missing, ["entry_day", "exit_day"]].itertuples(index=False)
        for day in sessions[(sessions >= start) & (sessions <= end)]
    )
    return TradeSource(
        trades=_zn_trades(rows.loc[~missing], costs), windows=WINDOWS, unavailable=unavailable
    )


def _auc_source(costs: Mapping[str, desk_cost.DeskCost]) -> TradeSource:
    rows = _read_csv(
        "AUC-1/claude/events_p.csv", ("auction_date",), "gross_bp", "map_root", "tenor_years"
    )
    weights = pd.get_dummies(rows["map_root"], dtype=float)
    net = desk_net_pnl(rows["gross_bp"], weights, costs, round_trips=2)
    trades = rows.assign(
        entry_day=rows["auction_date"], exit_day=rows["auction_date"], desk_net_bp=net
    )
    excluded = json.loads((SIGNALS / "AUC-1/codex/results.json").read_text())["excluded_auctions"]
    tenors = set(rows["tenor_years"])
    unavailable = frozenset(
        date.fromisoformat(event["date"])
        for event in excluded
        if event["tenor_years"] in tenors
        and event["kind"] == "nominal"
        and event["close_et"] == "13:00"
        and "databento_degraded" in event["reasons"]
        and "fomc_statement" not in event["reasons"]
    )
    return TradeSource(
        trades=trades.loc[:, TRADE_COLUMNS], windows=WINDOWS[:2], unavailable=unavailable
    )


def _gk_source(
    costs: Mapping[str, desk_cost.DeskCost], declared: Mapping[str, list[str]]
) -> TradeSource:
    """Replay only the frozen continuation basket, on the development and validation extract."""
    extract = gk112.study_dir()
    # These study functions are defined in the published script. Its CLI and search never run.
    study = runpy.run_path(str(SIGNALS / "GK-112/gemini/study.py"))
    manifest = gk112.manifest()
    _reconcile(
        "GK-112C extract windows",
        {name: declared[name] for name in WINDOWS},
        {name: bounds for name, bounds in manifest["windows"].items() if name in WINDOWS},
    )
    windows = {name: tuple(date.fromisoformat(day) for day in declared[name]) for name in WINDOWS}
    start, end = windows["development"][0], windows["validation"][1]
    holdout_bounds = windows["holdout"]
    if end >= holdout_bounds[0]:
        msg = "GK-112C development and validation must end before its holdout"
        raise ValueError(msg)

    events = pd.read_parquet(
        extract / "events.parquet",
        filters=[("session_date", ">=", start), ("session_date", "<=", end)],
    ).sort_values("time_utc", ignore_index=True)
    if events.empty or not events["session_date"].between(start, end).all():
        msg = "GK-112C events must fall within development and validation"
        raise ValueError(msg)
    events["key"] = np.arange(len(events), dtype=np.int64)
    rolls = pd.read_parquet(extract / "rolls.parquet")
    rolls = rolls.assign(sdate=pd.to_datetime(rolls["session_date"]).dt.date)
    instruments = pd.read_parquet(extract / "instruments.parquet")
    condition = pd.read_parquet(
        extract / "dataset_condition.parquet", columns=["date", "condition"]
    )
    degraded = frozenset(
        pd.to_datetime(condition.loc[condition["condition"].ne("available"), "date"]).dt.date
    )
    quality, repaired = study["load_quality_csv"](extract / "quality.csv")
    lookup = study["build_tick_size_lookup"](rolls, instruments, quality)
    inputs = study["StudyInputs"](
        manifest=manifest,
        events=events,
        degraded_dates=degraded,
        quality=quality,
        rolls=rolls,
        tick_lookup=lookup,
        spreads=pd.DataFrame(),
        windows=windows,
        quality_csv_malformed_rows=repaired,
    )

    roots = study["BASKET_ROOTS"]
    panels = {root: _gk_leg(study, inputs, root, lookup) for root in roots}
    basket = study["build_basket_frame"](panels, holdout_bounds, horizons_min=(30,), deltas_s=(1,))
    eligible = basket.dropna(
        subset=[f"{field}_{root}_h30_d1" for root in roots for field in ("p_in", "fwd")]
    )
    triggered = eligible.loc[eligible["z_bar"].abs().ge(2.0)]
    _check_gk_counts(eligible, triggered, windows)
    direction = np.sign(triggered["z_bar"])
    # Per-leg yield bp sum to USD P&L divided by the USD 3k unit because each leg trades one unit.
    gross = direction * sum(
        triggered[f"fwd_{root}_h30_d1"] / study["MODIFIED_DURATION"][root] for root in roots
    )
    net = desk_net_pnl(gross, pd.DataFrame(dict.fromkeys(roots, direction)), costs)
    trades = triggered.assign(
        entry_day=triggered["session_date"],
        exit_day=triggered["session_date"],
        gross_bp=gross,
        desk_net_bp=net,
    )
    unavailable = frozenset(events["session_date"]) - frozenset(eligible["session_date"])
    return TradeSource(
        trades=trades.loc[:, TRADE_COLUMNS], windows=WINDOWS[:2], unavailable=unavailable
    )


def _gk_leg(
    study: dict[str, Any], inputs: object, root: str, lookup: dict[tuple[str, date], float]
) -> pd.DataFrame:
    candidates, _ = study["filter_candidate_events"](inputs, root)
    bars = study["load_event_bars_1s"](root, candidates, post_min=32)
    panel: pd.DataFrame
    panel, _ = study["build_event_panel_from_bars"](
        candidates, bars, root, lookup, horizons_min=(30,), deltas_s=(1,)
    )
    return panel


def _check_gk_counts(
    eligible: pd.DataFrame, triggered: pd.DataFrame, windows: Mapping[str, tuple[date, ...]]
) -> None:
    path = SIGNALS / "GK-112/gemini/results.json"
    published = json.loads(path.read_text())["round2_continuation"]["proposal"]["windows"]
    for name in WINDOWS[:2]:
        start, end = windows[name]
        observed = tuple(
            int(frame["session_date"].between(start, end).sum()) for frame in (eligible, triggered)
        )
        expected = (
            published[name]["headline"]["n_events"],
            published[name]["per_trade"]["n_traded"],
        )
        if observed != expected:
            msg = f"GK-112C {name} event and trade counts {observed} differ from {expected}"
            raise ValueError(msg)


def _reconcile(label: str, observed: Any, published: Any) -> None:
    """Check published fields and counts exactly, allowing floating-point calculation noise."""
    if isinstance(observed, dict) and isinstance(published, dict):
        if observed.keys() != published.keys():
            missing = sorted(published.keys() - observed.keys())
            extra = sorted(observed.keys() - published.keys())
            msg = f"{label}: published fields differ, missing {missing}, extra {extra}"
            raise ValueError(msg)
        for key, value in observed.items():
            _reconcile(f"{label}.{key}", value, published[key])
        return
    if (
        isinstance(observed, (list, tuple))
        and isinstance(published, (list, tuple))
        and len(observed) == len(published)
    ):
        for index, (actual, expected) in enumerate(zip(observed, published, strict=True)):
            _reconcile(f"{label}[{index}]", actual, expected)
        return
    matches = (
        math.isclose(observed, published, rel_tol=1e-10, abs_tol=1e-12)
        if isinstance(observed, float)
        else observed == published
    )
    if not matches:
        msg = f"{label}: replay {observed!r} differs from published {published!r}"
        raise ValueError(msg)


@contextmanager
def _project_instruments(extract: Path, roots: Sequence[str]) -> Iterator[None]:
    """Limit the legacy helpers' instrument read to the futures they score."""
    path = extract / "instruments.parquet"
    read = pd.read_parquet
    instruments = read(
        path,
        columns=["root", "instrument_id", "first_seen", "last_seen", "min_price_increment"],
        filters=[("root", "in", list(roots))],
    )

    def projected(file: Path, *args: Any, **kwargs: Any) -> pd.DataFrame:
        if file == path:
            return instruments.copy(deep=False)
        return read(file, *args, **kwargs)

    with patch.object(pd, "read_parquet", projected):
        yield


def _same_session_trades(
    days: Sequence[date] | pd.Index[date],
    long_bp: npt.ArrayLike,
    positions: npt.ArrayLike,
    root: str,
    costs: Mapping[str, desk_cost.DeskCost],
) -> pd.DataFrame:
    weights = pd.DataFrame({root: np.asarray(positions)})
    gross = weights[root] * np.asarray(long_bp)
    return pd.DataFrame(
        {
            "entry_day": days,
            "exit_day": days,
            "gross_bp": gross,
            "desk_net_bp": desk_net_pnl(gross, weights, costs),
        }
    )


def _replay_daily(days: Sequence[date] | pd.Index[date], trades: pd.DataFrame) -> pd.DataFrame:
    sessions = pd.Index(days, name="session_date")
    return align_trades(sessions, trades, sessions)


def _yearly_mean(net: pd.Series) -> dict[str, float]:
    return net.groupby(lambda day: str(day.year)).mean().to_dict()


def _ofi_source() -> TradeSource:
    holdout_path = SIGNALS / "OFI-1/holdout_ofi1.json"
    holdout = json.loads(holdout_path.read_text())
    historical = json.loads((SIGNALS / "OFI-1/claude/round2.json").read_text())["round2_followup"]
    study = runpy.run_path(str(holdout_path.with_suffix(".py")))
    r2, st = study["r2"], study["st"]
    variant = next(v for v in r2.VARIANTS if v[0] == "v01" and v[-1] == desk_cost.DECISION_K)
    _reconcile("OFI-1b development rule", variant, historical["spec"])
    _reconcile("OFI-1b holdout rule", variant, holdout["spec"])
    fc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_dates = set(pd.to_datetime(fc.loc[fc["scheduled"].eq(1), "date"]).dt.date)

    with (
        patch.object(ofi1, "NAME", "ofi1_full"),
        _project_instruments(ofi1.study_dir(), r2.STRIP),
    ):
        costs = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")
        days = st.trading_days()
        # The committed holdout run starts a new RMS warm-up. Historical validation shares
        # the contiguous development history, as it did in the round-2 run.
        historic_days = [day for day in days if st.window_of(day) in WINDOWS[:2]]
        holdout_days = [day for day in days if st.window_of(day) == "holdout"]
        historical_trades, historical_sessions = _ofi_block(
            r2, historic_days, variant, fomc_dates, costs, windows=WINDOWS[:2], published=historical
        )
        holdout_trades, holdout_sessions = _ofi_block(
            r2, holdout_days, variant, fomc_dates, costs, windows=WINDOWS[2:], published=holdout
        )
    _reconcile(
        "OFI-1b holdout dates",
        [str(day) for day in (holdout_days[0], holdout_days[-1])],
        holdout["window"],
    )
    return TradeSource(
        trades=pd.concat([historical_trades, holdout_trades], ignore_index=True),
        windows=WINDOWS,
        available=historical_sessions | holdout_sessions,
    )


def _ofi_block(
    r2: Any,
    days: list[date],
    variant: tuple[Any, ...],
    fomc_dates: set[date],
    costs: dict[str, desk_cost.DeskCost],
    *,
    windows: tuple[str, ...],
    published: Mapping[str, Any],
) -> tuple[pd.DataFrame, frozenset[date]]:
    if not days:
        msg = f"OFI-1b extract has no sessions for {windows}"
        raise ValueError(msg)
    panel = r2.Panel(days, "tick")
    _, root, _, _, minutes, _, _, size_k = variant
    taken = r2.positions(panel, variant, fomc_dates)
    forward = panel.fwd(root, minutes)
    rows, columns = np.nonzero((taken != 0) & np.isfinite(forward))
    trades = _same_session_trades(
        pd.Index(panel.days).take(rows), forward[rows, columns], taken[rows, columns], root, costs
    )
    daily = _replay_daily(panel.days, trades)
    delayed = panel.fwd(root, minutes, delay=1)
    round_trip = r2.rt_cost(root, size_k, costs)
    delayed_net = taken * delayed - np.abs(taken) * round_trip
    delayed_daily, _ = r2.score_days(taken, delayed, round_trip)
    stress_daily, _ = r2.score_days(taken, forward, panel.stress(root))
    first_minute = taken * panel.fwd(root, 1)
    after_first = taken * panel.fwd(root, minutes - 1, delay=1)
    for window in windows:
        in_window = panel.window == window
        net = daily.loc[in_window, "desk_net_bp"]
        fills = trades.loc[in_window[rows]]
        stats = r2.st.summary(net.to_numpy(), fills["desk_net_bp"].to_numpy(), len(net))
        stats["usd_per_day"] = stats.pop("usd_per_day_3k")
        executed = in_window[rows]
        stats.update(
            gross_per_trade_bp=float(fills["gross_bp"].mean()),
            gross_0_1m_per_trade_bp=float(
                np.nanmean(first_minute[rows[executed], columns[executed]])
            ),
            gross_1_hm_per_trade_bp=float(
                np.nanmean(after_first[rows[executed], columns[executed]])
            ),
            by_year=_yearly_mean(net),
            concentration=r2.st.concentration(net.to_numpy(), net.index.to_list()),
            stress_daily_net_bp=float(stress_daily[in_window].mean()),
            one_minute_later=r2.stats(panel, delayed_daily, taken, delayed_net, window, size_k),
        )
        _reconcile(f"OFI-1b {window}", stats, published[window])
    return trades, frozenset(panel.days)


def _seas1_source() -> TradeSource:
    path = SIGNALS / "SEAS-1/holdout_seas1.py"
    holdout = json.loads(path.with_suffix(".json").read_text())
    published = holdout["rules"]["SEAS-1b"]
    extract = DATA_DIR / "studies" / "seas1_full"
    with (
        # The legacy holdout module assigns its full-extract readers at import time.
        patch.multiple(
            seas1, study_dir=seas1.study_dir, bars_1m=seas1.bars_1m, sessions=seas1.sessions
        ),
        _project_instruments(extract, ("UB",)),
    ):
        study = runpy.run_path(str(path))
        st = study["st"]
        st.WINDOWS["holdout"] = study["HOLD"]
        _reconcile("SEAS-1b holdout dates", [str(day) for day in study["HOLD"]], holdout["window"])
        costs = desk_cost.load(extract / "desk_cost.toml")
        table = study["table"]("UB", st.trading_days(), costs)

    pos = study["zsize"](table["r1430"])
    gross = table["g_1430_1500"]
    covered = pos.notna() & gross.notna()
    traded = covered & pos.ne(0.0)
    trades = _same_session_trades(table.index[traded], gross[traded], pos[traded], "UB", costs)
    days = table.index[covered]
    daily = _replay_daily(days, trades)
    for window in WINDOWS:
        rows = daily.loc[days.map(st.window_of) == window]
        net = rows["desk_net_bp"]
        stats = st.summary(net)
        if window == "holdout":
            stats["concentration"] = st.concentration(net)
            _reconcile(
                "SEAS-1b holdout trades", int(rows["n_trades"].sum()), published["trade_days"]
            )
            _reconcile("SEAS-1b holdout by year", _yearly_mean(net), published["by_year"])
        _reconcile(f"SEAS-1b {window}", stats, published[window])
    return TradeSource(trades=trades, windows=WINDOWS, available=frozenset(days))


def _seas2_source() -> TradeSource:
    path = SIGNALS / "SEAS-2/holdout_seas2c.py"
    published = json.loads(path.with_suffix(".json").read_text())
    with (
        patch.object(seas2, "NAME", "seas2_full"),
        _project_instruments(seas2.study_dir(), ("UB",)),
    ):
        study = runpy.run_path(str(path))
        costs = desk_cost.load(seas2.study_dir() / "desk_cost.toml")
        grid = study["grid"]("UB", study["sessions_all"]())
    days = pd.Index(grid.days, name="session_date")
    gross, _, stress, priced = study["rule"](
        grid, 0, costs["UB"].round_trip_bp(desk_cost.DECISION_K)
    )
    trades = _same_session_trades(days[priced], gross[priced], np.ones(priced.sum()), "UB", costs)
    windows = {**study["st"].WINDOWS, "holdout": study["HOLD"]}
    _reconcile(
        "SEAS-2c holdout dates", [str(day) for day in windows["holdout"]], published["window"]
    )
    included = days.map(lambda day: any(a <= day <= b for a, b in windows.values()))
    stress_daily = pd.Series(stress[included], index=days[included])
    trades = trades.loc[trades["exit_day"].isin(stress_daily.index)]
    daily = _replay_daily(stress_daily.index, trades).assign(stress_bp=stress_daily)
    _check_seas2(daily, windows, study["summary"], published["SEAS-2c"])
    return TradeSource(trades=trades, windows=WINDOWS, available=frozenset(daily.index))


def _check_seas2(
    daily: pd.DataFrame,
    windows: Mapping[str, tuple[date, date]],
    summary: Any,
    published: Mapping[str, Any],
) -> None:
    # SEAS-2 README Amendment 2 (2026-12-03). Its historical "days" match priced trades;
    # the reported means and t-statistics use the full grid of sessions, with unpriced trades flat.
    historical = {
        "development": (1237, 0.118, 0.088, 3.50, 0.045, 1.82),
        "validation": (981, 0.166, 0.119, 1.70, 0.066, 0.94),
    }
    for window, (start, end) in windows.items():
        rows = daily.loc[start:end]
        net = rows["desk_net_bp"]
        metrics = {
            "n_traded": int(rows["n_trades"].sum()),
            "net": summary(net.to_numpy()),
            "gross": summary(rows["gross_bp"].to_numpy()),
            "stress": summary(rows["stress_bp"].to_numpy()),
        }
        if window == "holdout":
            metrics["by_year"] = _yearly_mean(net)
            metrics["2025_2026"] = summary(net.loc[date(2025, 1, 1) :].to_numpy())
            _reconcile("SEAS-2c holdout", metrics, published)
        else:
            rounded = (
                metrics["n_traded"],
                round(metrics["gross"]["mean_bp"], 3),
                round(metrics["net"]["mean_bp"], 3),
                round(metrics["net"]["nw_t"], 2),
                round(metrics["stress"]["mean_bp"], 3),
                round(metrics["stress"]["nw_t"], 2),
            )
            _reconcile(
                f"SEAS-2c {window} trade count, means and t-statistics", rounded, historical[window]
            )


def _session_windows(sessions: pd.Index[date], declared: Mapping[str, list[str]]) -> pd.Series:
    labels = pd.Series(index=sessions, dtype=str)
    for name in WINDOWS:
        start, end = (date.fromisoformat(value) for value in declared[name])
        dates = sessions[(sessions >= start) & (sessions <= end)]
        if labels.loc[dates].notna().any():
            msg = "a session belongs to two windows for the same rule"
            raise ValueError(msg)
        labels.loc[dates] = name
    return labels


def _rule_panel(
    rule: Rule,
    status: str,
    sessions: pd.Index[date],
    windows: pd.Series,
    source: TradeSource,
) -> pd.DataFrame:
    trades = source.trades
    covered = sessions[
        windows.isin(source.windows).to_numpy()
        & (sessions >= FIRST_EXTRACT_SESSION)
        & ~sessions.isin(source.unavailable)
    ]
    if source.available is not None:
        extra = source.available.difference(covered)
        if extra:
            msg = f"{rule.name} replay has sessions outside its panel coverage: {sorted(extra)}"
            raise ValueError(msg)
        covered = covered[covered.isin(source.available)]
    entry_window = trades["entry_day"].map(windows)
    if not entry_window.eq(trades["exit_day"].map(windows)).all():
        msg = f"a {rule.name} trade crosses a study window boundary"
        raise ValueError(msg)
    daily = align_trades(sessions, trades, covered)
    return daily.assign(rule=rule.name, status=status, window=windows).reset_index()


def build_panel() -> pd.DataFrame:
    """Assemble the common session calendar, P&L, and activity for the frozen rules."""
    costs = desk_cost.load(DATA_DIR / "desk_cost.toml")
    sessions = cme_sessions()
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    registry = tomllib.loads((SIGNALS / "registry.toml").read_text())["signal"]
    status = {row["id"]: row["status"] for row in registry}
    sources = {
        "OFI-1b": _ofi_source(),
        "SEAS-1b": _seas1_source(),
        "SEAS-2c": _seas2_source(),
        "FOMC-1 H1": _fomc_source(costs),
        "EOM-1": _eom_source(sessions, costs),
        "AUC-1": _auc_source(costs),
        "GK-112C": _gk_source(costs, windows["gk112"]),
    }
    parts = [
        _rule_panel(
            rule,
            "rejected, reference only"
            if status[rule.registry_id] == "rejected"
            else status[rule.registry_id],
            sessions,
            _session_windows(sessions, windows[rule.window_key]),
            sources[rule.name],
        )
        for rule in RULES
    ]
    panel = pd.concat(parts, ignore_index=True).sort_values(
        ["session_date", "rule"], ignore_index=True
    )
    return panel.loc[:, list(PANEL_COLUMNS)]


def main() -> None:
    """Write the private panel atomically in this worktree after reconciliation."""
    if not os.environ.get("USTALPHA_DATA_DIR"):
        msg = "set USTALPHA_DATA_DIR to the authorized study bundle"
        raise SystemExit(msg)
    panel = build_panel()
    output = PANEL_FILE
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / output.name
        panel.to_parquet(staged, index=False)
        staged.replace(output)


if __name__ == "__main__":
    main()
