"""COMBO-1, Claude: equal risk contributions on shrunk weekly correlations (Deep Research #16).

Usage: uv run --locked python research/signals/COMBO-1/claude/erc.py

Reads the private daily panel (``ustalpha.combo.panel.read_panel``) and writes ``results.json``
beside this file. Weights are fitted on development only and applied unchanged to validation and
holdout (the holdouts are the components' already published ones, so the holdout row is a
reuse, not a fresh test). Method, fixed before running:

1. weekly desk-net P&L per sleeve (sum of daily yield bp per USD 3k DV01, weeks ending Friday) on
   the development sessions every sleeve covers; weekly sums catch multi-day trades whose P&L is
   booked on the exit day;
2. correlation shrunk halfway toward 0.10 (rho = 0.5 * sample + 0.5 * 0.10), negatives floored at 0;
3. equal risk contributions on that covariance (weights sum to one);
4. compared with Codex's inverse-volatility weights (daily development volatility).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.combo.panel import combine_pnl, equal_risk_weights, read_panel, shared_sessions

OUT = Path(__file__).with_name("results.json")
RHO0, DELTA = 0.10, 0.5
SETS = {
    "three": ("FOMC-1 H1", "EOM-1", "OFI-1b"),
    "five": ("FOMC-1 H1", "EOM-1", "OFI-1b", "AUC-1", "GK-112C"),
}


def weekly_net(panel: pd.DataFrame, rules: tuple[str, ...]) -> pd.DataFrame:
    """Weekly sums of daily desk-net bp on development sessions shared by every rule."""
    dev = shared_sessions(panel, rules, "development")
    net = dev.reindex(columns=["desk_net_bp"], level=0).droplevel(0, axis=1).astype(float)
    net.index = pd.to_datetime(net.index)
    return net.resample("W-FRI").sum()


def shrunk_cov(weekly: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(shrunk covariance, shrunk correlation) from weekly P&L."""
    vol = weekly.std()
    r = (DELTA * weekly.corr().to_numpy() + (1 - DELTA) * RHO0).clip(min=0.0)
    np.fill_diagonal(r, 1.0)
    rho = pd.DataFrame(r, index=weekly.columns, columns=weekly.columns)
    return rho * np.outer(vol, vol), rho


def erc(cov: pd.DataFrame, iters: int = 10_000) -> pd.Series:
    """Equal-risk-contribution weights (sum one) by the fixed-point iteration w_i ~ 1 / (C w)_i."""
    c = cov.to_numpy()
    w = 1.0 / np.sqrt(np.diag(c))
    w /= w.sum()
    for _ in range(iters):
        new = 1.0 / (c @ w)
        new /= new.sum()
        if np.max(np.abs(new - w)) < 1e-12:
            break
        w = new
    return pd.Series(w, index=cov.index, name="weight")


def summary(panel: pd.DataFrame, w: pd.Series) -> dict[str, dict[str, float]]:
    """Desk-net bp and USD per session and annualised Sharpe, all sessions, per window."""
    out = {}
    for window in ("development", "validation", "holdout"):
        c = combine_pnl(panel, w, window)
        if c.empty:
            continue
        x = c["desk_net_bp"]
        out[window] = {
            "sessions": len(x),
            "net_bp_per_session": round(float(x.mean()), 4),
            "usd_per_session": round(float(x.mean()) * 3000, 0),
            "sharpe_annual": round(float(x.mean() / x.std() * np.sqrt(252)), 2),
        }
    return out


def collisions(panel: pd.DataFrame, rules: tuple[str, ...]) -> dict[str, int]:
    """Development sessions on which two or more sleeves are active (open risk)."""
    dev = shared_sessions(panel, rules, "development")
    active = dev.reindex(columns=["active"], level=0).droplevel(0, axis=1).astype(bool)
    n = active.sum(axis=1)
    return {
        "sessions": len(n),
        "two_or_more_active": int((n >= 2).sum()),
        "max_active": int(n.max()),
    }


def main() -> None:
    """Fit both weightings on development and write results.json."""
    panel = read_panel()
    res: dict[str, object] = {"method": {"rho0": RHO0, "delta": DELTA, "frequency": "weekly"}}
    for name, rules in SETS.items():
        weekly = weekly_net(panel, rules)
        cov, rho = shrunk_cov(weekly)
        w_erc = erc(cov)
        w_iv = equal_risk_weights(panel, rules)
        res[name] = {
            "rules": list(rules),
            "weeks": len(weekly),
            "weekly_corr_sample": weekly.corr().round(4).to_dict(),
            "weekly_corr_shrunk": rho.round(4).to_dict(),
            "weights_erc": w_erc.round(4).to_dict(),
            "weights_inverse_vol": w_iv.round(4).to_dict(),
            "erc": summary(panel, w_erc),
            "inverse_vol": summary(panel, w_iv),
            "collisions_development": collisions(panel, rules),
        }
    OUT.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "method"}, indent=1)[:4000])


if __name__ == "__main__":
    main()
