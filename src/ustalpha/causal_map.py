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
"""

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
MIN_STAGES: Final = 4
MAX_STAGES: Final = 6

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
    try:
        return CausalMap(
            id=sid,
            title=_text(raw, "title", sid),
            subtitle=_text(raw, "subtitle", sid),
            verdict=verdict,
            stages=tuple(_stage(s, i) for i, s in enumerate(stages_raw)),
            links=tuple(_link(lk, i) for i, lk in enumerate(links_raw)),
            sources=tuple(sources),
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
