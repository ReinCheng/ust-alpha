#!/usr/bin/env python3
"""Draw version 2 of each signal's one-figure explainer: why it should work, what it captures.

Usage:
    uv run --locked python scripts/build_signal_figures.py [ID ...]   (default: every v2 spec)

Two panels, read top to bottom:

- **Why it should work**: the causal chain in 3-4 short nodes. The arrow style says what supports
  each step (solid: our data; dashed: published studies; dotted: an assumption; a red break: the
  step our data did not support). The last node, the rule, sits on the same wash as the span it
  trades in the panel below.
- **What the signal captures**: the mean path of the traded contract around the signal's clock in
  the development sample, with a 95% band, normalised to 0 at a reference time. The span the rule
  holds is shaded and its part of the path drawn in full ink: that segment is what the rule earns
  before costs. The driver is named over it. Beside it, the net result per sample (the same
  published numbers as version 1).

Inputs: ``research/signals/<ID>/causal_map.toml`` (``[[node]]``, ``[[edge]]``, ``[path]``; schema
in ``ustalpha.causal_map``) and ``signal_path.csv`` (aggregates written by
``scripts/build_signal_paths.py``; no data is read here). The build stops on any provenance or
layout problem. Output per signal: ``causal_map_v2.png`` / ``.svg`` and ``causal_map_v2_zh.png`` /
``.svg``, which ``scripts/build_site.py`` puts at the top of the signal page in place of version 1.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib as mpl

mpl.use("Agg")
import build_causal_maps as v1
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.ticker import FixedLocator, MaxNLocator

from ustalpha.causal_map import (
    SIGNALS,
    CausalMap,
    CausalMapError,
    Chart,
    Kind,
    PathData,
    PathSpec,
    Role,
    load,
    numbers_not_in_sources,
    path_problems,
    read_path,
    spec_paths,
)

SHEET, INK, INK2, INK3, RULE = v1.SHEET, v1.INK, v1.INK2, v1.INK3, v1.RULE
INTAGLIO = "#2d5947"  # site token --intaglio: the captured segment, the one loud element
TRADE_WASH = "#e3ebe6"  # site token --intaglio-wash: the rule's span, in both panels
BAND = "#2d5947"
BAND_ALPHA = 0.13
CLOSED_FILL = "#eef1ef"
HATCH = "#d3dbd6"  # where the signal is measured: quieter than the rule's wash
mpl.rcParams["hatch.linewidth"] = 0.7
mpl.rcParams["svg.hashsalt"] = "ust-alpha"  # stable ids: an unchanged figure gives the same SVG

W = 11.0
MARGIN = 0.32
SIZE = {
    "title": 21.0,
    "sub": 15.0,
    "head": 15.5,
    "node": 15.0,
    "axis": 13.6,
    "note": 13.6,
    "label": 14.0,
}
INSET_W = 2.55
INSET_GAP = 0.55
PLOT_H = 3.05
ARROW_W = 0.62
NODE_LINES = 3
Y_TITLE = 0.26

LABELS = {
    "en": {
        "why": "Why it should work",
        "what": "What the signal captures",
        "result": "Net result per sample",
        "so_far": "Verdict so far: {v}",
    },
    "zh": {
        "why": "为什么应当有效",
        "what": "信号捕捉的是哪一段走势",
        "result": "各样本扣成本后的结果",
        "so_far": "目前判定：{v}",
    },
}


def fmt_tick(v: float) -> str:
    """A y tick: explicit sign, a true minus, no trailing zeros beyond what the step needs."""
    if abs(v) < 1e-12:
        return "0"
    s = f"{v:+.2f}".rstrip("0").rstrip(".")
    return s.replace("-", "−")


@dataclass(frozen=True, slots=True, kw_only=True)
class Layout:
    """Measured texts and vertical positions (inches from the top) of one figure."""

    sub: list[str]
    verdict: str
    nodes: list[list[str]]
    node_w: float
    y_sub: float
    y_head_a: float
    y_nodes: float
    nodes_h: float
    y_head_b: float
    y_plot: float
    plot_h: float
    y_note: float
    inset_unit: list[str]
    tick_lines: int  # lines of the tallest x tick label (either language, so both figures match)
    height: float


def result_chart(cmap: CausalMap) -> Chart:
    """The result inset: the chart of the last stage that has one (the published net results)."""
    for stage in reversed(cmap.stages):
        if stage.chart is not None:
            return stage.chart
    raise CausalMapError(f"{cmap.id}: no stage has a chart (the result inset)")


def measure(cmap: CausalMap, pen: v1.Pen) -> Layout:
    """Wrap every text to its place and fix the vertical layout."""
    lang = pen.lang
    lh = v1.line_h
    sub = pen.wrap(
        cmap.subtitle.get(lang),
        SIZE["sub"],
        W - 2 * MARGIN,
        budget=2,
        what=f"{cmap.id} subtitle",
    )
    lab = v1.LABELS[lang]
    word = lab[cmap.verdict.value]
    verdict = (
        LABELS[lang]["so_far"].format(v=word) if cmap.in_study else lab["verdict"].format(v=word)
    )
    title = f"{cmap.id}   {cmap.title.get(lang)}"
    room = W - 2 * MARGIN - pen.width(verdict, SIZE["sub"], bold=True) - 0.6
    if pen.width(title, SIZE["title"], bold=True) > room:
        raise v1.LayoutError(f"{cmap.id} title too wide for one line: {title!r}")
    n = len(cmap.nodes)
    node_w = (W - 2 * MARGIN - (n - 1) * ARROW_W) / n
    nodes = [
        pen.wrap(
            nd.text.get(lang),
            SIZE["node"],
            node_w - 0.24,
            bold=True,
            budget=NODE_LINES,
            what=f"{cmap.id} node {i + 1}",
        )
        for i, nd in enumerate(cmap.nodes)
    ]
    chart = result_chart(cmap)
    inset_unit = pen.wrap(
        chart.unit.get(lang), SIZE["note"], INSET_W, budget=2, what=f"{cmap.id} inset unit"
    )
    y_sub = Y_TITLE + lh(SIZE["title"]) + 0.06
    y_head_a = y_sub + len(sub) * lh(SIZE["sub"]) + 0.34
    y_nodes = y_head_a + lh(SIZE["head"]) + 0.2
    nodes_h = NODE_LINES * lh(SIZE["node"]) + 0.2
    y_head_b = y_nodes + nodes_h + 0.5
    y_plot = y_head_b + lh(SIZE["head"]) + 0.16 + lh(SIZE["axis"]) + 0.1  # y label above plot
    spec = cmap.path
    assert spec is not None
    tick_lines = max(len(t.split("\n")) for lab in spec.x_tick_labels for t in (lab.en, lab.zh))
    y_note = (
        y_plot + PLOT_H + 0.12 + tick_lines * (lh(SIZE["axis"]) + 0.08) + lh(SIZE["axis"]) + 0.14
    )
    return Layout(
        sub=sub,
        verdict=verdict,
        nodes=nodes,
        node_w=node_w,
        y_sub=y_sub,
        y_head_a=y_head_a,
        y_nodes=y_nodes,
        nodes_h=nodes_h,
        y_head_b=y_head_b,
        y_plot=y_plot,
        plot_h=PLOT_H,
        y_note=y_note,
        inset_unit=inset_unit,
        tick_lines=tick_lines,
        height=y_note + lh(SIZE["note"]) + 0.3,
    )


# --------------------------------------------------------------------------- header and panel A


def draw_header(ax: Axes, cmap: CausalMap, pen: v1.Pen, lay: Layout) -> None:
    """Id and title, the verdict chip on the right, the question below."""
    put = v1.put
    put(ax, (MARGIN, Y_TITLE), cmap.id, pen, SIZE["title"], color=INK3, bold=True)
    x_title = MARGIN + pen.width(f"{cmap.id}   ", SIZE["title"], bold=True)
    put(ax, (x_title, Y_TITLE), cmap.title.get(pen.lang), pen, SIZE["title"], bold=True)
    vx = W - MARGIN - pen.width(lay.verdict, SIZE["sub"], bold=True)
    sq = 0.17
    chip = Rectangle((vx - sq - 0.1, Y_TITLE + 0.07), sq, sq, lw=0)
    chip.set_color(v1.VERDICT_INK[cmap.verdict.value])
    ax.add_patch(chip)
    put(ax, (vx, Y_TITLE + 0.035), lay.verdict, pen, SIZE["sub"], bold=True)
    for j, s in enumerate(lay.sub):
        put(ax, (MARGIN, lay.y_sub + j * v1.line_h(SIZE["sub"])), s, pen, SIZE["sub"], color=INK2)


def draw_edge_legend(ax: Axes, cmap: CausalMap, pen: v1.Pen, y: float) -> None:
    """Right-aligned samples of the edge kinds this chain uses, on the panel heading line."""
    lab = v1.LABELS[pen.lang]
    kinds: list[tuple[str, tuple[str, Any], bool]] = [
        (lab[b], v1.LINK_STYLE[b], False)
        for b in v1.Basis
        if any(e.basis is b and not e.broken for e in cmap.edges)
    ]
    if any(e.broken for e in cmap.edges):
        kinds.append((lab["broken"], (v1.BREAK, "solid"), True))
    size = SIZE["note"]
    sample, gap_in, gap_out = 0.5, 0.12, 0.34
    widths = [sample + gap_in + pen.width(t, size) for t, _, _ in kinds]
    x = W - MARGIN - sum(widths) - gap_out * (len(kinds) - 1)
    left_limit = MARGIN + pen.width(LABELS[pen.lang]["why"], SIZE["head"], bold=True) + 0.4
    if x < left_limit:
        raise v1.LayoutError(f"{cmap.id} edge legend collides with the panel heading")
    yc = y + v1.line_h(SIZE["head"]) / 2
    for (text, style, broken), w in zip(kinds, widths, strict=True):
        v1.draw_link(ax, (x, x + sample), yc, style, broken=broken)
        v1.put(ax, (x + sample + gap_in, yc), text, pen, size, va="center", color=INK2)
        x += w + gap_out


def draw_chain(ax: Axes, cmap: CausalMap, pen: v1.Pen, lay: Layout) -> None:
    """Panel A: the nodes in a row joined by edges; the rule node on the trade wash."""
    v1.put(ax, (MARGIN, lay.y_head_a), LABELS[pen.lang]["why"], pen, SIZE["head"], bold=True)
    draw_edge_legend(ax, cmap, pen, lay.y_head_a)
    lh = v1.line_h(SIZE["node"])
    yc = lay.y_nodes + lay.nodes_h / 2
    for i, lines in enumerate(lay.nodes):
        x = MARGIN + i * (lay.node_w + ARROW_W)
        if i == len(lay.nodes) - 1:
            box = FancyBboxPatch(
                (x, lay.y_nodes),
                lay.node_w,
                lay.nodes_h,
                boxstyle="round,pad=0,rounding_size=0.05",
                color=TRADE_WASH,
                lw=0,
                zorder=0,
            )
            ax.add_patch(box)
        else:
            ax.plot([x, x], [lay.y_nodes, lay.y_nodes + lay.nodes_h], color=RULE, lw=1.4)
        top = yc - len(lines) * lh / 2
        for j, s in enumerate(lines):
            v1.put(ax, (x + 0.12, top + j * lh), s, pen, SIZE["node"], bold=True)
        if i < len(cmap.edges):
            e = cmap.edges[i]
            style = (v1.BREAK, "solid") if e.broken else v1.LINK_STYLE[e.basis]
            x0 = x + lay.node_w + 0.1
            v1.draw_link(ax, (x0, x0 + ARROW_W - 0.24), yc, style, broken=e.broken)


# --------------------------------------------------------------------------- panel B


def masked(d: PathData, spec: PathSpec) -> tuple[np.ndarray, ...]:
    """Offsets, mean, lower and upper with closed-market spans blanked (no line through them)."""
    x = np.array(d.offset)
    m, lo, hi = (np.array(v, dtype=float) for v in (d.mean, d.lower, d.upper))
    for w in spec.windows:
        if w.role is Role.CLOSED:
            inside = (x > w.start) & (x < w.end)
            m[inside] = lo[inside] = hi[inside] = np.nan
    return x, m, lo, hi


def segment(x: np.ndarray, y: np.ndarray, a: float, b: float) -> tuple[np.ndarray, np.ndarray]:
    """The part of a polyline between x = a and x = b, interpolated at both ends."""
    inside = (x > a) & (x < b)
    xs = np.concatenate([[a], x[inside], [b]])
    ys = np.concatenate([[np.interp(a, x, y)], y[inside], [np.interp(b, x, y)]])
    return xs, ys


def text_w(pen: v1.Pen, ax: Axes, s: str, size: float) -> float:
    """Width of ``s`` in data units of ``ax``'s x axis."""
    x0, x1 = ax.get_xlim()
    return pen.width(s, size) * (x1 - x0) / ax.get_position().width / ax.figure.get_figwidth()


@dataclass(frozen=True, slots=True, kw_only=True)
class Frame:
    """The path chart's axes and its text rows, in data units."""

    ax: Axes
    ymin: float  # lowest band value (or 0)
    per_in: float  # data units per inch, vertically
    y_row1: float  # top of the window-label row
    y_row2: float  # top of the driver row
    y_marks: float  # baseline of the mark labels
    rows_top: float  # inches above the data kept for the two rows


def frame(fig: Figure, spec: PathSpec, d: PathData, lay: Layout) -> Frame:
    """Axes for the path with room for two text rows above the data and mark labels below."""
    fw, fh = fig.get_size_inches()
    left, right = MARGIN + 0.62, W - MARGIN - INSET_W - INSET_GAP
    ax = fig.add_axes(
        (left / fw, (fh - lay.y_plot - lay.plot_h) / fh, (right - left) / fw, lay.plot_h / fh)
    )
    x0, x1 = d.offset[0], d.offset[-1]
    if spec.kind is Kind.BUCKET:
        ax.set_xlim(x0 - 0.6, x1 + 0.6)
    else:
        ax.set_xlim(x0 - 0.01 * (x1 - x0), x1 + 0.01 * (x1 - x0))
    ymin = min(float(np.nanmin(d.lower)), 0.0)
    ymax = max(float(np.nanmax(d.upper)), 0.0)
    rows_top = 2 * (v1.line_h(SIZE["label"]) + 0.04) + 0.2  # the bracket clears the data
    rows_bot = (v1.line_h(SIZE["axis"]) + 0.1) if spec.marks else 0.1
    per_in = (ymax - ymin) / (lay.plot_h - rows_top - rows_bot)
    ax.set_ylim(ymin - rows_bot * per_in, ymax + rows_top * per_in)
    y_row1 = ymax + (rows_top - 0.06) * per_in
    return Frame(
        ax=ax,
        ymin=ymin,
        per_in=per_in,
        y_row1=y_row1,
        y_row2=y_row1 - (v1.line_h(SIZE["label"]) + 0.06) * per_in,
        y_marks=ymin - (rows_bot - 0.06) * per_in,
        rows_top=rows_top,
    )


def centred(f: Frame, pen: v1.Pen, s: str, cx: float) -> tuple[float, float]:
    """Centre and half-width (data units) of label ``s`` at ``cx``, slid inside the plot."""
    half = text_w(pen, f.ax, s, SIZE["label"]) / 2
    x_lo, x_hi = f.ax.get_xlim()
    if 2 * half > x_hi - x_lo:
        raise v1.LayoutError(f"label {s!r} wider than the plot")
    return min(max(cx, x_lo + half), x_hi - half), half


def draw_spans(f: Frame, cmap: CausalMap, spec: PathSpec, pen: v1.Pen) -> None:
    """The rule's spans (wash), where the signal is measured (hatched), closed (flat grey)."""
    ax, taken = f.ax, []
    for w in spec.windows:
        match w.role:
            case Role.TRADE:
                ax.axvspan(w.start, w.end, color=TRADE_WASH, lw=0, zorder=0)
            case Role.SIGNAL:
                ax.axvspan(w.start, w.end, fc="none", ec=HATCH, hatch="////", lw=0, zorder=0)
            case Role.CLOSED:
                ax.axvspan(w.start, w.end, color=CLOSED_FILL, lw=0, zorder=0)
        if w.label is None:
            continue
        s = w.label.get(pen.lang)
        cx, half = centred(f, pen, s, (w.start + w.end) / 2)
        if any(cx - half < b and a < cx + half for a, b in taken):
            raise v1.LayoutError(f"{cmap.id} window label {s!r} overlaps another")
        taken.append((cx - half, cx + half))
        bold = w.role is Role.TRADE
        pad = None if bold else {"facecolor": SHEET, "edgecolor": "none", "pad": 2.0}
        ax.text(cx, f.y_row1, s, ha="center", va="top", color=INK if bold else INK2, bbox=pad,
                fontproperties=pen.font(SIZE["label"], bold=bold), parse_math=False)  # fmt: skip


def draw_driver(f: Frame, spec: PathSpec, pen: v1.Pen) -> None:
    """The driver in the accent ink over a thin bracket spanning ``driver_at``."""
    a, b = spec.driver_at
    s = spec.driver.get(pen.lang)
    cx, _ = centred(f, pen, s, (a + b) / 2)
    style = "italic" if pen.lang == "en" else "normal"
    f.ax.text(cx, f.y_row2, s, ha="center", va="top", color=INTAGLIO, style=style,
              fontproperties=pen.font(SIZE["label"]), parse_math=False)  # fmt: skip
    yb = f.y_row2 - (v1.line_h(SIZE["label"]) + 0.02) * f.per_in
    tick = 0.07 * f.per_in
    f.ax.plot([a, a, b, b], [yb - tick, yb, yb, yb - tick], color=INTAGLIO, lw=1.1, zorder=3)


def draw_marks(f: Frame, spec: PathSpec, pen: v1.Pen, lay: Layout) -> None:
    """A dashed hairline at each mark, its label at the bottom."""
    x_lo, x_hi = f.ax.get_xlim()
    for mk in spec.marks:
        top = 1 - f.rows_top / lay.plot_h
        f.ax.axvline(mk.at, ymax=top, color=INK3, lw=1.0, ls=(0, (3, 2.5)), zorder=1)
        f.ax.text(mk.at + 0.008 * (x_hi - x_lo), f.y_marks, mk.label.get(pen.lang), ha="left",
                  va="bottom", color=INK2, fontproperties=pen.font(SIZE["axis"]),
                  parse_math=False)  # fmt: skip


def draw_curve(f: Frame, spec: PathSpec, d: PathData) -> None:
    """Zero line, band, the muted mean path, the captured segments in full ink, the reference."""
    ax = f.ax
    x, m, lo, hi = masked(d, spec)
    ax.axhline(0, color=INK3, lw=0.9, zorder=1)
    ax.fill_between(x, lo, hi, color=BAND, alpha=BAND_ALPHA, lw=0, zorder=2)
    dots = len(x) <= 20  # daily marks: show each mark
    ax.plot(x, m, color=INK3, lw=1.8, zorder=3, marker="o" if dots else None, ms=4.5, mew=0)
    for w in spec.windows:
        if w.role is not Role.TRADE:
            continue
        xs, ys = segment(x, m, w.start, w.end)
        ax.plot(xs, ys, color=INTAGLIO, lw=3.6, solid_capstyle="round", zorder=4)
        if dots:
            k = (x >= w.start) & (x <= w.end)
            ax.plot(x[k], m[k], ls="none", marker="o", ms=7, color=INTAGLIO, mec=SHEET, mew=1.4,
                    zorder=5)  # fmt: skip
    if spec.reference is not None:
        ax.plot([spec.reference], [0], ls="none", marker="o", ms=8, mfc=SHEET, mec=INK, mew=1.6,
                zorder=6)  # fmt: skip


def draw_buckets(f: Frame, spec: PathSpec, d: PathData) -> None:
    """Mean per group with its 95% interval; groups inside a trade span in full ink."""
    ax = f.ax
    x = np.array(d.offset)
    m, lo, hi = (np.array(v, dtype=float) for v in (d.mean, d.lower, d.upper))
    traded = np.zeros(len(x), dtype=bool)
    for w in spec.windows:
        if w.role is Role.TRADE:
            traded |= (x >= w.start) & (x <= w.end)
    ax.axhline(0, color=INK3, lw=0.9, zorder=1)
    big = len(x) <= 8
    for on, colour in ((False, INK3), (True, INTAGLIO)):
        k = traded == on
        ax.vlines(x[k], lo[k], hi[k], color=colour, lw=3.0 if big else 2.2, zorder=3)
        ax.plot(x[k], m[k], ls="none", marker="o", ms=11 if big else 7.5, color=colour,
                mec=SHEET, mew=1.6, zorder=4)  # fmt: skip


def style_axes(f: Frame, spec: PathSpec, d: PathData, pen: v1.Pen) -> None:
    """Y grid at a few round values, x ticks as the spec gives them, one bottom rule."""
    ax = f.ax
    ymax = max(float(np.nanmax(d.upper)), 0.0)
    steps = MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]).tick_values(f.ymin, ymax)
    yt = [float(t) for t in steps if f.ymin - 1e-9 <= t <= ymax + 1e-9]
    ax.yaxis.set_major_locator(FixedLocator(yt))
    ax.set_yticklabels([fmt_tick(t) for t in yt])
    for t in yt:
        ax.axhline(t, color=RULE, lw=0.7, zorder=0.5)
    ax.set_xticks(list(spec.x_ticks), [t.get(pen.lang) for t in spec.x_tick_labels])
    for t in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        t.set_fontproperties(pen.font(SIZE["axis"]))
        t.set_color(INK2)
    ax.tick_params(axis="both", length=0, pad=5)
    ax.tick_params(axis="x", length=4, color=RULE, width=1.0)
    for name, spine in ax.spines.items():
        spine.set_visible(name == "bottom")
        spine.set_color(RULE)
    ax.set_facecolor("none")


def draw_path(fig: Figure, cmap: CausalMap, pen: v1.Pen, lay: Layout) -> None:
    """Panel B's chart: spans, driver, marks, band and path, axes."""
    spec = cmap.path
    assert spec is not None
    d = read_path(SIGNALS / cmap.id / "signal_path.csv")
    f = frame(fig, spec, d, lay)
    draw_spans(f, cmap, spec, pen)
    draw_driver(f, spec, pen)
    draw_marks(f, spec, pen, lay)
    if spec.kind is Kind.BUCKET:
        draw_buckets(f, spec, d)
    else:
        draw_curve(f, spec, d)
    style_axes(f, spec, d, pen)


def draw_panel_b(fig: Figure, ax0: Axes, cmap: CausalMap, pen: v1.Pen, lay: Layout) -> None:
    """Heading, y label, the path chart, x label, sample note and the result inset."""
    spec = cmap.path
    assert spec is not None
    lang = pen.lang
    ax0.plot([MARGIN, W - MARGIN], [lay.y_head_b - 0.24] * 2, color=RULE, lw=0.8)
    v1.put(ax0, (MARGIN, lay.y_head_b), LABELS[lang]["what"], pen, SIZE["head"], bold=True)
    y_ylab = lay.y_plot - v1.line_h(SIZE["axis"]) - 0.1
    right = W - MARGIN - INSET_W - INSET_GAP
    for s, w in ((spec.y_label.get(lang), right - MARGIN),):
        if pen.width(s, SIZE["axis"]) > w:
            raise v1.LayoutError(f"{cmap.id} y label wider than the plot: {s!r}")
        v1.put(ax0, (MARGIN, y_ylab), s, pen, SIZE["axis"], color=INK2)
    draw_path(fig, cmap, pen, lay)
    y_xlab = lay.y_plot + lay.plot_h + 0.12 + lay.tick_lines * (v1.line_h(SIZE["axis"]) + 0.08)
    xlab = spec.x_label.get(lang)
    left = MARGIN + 0.62
    if pen.width(xlab, SIZE["axis"]) > right - MARGIN:
        raise v1.LayoutError(f"{cmap.id} x label wider than the plot: {xlab!r}")
    v1.put(ax0, ((left + right) / 2, y_xlab), xlab, pen, SIZE["axis"], ha="center", color=INK2)
    d = read_path(SIGNALS / cmap.id / "signal_path.csv")
    note = spec.sample.get(lang).replace("{n}", str(max(d.n)))
    if pen.width(note, SIZE["note"]) > W - 2 * MARGIN:
        raise v1.LayoutError(f"{cmap.id} sample note wider than the figure: {note!r}")
    v1.put(ax0, (MARGIN, lay.y_note), note, pen, SIZE["note"], color=INK3)

    # inset: the net result per sample (the published bars of version 1)
    chart = result_chart(cmap)
    x = W - MARGIN - INSET_W
    y = lay.y_plot - v1.line_h(SIZE["axis"]) - 0.1
    v1.put(ax0, (x, y), LABELS[lang]["result"], pen, SIZE["note"], bold=True)
    y += v1.line_h(SIZE["note"])
    for s in lay.inset_unit:
        v1.put(ax0, (x, y), s, pen, SIZE["note"], color=INK2)
        y += v1.line_h(SIZE["note"])
    h = v1.chart_height(chart)
    if y + 0.1 + h > lay.y_plot + lay.plot_h + 0.7:
        raise v1.LayoutError(f"{cmap.id} result inset taller than the path chart")
    v1.draw_chart(fig, chart, pen, (x, y + 0.12, INSET_W, h))


def render(cmap: CausalMap, lang: str) -> Figure:
    """The version-2 explainer of ``cmap`` in ``lang``."""
    probe = plt.figure(figsize=(W, 4), dpi=v1.MEASURE_DPI)
    pen = v1.Pen(lang=lang, renderer=probe.canvas.get_renderer())  # type: ignore[attr-defined]
    lay = measure(cmap, pen)
    plt.close(probe)
    fig = plt.figure(figsize=(W, lay.height), dpi=200, facecolor=SHEET)
    ax0 = fig.add_axes((0, 0, 1, 1))
    ax0.set_xlim(0, W)
    ax0.set_ylim(lay.height, 0)
    ax0.axis("off")
    draw_header(ax0, cmap, pen, lay)
    draw_chain(ax0, cmap, pen, lay)
    draw_panel_b(fig, ax0, cmap, pen, lay)
    return fig


def build(spec: Path) -> list[Path]:
    """Check one spec and render it in English and Chinese; return the files written."""
    cmap = load(spec)
    if cmap.path is None:
        return []
    if problems := numbers_not_in_sources(cmap) + path_problems(cmap):
        raise CausalMapError("; ".join(problems))
    out = []
    for lang, stem in (("en", "causal_map_v2"), ("zh", "causal_map_v2_zh")):
        fig = render(cmap, lang)
        for ext in ("png", "svg"):
            path = spec.parent / f"{stem}.{ext}"
            meta = {"Software": None} if ext == "png" else {"Date": None, "Creator": None}
            fig.savefig(path, facecolor=SHEET, metadata=meta)
            out.append(path)
        plt.close(fig)
    return out


def main() -> int:
    """Build the requested version-2 explainers."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("ids", nargs="*", help="signal ids (default: every spec with a [path])")
    ids = set(ap.parse_args().ids)
    specs = [p for p in spec_paths() if not ids or p.parent.name in ids]
    if missing := ids - {p.parent.name for p in specs}:
        raise SystemExit(f"no causal_map.toml for {sorted(missing)} under {SIGNALS}")
    for spec in specs:
        for path in build(spec):
            print(path.relative_to(SIGNALS.parents[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
