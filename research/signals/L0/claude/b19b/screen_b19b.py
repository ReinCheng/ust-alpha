"""L0 batch 19b screen (Claude): B2 ROLLFV-1 as registered, and B1b LBASIS-1 with a fitted hedge.

Binding: ``research/signals/L0/batch_2026-12-08_b19b_basis.md`` and, for everything it does not
change, ``batch_2026-12-08_b19_basis.md``. The engine is the batch 19 main screen
(``../b19main/screen_b19main.py``, imported unchanged): its rulings R1-R19 stand; the rulings added
here are ``RULINGS_19B``, written before any return was computed. Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b19b/screen_b19b.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file: no price
level, no trade ledger, no desk-cost parameter, no null value. Development 2018-01-02..2020-12-31
only; the last date read per source is asserted and recorded.
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.cashrv import cards, financing, marks, pnl, windows
from ustalpha.data import basis as basis_data


def _load_main() -> ModuleType:
    path = Path(__file__).resolve().parent.parent / "b19main" / "screen_b19main.py"
    spec = importlib.util.spec_from_file_location("screen_b19main", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load the batch 19 engine from {path.name}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules["screen_b19main"] = module
    spec.loader.exec_module(module)
    return module


sb: Final = _load_main()
ENGINE_PATH: Final = Path(sb.__file__)

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
H1B: Final = "LBASIS-1/H1b/beta10"
B2_H1: Final = "ROLLFV-1/H1/fnd"
B2_S1: Final = "ROLLFV-1/S1/am"
BETA_WINDOW: Final = 60
BETA_MIN_PAIRS: Final = 40
BETA_BOUNDS: Final = (0.8, 1.25)

RULINGS_19B: Final = (
    "R20 Engine: the batch 19 main screen's code and rulings R1-R19, unchanged. B2 H1 and S1 are "
    "its R15-R17 exactly; C0.3 does not apply to B2 (19b).",
    "R21 Beta pairs: for root r and session d, the pair uses the decision row of d (the front "
    "CTD and contract known at 13:00 on d): y = CTD clean 15:30 eod_px(d) - eod_px(previous "
    "session), x = CF x (15:30 mark(d) - 15:30 mark(previous session)) of that dated contract. A "
    "pair is used only if both cash marks pass the spike rule and both futures marks exist; no "
    "decision row on d: no pair. Pairs never span two CUSIPs or two contracts.",
    "R22 Beta at decision day t = OLS slope (with intercept) of y on x over the pairs of the 60 "
    "sessions before t (t excluded; pair d's eod is public at 13:00 on the next price date, so "
    "every pair is public by t's 13:00 decision), clipped to 0.8-1.25. Beta = 1 when t has fewer "
    "than 60 earlier development sessions (the card's 'first 60 sessions') or fewer than 40 "
    "valid pairs in the window.",
    "R23 H1b trade: batch 19 B1 H1 (R2-R10) with futures contracts = cash face x CF x beta / "
    "contract face, beta fixed at entry. The futures order is costed at its own size, beta x USD "
    "3k DV01 (desk-v1 inside its fitted range), and weighted by beta in bp per unit of CTD DV01; "
    "the cash order is unchanged. The delay check keeps the entry beta.",
    "R24 Split of H1b gross: carry (R19, from the CF-hedged gross), net-basis change (CF-hedged "
    "gross - carry) and the beta overlay = -CF x (beta - 1) x dF / DV01, so carry + basis change "
    "+ overlay = gross.",
    "R25 C0.3b: the batch 19 C0.2 control trades re-hedged at their entry beta; per root and "
    "year, corr(daily gross, futures yield change), the yield change being -CF x dF / CTD DV01 "
    "per 100 (entry day excluded). Reported, not a stop rule. The same on H1b trade-days.",
    "R26 ZT+ZF alone: the H1b book restricted to ZT and ZF trades, reported as a snooped "
    "diagnostic (gate numbers shown, decides nothing). Trial rows for diagnostics carry the H1b "
    "candidate id with a 'diag_' metric prefix and a note.",
    "R27 B1 diagnostics of batch 19 on H1b: by root and year, IRR - SOFR deciles, March-April "
    "2020 alone, BGCR financing, Z3N from 2020-07-14 (beta from its own pairs), correlation "
    "with CRES-1 H1b (cashrv re-run) and EOM-1 daily net.",
    "R28 Output: results.json drops non-finite numbers (their keys are listed under "
    "'non_finite_fields'); trials.jsonl rows are finite only.",
)


# ---------------------------------------------------------------------------------------------
# Beta
# ---------------------------------------------------------------------------------------------


def beta_pairs(book: Any, rows: pd.DataFrame, root: str) -> pd.DataFrame:
    """R21: daily (y, x) pairs per session in clean points per 100, NaN when not usable."""
    cal = book.calendar
    mine = rows.loc[rows["root"].eq(root)].set_index("day")
    ys, xs = [], []
    for i, day in enumerate(cal.sessions):
        y = x = math.nan
        if i > 0 and day in mine.index:
            row = mine.loc[day]
            prev = cal.sessions[i - 1]
            cusip, cm, cf = str(row["cusip"]), row["cm"], float(row["conversion_factor"])
            a, b = book.cash_row(cusip, prev), book.cash_row(cusip, day)
            px = book.px(root, cm)
            if (
                a is not None
                and b is not None
                and bool(a["checked"])
                and bool(b["checked"])
                and prev in px.index
                and day in px.index
            ):
                y = float(b["eod_px"]) - float(a["eod_px"])
                x = cf * (float(px.loc[day]) - float(px.loc[prev]))
        ys.append(y)
        xs.append(x)
    return pd.DataFrame({"y": ys, "x": xs}, index=pd.Index(list(cal.sessions)))


def beta_series(
    pairs: pd.DataFrame,
    *,
    window: int = BETA_WINDOW,
    min_pairs: int = BETA_MIN_PAIRS,
    bounds: tuple[float, float] = BETA_BOUNDS,
) -> pd.Series:
    """R22: beta for each session from the pairs of the previous ``window`` sessions only."""
    y, x = pairs["y"].to_numpy(dtype=float), pairs["x"].to_numpy(dtype=float)
    out = np.ones(len(pairs))
    for i in range(window, len(pairs)):
        yy, xx = y[i - window : i], x[i - window : i]
        ok = np.isfinite(yy) & np.isfinite(xx)
        if ok.sum() < min_pairs:
            continue
        xc = xx[ok] - xx[ok].mean()
        var = float(xc @ xc)
        if var <= 0:
            continue
        slope = float(xc @ (yy[ok] - yy[ok].mean())) / var
        out[i] = min(max(slope, bounds[0]), bounds[1])
    return pd.Series(out, index=pairs.index, name="beta")


# ---------------------------------------------------------------------------------------------
# H1b path
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Hedged:
    """A batch 19 long-basis trade and its entry beta (hedge = CF x beta)."""

    trade: Any
    beta: float

    @property
    def scaled(self) -> Any:
        """The engine trade with its hedge ratio multiplied by beta."""
        intent = replace(self.trade.intent, cf=self.trade.intent.cf * self.beta)
        return replace(self.trade, intent=intent)


def futures_order_delta(book: Any, root: str, beta: float) -> float:
    """R23: beta-sized futures order cost minus the engine's 3k order, bp per unit CTD DV01."""
    costs = book.market.costs
    name = sb.futures_cost_name(root, costs)
    return beta * costs.per_order_bp(name, beta) - costs.per_order_bp(name)


def b1b_path(book: Any, hedged: Hedged, carry: pnl.Carry = pnl.GC) -> pd.DataFrame:
    """Daily H1b P&L: engine path at CF x beta plus the beta-sized futures order costs."""
    path = sb.b1_path(book, hedged.scaled, carry)
    delta = futures_order_delta(book, hedged.trade.intent.root, hedged.beta)
    adjust = np.zeros(len(path))
    adjust[0] += delta
    adjust[-1] += delta
    fut_dy = path["hedge_bp"] / hedged.beta
    return path.assign(
        cost_bp=path["cost_bp"] + adjust,
        net_bp=path["net_bp"] - adjust,
        stress_net_bp=path["stress_net_bp"] - 2 * adjust,
        fut_dy_bp=fut_dy,
        overlay_bp=path["hedge_bp"] - fut_dy,
    )


def simulate_b1b(book: Any, hedged: Sequence[Hedged], carry: pnl.Carry = pnl.GC) -> Any:
    """Daily H1b book with per-trade sums (conserved by the engine's ``run_paths``)."""
    paths = [b1b_path(book, h, carry) for h in hedged]
    meta = [
        sb.b1_meta(h.trade) | {"sessions_held": len(p) - 1, "beta": h.beta}
        for h, p in zip(hedged, paths, strict=True)
    ]
    return sb.run_paths(book.calendar.sessions, meta, paths)


def round_trips_b1b(book: Any, hedged: Sequence[Hedged]) -> dict[str, float]:
    """Mean four-order round trip per trade by root, from the order slate only."""
    values: dict[str, list[float]] = {}
    for h in hedged:
        entry, exit_ = sb.b1_orders(book, h.trade)
        delta = futures_order_delta(book, h.trade.intent.root, h.beta)
        values.setdefault(h.trade.intent.root, []).append(entry + exit_ + 2 * delta)
    return {root: float(np.mean(v)) for root, v in values.items()}


def corr_table(paths: Sequence[pd.DataFrame], roots: Sequence[str]) -> dict[str, Any]:
    """R25: per root and year correlation of daily gross with the futures yield change."""
    frames: dict[str, list[pd.DataFrame]] = {}
    for path, root in zip(paths, roots, strict=True):
        part = path.iloc[1:].assign(year=[d.year for d in path.index[1:]])
        frames.setdefault(root, []).append(part)
    out: dict[str, Any] = {}
    for root, parts in frames.items():
        pooled = pd.concat(parts)
        out[root] = {
            "trade_days": len(pooled),
            "corr": float(pooled["gross_bp"].corr(pooled["fut_dy_bp"])),
            "corr_by_year": {
                str(y): float(g["gross_bp"].corr(g["fut_dy_bp"])) for y, g in pooled.groupby("year")
            },
        }
    return out


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Output:
    """Aggregate results and finite trial rows (duck-compatible with the engine's Output)."""

    code: str
    results: dict[str, Any] = field(default_factory=dict)
    trials: list[dict[str, Any]] = field(default_factory=list)

    def trial(
        self,
        candidate: str,
        metric: str,
        value: float,
        *,
        unit: str,
        n_obs: int,
        note: str = "",
    ) -> None:
        """Append a finite trial row; non-finite values are not written."""
        if not math.isfinite(float(value)):
            return
        self.trials.append(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok",
                "note": note,
            }
        )

    def record_card(self, candidate: str, verdict: Mapping[str, Any], prefix: str = "") -> None:
        """Trial rows of one card's gate metrics."""
        m = verdict["metrics"]
        note = "diagnostic only (snooped), decides nothing" if prefix else ""
        units = {
            "trades": ("count", m["trades"]),
            "net_daily_bp": ("bp", m["sessions"]),
            "net_daily_t": ("t", m["sessions"]),
            "gross_daily_bp": ("bp", m["sessions"]),
            "gross_daily_t": ("t", m["sessions"]),
            "usd_per_day_net": ("usd", m["sessions"]),
            "gross_bp_per_trade": ("bp", m["trades"]),
            "net_bp_per_trade": ("bp", m["trades"]),
            "round_trip_bp_per_trade": ("bp", m["trades"]),
            "gross_over_round_trip": ("ratio", m["trades"]),
            "delayed_gross_bp_per_trade": ("bp", m["delayed_trades"]),
            "stress_net_daily_bp": ("bp", m["sessions"]),
            "net_2018_bp": ("bp", m["sessions"]),
            "net_2019_bp": ("bp", m["sessions"]),
            "net_2020_bp": ("bp", m["sessions"]),
            "net_ex_march_april_2020_bp": ("bp", m["sessions"]),
        }
        for name, (unit, n) in units.items():
            self.trial(candidate, prefix + name, float(m[name]), unit=unit, n_obs=int(n), note=note)
        for gate, state in verdict["gates"].items():
            self.trial(
                candidate,
                f"{prefix}gate_{gate}",
                int(state),
                unit="bool",
                n_obs=m["sessions"],
                note=note,
            )

    def save(self) -> None:
        """Write results.json (no nulls) and trials.jsonl."""
        dropped: list[str] = []
        clean = _clean(self.results, "", dropped)
        clean["non_finite_fields"] = dropped
        (OUT / "results.json").write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
        with (OUT / "trials.jsonl").open("w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in self.trials)


def _clean(value: Any, path: str, dropped: list[str]) -> Any:
    """JSON-safe copy without nulls: non-finite numbers and None are dropped and listed."""
    match value:
        case Mapping():
            out: Any = {}
            for k, v in value.items():
                item = _clean(v, f"{path}/{k}", dropped)
                if item is not _DROP:
                    out[str(k)] = item
        case list() | tuple():
            out = [x for x in (_clean(v, path, dropped) for v in value) if x is not _DROP]
        case bool() | str():
            out = value
        case int() | np.integer():
            out = int(value)
        case float() | np.floating():
            out = float(value) if math.isfinite(float(value)) else _DROP
        case date():
            out = value.isoformat()
        case None:
            out = _DROP
        case _:
            out = str(value)
    if out is _DROP:
        dropped.append(path)
    return out


_DROP: Final = object()


# ---------------------------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------------------------


def figure_cumulative(runs: Mapping[str, Any]) -> None:
    """Figure 1: cumulative daily net of H1b and the two B2 rules."""
    fig = Figure(figsize=(8, 4))
    FigureCanvasAgg(fig)
    axis = fig.add_subplot()
    for label, run in runs.items():
        series = run.daily["net_bp"].cumsum()
        axis.plot(pd.to_datetime(list(series.index)), series.to_numpy(), label=label, lw=1.2)
    axis.axhline(0, color="grey", lw=0.6)
    axis.set(
        title="Batch 19b: cumulative daily net, development 2018-2020",
        xlabel="Session",
        ylabel="Cumulative net, bp per USD 3k DV01 unit",
    )
    axis.legend(frameon=False, fontsize=8, loc="upper left")
    fig.savefig(OUT / "fig1_cumulative_net.png", dpi=150, bbox_inches="tight")


def figure_c03(cf: Mapping[str, Any], beta: Mapping[str, Any]) -> None:
    """Figure 2: C0.3 (CF hedge) and C0.3b (beta hedge) correlations by root."""
    roots = [r for r in sb.ROOTS if r in cf and r in beta]
    fig = Figure(figsize=(8, 4))
    FigureCanvasAgg(fig)
    axis = fig.add_subplot()
    width = 0.2
    series = (
        ("CF hedge 2018-19", cf, ("2018", "2019")),
        ("CF hedge 2020", cf, ("2020",)),
        ("beta hedge 2018-19", beta, ("2018", "2019")),
        ("beta hedge 2020", beta, ("2020",)),
    )
    for k, (label, table, years) in enumerate(series):
        values = [
            float(
                np.mean(
                    [table[r]["corr_by_year"][y] for y in years if y in table[r]["corr_by_year"]]
                )
            )
            for r in roots
        ]
        axis.bar(np.arange(len(roots)) + (k - 1.5) * width, values, width, label=label)
    axis.axhline(0.3, color="red", lw=0.8, ls="--", label="batch 19 C0.3 limit")
    axis.set_xticks(np.arange(len(roots)), roots)
    axis.set(
        title="Control trades: daily long-basis P&L vs futures yield change",
        xlabel="Root",
        ylabel="Pearson correlation (2018-19: mean of the two years)",
    )
    axis.legend(frameon=False, fontsize=8, loc="upper left")
    fig.savefig(OUT / "fig2_c03_cf_vs_beta.png", dpi=150, bbox_inches="tight")


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def run_b2(output: Output, book: Any, table: pd.DataFrame) -> dict[str, Any]:
    """B2 H1 and S1 through the engine (round trips are saved before returns)."""
    trades = sb.plan_b2_all(output, book, table)
    runs = sb.run_b2(output, book, trades)
    fallback = [t for t in trades if t.fallback_entry]
    survey = [t for t in trades if not t.fallback_entry]
    h1 = runs[B2_H1]
    entries = h1.trades.assign(fallback=h1.trades["fallback_entry"].astype(bool))
    output.results["b2_diagnostics"] = {
        "entries_survey_signal": len(survey),
        "entries_fallback_signal": len(fallback),
        "by_signal_source": sb.group_table(entries, ["fallback"]),
        "by_root_side": sb.group_table(h1.trades, ["root", "side"]),
        "mean_abs_cheapness_32_at_entry": float(h1.trades["cheap_32"].abs().mean()),
        "exits_before_fnd_minus_2": int(sum(t.exit < t.cap for t in trades)),
    }
    return runs


def c03b(
    output: Output,
    book: Any,
    table: pd.DataFrame,
    rows: pd.DataFrame,
    betas: Mapping[str, pd.Series],
) -> None:
    """R25: C0.3 on the batch 19 control trades with the CF hedge and with the entry beta."""
    _, cf_paths, controls = sb.c0_identity(book, table, rows)
    control_beta = [
        Hedged(trade=t, beta=float(betas[t.intent.root].loc[t.entry])) for t in controls
    ]
    cf_control = [b1b_path(book, Hedged(trade=t, beta=1.0)) for t in controls]
    beta_control = [b1b_path(book, h) for h in control_beta]
    control_roots = [t.intent.root for t in controls]
    c03_cf = corr_table(cf_control, control_roots)
    c03_beta = corr_table(beta_control, control_roots)
    if len(cf_paths) != len(cf_control):
        msg = "control trade count changed"
        raise AssertionError(msg)
    output.results["c03b"] = {"cf_hedge": c03_cf, "beta_hedge": c03_beta}
    for root in sb.ROOTS:
        if root in c03_beta:
            output.trial(
                H1B,
                f"c03b_corr_{root}",
                c03_beta[root]["corr"],
                unit="corr",
                n_obs=c03_beta[root]["trade_days"],
                note="control trades, beta hedge; reported, not a stop rule",
            )


def b1b_diagnostics(
    output: Output,
    book: Any,
    *,
    table: pd.DataFrame,
    rows: pd.DataFrame,
    runs: tuple[Any, Sequence[Hedged], Sequence[Hedged]],
    betas: Mapping[str, pd.Series],
) -> None:
    """R24, R26, R27: split, ZT+ZF, deciles, spring 2020, BGCR and Z3N for H1b."""
    base, hedged, delayed_hedged = runs
    diag: dict[str, Any] = {}
    cf_hedged_gross = base.trades["gross_bp"] - base.trades["overlay_bp"]
    split = sb.carry_split(
        book, table, replace(base, trades=base.trades.assign(gross_bp=cf_hedged_gross))
    )
    split["overlay_bp_per_trade"] = float(base.trades["overlay_bp"].mean())
    split["overlay_by_root"] = {
        root: float(g["overlay_bp"].mean()) for root, g in base.trades.groupby("root")
    }
    diag["carry_basis_overlay_split"] = split
    diag["c03b_on_h1b_trade_days"] = corr_table(
        list(base.paths), [str(r) for r in base.trades["root"]]
    )
    diag["irr_minus_sofr_deciles"] = sb.spread_deciles(base)
    idx = pd.DatetimeIndex(pd.to_datetime(list(base.daily.index)))
    spring = (idx >= pd.Timestamp(sb.SPRING[0])) & (idx <= pd.Timestamp(sb.SPRING[1]))
    entered = base.trades["entry"].between(sb.SPRING[0], sb.SPRING[1])
    diag["march_april_2020"] = {
        "sessions": int(spring.sum()),
        "net_daily_bp": float(base.daily["net_bp"][spring].mean()),
        "net_sum_bp": float(base.daily["net_bp"][spring].sum()),
        "trades_entered": int(entered.sum()),
        "net_bp_per_trade_entered": float(base.trades.loc[entered, "net_bp"].mean()),
    }
    # ZT + ZF alone (snooped diagnostic)
    keep = [h for h in hedged if h.trade.intent.root in {"ZT", "ZF"}]
    keep_delayed = [h for h in delayed_hedged if h.trade.intent.root in {"ZT", "ZF"}]
    ztzf = sb.gates(simulate_b1b(book, keep), simulate_b1b(book, keep_delayed), two_of_three=False)
    diag["zt_zf_only_snooped"] = ztzf
    output.record_card(H1B, ztzf, prefix="diag_ztzf_")
    # BGCR financing
    bgcr_market = replace(
        book.market,
        financing=financing.financing_fractions(
            sb.read_bgcr(), book.market.sessions, list(book.market.settlement.dt.date)
        ),
    )
    bgcr = simulate_b1b(replace(book, market=bgcr_market), hedged)
    diag["bgcr_financing"] = {
        "net_daily_bp": float(bgcr.daily["net_bp"].mean()),
        "net_daily_t": cards.se_floor(bgcr.daily["net_bp"]).t,
        "net_bp_per_trade": float(bgcr.trades["net_bp"].mean()),
    }
    # Z3N
    z_rows = rows.loc[rows["root"].eq("Z3N") & rows["day"].ge(sb.Z3N_START)]
    z_variant = sb.BasisVariant(candidate_id="LBASIS-1/D/z3n10b", roots=("Z3N",))
    z_trades, _ = sb.fill_b1(book, sb.b1_intents(z_rows, book.calendar, z_variant), 10)
    if z_trades:
        z_hedged = [Hedged(trade=t, beta=float(betas["Z3N"].loc[t.entry])) for t in z_trades]
        z = simulate_b1b(book, z_hedged)
        days = book.calendar.between(sb.Z3N_START, sb.END)
        zd = z.daily.loc[days]
        diag["z3n"] = {
            "trades": len(z.trades),
            "round_trip_bp_per_trade": float(z.trades["cost_bp"].mean()),
            "gross_bp_per_trade": float(z.trades["gross_bp"].mean()),
            "net_bp_per_trade": float(z.trades["net_bp"].mean()),
            "net_daily_bp": float(zd["net_bp"].mean()),
            "net_daily_t": cards.se_floor(zd["net_bp"]).t,
        }
    output.results["b1b_diagnostics"] = diag


def run_b1b(output: Output, book: Any, table: pd.DataFrame, rows: pd.DataFrame) -> Any:
    """H1b: slate, betas and round trips first; then C0.3b, returns, gates and diagnostics."""
    variant = sb.B1_VARIANTS[0]
    trades, skipped = sb.fill_b1(book, sb.b1_intents(rows, book.calendar, variant), variant.hold)
    roots = (*sb.ROOTS, "Z3N")
    betas = {root: beta_series(beta_pairs(book, rows, root)) for root in roots}
    hedged = [Hedged(trade=t, beta=float(betas[t.intent.root].loc[t.entry])) for t in trades]
    beta_frame = pd.DataFrame(
        {"root": [h.trade.intent.root for h in hedged], "beta": [h.beta for h in hedged]}
    )
    output.results["b1b_slate"] = {
        "trades": len(hedged),
        "by_root": dict(Counter(h.trade.intent.root for h in hedged)),
        "skipped": dict(skipped),
        "round_trips_bp_by_root": round_trips_b1b(book, hedged),
        "beta_at_entry_by_root": {
            root: {
                "mean": float(g["beta"].mean()),
                "p10": float(g["beta"].quantile(0.1)),
                "p90": float(g["beta"].quantile(0.9)),
                "share_at_bounds": float(g["beta"].isin(BETA_BOUNDS).mean()),
                "share_equal_1": float(g["beta"].eq(1.0).mean()),
            }
            for root, g in beta_frame.groupby("root")
        },
    }
    output.save()
    c03b(output, book, table, rows, betas)
    # returns
    base = simulate_b1b(book, hedged)
    delayed_hedged = [
        Hedged(trade=s, beta=h.beta)
        for h in hedged
        if (s := sb.shift_b1(book, h.trade)) is not None
    ]
    delayed = simulate_b1b(book, delayed_hedged)
    verdict = sb.gates(base, delayed, two_of_three=False)
    verdict["by_root"] = sb.group_table(base.trades, ["root"])
    verdict["by_year"] = sb.group_table(base.trades, ["year"])
    verdict["by_root_year"] = sb.group_table(base.trades, ["root", "year"])
    verdict["forced_exits"] = int(base.trades["forced"].sum())
    verdict["usd_per_day_gross"] = verdict["metrics"]["gross_daily_bp"] * sb.DV01_USD
    output.results[H1B] = verdict
    output.record_card(H1B, verdict)
    output.save()
    b1b_diagnostics(
        output,
        book,
        table=table,
        rows=rows,
        runs=(base, hedged, delayed_hedged),
        betas=betas,
    )
    output.save()
    return base


def spring_mask(index: pd.Index) -> np.ndarray:
    """True on development sessions in 2020-03-01..2020-04-30."""
    days = pd.DatetimeIndex(pd.to_datetime(list(index)))
    return np.asarray((days >= pd.Timestamp(sb.SPRING[0])) & (days <= pd.Timestamp(sb.SPRING[1])))


def daily_distribution(net: pd.Series) -> dict[str, Any]:
    """Concentration of the daily book: sd, extremes, and the floored t without them."""
    values = net.to_numpy(dtype=float)
    order = np.argsort(values)
    calm = ~spring_mask(net.index)
    largest = order[::-1][:5]
    return {
        "daily_sd_bp": float(values.std(ddof=1)),
        "best_5_days": {str(net.index[i]): float(values[i]) for i in largest},
        "worst_5_days": {str(net.index[i]): float(values[i]) for i in order[:5]},
        "net_without_best_5_days_bp_per_day": float(np.delete(values, largest).mean()),
        "share_of_net_sum_in_best_5_days": float(values[largest].sum() / values.sum()),
        "ex_march_april_2020": {
            "sessions": int(calm.sum()),
            "net_daily_bp": float(values[calm].mean()),
            "net_daily_t": cards.se_floor(values[calm]).t,
            "daily_sd_bp": float(values[calm].std(ddof=1)),
        },
    }


def main() -> int:
    """B2 first, then B1b, on development only."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output = Output(code=code)
    output.results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [sb.START.isoformat(), sb.END.isoformat()],
        "cost_id": COST_ID,
        "code_sha256": code,
        "engine_sha256": hashlib.sha256(ENGINE_PATH.read_bytes()).hexdigest(),
        "rulings_batch19": list(sb.RULINGS),
        "rulings_batch19b": list(RULINGS_19B),
    }
    table = sb.read_basis()
    prices = windows.read_cash_prices(sample=SAMPLE)
    futures_marks = basis_data.read_futures_marks(sb.START, sb.END, panel_version="v2")
    rates = financing.read_rates(sample=SAMPLE)
    held = marks.read_futures_marks(sample=SAMPLE)
    book = sb.build_book(prices, futures_marks, rates, held)
    rows = sb.decision_rows(table)
    output.results["last_dates_read"] = sb.last_dates(
        basis_table=table["day"],
        fedinvest=pd.to_datetime(prices["date"]),
        futures_marks_basis=futures_marks["session_date"],
        futures_marks_cashrv=[d for frame in held.values() for d in frame.index],
        sofr_effr=pd.to_datetime(rates["date"]).dt.tz_localize(None),
    )
    output.save()
    b2 = run_b2(output, book, table)
    output.save()
    h1b = run_b1b(output, book, table, rows)
    eom = sb.read_eom_daily()
    output.results["last_dates_read"]["eom1_daily"] = max(eom.index).isoformat()
    output.results["last_dates_read"]["bgcr"] = sb.last_dates(
        bgcr=pd.to_datetime(sb.read_bgcr()["date"]).dt.tz_localize(None)
    )["bgcr"]
    net = h1b.daily["net_bp"]
    cres = sb.cres_daily(prices, book.market)
    others = {
        "cres1_h1b_daily_net": cres.reindex(net.index).fillna(0.0),
        "eom1_daily_net": eom.reindex(net.index).fillna(0.0),
        "b2_h1_daily_net": b2[B2_H1].daily["net_bp"],
    }
    calm = ~spring_mask(net.index)
    output.results["b1b_diagnostics"]["correlations"] = {
        name: float(net.corr(series)) for name, series in others.items()
    } | {
        f"{name}_ex_march_april_2020": float(net[calm].corr(series[calm]))
        for name, series in others.items()
    }
    output.results["b1b_diagnostics"]["daily_distribution"] = daily_distribution(net)
    figure_cumulative(
        {"LBASIS-1 H1b beta10": h1b, "ROLLFV-1 H1": b2[B2_H1], "ROLLFV-1 S1 am": b2[B2_S1]}
    )
    c03 = output.results["c03b"]
    figure_c03(c03["cf_hedge"], c03["beta_hedge"])
    output.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
