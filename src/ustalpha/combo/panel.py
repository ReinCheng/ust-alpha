"""COMBO-1 session alignment and P&L in yield bp per USD 3k DV01 unit."""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.eval.desk_cost import DECISION_K, DeskCost

PANEL_FILE = REPO_ROOT / "data" / "combo1" / "daily_pnl.parquet"
PANEL_COLUMNS = (
    "session_date",
    "rule",
    "status",
    "window",
    "gross_bp",
    "desk_net_bp",
    "n_trades",
    "active",
)

# Full Good Friday closures for CME rates; the other Good Fridays had shortened sessions.
# CME_Bond calendar, checked against the study sessions and CME notices on 2026-12-03.
_GOOD_FRIDAY_CLOSURES = (
    "2011-04-22",
    "2013-03-29",
    "2014-04-18",
    "2016-03-25",
    "2017-04-14",
    "2018-03-30",
    "2019-04-19",
    "2020-04-10",
    "2022-04-15",
    "2024-03-29",
    "2025-04-18",
)


def cme_sessions() -> pd.Index[date]:
    """Return 2010 through 2026 Treasury Globex session dates, including shortened sessions.

    Dates use the project's local session convention, which labels Sunday evening as Monday.
    A shortened holiday session keeps its local date even when clearing groups it with the next
    business day. See the calendar sources in the COMBO-1 panel report.
    """
    closed = {date.fromisoformat(day) for day in _GOOD_FRIDAY_CLOSURES}
    closed.add(date(2018, 12, 5))  # National day of mourning, CME SER-8289.
    for year in range(2010, 2027):
        new_year = date(year, 1, 1)
        christmas = date(year, 12, 25)
        if new_year.weekday() == 6:
            new_year += timedelta(days=1)
        closed.add(new_year)
        closed.add(christmas + timedelta(days={5: -1, 6: 1}.get(christmas.weekday(), 0)))

    weekdays = pd.bdate_range("2010-01-01", "2026-12-31").date
    sessions: pd.Index[date] = pd.Index(
        [day for day in weekdays if day not in closed], name="session_date"
    )
    return sessions


def desk_net_pnl(
    gross_bp: pd.Series[float],
    leg_weights: pd.DataFrame,
    costs: Mapping[str, DeskCost],
    *,
    round_trips: int = 1,
) -> pd.Series[float]:
    """Deduct entry and exit costs from signed gross yield bp per USD 3k DV01 unit.

    Each column is a traded CME root. Each row contains the signed leg weights in units of
    USD 3k DV01. Every entry and exit is priced at the same base order size, and its cost is
    multiplied by the absolute leg weight. ``round_trips`` counts completed cycles per leg.
    """
    if leg_weights.empty or not leg_weights.columns.is_unique or round_trips < 1:
        msg = "weights must have rows and unique roots, with at least one round trip"
        raise ValueError(msg)
    if not gross_bp.index.equals(leg_weights.index):
        msg = "gross P&L and leg weights must have the same index"
        raise ValueError(msg)
    if not np.isfinite(leg_weights.to_numpy(dtype=float)).all():
        msg = "leg weights must be finite"
        raise ValueError(msg)
    roots = [root for root in leg_weights if isinstance(root, str)]
    if len(roots) != len(leg_weights.columns):
        msg = "leg weight columns must be CME root strings"
        raise ValueError(msg)
    order_bp = pd.Series(
        [costs[root].order_cost_bp(DECISION_K) for root in roots], index=roots, dtype=float
    )
    trade_cost_bp = 2 * round_trips * leg_weights.abs().mul(order_bp).sum(axis=1)
    return (gross_bp - trade_cost_bp).rename("desk_net_bp")


def align_trades(
    sessions: pd.Index[date], trades: pd.DataFrame, covered: pd.Index[date]
) -> pd.DataFrame:
    """Align completed trades to CME session dates with cash P&L on exit.

    Trades carry ``entry_day``, ``exit_day``, ``gross_bp``, and ``desk_net_bp``. P&L is summed in
    yield bp per USD 3k DV01 unit. An exposure is active on every session from entry through exit.
    Covered sessions without exits have zero realized P&L and zero completed trades. Uncovered
    sessions have missing P&L, trade count and activity.
    """
    if sessions.empty or not sessions.is_unique or not sessions.is_monotonic_increasing:
        msg = "the session calendar must be nonempty, unique and ascending"
        raise ValueError(msg)
    if not covered.isin(sessions).all():
        msg = "covered dates must belong to the session calendar"
        raise ValueError(msg)
    entry, exit_day = trades["entry_day"], trades["exit_day"]
    if not (entry.isin(covered) & exit_day.isin(covered) & entry.le(exit_day)).all():
        msg = "trade entry and exit must be ordered and fall on covered sessions"
        raise ValueError(msg)
    if not np.isfinite(trades[["gross_bp", "desk_net_bp"]].to_numpy(dtype=float)).all():
        msg = "trade P&L must be finite"
        raise ValueError(msg)

    daily = trades.groupby("exit_day").agg(
        gross_bp=("gross_bp", "sum"),
        desk_net_bp=("desk_net_bp", "sum"),
        n_trades=("gross_bp", "size"),
    )
    changes = np.zeros(len(sessions) + 1, dtype=np.int64)
    np.add.at(changes, sessions.get_indexer(pd.Index(entry)), 1)
    np.add.at(changes, sessions.get_indexer(pd.Index(exit_day)) + 1, -1)
    aligned = daily.reindex(sessions, fill_value=0).astype({"n_trades": "Int64"})
    aligned["active"] = pd.array(changes.cumsum()[:-1] > 0, dtype="boolean")
    return aligned.loc[covered].reindex(sessions)


def read_panel(path: Path | None = None) -> pd.DataFrame:
    """Read one row per CME session and COMBO-1 rule from a local Parquet file.

    ``session_date`` is a calendar date. Gross and desk-net are realized yield bp per USD 3k
    DV01 unit. The ``window`` label belongs to the rule. Missing values denote unavailable
    observations or dates outside the rule's windows.
    """
    data = pd.read_parquet(path if path is not None else PANEL_FILE)
    if not set(PANEL_COLUMNS).issubset(data.columns):
        msg = "Parquet file is missing COMBO-1 panel columns"
        raise ValueError(msg)
    if data.empty or data.duplicated(["session_date", "rule"]).any():
        msg = "COMBO-1 panel must contain unique (session_date, rule) rows"
        raise ValueError(msg)
    return data.loc[:, list(PANEL_COLUMNS)].astype({"n_trades": "Int64", "active": "boolean"})


def shared_sessions(panel: pd.DataFrame, rules: Sequence[str], window: str) -> pd.DataFrame:
    """Return complete session rows in the requested native window for every named rule.

    Columns are (gross yield bp, desk-net yield bp, or activity) by rule. Observed flats
    count as sessions, and unavailable P&L or activity in any rule drops the date.
    """
    if not rules or len(set(rules)) != len(rules):
        msg = "the combination needs a nonempty list of unique rules"
        raise ValueError(msg)
    fields = ["gross_bp", "desk_net_bp", "active"]
    rows = panel.loc[panel["window"].eq(window) & panel["rule"].isin(rules)]
    # pivot raises if a session-rule key is duplicated.
    wide = rows.pivot(index="session_date", columns="rule", values=fields)  # noqa: PD010
    columns = pd.MultiIndex.from_product([fields, rules])
    return wide.reindex(columns=columns).dropna()


def equal_risk_weights(panel: pd.DataFrame, rules: Sequence[str]) -> pd.Series[float]:
    """Fit unit-sum inverse-volatility weights on common development sessions, including flats.

    Volatility is the sample standard deviation of daily desk-net yield bp per USD 3k DV01.
    The returned weights apply unchanged to every later window.
    """
    development = shared_sessions(panel, rules, "development")
    net = development.reindex(columns=["desk_net_bp"], level=0)
    volatility = net.droplevel(0, axis=1).astype(float).std()
    if volatility.empty or not (np.isfinite(volatility) & volatility.gt(0)).all():
        msg = "each sleeve needs positive finite volatility on shared development sessions"
        raise ValueError(msg)
    inverse = 1.0 / volatility
    return (inverse / inverse.sum()).rename("weight")


def combine_pnl(panel: pd.DataFrame, weights: pd.Series[float], window: str) -> pd.DataFrame:
    """Apply fixed weights to gross and desk-net yield bp on shared sessions in a window.

    ``active`` means at least one sleeve has exposure during the session. An active-only
    performance view can filter on this flag and use the same P&L and weights.
    """
    rows = shared_sessions(panel, weights.index.to_list(), window)
    gross = rows.reindex(columns=["gross_bp"], level=0).droplevel(0, axis=1).astype(float)
    net = rows.reindex(columns=["desk_net_bp"], level=0).droplevel(0, axis=1).astype(float)
    active = rows.reindex(columns=["active"], level=0).astype(bool)
    return pd.DataFrame(
        {
            "gross_bp": gross @ weights,
            "desk_net_bp": net @ weights,
            "active": active.any(axis=1),
        }
    )
