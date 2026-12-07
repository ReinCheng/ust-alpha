#!/usr/bin/env python3
"""Build the "how this signal works" figure for each signal paper.

Usage:
    uv run --locked python scripts/build_explainers.py [ID ...]   (default: every signal)

Each figure answers three questions at a glance: what drives the signal, how the next move depends
on the signal (change on change), and when the rule goes long or short. Left panel: the mechanism
(an event-time path or a profile). Right panel: the signal binned against the next-period return,
with the rule's long, short and flat zones shaded. Only development and validation data are used
(the holdout is shown only where it has already been run and published); returns are gross, in
basis points of yield, so no desk-cost figure appears. Output: ``research/signals/<ID>/explainer.png``
(``scripts/build_site.py`` copies it to ``website/figures/<id>/``).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
SIG = REPO / "research" / "signals"

# Palette (validated with the dataviz skill's checker against the page surface #fdfefd):
LONG, SHORT = "#2a78d6", "#e34948"  # diverging poles: long = blue, short = red
FLAT = "#f0efec"  # neutral midpoint
INK, MUTED, GRID = "#19211d", "#5d6a64", "#dfe5e1"
LINE = "#2d3a34"  # data lines that are not a position (paths, means)

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Public Sans", "Helvetica Neue", "Arial", "DejaVu Sans"],
    "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.edgecolor": GRID, "axes.labelcolor": INK, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
    "axes.spines.right": False, "figure.facecolor": "#fdfefd", "axes.facecolor": "#fdfefd",
    "legend.frameon": False, "savefig.dpi": 200,
})  # fmt: skip


def zone(
    ax: plt.Axes, lo: float, hi: float, side: str, label: str | None = None, *, y: float = 0.97
) -> None:
    """Shade an x-range as a LONG, SHORT or FLAT zone, with its label at the top."""
    colour = {"long": LONG, "short": SHORT, "flat": FLAT}[side]
    alpha = 0.10 if side != "flat" else 0.6
    ax.axvspan(lo, hi, color=colour, alpha=alpha, lw=0, zorder=0)
    if label:
        ax.text((lo + hi) / 2, y, label, transform=ax.get_xaxis_transform(), ha="center",
                va="top" if y > 0.5 else "bottom", fontsize=9, fontweight="bold",
                color={"long": LONG, "short": SHORT, "flat": MUTED}[side])  # fmt: skip


def binned(ax: plt.Axes, x: np.ndarray, y: np.ndarray, day: np.ndarray, edges: list[float]) -> None:
    """Mean of y in bins of x with 95% intervals clustered by day; points sized by count."""
    centres, means, half, counts = [], [], [], []
    for lo, hi in pairwise(edges):
        m = (x >= lo) & (x < hi) & np.isfinite(y)
        if m.sum() < 30:
            continue
        per_day = pd.Series(y[m]).groupby(day[m]).mean()
        means.append(float(np.mean(y[m])))
        half.append(1.96 * float(per_day.std(ddof=1) / np.sqrt(len(per_day))))
        counts.append(int(m.sum()))
        xs = x[m]
        centres.append(float(np.clip(np.median(xs), lo if np.isfinite(lo) else -1e9,
                                     hi if np.isfinite(hi) else 1e9)))  # fmt: skip
    ax.axhline(0, color=MUTED, lw=0.8, zorder=1)
    ax.errorbar(centres, means, yerr=half, fmt="none", ecolor=MUTED, elinewidth=1, capsize=2,
                zorder=2)  # fmt: skip
    sizes = 18 + 40 * np.sqrt(np.array(counts) / max(counts))
    ax.scatter(centres, means, s=sizes, color=LINE, edgecolor="#fdfefd", linewidth=1.5, zorder=3)
    lo = min(m - h for m, h in zip(means, half, strict=True))
    hi = max(m + h for m, h in zip(means, half, strict=True))
    pad = 0.12 * (hi - lo)
    ax.set_ylim(lo - pad, hi + 3 * pad)  # headroom for the zone labels


def finish(fig: plt.Figure, sid: str, title: str, note: str) -> Path:
    """Title, footnote and save."""
    fig.suptitle(
        title, x=0.01, y=0.995, ha="left", va="top", fontsize=12.5, fontweight="bold", color=INK
    )
    fig.text(0.01, 0.005, note, ha="left", va="bottom", fontsize=8, color=MUTED, wrap=True)
    fig.tight_layout(rect=(0, 0.05, 1, 0.955), w_pad=2.5)
    path = SIG / sid / "explainer.png"  # copied to website/figures/<id>/ by build_site.py
    fig.savefig(path)
    plt.close(fig)
    return path


# --------------------------------------------------------------------------- EOM-1


def eom1() -> Path:
    """Month-end duration bid: the daily profile around month end, and month end against other days."""
    res = json.loads((SIG / "EOM-1/claude/results.json").read_text())
    hold = json.loads((SIG / "EOM-1/holdout_eom1.json").read_text())["ZN"]
    prof = res["daily_profile"]
    keys = [k for k in prof if k.startswith("E")]
    order = sorted(keys, key=lambda k: int(k[1:]) if k[1:] else 0)
    xs = np.array([int(k[1:]) if k[1:] else 0 for k in order])
    dev = np.array([prof[k]["development_mean_pbps"] for k in order])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.35, 1]})
    zone(a, -2.5, 0.5, "long", "LONG: 15:00 on E-3 to 15:00 on E")
    a.bar(xs, dev, width=0.7, color=[LINE if -2 <= x <= 0 else "#b9c3bd" for x in xs], zorder=2)
    a.axhline(0, color=MUTED, lw=0.8)
    a.set_xticks(xs, [("E" if x == 0 else f"E{x:+d}") for x in xs])
    a.set_xlabel("trading day relative to the last trading day of the month (E)")
    a.set_ylabel("mean ZN return that day, price bps")
    a.set_title("What drives it: index funds extend duration at month end")
    a.set_ylim(min(dev.min() * 1.3, -6), max(dev) * 1.45)
    pl = res["placebo"]
    groups = ["Development\n2010-18", "Validation\n2019-22", "Holdout\n2022-26"]
    me = [res["primary"]["development"]["mean_gross_pbps"], res["primary"]["validation"]["mean_gross_pbps"],
          hold["holdout"]["mean_gross_pbps"]]  # fmt: skip
    other = [pl["development"]["other_days_3d_mean_gross_pbps"],
             pl["validation"]["other_days_3d_mean_gross_pbps"],
             hold["placebo_other_days_gross"]["mean_gross_pbps"]]  # fmt: skip
    x = np.arange(3)
    b.bar(x - 0.19, me, 0.36, color=LONG, label="last 3 days of the month (the rule)", zorder=2)
    b.bar(x + 0.19, other, 0.36, color="#b9c3bd", label="same 3-day hold, other days", zorder=2)
    for xi, v in zip(x - 0.19, me, strict=True):
        b.text(xi, v + (1 if v >= 0 else -1), f"{v:+.1f}", ha="center",
               va="bottom" if v >= 0 else "top", fontsize=8.5, color=INK)  # fmt: skip
    for xi, v in zip(x + 0.19, other, strict=True):
        b.text(xi, v + (1 if v >= 0 else -1), f"{v:+.1f}", ha="center",
               va="bottom" if v >= 0 else "top", fontsize=8.5, color=MUTED)  # fmt: skip
    b.axhline(0, color=MUTED, lw=0.8)
    b.set_xticks(x, groups)
    b.set_ylabel("mean gross return per hold, price bps")
    b.set_title("When it pays: only at month end")
    b.legend(loc="upper right", fontsize=8.5)
    b.set_ylim(min(other) * 1.5, max(me) * 1.75)
    return finish(fig, "EOM-1", "EOM-1 · Month-end duration bid: buy ZN for the last three days of the month",
                  "Left: development 2010-2018; the shaded bars are the three days the rule holds. "
                  "Right: gross returns before costs. The effect is specific to month end and smaller "
                  "after 2022.")  # fmt: skip


# --------------------------------------------------------------------------- OFI-1


def ofi1() -> Path:
    """Strip-wide order flow: the price path around flow shocks, and the score against the next move."""
    sys.path.insert(0, str(SIG / "OFI-1/claude"))
    import round2 as r2  # noqa: PLC0415  (study code; loaded only when this figure is built)

    st = r2.st
    days = [d for d in st.trading_days() if st.window_of(d) == "development"]
    p = r2.Panel(days, "tick")
    s = p.score(10, "strip", "ZF")
    f = p.fwd("ZF", 10)
    win = np.zeros(s.shape, bool)
    win[:, st.K0 : st.K1 + 1] = True
    day = np.repeat(np.arange(s.shape[0])[:, None], s.shape[1], axis=1)
    ok = win & np.isfinite(s) & np.isfinite(f)
    # Event-time path: ZF cumulative return from 10 minutes before to 15 after a shock, sign-aligned.
    one = p.fwd("ZF", 1)
    rows, cols = np.nonzero(ok & (np.abs(s) >= 3))
    sign = np.sign(s[rows, cols])
    lags = np.arange(-10, 16)
    path = []
    for lag in lags:
        c = cols + lag
        good = (c >= 0) & (c < one.shape[1])
        v = np.full(len(rows), np.nan)
        v[good] = one[rows[good], c[good]] * sign[good]
        path.append(np.nanmean(v))
    edges_t = np.arange(lags[0], lags[-1] + 2)  # minute boundaries; minute k spans k..k+1
    cum = np.concatenate([[0.0], np.cumsum(np.array(path))])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.2, 1]})
    zone(a, -10, 0, "flat", "flow builds", y=0.04)
    zone(a, 0, 10, "short", "FADE for 10 minutes", y=0.04)
    a.plot(edges_t, cum, color=LINE, lw=2, marker="o", ms=3.5, zorder=3)
    a.axhline(0, color=MUTED, lw=0.8)
    a.axvline(0, color=INK, lw=0.8, ls="--")
    a.set_xlabel("minutes from the moment strip-wide flow reaches 3 standard deviations")
    a.set_ylabel("ZF return in the flow's direction, bp of yield")
    a.set_title("What drives it: a market-wide rush overshoots, then reverts")
    edges = [-np.inf, -4, -3, -2, -1, -0.5, 0.5, 1, 2, 3, 4, np.inf]
    zone(b, -6, -3, "long", "LONG")
    zone(b, -3, 3, "flat", "no trade")
    zone(b, 3, 6, "short", "SHORT")
    binned(b, s[ok], f[ok], day[ok], edges)
    b.set_xlim(-6, 6)
    b.set_xlabel("strip-wide flow score S (average of five contracts, standard deviations)")
    b.set_ylabel("next 10 minutes ZF return, bp of yield")
    b.set_title("When it trades: against the rush")
    return finish(fig, "OFI-1", "OFI-1b · Fade strip-wide order-flow extremes in ZF",
                  "Development 2010-2018, decision minutes 08:35-14:55, gross before costs. Right: mean "
                  "next-10-minute return by score bin with 95% intervals (clustered by day); dot size "
                  "shows how many minutes fall in the bin.")  # fmt: skip


# --------------------------------------------------------------------------- shared helpers


def load_study(sid: str, name: str = "study") -> object:
    """Import a researcher's study module (Claude's) by path."""
    import importlib.util  # noqa: PLC0415

    path = SIG / sid / "claude" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{sid.replace('-', '').lower()}_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(mod)
    return mod


def window_bars(
    ax: plt.Axes,
    groups: list[str],
    series: dict[str, list[float]],
    colours: dict[str, str],
    ylabel: str,
    *,
    fmt: str | None = None,
) -> None:
    """Grouped bars (one group per sample window) with value labels."""
    x = np.arange(len(groups))
    w = 0.8 / len(series)
    for i, (name, vals) in enumerate(series.items()):
        xs = x - 0.4 + w / 2 + i * w
        ax.bar(xs, vals, w * 0.92, color=colours[name], label=name, zorder=2)
        for xi, v in zip(xs, vals, strict=True):
            if np.isfinite(v):
                label = fmt.format(v) if fmt else (f"{v:+.2f}" if abs(v) < 10 else f"{v:+.1f}")
                ax.text(xi, v, label, ha="center",
                        va="bottom" if v >= 0 else "top", fontsize=8.5, color=INK)  # fmt: skip
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_xticks(x, groups)
    ax.set_ylabel(ylabel)
    lo, hi = (
        np.nanmin([min(v) for v in series.values()]),
        np.nanmax([max(v) for v in series.values()]),
    )
    span = hi - lo if hi > lo else 1.0
    ax.set_ylim(min(lo, 0) - 0.2 * span, max(hi, 0) + 0.45 * span)
    ax.legend(loc="upper right", fontsize=8.5)


def event_path(ax: plt.Axes, x: np.ndarray, y: np.ndarray, xlabel: str, ylabel: str) -> None:
    """A mean path with markers."""
    ax.plot(x, y, color=LINE, lw=2, marker="o", ms=3.5, zorder=3)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.axvline(0, color=INK, lw=0.8, ls="--")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)


# --------------------------------------------------------------------------- FOMC-1


def fomc1() -> Path:
    """FOMC drift: daily profile around the meeting, and the FOMC window against other days."""
    res = json.loads((SIG / "FOMC-1/claude/results.json").read_text())["h1"]
    hold = json.loads((SIG / "FOMC-1/holdout_fomc1.json").read_text())
    prof = res["daily_profile_gross_pbps"]
    xs = np.array(sorted(int(k) for k in prof))
    dev = np.array([prof[str(k)]["development_mean_pbps"] for k in xs])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.3, 1]})
    zone(a, -1.5, 1.5, "long", "LONG: 15:00 on T-2 to 15:00 on T+1")
    a.bar(xs, dev, width=0.7, color=[LINE if -1 <= x <= 1 else "#b9c3bd" for x in xs], zorder=2)
    a.axhline(0, color=MUTED, lw=0.8)
    a.set_xticks(xs, [("T" if x == 0 else f"T{x:+d}") for x in xs])
    a.set_xlabel("trading day relative to the FOMC statement day (T)")
    a.set_ylabel("mean ZN return that day, price bps")
    a.set_title("What drives it: duration rallies into and after the Fed")
    a.set_ylim(min(dev.min() * 1.4, -6), max(dev.max() * 1.5, 6))
    pl = res["placebo"]
    window_bars(b, ["Development\n2010-18", "Validation\n2019-22", "Holdout\n2023-26"], {
        "FOMC window (the rule)": [pl["development"]["fomc_window_mean_gross_pbps"],
                                   pl["validation"]["fomc_window_mean_gross_pbps"],
                                   hold["primary_ZN"]["mean_gross_pbps"]],
        "same 3-day hold, other days": [pl["development"]["other_days_3d_mean_gross_pbps"],
                                        pl["validation"]["other_days_3d_mean_gross_pbps"],
                                        hold["placebo_other_days_gross"]["mean_gross_pbps"]],
    }, {"FOMC window (the rule)": LONG, "same 3-day hold, other days": "#b9c3bd"},
        "mean gross return per hold, price bps")  # fmt: skip
    b.set_title("When it pays: only around scheduled meetings")
    return finish(fig, "FOMC-1", "FOMC-1 · Buy ZN from two days before each scheduled FOMC statement",
                  "Left: development 2010-2018 (gross). The shaded days are the hold. Right: gross "
                  "return per hold; the holdout is the one published run. Returns are noisy: one "
                  "meeting can move a year's result.")  # fmt: skip


# --------------------------------------------------------------------------- GK-112


def gk112() -> Path:
    """08:30 releases: the path after the first-minute move, and the move against the next 30 minutes."""
    ev = pd.read_csv(SIG / "GK-112/claude/events_zn.csv")
    dev = ev[
        ev["segment"].astype(str).str.contains("dev", case=False)
        | (pd.to_datetime(ev["session_date"]) < "2020-01-01")
    ]
    big = dev[dev["z1"].abs() >= 1]
    hs = [0, 2, 3, 5, 15, 30]
    path = [0.0] + [float((np.sign(big["z1"]) * big[f"fwd_d1_h{h}"]).mean()) for h in hs[1:]]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.15, 1]})
    zone(a, 0, 30, "short", "the rule FADES here (against the first minute)", y=0.04)
    event_path(a, np.array(hs), np.array(path), "minutes after 08:31 (first minute already known)",
               "ZN return in the first minute's direction, price bps")  # fmt: skip
    a.set_title("What happens: the move continues, it does not revert")
    zone(b, -4.2, 0, "long", "LONG")
    zone(b, 0, 4.2, "short", "SHORT")
    day = pd.to_datetime(dev["session_date"]).astype("int64").to_numpy()
    binned(b, dev["z1"].to_numpy(), dev["fwd_d1_h30"].to_numpy(), day,
           [-np.inf, -2, -1, -0.5, 0, 0.5, 1, 2, np.inf])  # fmt: skip
    b.set_xlim(-4.2, 4.2)
    b.set_xlabel("first-minute move z (standardised by recent releases)")
    b.set_ylabel("next 30 minutes ZN return, price bps")
    b.set_title("Why the fade loses: no reversal; big moves keep going")
    return finish(fig, "GK-112", "GK-112 · Fading the first minute after 08:30 data releases",
                  "Development 2010-2019, ZN, gross before costs. The rule takes a position against z "
                  "(short after a rise, long after a fall); the rising dots show the market keeps "
                  "going the same way, which is why it was rejected and riding the move (GK-112C) is "
                  "on watch.")  # fmt: skip


# --------------------------------------------------------------------------- AUC-1


def auc1() -> Path:
    """Auction pressure: the inverted V in yields, and the two legs by window."""
    ev = pd.read_csv(SIG / "AUC-1/claude/events_p.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.15, 1]})
    zone(a, -180, 0, "short", "SHORT before the auction", y=0.04)
    zone(a, 5, 55, "long", "LONG after", y=0.04)
    for w, colour, ls in (("development", LINE, "-"), ("validation", MUTED, "--")):
        e = ev[ev["window"] == w]
        pre, post = e["pre_leg_bp"].mean(), e["post_leg_bp"].mean()
        a.plot([-180, 0, 5, 55], [0, pre, pre, pre - post], color=colour, ls=ls, lw=2, marker="o",
               ms=4, label=f"{w} ({len(e)} auctions)")  # fmt: skip
    a.axhline(0, color=MUTED, lw=0.8)
    a.axvline(0, color=INK, lw=0.8, ls="--")
    a.set_xlabel("minutes from the 13:00 auction close")
    a.set_ylabel("average yield change, bp (up = prices down)")
    a.set_title("What drives it: dealers cheapen bonds into the auction")
    a.legend(loc="upper left", fontsize=8.5)
    g = ["Development\n2010-18", "Validation\n2019-24"]
    d, v = ev[ev["window"] == "development"], ev[ev["window"] == "validation"]
    window_bars(b, g, {
        "short before (pre-leg)": [d["pre_leg_bp"].mean(), v["pre_leg_bp"].mean()],
        "long after (post-leg)": [d["post_leg_bp"].mean(), v["post_leg_bp"].mean()],
    }, {"short before (pre-leg)": SHORT, "long after (post-leg)": LONG},
        "mean gross P&L per auction, bp of yield")  # fmt: skip
    b.set_title("When it trades: every coupon auction day")
    return finish(fig, "AUC-1", "AUC-1 · Treasury auction price pressure (the inverted V)",
                  "Gross before costs, bp of yield per auction (legs averaged across tenors). Two round "
                  "trips cost about 0.39 bp, roughly the whole gross edge; the follow-up on UB failed "
                  "its holdout.")  # fmt: skip


# --------------------------------------------------------------------------- ZQ-1


def zq1() -> Path:
    """Fed funds futures premium: each trade over time, and the zero-lower-bound split."""
    tr = pd.read_csv(SIG / "ZQ-1/claude/trades_h1.csv")
    tr["m"] = pd.to_datetime(tr["contract_month"])
    # The study charged a quarter tick; the six-month contract trades in half ticks (0.005), so one
    # tick costs 0.25 bp of rate more (Fable review 2026-12-05, ZQ-1 item 1).
    tr["net_bp"] = tr["net_bp"] - 100 * (0.005 - 0.0025)
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.3, 1]})
    a.bar(
        tr["m"],
        tr["gross_bp"],
        width=25,
        color=np.where(tr["gross_bp"] >= 0, LONG, SHORT),
        zorder=2,
    )
    a.axhline(0, color=MUTED, lw=0.8)
    a.set_ylabel("gross return of the long, bp of rate")
    a.set_xlabel("contract (settlement) month")
    a.set_title("What drives it: whether the Fed moves faster or slower than priced")
    a.text(0.02, 0.96, "blue: the Fed eased or held more than priced (the long pays)\nred: it hiked faster than priced",
           transform=a.transAxes, va="top", fontsize=8.5, color=MUTED)  # fmt: skip
    rows = {}
    for w in ("development", "validation"):
        e = tr[tr["window"] == w]
        rows[w] = (e[e["zlb"]]["net_bp"].mean(), e[~e["zlb"]]["net_bp"].mean())
    window_bars(b, ["Development\n2010-18", "Validation\n2019-22"], {
        "entered at the zero lower bound": [rows["development"][0], rows["validation"][0]],
        "entered above it": [rows["development"][1], rows["validation"][1]],
    }, {"entered at the zero lower bound": LONG, "entered above it": "#b9c3bd"},
        "mean net return per trade, bp of rate")  # fmt: skip
    b.set_title("When it pays: not reliably (the split reverses)")
    return finish(fig, "ZQ-1", "ZQ-1 · Buying 6-month fed funds futures to earn a risk premium",
                  "The rule is always long the contract six months ahead, held to settlement. Each bar "
                  "on the left is one trade. Right: net of one half tick (0.005) plus USD 2.50.")  # fmt: skip


# --------------------------------------------------------------------------- REF-1


def ref1() -> Path:
    """Pre-refunding gain: month-end overlap and the split (34-event studies, the result of record).

    Reads Codex's ``month_end_split`` (Codex, Grok and Antigravity agree to the third decimal);
    Claude's study drops five quiet sessions and has 29 development events (Fable review
    2026-12-05, REF-1 item 1).
    """
    res = json.loads((SIG / "REF-1/codex/results.json").read_text())
    sp = res["month_end_split"]
    win = ("development", "validation")
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1, 1]})
    n_me = [sp[w]["in_eom1_window"]["n_events"] for w in win]
    n_ot = [sp[w]["outside_eom1_window"]["n_events"] for w in win]
    window_bars(a, ["Development\n2010-18", "Validation\n2019-22"],
                {"trade day is a month-end day": n_me, "other days": n_ot},
                {"trade day is a month-end day": LINE, "other days": "#b9c3bd"}, "number of events", fmt="{:.0f}")  # fmt: skip
    a.set_title("Where it falls: the day before the release is usually month end")
    window_bars(b, ["Development\n2010-18", "Validation\n2019-22"], {
        "month-end days": [sp[w]["in_eom1_window"]["desk"]["mean_bp"] for w in win],
        "other days": [sp[w]["outside_eom1_window"]["desk"]["mean_bp"] for w in win],
    }, {"month-end days": LONG, "other days": "#b9c3bd"}, "mean net per event, bp of yield")  # fmt: skip
    b.set_title("When it paid: month-end pre-refunding days, until 2018")
    return finish(fig, "REF-1", "REF-1 · Long the bond the day before refunding estimates",
                  "34 development and 16 validation events (Codex, Grok and Antigravity agree), desk "
                  "cost at USD 3k DV01. In 2010-18 the pre-refunding day earned more than other "
                  "month-end days; after 2018 the gain is gone.")  # fmt: skip


# --------------------------------------------------------------------------- SEAS-1


def seas1() -> Path:
    """Late-day momentum: the half hour against the day so far."""
    st = load_study("SEAS-1")
    days = st.trading_days()
    px = st.price_table("ZN", days)
    sig = px["p_14:30"] / px["p_prev"] - 1
    ret = 1e4 * (px["p_15:00"] / px["p_14:30"] - 1) / 6.3
    sd = sig.rolling(60, min_periods=40).std().shift(1)
    z = (sig / sd).to_numpy()
    dev = (px["window"] == "development").to_numpy()
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1, 1.15]})
    up = [float(ret[(px["window"] == w) & (sig > 0)].mean()) for w in ("development", "validation")]
    dn = [float(ret[(px["window"] == w) & (sig < 0)].mean()) for w in ("development", "validation")]
    window_bars(a, ["Development\n2010-18", "Validation\n2019-22"],
                {"day so far up": up, "day so far down": dn},
                {"day so far up": LONG, "day so far down": SHORT}, "mean ZN return 14:30-15:00, bp of yield")  # fmt: skip
    a.set_title("What drives it: the last half hour follows the day")
    zone(b, -4, 0, "short", "SHORT")
    zone(b, 0, 4, "long", "LONG")
    binned(b, z[dev], ret.to_numpy()[dev], np.arange(len(z))[dev],
           [-np.inf, -2, -1, -0.5, 0, 0.5, 1, 2, np.inf])  # fmt: skip
    b.set_xlim(-4, 4)
    b.set_xlabel("ZN move from yesterday's 15:00 to 14:30 (standardised)")
    b.set_ylabel("ZN return 14:30-15:00, bp of yield")
    b.set_title("When it trades: with the day's direction")
    return finish(fig, "SEAS-1", "SEAS-1 · Momentum into the 15:00 settlement",
                  "Gross before costs. Right: development 2010-2018, daily, 95% intervals. The edge is "
                  "real but about the size of the round trip, and the sized Ultra-bond version lost on "
                  "its holdout.")  # fmt: skip


# --------------------------------------------------------------------------- CRV-1


def crv1() -> Path:
    """Curve reversion: 2s10s after a large 60-minute move."""
    st = load_study("CRV-1")
    days = st.trading_days()
    legs = {r: st.Leg(r, days) for r in ("ZT", "ZN")}

    class _C:
        def round_trip_bp(self, k: float) -> float:
            return 0.0

    s = st.Structure("2s10s", legs, days, {"ZT": _C(), "ZN": _C()})
    m = s.move(60)
    sd = st.threshold_sd(m)
    z = m / sd[:, None]
    f = s.forward(60)
    one = s.forward(1)
    win = np.zeros(z.shape, bool)
    win[:, st.K0 : st.K1 + 1] = True
    dev = (s.window == "development")[:, None] & win & np.isfinite(z) & np.isfinite(f)
    rows, cols = np.nonzero(dev & (np.abs(z) >= 2))
    sign = np.sign(z[rows, cols])
    lags = np.arange(0, 61)
    path = []
    for lag in lags[:-1]:
        c = cols + lag
        ok = c < one.shape[1]
        v = np.full(len(rows), np.nan)
        v[ok] = one[rows[ok], c[ok]] * sign[ok]
        path.append(np.nanmean(v))
    cum = np.concatenate([[0.0], np.cumsum(path)])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.1, 1]})
    zone(a, 0, 60, "short", "FADE for 60 minutes")
    event_path(a, lags, cum, "minutes after a 2-standard-deviation 60-minute curve move",
               "2s10s move in the same direction, bp of yield")  # fmt: skip
    a.set_title("What drives it: big curve moves partly retrace")
    day = np.repeat(np.arange(z.shape[0])[:, None], z.shape[1], axis=1)
    zone(b, -5, -2, "long", "FLATTENER")
    zone(b, -2, 2, "flat", "no trade")
    zone(b, 2, 5, "short", "STEEPENER")
    binned(b, z[dev], f[dev], day[dev], [-np.inf, -3, -2, -1, -0.5, 0.5, 1, 2, 3, np.inf])
    b.set_xlim(-5, 5)
    b.set_xlabel("60-minute 2s10s move z (positive = flattened)")
    b.set_ylabel("next 60 min 2s10s move, bp (+ = flatter)")
    b.set_title("When it trades: against large moves; too small for two legs")
    return finish(fig, "CRV-1", "CRV-1 · Fading intraday 2s10s curve moves",
                  "Development 2010-2018, ZN against ZT at equal DV01, gross before costs. The reversion "
                  "is about +0.045 bp a trade; two legs of cost are about twice that.")  # fmt: skip


# --------------------------------------------------------------------------- XA-1


def xa1() -> Path:
    """Cross-asset lead-lag: ZN after an equity-implied gap."""
    st = load_study("XA-1")
    days = st.trading_days()
    win = np.array([st.window_of(d) for d in days], dtype=object)
    excl = np.zeros((len(days), st.N_MIN), dtype=bool)
    op, ff = st.rates("ZN", days)
    p = st.Pair(st.leader("ES", days), op, ff, "ZN", win, excl)
    g = p.gap(5)
    z = g / st.trailing_sd(g)[:, None]
    f = st.forward_bp(p.op, p.ff, 5, p.dur)
    one = st.forward_bp(p.op, p.ff, 1, p.dur)
    k = np.zeros(z.shape, bool)
    k[:, st.K0 : st.K1 + 1] = True
    dev = (win == "development")[:, None] & k & np.isfinite(z) & np.isfinite(f)
    rows, cols = np.nonzero(dev & (np.abs(z) >= 2))
    sign = np.sign(z[rows, cols])
    lags = np.arange(0, 16)
    path = []
    for lag in lags[:-1]:
        c = cols + lag
        ok = c < one.shape[1]
        v = np.full(len(rows), np.nan)
        v[ok] = one[rows[ok], c[ok]] * sign[ok]
        path.append(np.nanmean(v))
    cum = np.concatenate([[0.0], np.cumsum(path)])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.1, 1]})
    zone(a, 0, 5, "long", "follow the gap for 5 min", y=0.04)
    event_path(a, lags, cum, "minutes after ES implies a 2-standard-deviation gap",
               "ZN return in the gap's direction, bp of yield")  # fmt: skip
    a.set_title("What drives it: ZN catches up with stocks, a little")
    day = np.repeat(np.arange(z.shape[0])[:, None], z.shape[1], axis=1)
    zone(b, -5, -2, "short", "SHORT")
    zone(b, -2, 2, "flat", "no trade")
    zone(b, 2, 5, "long", "LONG")
    binned(b, z[dev], f[dev], day[dev], [-np.inf, -3, -2, -1, -0.5, 0.5, 1, 2, 3, np.inf])
    b.set_xlim(-5, 5)
    b.set_xlabel("ES-implied gap z (positive = ZN should be higher)")
    b.set_ylabel("next 5 minutes ZN return, bp of yield")
    b.set_title("When it trades: with the gap; the edge is half a round trip")
    return finish(fig, "XA-1", "XA-1 · Equity futures leading Treasury futures (ES into ZN)",
                  "Development 2010-2018, gross before costs. The catch-up is real (t 5.5) but about "
                  "+0.026 bp a trade, half the cost of trading it; the round-2 gold and yen versions "
                  "lose in validation.")  # fmt: skip


# --------------------------------------------------------------------------- SEAS-2


def seas2() -> Path:
    """Time of day: mean return by session hour, and the reopen after a falling or rising close."""
    st = load_study("SEAS-2")
    r2 = load_study("SEAS-2", "round2")
    g = st.Grid("ZN", st.sessions_ok())
    r = g.bucket_returns(60)
    hours = [f"{(18 + j) % 24:02d}" for j in range(r.shape[1])]
    dev = g.window == "development"
    val = g.window == "validation"
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 4.2), gridspec_kw={"width_ratios": [1.6, 1]})
    x = np.arange(len(hours))
    a.bar(
        x - 0.2, np.nanmean(r[dev], axis=0), 0.38, color=LINE, label="development 2010-18", zorder=2
    )
    a.bar(
        x + 0.2,
        np.nanmean(r[val], axis=0),
        0.38,
        color="#b9c3bd",
        label="validation 2019-22",
        zorder=2,
    )
    a.axhline(0, color=MUTED, lw=0.8)
    a.set_xticks(x, hours, fontsize=8)
    a.set_xlabel("hour of the CME session (New York; the session opens at 18:00)")
    a.set_ylabel("mean ZN return in the hour, bp of yield")
    a.set_title("What drives it: most hours earn nothing that repeats")
    a.legend(loc="lower left", fontsize=8.5)
    a.axvspan(-0.5, 0.5, color=LONG, alpha=0.10, lw=0)
    a.text(0, 0.97, "reopen", transform=a.get_xaxis_transform(), ha="center", va="top",
           fontsize=8.5, color=LONG, fontweight="bold")  # fmt: skip
    m = r2.prev_close_move(g)
    gross = r2.trade(g, "18:00", 60, np.ones(len(g.days)))
    vals = {}
    for w, sel in (("dev", dev), ("val", val)):
        vals[w] = (np.nanmean(gross[sel & (m < 0)]), np.nanmean(gross[sel & (m > 0)]))
    window_bars(b, ["Development\n2010-18", "Validation\n2019-22"], {
        "after a falling 15:00-17:00 close": [vals["dev"][0], vals["val"][0]],
        "after a rising close": [vals["dev"][1], vals["val"][1]],
    }, {"after a falling 15:00-17:00 close": LONG, "after a rising close": "#b9c3bd"},
        "mean ZN return 18:00-19:00, bp of yield")  # fmt: skip
    b.set_title("The one lead: buy the reopen after a sell-off")
    return finish(fig, "SEAS-2", "SEAS-2 · Time-of-day drift across the 23-hour session",
                  "Gross before costs. The reopen-after-a-falling-close rule was chosen after validation "
                  "had been seen and has weak development evidence (desk-net t 1.4; gross t 3.4); it is a lead "
                  "for a forward "
                  "test, not a result.")  # fmt: skip


BUILDERS: dict[str, Callable[[], Path]] = {
    "GK-112": gk112,
    "AUC-1": auc1,
    "EOM-1": eom1,
    "FOMC-1": fomc1,
    "ZQ-1": zq1,
    "SEAS-1": seas1,
    "CRV-1": crv1,
    "OFI-1": ofi1,
    "REF-1": ref1,
    "XA-1": xa1,
    "SEAS-2": seas2,
}


def main() -> int:
    """Build the requested explainer figures."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("ids", nargs="*", default=list(BUILDERS))
    for sid in ap.parse_args().ids:
        print(f"{sid}: {BUILDERS[sid]().relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
