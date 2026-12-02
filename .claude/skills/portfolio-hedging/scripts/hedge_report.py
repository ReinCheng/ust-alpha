#!/usr/bin/env python3
"""Hedge effectiveness evaluation (VR, ASC 815/IFRS 9, tail risk) and rebalancing simulation."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

ASC815_LOW = 0.80
ASC815_HIGH = 1.25
ASC815_R2_MIN = 0.80


def _tail_metrics(series: np.ndarray, alpha: float = 0.05) -> dict[str, float]:
    """Compute left-tail VaR, CVaR (Expected Shortfall), and max drawdown on a P&L series."""
    q = float(np.quantile(series, alpha))
    tail = series[series <= q]
    cvar = float(np.mean(tail)) if len(tail) > 0 else q
    cum = np.cumsum(series)
    running_max = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    max_dd = float(np.min(cum - running_max))
    return {"var_95": -q, "cvar_95": -cvar, "max_drawdown": -max_dd}


def _audit_pnl_series(
    u: np.ndarray,
    h: np.ndarray,
    blocks: list[str],
    warns: list[str],
) -> None:
    """Validate numeric P&L arrays for NaNs, zero variance, and sign reversal."""
    if np.isnan(u).any() or np.isnan(h).any():
        blocks.append("NaN or non-numeric values found in unhedged_pnl or hedge_pnl.")
        return
    if len(u) < 2:
        return
    std_u = float(np.std(u, ddof=1))
    std_h = float(np.std(h, ddof=1))
    if std_u <= 1e-15:
        blocks.append("Zero variance in unhedged_pnl.")
    if std_h <= 1e-15:
        blocks.append("Zero variance in hedge_pnl.")
    if std_u <= 1e-15 or std_h <= 1e-15:
        return
    corr_uh = float(np.corrcoef(u, h)[0, 1])
    if corr_uh > 0.20:
        blocks.append(
            f"Sign reversal suspected: corr(unhedged_pnl, hedge_pnl) = {corr_uh:+.3f} > 0. "
            "Offsetting hedge P&L must be negatively correlated with unhedged P&L."
        )
    elif corr_uh > -0.20:
        warns.append(
            f"Weak hedge offset correlation: corr(unhedged_pnl, hedge_pnl) = {corr_uh:+.3f}."
        )


def audit_hedge_data(
    df: pd.DataFrame,
    date_col: str = "date",
    unhedged_col: str = "unhedged_pnl",
    hedge_col: str = "hedge_pnl",
) -> dict[str, object]:
    """Validate hedge P&L table before computing effectiveness metrics (fail-closed).

    Sign convention: hedge_col is the signed P&L of the hedge leg so net_pnl = unhedged + hedge.

    Args:
        df: Input DataFrame.
        date_col: Date column name.
        unhedged_col: Unhedged portfolio P&L or return column.
        hedge_col: Signed offsetting hedge-leg P&L or return column.

    Returns:
        Dictionary with `blocking_issues`, `warnings`, and `ok` flag.
    """
    blocks: list[str] = []
    warns: list[str] = []
    for col in (date_col, unhedged_col, hedge_col):
        if col not in df.columns:
            blocks.append(f"Missing required column '{col}'.")
    if blocks:
        return {"ok": False, "blocking_issues": blocks, "warnings": warns}

    if len(df) < 10:
        blocks.append(f"Too few rows ({len(df)} < 10) for reliable hedge evaluation.")

    parsed_dates = pd.to_datetime(df[date_col], errors="coerce")
    if parsed_dates.isna().any():
        blocks.append("Unparseable dates found in date column.")
    else:
        if parsed_dates.duplicated().any():
            blocks.append(f"Found {int(parsed_dates.duplicated().sum())} duplicate dates.")
        if not parsed_dates.is_monotonic_increasing:
            blocks.append("Dates are not monotonically increasing.")

    u = pd.to_numeric(df[unhedged_col], errors="coerce").to_numpy(dtype=float)
    h = pd.to_numeric(df[hedge_col], errors="coerce").to_numpy(dtype=float)
    _audit_pnl_series(u, h, blocks, warns)
    return {"ok": len(blocks) == 0, "blocking_issues": blocks, "warnings": warns}


def compute_effectiveness_metrics(
    unhedged_pnl: np.ndarray,
    hedge_pnl: np.ndarray,
    rolling_window: int = 30,
    periods_per_year: int = 252,
) -> dict[str, object]:
    """Compute hedge effectiveness, ASC 815 / IFRS 9 checks, and tail-risk reduction.

    Sign convention: `hedged_pnl = unhedged_pnl + hedge_pnl` (hedge_pnl offsets unhedged_pnl).

    Args:
        unhedged_pnl: 1D array of unhedged portfolio P&L or returns.
        hedge_pnl: 1D array of signed hedge-leg P&L or returns.
        rolling_window: Window length for rolling dollar-offset stability.
        periods_per_year: Annualization factor for tracking error (default 252).

    Returns:
        Dictionary of effectiveness, accounting corridor, and tail-risk metrics.
    """
    u = np.asarray(unhedged_pnl, dtype=float)
    h = np.asarray(hedge_pnl, dtype=float)
    e = u + h
    n_obs = len(u)

    var_u = float(np.var(u, ddof=1))
    var_e = float(np.var(e, ddof=1))
    std_u = math.sqrt(max(var_u, 0.0))
    std_e = math.sqrt(max(var_e, 0.0))
    vr = 1.0 - var_e / var_u if var_u > 1e-15 else 0.0
    vol_red = 1.0 - std_e / std_u if std_u > 1e-15 else 0.0
    ann_te = std_e * math.sqrt(periods_per_year)

    neg_h = -h
    std_h = float(np.std(neg_h, ddof=1))
    corr_offset = float(np.corrcoef(u, neg_h)[0, 1]) if std_u > 1e-15 and std_h > 1e-15 else 0.0
    r_squared = corr_offset * corr_offset
    reg_slope = float(np.cov(u, neg_h, ddof=1)[0, 1] / var_u) if var_u > 1e-15 else 0.0

    cum_u = float(np.sum(u))
    cum_neg_h = float(np.sum(neg_h))
    denom_floor = 0.25 * std_u * math.sqrt(n_obs)
    do_reliable = abs(cum_u) >= denom_floor and abs(cum_u) > 1e-12
    cum_dollar_offset = float(cum_neg_h / cum_u) if abs(cum_u) > 1e-12 else float("nan")
    do_in_corridor = bool(do_reliable and ASC815_LOW <= cum_dollar_offset <= ASC815_HIGH)

    rolling_pass_rate: float | None = None
    if n_obs >= rolling_window:
        pass_count = 0
        valid_windows = 0
        win_floor = 0.25 * std_u * math.sqrt(rolling_window)
        for i in range(rolling_window, n_obs + 1):
            wu = float(np.sum(u[i - rolling_window : i]))
            wh = float(np.sum(neg_h[i - rolling_window : i]))
            if abs(wu) >= win_floor:
                valid_windows += 1
                ratio = wh / wu
                if ASC815_LOW <= ratio <= ASC815_HIGH:
                    pass_count += 1
        if valid_windows > 0:
            rolling_pass_rate = float(pass_count / valid_windows)

    asc815_reg_pass = bool(r_squared >= ASC815_R2_MIN and ASC815_LOW <= reg_slope <= ASC815_HIGH)
    ifrs9_econ_rel = bool(corr_offset >= 0.70 and vr >= 0.50)

    tail_u = _tail_metrics(u)
    tail_e = _tail_metrics(e)
    cvar_red = 1.0 - tail_e["cvar_95"] / tail_u["cvar_95"] if tail_u["cvar_95"] > 1e-12 else 0.0
    var_red_95 = 1.0 - tail_e["var_95"] / tail_u["var_95"] if tail_u["var_95"] > 1e-12 else 0.0
    mdd_red = (
        1.0 - tail_e["max_drawdown"] / tail_u["max_drawdown"]
        if tail_u["max_drawdown"] > 1e-12
        else 0.0
    )

    return {
        "n_obs": int(n_obs),
        "unhedged_std": float(std_u),
        "hedged_std": float(std_e),
        "annualized_tracking_error": float(ann_te),
        "variance_reduction": float(vr),
        "volatility_reduction": float(vol_red),
        "offset_correlation": float(corr_offset),
        "ols_r_squared": float(r_squared),
        "realized_offset_slope": float(reg_slope),
        "cumulative_dollar_offset": None if math.isnan(cum_dollar_offset) else cum_dollar_offset,
        "dollar_offset_reliable": bool(do_reliable),
        "asc815_dollar_offset_pass": do_in_corridor,
        "asc815_regression_pass": asc815_reg_pass,
        "rolling_dollar_offset_pass_rate": rolling_pass_rate,
        "ifrs9_economic_relationship": ifrs9_econ_rel,
        "unhedged_var_95": tail_u["var_95"],
        "hedged_var_95": tail_e["var_95"],
        "var_95_reduction": float(var_red_95),
        "unhedged_cvar_95": tail_u["cvar_95"],
        "hedged_cvar_95": tail_e["cvar_95"],
        "cvar_95_reduction": float(cvar_red),
        "max_drawdown_reduction": float(mdd_red),
    }


def _issue_verdict(
    audit: dict[str, object],
    primary: dict[str, object],
    is_metrics: dict[str, object] | None,
) -> tuple[str, list[str]]:
    """Determine fail-closed verdict: FIX_DATA, INEFFECTIVE, MARGINAL, or EFFECTIVE."""
    if not bool(audit["ok"]):
        raw_blocks = audit["blocking_issues"]
        block_list = [str(x) for x in raw_blocks] if isinstance(raw_blocks, list) else []
        return "FIX_DATA", block_list

    reasons: list[str] = []
    vr = float(primary["variance_reduction"])
    r2 = float(primary["ols_r_squared"])
    cvar_red = float(primary["cvar_95_reduction"])
    asc_reg = bool(primary["asc815_regression_pass"])

    if vr < 0.50 or r2 < 0.50 or float(primary["hedged_std"]) >= float(primary["unhedged_std"]):
        reasons.append(f"Primary VR={vr:.2%} or R^2={r2:.3f} below minimum 50% effectiveness gate.")
        return "INEFFECTIVE", reasons

    degraded = False
    if is_metrics is not None:
        vr_drop = float(is_metrics["variance_reduction"]) - vr
        if vr_drop > 0.20:
            degraded = True
            reasons.append(
                f"OOS variance reduction dropped {vr_drop:.2%} relative to in-sample "
                f"({float(is_metrics['variance_reduction']):.2%} -> {vr:.2%})."
            )

    if vr < 0.75 or r2 < 0.75 or cvar_red <= 0.0 or degraded or not asc_reg:
        if vr < 0.75:
            reasons.append(f"Variance reduction {vr:.2%} is between 50% and 75%.")
        if r2 < 0.75:
            reasons.append(f"OLS R^2 ({r2:.3f}) is below 0.75 target.")
        if cvar_red <= 0.0:
            reasons.append(f"Tail CVaR(95%) was not reduced ({cvar_red:.2%}).")
        if not asc_reg:
            reasons.append(
                "ASC 815 quantitative regression test (R^2 >= 0.80 and slope in 0.80-1.25) failed."
            )
        return "MARGINAL", reasons

    reasons.append(
        f"VR={vr:.2%}, R^2={r2:.3f}, CVaR(95%) reduced by {cvar_red:.2%}, ASC 815 regression pass."
    )
    return "EFFECTIVE", reasons


def evaluate_hedge_report(
    df: pd.DataFrame,
    *,
    date_col: str = "date",
    unhedged_col: str = "unhedged_pnl",
    hedge_col: str = "hedge_pnl",
    oos_start: str | None = None,
    rolling_window: int = 30,
    out_dir: Path | None = None,
) -> dict[str, object]:
    """Audit data, compute IS/OOS hedge effectiveness, issue verdict, and write report.md.

    Args:
        df: Input DataFrame with date, unhedged P&L, and signed hedge-leg P&L.
        date_col: Date column name.
        unhedged_col: Unhedged P&L/return column.
        hedge_col: Signed offsetting hedge-leg P&L/return column.
        oos_start: Optional YYYY-MM-DD start of out-of-sample evaluation window.
        rolling_window: Window for rolling dollar-offset pass rate.
        out_dir: Optional directory to write `report.md` and `results.json`.

    Returns:
        Full results dictionary including verdict, reasons, audit, and metrics.
    """
    audit = audit_hedge_data(df, date_col=date_col, unhedged_col=unhedged_col, hedge_col=hedge_col)
    if not bool(audit["ok"]):
        verdict, reasons = _issue_verdict(audit, {}, None)
        result: dict[str, object] = {
            "verdict": verdict,
            "reasons": reasons,
            "audit": audit,
            "full_sample": None,
            "in_sample": None,
            "out_of_sample": None,
        }
        if out_dir is not None:
            _write_report_files(out_dir, result)
        return result

    dates = pd.to_datetime(df[date_col])
    u = df[unhedged_col].to_numpy(dtype=float)
    h = df[hedge_col].to_numpy(dtype=float)
    full_m = compute_effectiveness_metrics(u, h, rolling_window=rolling_window)
    is_m: dict[str, object] | None = None
    oos_m: dict[str, object] | None = None

    if oos_start is not None:
        split = pd.Timestamp(oos_start)
        is_mask = np.asarray(dates < split, dtype=bool)
        oos_mask = np.asarray(dates >= split, dtype=bool)
        if int(np.sum(is_mask)) < 5 or int(np.sum(oos_mask)) < 5:
            msg = f"Need >= 5 observations before and after oos_start={oos_start}"
            raise ValueError(msg)
        is_m = compute_effectiveness_metrics(u[is_mask], h[is_mask], rolling_window=rolling_window)
        oos_m = compute_effectiveness_metrics(
            u[oos_mask], h[oos_mask], rolling_window=rolling_window
        )
        primary = oos_m
    else:
        primary = full_m

    verdict, reasons = _issue_verdict(audit, primary, is_m)
    result = {
        "verdict": verdict,
        "reasons": reasons,
        "oos_start": oos_start,
        "audit": audit,
        "full_sample": full_m,
        "in_sample": is_m,
        "out_of_sample": oos_m,
    }
    if out_dir is not None:
        _write_report_files(out_dir, result)
    return result


def simulate_rebalancing(
    unhedged_ret: np.ndarray,
    hedge_instr_ret: np.ndarray,
    target_hedge_ratio: np.ndarray,
    *,
    cost_bps: float = 2.0,
    periodic_steps: Sequence[int] = (5, 21),
    threshold_bands: Sequence[float] = (0.05, 0.10, 0.20),
) -> list[dict[str, object]]:
    """Compare static, periodic, and threshold-band rebalancing net of transaction costs.

    Sign convention: target_hedge_ratio[t] must be causal (known before period t return);
    period t net hedged return is `u[t] - h_held * f[t] - cost`.

    Args:
        unhedged_ret: 1D array of unhedged target returns/P&L.
        hedge_instr_ret: 1D array of unit hedge instrument returns/P&L.
        target_hedge_ratio: 1D array of causal target hedge ratios h*_t.
        cost_bps: One-way transaction cost in basis points per unit of hedge ratio change.
        periodic_steps: Rebalance intervals (in periods) to evaluate.
        threshold_bands: Absolute no-trade band half-widths |h_held - h*_t| > delta.

    Returns:
        List of policy summary dictionaries sorted by net variance reduction descending.
    """
    u = np.asarray(unhedged_ret, dtype=float)
    f = np.asarray(hedge_instr_ret, dtype=float)
    h_star = np.asarray(target_hedge_ratio, dtype=float)
    if not (len(u) == len(f) == len(h_star)) or len(u) < 5:
        msg = "unhedged_ret, hedge_instr_ret, and target_hedge_ratio must share length >= 5"
        raise ValueError(msg)

    var_u = float(np.var(u, ddof=1))

    def _run_policy(name: str, mode: str, param: float) -> dict[str, object]:
        held = float(h_star[0])
        gross_e = np.empty(len(u), dtype=float)
        net_e = np.empty(len(u), dtype=float)
        total_turn = 0.0
        n_trades = 0

        for t in range(len(u)):
            trade = 0.0
            if t > 0:
                should_trade = (mode == "periodic" and t % int(param) == 0) or (
                    mode == "threshold" and abs(h_star[t] - held) > param
                )
                if should_trade:
                    trade = abs(float(h_star[t]) - held)
                    held = float(h_star[t])
                    total_turn += trade
                    n_trades += 1
            g_ret = u[t] - held * f[t]
            cost = trade * cost_bps * 1e-4
            gross_e[t] = g_ret
            net_e[t] = g_ret - cost

        var_g = float(np.var(gross_e, ddof=1))
        var_n = float(np.var(net_e, ddof=1))
        return {
            "policy": name,
            "n_rebalances": int(n_trades),
            "total_turnover": float(total_turn),
            "total_cost": float(total_turn * cost_bps * 1e-4),
            "gross_variance_reduction": float(1.0 - var_g / var_u) if var_u > 1e-15 else 0.0,
            "net_variance_reduction": float(1.0 - var_n / var_u) if var_u > 1e-15 else 0.0,
            "net_tracking_error": float(math.sqrt(max(var_n, 0.0))),
            "mean_net_drag": float(np.mean(net_e - gross_e)),
        }

    policies: list[dict[str, object]] = [_run_policy("static", "static", 0.0)]
    for k in periodic_steps:
        policies.append(_run_policy(f"periodic_{k}", "periodic", float(k)))
    for band in threshold_bands:
        policies.append(_run_policy(f"threshold_{band:.2f}", "threshold", float(band)))
    return sorted(policies, key=lambda p: float(p["net_variance_reduction"]), reverse=True)


def _format_metrics_row(label: str, m: dict[str, object]) -> str:
    """Format one markdown table row for a metrics block."""
    do_val = m["cumulative_dollar_offset"]
    do_str = f"{float(do_val):.2%}" if do_val is not None else "n/a"
    if not bool(m["dollar_offset_reliable"]):
        do_str += " (unreliable)"
    return (
        f"| {label} | {int(m['n_obs'])} | {float(m['variance_reduction']):.2%} | "
        f"{float(m['volatility_reduction']):.2%} | {float(m['ols_r_squared']):.3f} | "
        f"{float(m['realized_offset_slope']):.3f} | {do_str} | "
        f"{float(m['cvar_95_reduction']):.2%} |"
    )


def _write_report_files(out_dir: Path, result: dict[str, object]) -> None:
    """Write structured report.md and results.json into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    lines = [
        "# Hedge Effectiveness Report",
        "",
        f"**Verdict: `{result['verdict']}`**",
        "",
        "## Summary Reasons",
    ]
    reasons = result.get("reasons", [])
    if isinstance(reasons, list):
        lines.extend(f"- {r}" for r in reasons)

    audit = result.get("audit", {})
    if isinstance(audit, dict):
        warns = audit.get("warnings", [])
        if isinstance(warns, list) and warns:
            lines.extend(["", "## Audit Warnings", *(f"- {w}" for w in warns)])

    full_m = result.get("full_sample")
    if isinstance(full_m, dict):
        hdr = "| Sample | N | Var Red. | Vol Red. | OLS R2 | Slope | Dollar Offset | CVaR95 Red. |"
        lines.extend(
            [
                "",
                "## Effectiveness Metrics",
                "",
                hdr,
                "|---|---:|---:|---:|---:|---:|---:|---:|",
                _format_metrics_row("Full", full_m),
            ]
        )
        is_m = result.get("in_sample")
        oos_m = result.get("out_of_sample")
        if isinstance(is_m, dict):
            lines.append(_format_metrics_row("In-Sample", is_m))
        if isinstance(oos_m, dict):
            lines.append(_format_metrics_row("Out-of-Sample", oos_m))

        primary = oos_m if isinstance(oos_m, dict) else full_m
        lines.extend(
            [
                "",
                "## Accounting and Risk Controls (Primary Window)",
                f"- **ASC 815 regression (R2 >= 0.80, slope in 0.80-1.25)**: "
                f"`{primary['asc815_regression_pass']}`",
                f"- **ASC 815 cumulative dollar-offset (80%-125%)**: "
                f"`{primary['asc815_dollar_offset_pass']}` "
                f"(reliable denominator: `{primary['dollar_offset_reliable']}`)",
                f"- **IFRS 9 economic relationship**: `{primary['ifrs9_economic_relationship']}`",
                f"- **Annualized residual tracking error**: "
                f"`{float(primary['annualized_tracking_error']):.4f}`",
            ]
        )

    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _build_parser() -> argparse.ArgumentParser:
    """Create CLI parser for hedge_report.py."""
    parser = argparse.ArgumentParser(
        description="Evaluate hedge effectiveness (ASC 815/IFRS 9/tail risk) and rebalancing."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_eval = sub.add_parser("evaluate", help="Audit hedge P&L CSV and generate report.md.")
    p_eval.add_argument("csv_path", type=Path, help="CSV with date, unhedged_pnl, hedge_pnl.")
    p_eval.add_argument("--date-col", default="date")
    p_eval.add_argument("--unhedged-col", default="unhedged_pnl")
    p_eval.add_argument("--hedge-col", default="hedge_pnl")
    p_eval.add_argument("--oos-start", type=str, default=None, help="OOS split date YYYY-MM-DD.")
    p_eval.add_argument("--rolling-window", type=int, default=30)
    p_eval.add_argument("--out", type=Path, default=None, help="Directory for report.md & JSON.")

    p_reb = sub.add_parser("rebalance", help="Compare static, periodic, and band rebalancing.")
    p_reb.add_argument("csv_path", type=Path, help="CSV with unhedged_ret, hedge_ret, target_h.")
    p_reb.add_argument("--unhedged-col", default="unhedged_ret")
    p_reb.add_argument("--hedge-col", default="hedge_ret")
    p_reb.add_argument("--ratio-col", default="target_h")
    p_reb.add_argument("--cost-bps", type=float, default=2.0)
    p_reb.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run hedge_report CLI."""
    args = _build_parser().parse_args(argv)
    df = pd.read_csv(args.csv_path)
    if args.cmd == "evaluate":
        res: object = evaluate_hedge_report(
            df=df,
            date_col=str(args.date_col),
            unhedged_col=str(args.unhedged_col),
            hedge_col=str(args.hedge_col),
            oos_start=args.oos_start,
            rolling_window=int(args.rolling_window),
            out_dir=args.out,
        )
    else:
        res = simulate_rebalancing(
            unhedged_ret=df[args.unhedged_col].to_numpy(dtype=float),
            hedge_instr_ret=df[args.hedge_col].to_numpy(dtype=float),
            target_hedge_ratio=df[args.ratio_col].to_numpy(dtype=float),
            cost_bps=float(args.cost_bps),
        )
        if args.out is not None:
            args.out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
