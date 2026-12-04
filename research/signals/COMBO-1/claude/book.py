"""COMBO-1, Claude: a size-aware book of FOMC-1 H1, EOM-1 and OFI-1b inside USD 3k DV01 of risk.

Usage: uv run --locked python research/signals/COMBO-1/claude/book.py

Reads the private daily panel (``ustalpha.combo.panel.read_panel``) and the private desk cost
(``ustalpha.eval.desk_cost.load``) and writes ``book.json`` beside this file. Rules fixed before
the first run (2026-12-03):

1. **Cap book (primary).** Gross open DV01 never exceeds USD 3k. The calendar sleeves' holding
   windows (FOMC-1 H1, EOM-1) are known in advance from the calendar, so each calendar trade is
   sized at entry to 3k divided by the largest number of calendar trades open on any session of
   its hold (3k alone, 1.5k each when an FOMC hold and a month-end hold overlap). OFI-1b trades
   at 3k only on sessions with no calendar position open (its 08:35-14:55 decisions would
   otherwise add to open risk), and is flat on the others.
2. **Cost at the real order size.** A sleeve run at ``u`` units of USD 3k earns
   ``u * (gross - orders * cost(3u))`` yield bp per 3k unit, two orders per trade, ZN for the
   calendar sleeves and ZF for OFI-1b. At ``u = 1`` this is the panel's desk net.
3. **References.** (a) the fixed-weight book of the panel report (inverse-volatility weights
   fitted on development, always on); (b) the sum book: every sleeve at 3k on every trade, which
   breaks the cap on overlap sessions (counted).
4. **OFI-1b one minute late.** The published per-trade change at 3k when OFI-1b enters one minute
   later (development -0.0389, validation +0.0140, holdout -0.0625 bp; ``OFI-1/claude/round2.json``
   and ``OFI-1/holdout_ofi1.json``) is applied to every OFI-1b trade in that window.
5. **Capacity (no cap).** Each sleeve alone at the order size that maximises its expected USD P&L
   on development (``DeskCost.max_pnl_size`` with the development mean gross per trade), applied
   unchanged to validation and holdout; P&L summed. This answers "how much can these rules make",
   not the 3k-risk target.

Holdout rows reuse the components' published holdouts (selection bias: these three were kept
partly because their holdouts were positive). Validation is the honest estimate.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.combo.panel import combine_pnl, equal_risk_weights, read_panel, shared_sessions
from ustalpha.eval.desk_cost import load

OUT = Path(__file__).with_name("book.json")
RULES = ("FOMC-1 H1", "EOM-1", "OFI-1b")
CALENDAR = ("FOMC-1 H1", "EOM-1")
ROOT = {"FOMC-1 H1": "ZN", "EOM-1": "ZN", "OFI-1b": "ZF"}
DELAY_SHIFT = {"development": 0.04382 - 0.08275, "validation": 0.03571 - 0.02175,
               "holdout": -0.00545 - 0.05696}  # fmt: skip
WINDOWS = ("development", "validation", "holdout")
BUDGET_K = 3.0


def costs() -> dict[str, object]:
    """Desk cost model by CME root."""
    return {c.root: c for c in load().values() if c.root in set(ROOT.values())}


def frame(panel: pd.DataFrame, window: str) -> pd.DataFrame:
    """Shared sessions of the three sleeves: gross, n_trades and active per rule."""
    rows = shared_sessions(panel, RULES, window)
    out = pd.DataFrame(index=rows.index)
    sub = panel.loc[panel["window"].eq(window) & panel["rule"].isin(RULES)]
    trades = sub.pivot(index="session_date", columns="rule", values="n_trades")  # noqa: PD010
    for r in RULES:
        out[("gross", r)] = rows[("gross_bp", r)].astype(float)
        out[("net3", r)] = rows[("desk_net_bp", r)].astype(float)
        out[("active", r)] = rows[("active", r)].astype(bool)
        out[("trades", r)] = trades[r].reindex(rows.index).fillna(0).astype(int)
    out.columns = pd.MultiIndex.from_tuples(out.columns)
    return out


def calendar_units(f: pd.DataFrame) -> pd.DataFrame:
    """Units of 3k for each calendar trade, booked on its exit session (rule 1)."""
    open_n = f["active"][list(CALENDAR)].sum(axis=1)
    units = pd.DataFrame(0.0, index=f.index, columns=list(CALENDAR))
    for r in CALENDAR:
        act = f["active"][r].to_numpy()
        trades = f["trades"][r].to_numpy()
        col = units.columns.get_loc(r)
        start: int | None = None
        for i in range(len(act)):
            if not act[i]:
                start = None
                continue
            start = i if start is None else start
            if trades[i] > 0:  # the exit session books the trade
                units.iloc[i, col] = 1.0 / float(open_n.iloc[start : i + 1].max())
                start = None
    return units


def sleeve_pnl(gross: pd.Series, trades: pd.Series, units: pd.Series, cost: object) -> pd.Series:
    """Rule 2: u * (gross - 2 n cost(3u)), yield bp per 3k unit."""
    c = np.array([cost.order_cost_bp(BUDGET_K * u) if u > 0 else 0.0 for u in units])  # type: ignore[attr-defined]
    return units * (gross - 2 * trades * c)


def stats(x: pd.Series) -> dict[str, float]:
    """Yield bp and USD a session and annualised Sharpe over all sessions."""
    return {
        "sessions": len(x),
        "net_bp_per_session": round(float(x.mean()), 4),
        "usd_per_session": round(float(x.mean()) * 3000, 0),
        "sharpe_annual": round(float(x.mean() / x.std() * np.sqrt(252)), 2),
    }


def books(
    panel: pd.DataFrame, window: str, cm: dict[str, object], *, late: bool
) -> dict[str, object]:
    """Cap, sum and fixed-weight books for one window."""
    f = frame(panel, window)
    shift = DELAY_SHIFT[window] if late else 0.0
    ofi_gross = f["gross"]["OFI-1b"] + shift * f["trades"]["OFI-1b"]
    cal_units = calendar_units(f)
    cal_open = f["active"][list(CALENDAR)].any(axis=1)
    ofi_units = (~cal_open).astype(float).where(f["trades"]["OFI-1b"] > 0, 0.0)
    cap = sum(
        sleeve_pnl(f["gross"][r], f["trades"][r], cal_units[r], cm[ROOT[r]]) for r in CALENDAR
    ) + sleeve_pnl(ofi_gross, f["trades"]["OFI-1b"], ofi_units, cm["ZF"])
    ones = pd.Series(1.0, index=f.index)
    total = sum(
        sleeve_pnl(f["gross"][r], f["trades"][r], ones.where(f["trades"][r] > 0, 0.0), cm[ROOT[r]])
        for r in CALENDAR
    ) + sleeve_pnl(
        ofi_gross, f["trades"]["OFI-1b"], ones.where(f["trades"]["OFI-1b"] > 0, 0.0), cm["ZF"]
    )
    w = equal_risk_weights(panel, RULES)
    fixed = combine_pnl(panel, w, window)["desk_net_bp"].reindex(f.index)
    if late:
        fixed = fixed + w["OFI-1b"] * DELAY_SHIFT[window] * f["trades"]["OFI-1b"]
    n_open = f["active"].sum(axis=1)
    return {
        "cap": stats(cap),
        "sum": stats(total),
        "fixed_weight": stats(fixed),
        "sum_breaks_cap_sessions": int((n_open >= 2).sum()),
        "ofi_trades_kept_in_cap": int((f["trades"]["OFI-1b"] * ofi_units).sum()),
        "ofi_trades_all": int(f["trades"]["OFI-1b"].sum()),
        "calendar_trades_at_half": int(((cal_units > 0) & (cal_units < 1)).sum().sum()),
        "calendar_trades": int((cal_units > 0).sum().sum()),
    }


def capacity(panel: pd.DataFrame, cm: dict[str, object]) -> dict[str, object]:
    """Rule 5: each sleeve at its development P&L-maximising size, no cap."""
    out: dict[str, object] = {}
    dev = frame(panel, "development")
    sizes = {}
    for r in RULES:
        g = float(dev["gross"][r].sum() / dev["trades"][r].sum())
        k, _ = cm[ROOT[r]].max_pnl_size(g)  # type: ignore[attr-defined]
        sizes[r] = round(k, 2)
    out["size_k"] = sizes
    for window in WINDOWS:
        f = frame(panel, window)
        usd = sum(
            1000.0
            * sizes[r]
            * (f["gross"][r] - 2 * f["trades"][r] * cm[ROOT[r]].order_cost_bp(sizes[r]))  # type: ignore[attr-defined]
            for r in RULES
        )
        out[window] = {
            "usd_per_session": round(float(usd.mean()), 0),
            "sharpe_annual": round(float(usd.mean() / usd.std() * np.sqrt(252)), 2),
            "peak_gross_dv01_k": round(sum(sizes.values()), 1),
        }
    return out


def main() -> None:
    """Build every book in every window and write book.json."""
    panel = read_panel()
    cm = costs()
    res: dict[str, object] = {"rules": list(RULES), "budget_dv01_k": BUDGET_K}
    for window in WINDOWS:
        res[window] = {
            "on_time": books(panel, window, cm, late=False),
            "ofi_one_minute_late": books(panel, window, cm, late=True),
        }
    res["capacity_no_cap"] = capacity(panel, cm)
    OUT.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
