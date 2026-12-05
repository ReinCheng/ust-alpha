#!/usr/bin/env python3
"""Draw the one-figure explainer (causal map) of each signal paper.

Usage:
    uv run --locked python scripts/build_causal_maps.py [ID ...]   (default: every spec)

Each figure reads left to right: the economic driver, what it forces, the price effect, the rule,
and the result, joined by arrows that carry the causal verb. The line style of an arrow says what
supports it (solid: our data; dashed: published literature; dotted: an assumption) and a red break
marks the step the data did not support. All text and numbers come from the signal's spec,
``research/signals/<ID>/causal_map.toml`` (checked by ``ustalpha.causal_map``: every number must
occur in the study's own files). Output, per signal: ``causal_map.png`` and ``causal_map.svg``
(English) and ``causal_map_zh.png`` and ``causal_map_zh.svg`` (simple Chinese, for website_zh);
``scripts/build_site.py`` copies them to ``website/figures/<id>/`` and puts them at the top of the
signal page.

Text sizes are set for the paper column (about 820 CSS pixels): at that width the smallest text is
about 11 pt. Text is wrapped to its column by measuring it; a text that does not fit in its line
budget stops the build, so a crowded figure is never published.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

from ustalpha.causal_map import (
    SIGNALS,
    Basis,
    CausalMap,
    CausalMapError,
    Chart,
    load,
    numbers_not_in_sources,
    spec_paths,
)

# Site tokens (website/assets/site.css): sheet, inks, rule, intaglio, seal, verdict inks.
SHEET, INK, INK2, INK3, RULE = "#fdfefd", "#19211d", "#4b5751", "#7a8680", "#ccd5cf"
WASH = "#eef2ef"
BREAK = "#b0352f"  # a link the data did not support (CVD-checked against the three link inks)
LINK_STYLE: dict[Basis, tuple[str, Any]] = {
    Basis.DATA: (INK, "solid"),
    Basis.LITERATURE: ("#234a75", (0, (4.5, 2.6))),
    Basis.ASSUMPTION: (INK3, (0, (0.1, 2.2))),
}
VERDICT_INK = {"validated": "#2e6b47", "watch": "#8a6214", "rejected": "#8e3a35"}
BAR, BAR_EMPH = "#9aa7a0", INK2

FONTS = {
    "en": ["Helvetica Neue", "Arial", "DejaVu Sans"],
    "zh": ["PingFang SC", "Hiragino Sans GB"],
}
BOLD = {"en": "bold", "zh": 600}

W = 11.0  # figure width, inches; the page shows it about 820 px wide
MARGIN = 0.32
SIZE = {"title": 21.0, "sub": 15.0, "stage": 16.0, "body": 14.6, "small": 14.6, "verb": 14.6}
NODE_R = 0.17
CHART_PLOT_H = 1.25  # inches, bars and their value labels
RESULT_WEIGHT = 1.3
LINE_W = 2.6
MEASURE_DPI = 100.0

LABELS = {
    "en": {
        "verdict": "Verdict: {v}",
        "validated": "validated",
        "watch": "watch",
        "rejected": "rejected",
        Basis.DATA: "our data",
        Basis.LITERATURE: "published studies",
        Basis.ASSUMPTION: "assumption",
        "broken": "the data broke this link",
    },
    "zh": {
        "verdict": "判定：{v}",
        "validated": "已验证",
        "watch": "观察",
        "rejected": "否决",
        Basis.DATA: "我们的数据",
        Basis.LITERATURE: "已发表研究",
        Basis.ASSUMPTION: "假设",
        "broken": "数据不支持这一步",
    },
}
MAX_LINES = {"title": 3, "evidence": 5, "verb": 2, "sub": 2, "unit": 2}


class LayoutError(RuntimeError):
    """A text does not fit its place in the figure."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Pen:
    """Measures and wraps text for one language."""

    lang: str
    renderer: RendererAgg

    def font(self, size: float, *, bold: bool = False) -> FontProperties:
        """The font for ``size`` points."""
        return FontProperties(
            family=FONTS[self.lang], size=size, weight=BOLD[self.lang] if bold else "normal"
        )

    def width(self, s: str, size: float, *, bold: bool = False) -> float:
        """Rendered width of ``s`` in inches."""
        w, _, _ = self.renderer.get_text_width_height_descent(
            s, self.font(size, bold=bold), ismath=False
        )
        return float(w) / MEASURE_DPI

    def wrap(
        self, s: str, size: float, width: float, *, bold: bool = False, budget: int, what: str
    ) -> list[str]:
        """Greedy wrap of ``s`` to ``width`` inches; error if it needs more than ``budget`` lines."""
        rows: list[list[str]] = [[]]
        for tok in tokens(s):
            if rows[-1] and self.width("".join([*rows[-1], tok]).rstrip(), size, bold=bold) > width:
                rows.append([])
            rows[-1].append(tok)
        # no orphan: a lone last word or character takes one more from the line above
        if len(rows) >= 2 and len(rows[-1]) == 1 and len(rows[-2]) >= 3:
            moved = [rows[-2].pop(), *rows[-1]]
            if self.width("".join(moved).rstrip(), size, bold=bold) <= width:
                rows[-1] = moved
            else:
                rows[-2].append(moved[0])
        lines = ["".join(r).strip() for r in rows if "".join(r).strip()]
        if len(lines) > budget or any(self.width(x, size, bold=bold) > width for x in lines):
            raise LayoutError(f"{what} needs {len(lines)} lines (budget {budget}): {s!r}")
        return lines


_CJK = "\u3400-\u9fff\u3000-\u303f\uff00-\uffef"  # CJK characters and full-width punctuation
_CLOSE = "\uff0c\u3002\u3001\uff1b\uff1a\uff09\u300d"  # never starts a line
_OPEN = "\uff08\u300c"  # never ends a line
_TOKEN = re.compile(
    rf"[{_OPEN}]?[^ {_CJK}]+[{_CLOSE}]* *"  # a Latin word or number (CJK punctuation stays attached)
    rf"|[{_OPEN}]?[{_CJK}][{_CLOSE}]* *"  # one CJK character
)
_UNITS = "minutes?|hours?|days?|months?|years?|SD|bp|events?|releases|meetings?|contracts"
# "5 minutes", "2 SD": a short number stays with its unit
_NUM_WORD = re.compile(rf"(?<![\d:.])(\d{{1,2}}(?:\.\d+)?) (?=(?:{_UNITS})\b)")
_GLUE = re.compile(r"(?<![\w])(\(?t|E|n) (?=[-+\u2212]?\d|\u503c)")  # "t 4.17", "t 值": no break


_ZH_GLUE = re.compile(r"\u503c (?=[-+\u2212]?\d)")  # "值 4.17"


def tokens(s: str) -> list[str]:
    """Break opportunities: at spaces and between CJK characters, never before CJK punctuation."""
    glued = _ZH_GLUE.sub("\u503c\u00a0", _NUM_WORD.sub("\\1\u00a0", _GLUE.sub("\\1\u00a0", s)))
    out: list[str] = []
    for tok in _TOKEN.findall(glued):  # a no-break space joins its neighbours into one token
        if out and (out[-1].endswith("\u00a0") or tok.startswith("\u00a0")):
            out[-1] += tok
        else:
            out.append(tok)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Column:
    """Wrapped text of one stage."""

    title: list[str]
    evidence: list[str]
    unit: list[str]


def line_h(size: float) -> float:
    """Line height in inches for ``size`` points."""
    return size * 1.32 / 72


def put(ax: Axes, xy: tuple[float, float], s: str, pen: Pen, size: float, **kw: Any) -> None:
    """Text at ``xy`` (inches from the top-left corner), top-left anchored by default."""
    bold = bool(kw.pop("bold", False))
    kw = {"va": "top", "ha": "left", "color": INK, **kw}
    ax.text(*xy, s, fontproperties=pen.font(size, bold=bold), parse_math=False, **kw)


def draw_link(
    ax: Axes, span: tuple[float, float], y: float, style: tuple[str, Any], *, broken: bool
) -> None:
    """A rail segment over ``span`` with an arrowhead; a broken link has a gap and two slashes."""
    (x0, x1), (colour, dash) = span, style
    head = 0.13
    if broken:
        mid, gap = (x0 + x1) / 2, 0.09
        for a, b in ((x0, mid - gap), (mid + gap, x1 - head)):
            ax.plot([a, b], [y, y], color=colour, lw=LINE_W, solid_capstyle="butt", zorder=2)
        for cx in (mid - gap, mid + gap):
            ax.plot(
                [cx - 0.05, cx + 0.05],
                [y + 0.12, y - 0.12],
                color=colour,
                lw=LINE_W,
                solid_capstyle="round",
                zorder=3,
            )
    else:
        ax.plot(
            [x0, x1 - head],
            [y, y],
            color=colour,
            lw=LINE_W,
            linestyle=dash,
            dash_capstyle="round",
            solid_capstyle="butt",
            zorder=2,
        )
    arrow = [(x1 - head, y - 0.075), (x1, y), (x1 - head, y + 0.075)]
    ax.add_patch(Polygon(arrow, closed=True, color=colour, lw=0, zorder=3))


def label_lines(chart: Chart) -> int:
    """Lines of the tallest category label (either language, so both figures match)."""
    return max(len(t.split("\n")) for lab in chart.labels for t in (lab.en, lab.zh))


def chart_height(chart: Chart) -> float:
    """Height of a chart in inches: the plot plus its category labels."""
    return CHART_PLOT_H + label_lines(chart) * line_h(SIZE["small"]) + 0.06


def check_chart_fits(chart: Chart, pen: Pen, width: float) -> None:
    """Each value and category label must fit its bar slot, so neighbours never touch."""
    slot = width / len(chart.values) * 0.98
    for i, (value, label) in enumerate(zip(chart.formatted(), chart.labels, strict=True)):
        if pen.width(value, SIZE["small"], bold=i in chart.emphasis) > slot:
            raise LayoutError(f"bar value {value} wider than its slot")
        text = label.get(pen.lang)
        if max(pen.width(t, SIZE["small"]) for t in text.split("\n")) > slot:
            raise LayoutError(f"bar label {text!r} wider than its slot")


def draw_chart(fig: Figure, chart: Chart, pen: Pen, box: tuple[float, float, float, float]) -> None:
    """Small bar chart with a value label on each bar; ``box`` = (x, y_top, w, h) in inches."""
    x, top, w, h = box
    check_chart_fits(chart, pen, w)
    fw, fh = fig.get_size_inches()
    below = label_lines(chart) * line_h(SIZE["small"]) + 0.06  # category labels under the plot
    plot_h = h - below
    ax = fig.add_axes((x / fw, (fh - top - h + below) / fh, w / fw, plot_h / fh))
    vals = list(chart.values)
    lo, hi = min(0.0, *vals), max(0.0, *vals)
    # room (inches) for the value labels above positive and below negative bars
    room = line_h(SIZE["small"]) + 0.06
    r_top, r_bot = (room if hi > 0 else 0.04), (room if lo < 0 else 0.04)
    per_inch = ((hi - lo) or 1.0) / (plot_h - r_top - r_bot)  # data units per inch
    ax.set_ylim(lo - r_bot * per_inch, hi + r_top * per_inch)
    n = len(vals)
    ax.set_xlim(-0.6, n - 0.4)
    colours = [BAR_EMPH if i in chart.emphasis else BAR for i in range(n)]
    ax.bar(range(n), vals, width=0.5, color=colours, zorder=2)
    ax.axhline(0, color=INK3, lw=1.0, zorder=3)
    off = 0.05 * per_inch
    for i, (v, s) in enumerate(zip(vals, chart.formatted(), strict=True)):
        ax.text(
            i,
            v + (off if v >= 0 else -off),
            s,
            ha="center",
            va="bottom" if v >= 0 else "top",
            fontproperties=pen.font(SIZE["small"], bold=i in chart.emphasis),
            color=INK,
            parse_math=False,
        )
    ax.set_xticks(range(n), [lab.get(pen.lang) for lab in chart.labels])
    for t in ax.get_xticklabels():
        t.set_fontproperties(pen.font(SIZE["small"]))
        t.set_color(INK2)
    ax.tick_params(axis="x", length=0, pad=3)
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_facecolor("none")


@dataclass(frozen=True, slots=True, kw_only=True)
class Layout:
    """Measured text and positions (inches from the top-left corner) of one figure."""

    lefts: list[float]
    widths: list[float]
    sub: list[str]
    cols: list[Column]
    verbs: list[list[str]]
    verdict: str
    y_sub: float
    rail: float
    y_text: float
    chart_tops: list[float]
    body_bottom: float
    y_legend: float
    height: float

    @property
    def nodes(self) -> list[float]:
        """x of each stage's node on the rail."""
        return [x + NODE_R for x in self.lefts]


Y_TITLE = 0.26
GUTTER = 0.22


def measure(cmap: CausalMap, pen: Pen) -> Layout:
    """Wrap every text to its place and size the figure to the tallest column."""
    lang, n = pen.lang, len(cmap.stages)
    weights = [1.0] * (n - 1) + [RESULT_WEIGHT]  # the result column holds the chart
    unit_w = (W - 2 * MARGIN) / sum(weights)
    widths = [w * unit_w for w in weights]
    lefts = [MARGIN + sum(widths[:i]) for i in range(n)]

    def wrap(
        s: str, size: float, width: float, key: str, what: str, *, bold: bool = False
    ) -> list[str]:
        return pen.wrap(s, size, width, bold=bold, budget=MAX_LINES[key], what=f"{cmap.id} {what}")

    sub = wrap(cmap.subtitle.get(lang), SIZE["sub"], W - 2 * MARGIN, "sub", "subtitle")
    cols = []
    for i, st in enumerate(cmap.stages):
        tw = widths[i] - GUTTER
        cols.append(
            Column(
                title=wrap(
                    st.title.get(lang),
                    SIZE["stage"],
                    tw,
                    "title",
                    f"stage {i + 1} title",
                    bold=True,
                ),
                evidence=wrap(
                    st.evidence.get(lang), SIZE["body"], tw, "evidence", f"stage {i + 1} evidence"
                ),
                unit=[]
                if st.chart is None
                else wrap(
                    st.chart.unit.get(lang), SIZE["small"], tw, "unit", f"stage {i + 1} unit"
                ),
            )
        )
    verbs = [
        wrap(
            lk.verb.get(lang), SIZE["verb"], widths[i] - 2 * NODE_R - 0.16, "verb", f"link {i + 1}"
        )
        for i, lk in enumerate(cmap.links)
    ]
    lab = LABELS[lang]
    verdict = lab["verdict"].format(v=lab[cmap.verdict.value])
    title = f"{cmap.id}   {cmap.title.get(lang)}"
    room = W - 2 * MARGIN - pen.width(verdict, SIZE["sub"], bold=True) - 0.6
    if pen.width(title, SIZE["title"], bold=True) > room:
        raise LayoutError(f"{cmap.id} title too wide for one line: {title!r}")

    y_sub = Y_TITLE + line_h(SIZE["title"]) + 0.06
    verbs_h = max(map(len, verbs)) * line_h(SIZE["verb"])
    rail = y_sub + len(sub) * line_h(SIZE["sub"]) + 0.14 + verbs_h + 0.16 + NODE_R
    y_text = rail + NODE_R + 0.22
    text_h = [
        len(c.title) * line_h(SIZE["stage"]) + 0.08 + len(c.evidence) * line_h(SIZE["body"])
        for c in cols
    ]
    chart_tops = [y_text + h + 0.24 for h in text_h]
    body_bottom = max(
        y_text + h
        if st.chart is None
        else top + len(c.unit) * line_h(SIZE["small"]) + 0.05 + chart_height(st.chart)
        for st, c, h, top in zip(cmap.stages, cols, text_h, chart_tops, strict=True)
    )
    y_legend = body_bottom + 0.3
    return Layout(
        lefts=lefts,
        widths=widths,
        sub=sub,
        cols=cols,
        verbs=verbs,
        verdict=verdict,
        y_sub=y_sub,
        rail=rail,
        y_text=y_text,
        chart_tops=chart_tops,
        body_bottom=body_bottom,
        y_legend=y_legend,
        height=y_legend + line_h(SIZE["small"]) + 0.2,
    )


def draw_header(ax: Axes, cmap: CausalMap, pen: Pen, lay: Layout) -> None:
    """Id and title on one line, the verdict marker on the right, the question below."""
    bold = {"bold": True}
    put(ax, (MARGIN, Y_TITLE), cmap.id, pen, SIZE["title"], color=INK3, **bold)
    x_title = MARGIN + pen.width(f"{cmap.id}   ", SIZE["title"], bold=True)
    put(ax, (x_title, Y_TITLE), cmap.title.get(pen.lang), pen, SIZE["title"], **bold)
    vx = W - MARGIN - pen.width(lay.verdict, SIZE["sub"], bold=True)
    sq = 0.17
    marker = Rectangle((vx - sq - 0.1, Y_TITLE + 0.07), sq, sq, lw=0)
    marker.set_color(VERDICT_INK[cmap.verdict.value])
    ax.add_patch(marker)
    put(ax, (vx, Y_TITLE + 0.035), lay.verdict, pen, SIZE["sub"], **bold)
    for j, s in enumerate(lay.sub):
        put(ax, (MARGIN, lay.y_sub + j * line_h(SIZE["sub"])), s, pen, SIZE["sub"], color=INK2)


def draw_rail(ax: Axes, cmap: CausalMap, pen: Pen, lay: Layout) -> None:
    """The chain: links with their verbs, numbered nodes, the result node in the verdict ink."""
    nodes, rail = lay.nodes, lay.rail
    for i, lk in enumerate(cmap.links):
        style = (BREAK, "solid") if lk.broken else LINK_STYLE[lk.basis]
        x0, x1 = nodes[i] + NODE_R + 0.05, nodes[i + 1] - NODE_R - 0.05
        draw_link(ax, (x0, x1), rail, style, broken=lk.broken)
        italic = "italic" if pen.lang == "en" else "normal"
        for j, s in enumerate(reversed(lay.verbs[i])):
            y = rail - 0.2 - j * line_h(SIZE["verb"])
            put(
                ax, ((x0 + x1) / 2, y), s, pen, SIZE["verb"], ha="center", va="bottom", style=italic
            )
    centred = {"ha": "center", "va": "center", "zorder": 5, "bold": True}
    for i, x in enumerate(nodes[:-1]):
        ax.add_patch(Circle((x, rail), NODE_R, facecolor=SHEET, edgecolor=INK, lw=2.0, zorder=4))
        put(ax, (x, rail), str(i + 1), pen, SIZE["small"], **centred)
    x = nodes[-1]
    end = Rectangle((x - NODE_R, rail - NODE_R), 2 * NODE_R, 2 * NODE_R, lw=0, zorder=4)
    end.set_color(VERDICT_INK[cmap.verdict.value])
    ax.add_patch(end)
    put(ax, (x, rail), str(len(nodes)), pen, SIZE["small"], color=SHEET, **centred)


def draw_columns(fig: Figure, ax: Axes, cmap: CausalMap, pen: Pen, lay: Layout) -> None:
    """Each stage's title, evidence and chart; a wash behind the result column."""
    wash = FancyBboxPatch(
        (lay.lefts[-1] - 0.1, lay.rail - NODE_R - 0.16),
        lay.widths[-1] + 0.08,
        lay.body_bottom - lay.rail + NODE_R + 0.26,
        boxstyle="round,pad=0,rounding_size=0.06",
        color=WASH,
        lw=0,
        zorder=0,
    )
    ax.add_patch(wash)
    for i, (st, c) in enumerate(zip(cmap.stages, lay.cols, strict=True)):
        x, y = lay.lefts[i], lay.y_text
        for s in c.title:
            put(ax, (x, y), s, pen, SIZE["stage"], bold=True)
            y += line_h(SIZE["stage"])
        y += 0.08
        for s in c.evidence:
            put(ax, (x, y), s, pen, SIZE["body"], color=INK2)
            y += line_h(SIZE["body"])
        if st.chart is None:
            continue
        y = lay.chart_tops[i]
        for s in c.unit:
            put(ax, (x, y), s, pen, SIZE["small"], color=INK2)
            y += line_h(SIZE["small"])
        box = (x, y + 0.05, lay.widths[i] - GUTTER, chart_height(st.chart))
        draw_chart(fig, st.chart, pen, box)


def draw_legend(ax: Axes, cmap: CausalMap, pen: Pen, lay: Layout) -> None:
    """Line samples for the kinds of link this map uses."""
    lab = LABELS[pen.lang]
    kinds: list[tuple[str, tuple[str, Any], bool]] = [
        (lab[b], LINK_STYLE[b], False)
        for b in Basis
        if any(lk.basis is b and not lk.broken for lk in cmap.links)
    ]
    if any(lk.broken for lk in cmap.links):
        kinds.append((lab["broken"], (BREAK, "solid"), True))
    ax.plot([MARGIN, W - MARGIN], [lay.y_legend - 0.14] * 2, color=RULE, lw=0.8)
    x, y = MARGIN, lay.y_legend + line_h(SIZE["small"]) / 2
    for text, style, broken in kinds:
        draw_link(ax, (x, x + 0.62), y, style, broken=broken)
        put(ax, (x + 0.74, y), text, pen, SIZE["small"], va="center", color=INK2)
        x += 0.74 + pen.width(text, SIZE["small"]) + 0.42
    if x > W:
        raise LayoutError(f"{cmap.id} legend too wide")


def render(cmap: CausalMap, lang: str) -> Figure:
    """The causal map of ``cmap`` in ``lang``."""
    probe = plt.figure(figsize=(W, 4), dpi=MEASURE_DPI)
    pen = Pen(lang=lang, renderer=probe.canvas.get_renderer())  # type: ignore[attr-defined]
    lay = measure(cmap, pen)
    plt.close(probe)
    fig = plt.figure(figsize=(W, lay.height), dpi=200, facecolor=SHEET)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, W)
    ax.set_ylim(lay.height, 0)  # inches from the top
    ax.axis("off")
    draw_header(ax, cmap, pen, lay)
    draw_rail(ax, cmap, pen, lay)
    draw_columns(fig, ax, cmap, pen, lay)
    draw_legend(ax, cmap, pen, lay)
    return fig


def build(spec: Path) -> list[Path]:
    """Render one spec in English and Chinese; return the files written."""
    cmap = load(spec)
    if problems := numbers_not_in_sources(cmap):
        raise CausalMapError("; ".join(problems))
    out = []
    for lang, stem in (("en", "causal_map"), ("zh", "causal_map_zh")):
        fig = render(cmap, lang)
        for ext in ("png", "svg"):
            path = spec.parent / f"{stem}.{ext}"
            meta = {"Software": None} if ext == "png" else {"Date": None, "Creator": None}
            fig.savefig(path, facecolor=SHEET, metadata=meta)
            out.append(path)
        plt.close(fig)
    return out


def main() -> int:
    """Build the requested causal maps."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("ids", nargs="*", help="signal ids (default: every spec)")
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
