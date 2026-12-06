"""Causal-map specs: each signal's one-figure explainer (``research/signals/<ID>/causal_map.toml``).

A causal map reads left to right in 4-6 stages, from the economic driver to the trade and its
result. Each pair of neighbouring stages is joined by a link that carries a causal verb, says what
supports it (our data, the published literature, or an assumption) and whether the data broke it.
Every text has an English and a Chinese form (``title`` and ``title_zh``). Numbers are never new:
``numbers_not_in_sources`` lists any number in the English text that none of the spec's source files
(the study's own README, FINAL, review and website page) contains, and any number in the Chinese
text that the English text does not contain.

``scripts/build_causal_maps.py`` draws the figures; ``scripts/build_site.py`` places them at the top
of each signal page.

Version 2 of the explainer (``scripts/build_signal_figures.py``) adds two optional parts to a spec:

- ``[[node]]`` and ``[[edge]]``: the chain compressed to 3-4 short nodes (at most eight English
  words each), joined by edges that carry the same basis and broken flag as the links;
- ``[path]``: what the signal captures, drawn from ``signal_path.csv`` beside the spec (written by
  ``scripts/build_signal_paths.py`` from the development window of the study extract: per offset of
  event time, the cross-event mean, a 95% band and the number of events). It names the reference
  offset (where every path is 0), the axis texts, the windows the rule trades (and where the signal
  is measured or the market is closed), marks such as the event itself, and the driver label.

``kind = "bucket"`` draws panel B instead as the mean outcome per group (offset = group index;
no reference): for rules without a natural event clock (monthly rules, hour-of-day books).

The provenance rules cover these texts too; the event count printed in the sample note comes from
the CSV, which therefore counts as a source of the spec.
"""

import csv
import math
import re
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

REPO: Final = Path(__file__).resolve().parents[2]
SIGNALS: Final = REPO / "research" / "signals"
SPEC_NAME: Final = "causal_map.toml"
PATH_NAME: Final = "signal_path.csv"
PATH_COLUMNS: Final = ("offset", "mean", "lower", "upper", "n")
MIN_STAGES: Final = 4
MAX_STAGES: Final = 6
MIN_NODES: Final = 3
MAX_NODES: Final = 4
MAX_NODE_WORDS: Final = 8
MAX_NODE_CHARS_ZH: Final = 24
MIN_EVENTS: Final = 10
BAND_PCT: Final = 95  # the band of signal_path.csv: mean +/- 1.96 standard errors

# A number as written in prose: optional sign, digits with thousands commas, optional decimals.
_NUM: Final = re.compile(r"(?<![\w.])[-+\u2212]?\d[\d,]*(?:\.\d+)?")
# Small counts ("3 days", "5 contracts") are written as words in the sources; they are not facts
# that need a source line of their own.
_SMALL: Final = frozenset(str(i) for i in range(13))


class CausalMapError(ValueError):
    """A causal-map spec is malformed."""


class Basis(StrEnum):
    """What supports a causal link."""

    DATA = "data"  # our own studies of the signal
    LITERATURE = "literature"  # a published paper or official source
    ASSUMPTION = "assumption"  # the hypothesis we set out to test


class Verdict(StrEnum):
    """The signal's verdict (``research/signals/PROCESS.md`` section 6)."""

    VALIDATED = "validated"
    WATCH = "watch"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True, kw_only=True)
class Text:
    """One text in English and Chinese."""

    en: str
    zh: str

    def get(self, lang: str) -> str:
        """The text in ``lang`` ("en" or "zh")."""
        match lang:
            case "en":
                return self.en
            case "zh":
                return self.zh
            case _:
                raise CausalMapError(f"unknown language {lang!r} (use 'en' or 'zh')")


@dataclass(frozen=True, slots=True, kw_only=True)
class Chart:
    """A small bar chart of numbers the study has already published (one bar per sample)."""

    labels: tuple[Text, ...]
    values: tuple[float, ...]
    decimals: tuple[int, ...]  # decimal places of each bar's printed value, as published
    unit: Text
    emphasis: tuple[int, ...] = ()  # bars drawn in full ink (e.g. the one-time holdout)

    def formatted(self) -> list[str]:
        """Bar labels as printed: explicit sign, ``decimals`` places, a true minus sign."""
        return [
            f"{v:+.{d}f}".replace("-", "\u2212")
            for v, d in zip(self.values, self.decimals, strict=True)
        ]


@dataclass(frozen=True, slots=True, kw_only=True)
class Stage:
    """One step of the chain: a short title, one line of evidence, an optional chart."""

    title: Text
    evidence: Text
    chart: Chart | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Link:
    """The arrow from one stage to the next."""

    verb: Text
    basis: Basis
    broken: bool = False  # the data did not support this step


class Kind(StrEnum):
    """How panel B is drawn."""

    PATH = "path"  # mean path in event or calendar time, 0 at the reference offset
    BUCKET = "bucket"  # mean outcome per group, offset = group index


class Role(StrEnum):
    """What a shaded span of event time is."""

    TRADE = "trade"  # the rule holds a position (the captured move)
    SIGNAL = "signal"  # the signal is measured here
    CLOSED = "closed"  # the market does not trade


@dataclass(frozen=True, slots=True, kw_only=True)
class Node:
    """One short step of the compressed chain (version 2, panel A)."""

    text: Text


@dataclass(frozen=True, slots=True, kw_only=True)
class Edge:
    """The arrow between two nodes: what supports it and whether the data broke it."""

    basis: Basis
    broken: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """A span of event time, ``start`` to ``end`` in the units of the path's offsets."""

    start: float
    end: float
    role: Role
    label: Text | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """A labelled instant of event time (the auction close, the FOMC statement)."""

    at: float
    label: Text


@dataclass(frozen=True, slots=True, kw_only=True)
class PathSpec:
    """Panel B: the mean path of the traded contract around the signal's clock."""

    y_label: Text
    x_label: Text
    x_ticks: tuple[float, ...]
    x_tick_labels: tuple[Text, ...]
    reference: float | None  # offset where every path is 0 (None for buckets)
    sample: Text  # "{n}" is replaced by the number of events
    driver: Text
    driver_at: tuple[float, float]
    windows: tuple[Window, ...]
    marks: tuple[Mark, ...] = ()
    kind: Kind = Kind.PATH

    def texts(self, lang: str) -> Iterator[str]:
        """Every text of the panel in ``lang`` except the x tick labels.

        Tick labels are an axis scale, like the y ticks: they state no result, so the provenance
        check does not read them.
        """
        yield self.y_label.get(lang)
        yield self.x_label.get(lang)
        yield self.sample.get(lang)
        yield self.driver.get(lang)
        yield from (w.label.get(lang) for w in self.windows if w.label is not None)
        yield from (m.label.get(lang) for m in self.marks)


@dataclass(frozen=True, slots=True, kw_only=True)
class PathData:
    """The aggregates of ``signal_path.csv`` (no single event is stored)."""

    offset: tuple[float, ...]
    mean: tuple[float, ...]
    lower: tuple[float, ...]
    upper: tuple[float, ...]
    n: tuple[int, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class CausalMap:
    """A signal's causal chain, from driver to result."""

    id: str
    title: Text
    subtitle: Text
    verdict: Verdict
    stages: tuple[Stage, ...]
    links: tuple[Link, ...]
    sources: tuple[str, ...]  # repo-relative files every English number must come from
    nodes: tuple[Node, ...] = ()  # version 2 (with ``edges`` and ``path``)
    edges: tuple[Edge, ...] = ()
    path: PathSpec | None = None
    in_study: bool = False  # verdict so far of a study listed in ``in_study.toml``

    def texts(self, lang: str) -> Iterator[str]:
        """Every text of the map in ``lang``, chart labels and printed values included."""
        yield self.title.get(lang)
        yield self.subtitle.get(lang)
        for stage in self.stages:
            yield stage.title.get(lang)
            yield stage.evidence.get(lang)
            if stage.chart is not None:
                yield stage.chart.unit.get(lang)
                yield from (label.get(lang) for label in stage.chart.labels)
                yield from stage.chart.formatted()
        yield from (link.verb.get(lang) for link in self.links)
        yield from (node.text.get(lang) for node in self.nodes)
        if self.path is not None:
            yield from self.path.texts(lang)


def _text(raw: Mapping[str, Any], key: str, where: str) -> Text:
    en, zh = raw.get(key), raw.get(f"{key}_zh")
    if not isinstance(en, str) or not en.strip():
        raise CausalMapError(f"{where}: '{key}' must be a non-empty string")
    if not isinstance(zh, str) or not zh.strip():
        raise CausalMapError(f"{where}: '{key}_zh' must be a non-empty string")
    return Text(en=en.strip(), zh=zh.strip())


def _texts(raw: Mapping[str, Any], key: str, where: str) -> tuple[Text, ...]:
    en, zh = raw.get(key), raw.get(f"{key}_zh")
    if not isinstance(en, list) or not isinstance(zh, list) or len(en) != len(zh) or not en:
        raise CausalMapError(
            f"{where}: '{key}' and '{key}_zh' must be equal-length, non-empty lists"
        )
    return tuple(
        _text({"t": e, "t_zh": z}, "t", f"{where}.{key}") for e, z in zip(en, zh, strict=True)
    )


def _chart(raw: Mapping[str, Any], where: str) -> Chart:
    labels = _texts(raw, "labels", where)
    values = raw.get("values")
    if not isinstance(values, list) or not all(isinstance(v, int | float) for v in values):
        raise CausalMapError(f"{where}: 'values' must be a list of numbers")
    if len(values) != len(labels):
        raise CausalMapError(f"{where}: {len(values)} values for {len(labels)} labels")
    decimals = raw.get("decimals", 2)
    if isinstance(decimals, int):
        decimals = [decimals] * len(values)
    if (
        not isinstance(decimals, list)
        or len(decimals) != len(values)
        or any(not isinstance(d, int) or not 0 <= d <= 3 for d in decimals)
    ):
        raise CausalMapError(f"{where}: 'decimals' must be 0-3, or a list of those, one per bar")
    emphasis = raw.get("emphasis", [])
    if not isinstance(emphasis, list) or any(
        not isinstance(i, int) or not 0 <= i < len(values) for i in emphasis
    ):
        raise CausalMapError(f"{where}: 'emphasis' must list bar indices 0..{len(values) - 1}")
    return Chart(
        labels=labels,
        values=tuple(float(v) for v in values),
        decimals=tuple(decimals),
        unit=_text(raw, "unit", where),
        emphasis=tuple(emphasis),
    )


def _stage(raw: Any, i: int) -> Stage:
    where = f"stage {i + 1}"
    if not isinstance(raw, Mapping):
        raise CausalMapError(f"{where}: not a table")
    chart = raw.get("chart")
    if chart is not None and not isinstance(chart, Mapping):
        raise CausalMapError(f"{where}.chart: not a table")
    return Stage(
        title=_text(raw, "title", where),
        evidence=_text(raw, "evidence", where),
        chart=None if chart is None else _chart(chart, f"{where}.chart"),
    )


def _link(raw: Any, i: int) -> Link:
    where = f"link {i + 1}->{i + 2}"
    if not isinstance(raw, Mapping):
        raise CausalMapError(f"{where}: not a table")
    try:
        basis = Basis(str(raw.get("basis")))
    except ValueError as e:
        e.add_note(f"{where}: basis must be one of {[b.value for b in Basis]}")
        raise CausalMapError(f"{where}: bad basis {raw.get('basis')!r}") from e
    broken = raw.get("broken", False)
    if not isinstance(broken, bool):
        raise CausalMapError(f"{where}: 'broken' must be true or false")
    return Link(verb=_text(raw, "verb", where), basis=basis, broken=broken)


def _number(raw: Mapping[str, Any], key: str, where: str) -> float:
    v = raw.get(key)
    if not isinstance(v, int | float) or isinstance(v, bool) or not math.isfinite(v):
        raise CausalMapError(f"{where}: '{key}' must be a finite number")
    return float(v)


def _optional_text(raw: Mapping[str, Any], key: str, where: str) -> Text | None:
    if key not in raw and f"{key}_zh" not in raw:
        return None
    return _text(raw, key, where)


def _node(raw: Any, i: int) -> Node:
    where = f"node {i + 1}"
    if not isinstance(raw, Mapping):
        raise CausalMapError(f"{where}: not a table")
    text = _text(raw, "text", where)
    if len(text.en.split()) > MAX_NODE_WORDS:
        raise CausalMapError(f"{where}: more than {MAX_NODE_WORDS} words: {text.en!r}")
    if len(text.zh.replace(" ", "")) > MAX_NODE_CHARS_ZH:
        raise CausalMapError(f"{where}: Chinese longer than {MAX_NODE_CHARS_ZH} characters")
    return Node(text=text)


def _edge(raw: Any, i: int) -> Edge:
    where = f"edge {i + 1}->{i + 2}"
    if not isinstance(raw, Mapping):
        raise CausalMapError(f"{where}: not a table")
    lk = _link({**raw, "verb": "-", "verb_zh": "-"}, i)
    return Edge(basis=lk.basis, broken=lk.broken)


def _window(raw: Any, i: int) -> Window:
    where = f"path.window {i + 1}"
    if not isinstance(raw, Mapping):
        raise CausalMapError(f"{where}: not a table")
    start, end = _number(raw, "from", where), _number(raw, "to", where)
    if not start < end:
        raise CausalMapError(f"{where}: 'from' must be before 'to'")
    try:
        role = Role(str(raw.get("role")))
    except ValueError as e:
        raise CausalMapError(f"{where}: role must be one of {[r.value for r in Role]}") from e
    return Window(start=start, end=end, role=role, label=_optional_text(raw, "label", where))


def _mark(raw: Any, i: int) -> Mark:
    where = f"path.mark {i + 1}"
    if not isinstance(raw, Mapping):
        raise CausalMapError(f"{where}: not a table")
    return Mark(at=_number(raw, "at", where), label=_text(raw, "label", where))


def _path(raw: Any) -> PathSpec:
    where = "path"
    if not isinstance(raw, Mapping):
        raise CausalMapError(f"{where}: not a table")
    ticks = raw.get("x_ticks")
    if not isinstance(ticks, list) or not ticks:
        raise CausalMapError(f"{where}: 'x_ticks' must be a non-empty list of numbers")
    ticks_f = tuple(_number({"t": t}, "t", f"{where}.x_ticks") for t in ticks)
    labels = _texts(raw, "x_tick_labels", where)
    if len(labels) != len(ticks_f):
        raise CausalMapError(f"{where}: {len(ticks_f)} x_ticks for {len(labels)} labels")
    driver_at = raw.get("driver_at")
    if not isinstance(driver_at, list) or len(driver_at) != 2:
        raise CausalMapError(f"{where}: 'driver_at' must be [from, to]")
    da = tuple(_number({"t": t}, "t", f"{where}.driver_at") for t in driver_at)
    windows_raw, marks_raw = raw.get("window", []), raw.get("mark", [])
    if not isinstance(windows_raw, list) or not isinstance(marks_raw, list):
        raise CausalMapError(f"{where}: [[path.window]] and [[path.mark]] must be arrays of tables")
    windows = tuple(_window(w, i) for i, w in enumerate(windows_raw))
    if not any(w.role is Role.TRADE for w in windows):
        raise CausalMapError(f"{where}: needs at least one window with role 'trade'")
    try:
        kind = Kind(str(raw.get("kind", "path")))
    except ValueError as e:
        raise CausalMapError(f"{where}: kind must be one of {[k.value for k in Kind]}") from e
    reference = None if kind is Kind.BUCKET else _number(raw, "reference", where)
    return PathSpec(
        kind=kind,
        y_label=_text(raw, "y_label", where),
        x_label=_text(raw, "x_label", where),
        x_ticks=ticks_f,
        x_tick_labels=labels,
        reference=reference,
        sample=_text(raw, "sample", where),
        driver=_text(raw, "driver", where),
        driver_at=(da[0], da[1]),
        windows=windows,
        marks=tuple(_mark(m, i) for i, m in enumerate(marks_raw)),
    )


def _version2(raw: Mapping[str, Any], sid: str) -> tuple[tuple[Node, ...], tuple[Edge, ...]]:
    nodes_raw, edges_raw = raw.get("node", []), raw.get("edge", [])
    if not isinstance(nodes_raw, list) or not isinstance(edges_raw, list):
        raise CausalMapError(f"{sid}: [[node]] and [[edge]] must be arrays of tables")
    if not nodes_raw and not edges_raw:
        return (), ()
    if not MIN_NODES <= len(nodes_raw) <= MAX_NODES:
        raise CausalMapError(f"{sid}: needs {MIN_NODES}-{MAX_NODES} [[node]] tables")
    if len(edges_raw) != len(nodes_raw) - 1:
        raise CausalMapError(f"{sid}: needs one [[edge]] between each pair of nodes")
    return (
        tuple(_node(n, i) for i, n in enumerate(nodes_raw)),
        tuple(_edge(e, i) for i, e in enumerate(edges_raw)),
    )


def parse(raw: Mapping[str, Any]) -> CausalMap:
    """Build a ``CausalMap`` from a parsed TOML table; raise ``CausalMapError`` on any problem."""
    sid = raw.get("id")
    if not isinstance(sid, str) or not re.fullmatch(r"[A-Z0-9]+-[0-9A-Za-z]+", sid):
        raise CausalMapError(f"'id' must look like EOM-1, got {sid!r}")
    try:
        verdict = Verdict(str(raw.get("verdict")))
    except ValueError as e:
        raise CausalMapError(f"{sid}: verdict must be one of {[v.value for v in Verdict]}") from e
    stages_raw, links_raw = raw.get("stage", []), raw.get("link", [])
    if not isinstance(stages_raw, list) or not MIN_STAGES <= len(stages_raw) <= MAX_STAGES:
        raise CausalMapError(f"{sid}: needs {MIN_STAGES}-{MAX_STAGES} [[stage]] tables")
    if not isinstance(links_raw, list) or len(links_raw) != len(stages_raw) - 1:
        raise CausalMapError(f"{sid}: needs one [[link]] between each pair of stages")
    sources = raw.get("sources")
    if not isinstance(sources, list) or not sources or not all(isinstance(s, str) for s in sources):
        raise CausalMapError(f"{sid}: 'sources' must list the files its numbers come from")
    in_study = raw.get("in_study", False)
    if not isinstance(in_study, bool):
        raise CausalMapError(f"{sid}: 'in_study' must be true or false")
    try:
        nodes, edges = _version2(raw, sid)
        path = None if raw.get("path") is None else _path(raw["path"])
        if (path is None) != (not nodes):
            raise CausalMapError(f"{sid}: version 2 needs both [[node]] tables and [path]")
        return CausalMap(
            id=sid,
            title=_text(raw, "title", sid),
            subtitle=_text(raw, "subtitle", sid),
            verdict=verdict,
            stages=tuple(_stage(s, i) for i, s in enumerate(stages_raw)),
            links=tuple(_link(lk, i) for i, lk in enumerate(links_raw)),
            sources=tuple(sources),
            nodes=nodes,
            edges=edges,
            path=path,
            in_study=in_study,
        )
    except CausalMapError as e:
        e.add_note(f"in the causal map of {sid}")
        raise


def load(path: Path) -> CausalMap:
    """Read and check one spec file."""
    try:
        raw = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise CausalMapError(f"{path}: not valid TOML") from e
    cmap = parse(raw)
    if path.parent.name != cmap.id:
        raise CausalMapError(f"{path}: id {cmap.id!r} does not match its folder")
    return cmap


def spec_paths(signals: Path = SIGNALS) -> list[Path]:
    """Every causal-map spec, in signal order."""
    return sorted(signals.glob(f"*/{SPEC_NAME}"))


def load_all(signals: Path = SIGNALS) -> list[CausalMap]:
    """Every causal-map spec under ``signals``."""
    return [load(p) for p in spec_paths(signals)]


def numbers(text: str) -> set[str]:
    """Numbers in ``text`` without sign or thousands commas ("-10.6" -> "10.6")."""
    return {n.lstrip("+-\u2212").replace(",", "") for n in _NUM.findall(text)}


def numbers_not_in_sources(cmap: CausalMap, repo: Path = REPO) -> list[str]:
    """Problems with the provenance of the map's numbers (empty = every number is sourced).

    English numbers (small counts aside) must occur in one of ``cmap.sources``; Chinese numbers must
    occur in the English text of the same map, so the Chinese figure adds nothing.
    """
    problems = []
    corpus: set[str] = set()
    for rel in cmap.sources:
        path = repo / rel
        if not path.is_file():
            problems.append(f"{cmap.id}: source {rel} does not exist")
            continue
        corpus |= numbers(path.read_text())
    if cmap.path is not None:  # panel B prints the CSV's event counts and its band level
        csv_path = repo / "research" / "signals" / cmap.id / PATH_NAME
        if csv_path.is_file():
            corpus |= {str(n) for n in read_path(csv_path).n} | {str(BAND_PCT)}
    english = set().union(*(numbers(t) for t in cmap.texts("en")))
    problems += [f"{cmap.id}: {n} is in no source file" for n in sorted(english - corpus - _SMALL)]
    chinese = set().union(*(numbers(t) for t in cmap.texts("zh")))
    problems += [
        f"{cmap.id}: Chinese {n} is not in the English text"
        for n in sorted(chinese - english - _SMALL)
    ]
    return problems


def broken_links(cmap: CausalMap) -> Sequence[int]:
    """Indices of links the data did not support (link i joins stage i and i + 1)."""
    return [i for i, link in enumerate(cmap.links) if link.broken]


def read_path(path: Path) -> PathData:
    """Read a ``signal_path.csv``; raise ``CausalMapError`` if its shape is wrong."""
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != PATH_COLUMNS:
            raise CausalMapError(f"{path}: columns must be {', '.join(PATH_COLUMNS)}")
        rows = list(reader)
    try:
        cols = {c: tuple(float(r[c]) for r in rows) for c in PATH_COLUMNS}
    except ValueError as e:
        raise CausalMapError(f"{path}: a value is not a number") from e
    if any(not float(n).is_integer() for n in cols["n"]):
        raise CausalMapError(f"{path}: n must be whole numbers")
    return PathData(
        offset=cols["offset"],
        mean=cols["mean"],
        lower=cols["lower"],
        upper=cols["upper"],
        n=tuple(int(n) for n in cols["n"]),
    )


def _reference_problems(sid: str, spec: PathSpec, d: PathData) -> list[str]:
    """A path is 0 at its reference offset; buckets are numbered 0, 1, 2, ..."""
    if spec.reference is None:
        if d.offset != tuple(float(i) for i in range(len(d.offset))):
            return [f"{sid}: bucket offsets must be 0, 1, 2, ..."]
        return []
    if spec.reference not in d.offset:
        return [f"{sid}: reference {spec.reference} is not an offset of the CSV"]
    if abs(d.mean[d.offset.index(spec.reference)]) > 1e-6:
        return [f"{sid}: the mean path is not 0 at the reference offset"]
    return []


def path_problems(cmap: CausalMap, repo: Path = REPO) -> list[str]:
    """Problems with panel B of ``cmap`` and its CSV (empty = fine, or no panel B)."""
    spec = cmap.path
    if spec is None:
        return []
    csv_path = repo / "research" / "signals" / cmap.id / PATH_NAME
    if not csv_path.is_file():
        return [f"{cmap.id}: {PATH_NAME} missing (run scripts/build_signal_paths.py)"]
    try:
        d = read_path(csv_path)
    except CausalMapError as e:
        return [f"{cmap.id}: {e}"]
    out = []
    if len(d.offset) < 3:
        out.append(f"{cmap.id}: {PATH_NAME} needs at least 3 rows")
        return out
    if any(b <= a for a, b in zip(d.offset, d.offset[1:], strict=False)):
        out.append(f"{cmap.id}: offsets must increase")
    values = (*d.mean, *d.lower, *d.upper)
    if not all(math.isfinite(v) for v in values):
        out.append(f"{cmap.id}: every mean and band value must be finite")
    eps = 1e-9
    if any(
        not lo - eps <= m <= hi + eps for m, lo, hi in zip(d.mean, d.lower, d.upper, strict=True)
    ):
        out.append(f"{cmap.id}: a mean lies outside its band")
    if min(d.n) < MIN_EVENTS:
        out.append(f"{cmap.id}: fewer than {MIN_EVENTS} events at some offset")
    out += _reference_problems(cmap.id, spec, d)
    lo, hi = d.offset[0], d.offset[-1]
    if spec.kind is Kind.BUCKET:  # a span may cover a whole group: half a group of margin
        lo, hi = lo - 0.5, hi + 0.5
    xs = [
        *spec.x_ticks,
        *spec.driver_at,
        *(x for w in spec.windows for x in (w.start, w.end)),
        *(m.at for m in spec.marks),
    ]
    out += [
        f"{cmap.id}: {x} lies outside the path's offsets {lo}..{hi}"
        for x in xs
        if not lo <= x <= hi
    ]
    return out
