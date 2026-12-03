#!/usr/bin/env python3
"""Build the COMBO-1 P&L panel from frozen rules and permitted study extracts.

Run with USTALPHA_DATA_DIR set to the study bundle and a writable combo1 output location:
    uv run --locked python scripts/build_combo1_panel.py
"""

import json
import os
import runpy
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.combo.panel import PANEL_COLUMNS, PANEL_FILE, align_trades, cme_sessions, desk_net_pnl
from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.studies import eom1, fomc1, gk112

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


def _gk_source(costs: Mapping[str, desk_cost.DeskCost]) -> TradeSource | None:
    """Replay only the frozen continuation basket, on the development and validation extract."""
    extract = gk112.study_dir()
    if not (extract / "MANIFEST.json").is_file():
        return None

    # These study functions are defined in the published script. Its CLI and search never run.
    study = runpy.run_path(str(SIGNALS / "GK-112/gemini/study.py"))
    manifest = gk112.manifest()
    windows = {
        name: tuple(date.fromisoformat(day) for day in manifest["windows"][name])
        for name in WINDOWS
    }
    start, end = windows["development"][0], windows["validation"][1]
    holdout_bounds = windows["holdout"]
    if end >= holdout_bounds[0]:
        msg = "GK-112C development and validation must end before its holdout"
        raise ValueError(msg)

    events = gk112.events()
    events = events.loc[events["session_date"].between(start, end)].reset_index(drop=True)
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


def _seas1_holdout_activity() -> pd.Series:
    """Recover holdout trade flags from the committed daily file and the restated trade count."""
    rows = _read_csv("SEAS-1/seas1_days.csv", ("date",), "window", "SEAS-1b")
    restated = json.loads((SIGNALS / "SEAS-1/holdout_seas1.json").read_text())["rules"]["SEAS-1b"]
    # Restatement kept the positions. Nonzero outcomes prove a trade; a rounded zero can be
    # classified as flat only if all published trades are already accounted for.
    amounts = rows.loc[rows["window"].eq("holdout")].set_index("date")["SEAS-1b"].dropna()
    active = amounts.ne(0.0).astype("boolean")
    if len(active) != restated["holdout"]["n_days"] or int(active.sum()) != restated["trade_days"]:
        msg = "SEAS-1b daily file cannot account for the restated holdout trade count"
        raise ValueError(msg)
    return active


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
    source: TradeSource | None,
) -> pd.DataFrame:
    trades = pd.DataFrame(columns=TRADE_COLUMNS) if source is None else source.trades
    included = () if source is None else source.windows
    excluded = frozenset() if source is None else source.unavailable
    covered = sessions[
        windows.isin(included).to_numpy()
        & (sessions >= FIRST_EXTRACT_SESSION)
        & ~sessions.isin(excluded)
    ]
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
        "FOMC-1 H1": _fomc_source(costs),
        "EOM-1": _eom_source(sessions, costs),
        "AUC-1": _auc_source(costs),
        "GK-112C": _gk_source(costs),
        "OFI-1b": None,  # Aggregates only and no tick-flow extract in this study bundle.
        "SEAS-1b": None,  # Daily CSV predates the fixed-unit cost restatement.
        "SEAS-2c": None,  # Aggregates only and no overnight extract in this study bundle.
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
    reference = panel["rule"].eq("SEAS-1b") & panel["window"].eq("holdout")
    flags = _seas1_holdout_activity()
    if (
        not flags.index.is_unique
        or not flags.index.isin(panel.loc[reference, "session_date"]).all()
    ):
        msg = "SEAS-1b holdout trade flags must have unique dates on the holdout session calendar"
        raise ValueError(msg)
    observed = panel.loc[reference, "session_date"].map(flags).astype("boolean")
    panel.loc[reference, "active"] = observed
    panel.loc[reference, "n_trades"] = observed.astype("Int64")
    return panel.loc[:, list(PANEL_COLUMNS)]


def main() -> None:
    """Write the private panel atomically under the configured data root."""
    if not os.environ.get("USTALPHA_DATA_DIR"):
        msg = "set USTALPHA_DATA_DIR to the authorized study bundle"
        raise SystemExit(msg)
    panel = build_panel()
    output = DATA_DIR / PANEL_FILE
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / output.name
        panel.to_parquet(staged, index=False)
        staged.replace(output)


if __name__ == "__main__":
    main()
