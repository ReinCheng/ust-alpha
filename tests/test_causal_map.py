"""Causal-map spec loader and provenance checks (``ustalpha.causal_map``)."""

import copy
import tomllib
from pathlib import Path
from typing import Any

import pytest

from ustalpha import causal_map as cm
from ustalpha.decisions import overlay


def stage(n: int, chart: dict[str, Any] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "title": f"Stage {n}",
        "title_zh": f"第 {n} 步",
        "evidence": f"Evidence {n}",
        "evidence_zh": f"证据 {n}",
    }
    if chart is not None:
        out["chart"] = chart
    return out


def link(basis: str = "data", *, broken: bool = False) -> dict[str, Any]:
    return {"verb": "forces", "verb_zh": "迫使", "basis": basis, "broken": broken}


CHART = {
    "labels": ["Dev", "Val"],
    "labels_zh": ["开发", "验证"],
    "values": [17.35, -0.5],
    "decimals": 2,
    "emphasis": [1],
    "unit": "net bp",
    "unit_zh": "净基点",
}

GOOD: dict[str, Any] = {
    "id": "TEST-1",
    "verdict": "watch",
    "title": "A test signal",
    "title_zh": "测试信号",
    "subtitle": "Does it work?",
    "subtitle_zh": "有效吗？",
    "sources": ["source.md"],
    "stage": [stage(1), stage(2), stage(3), stage(4, CHART)],
    "link": [link("literature"), link("assumption"), link(broken=True)],
}


def bad(**changes: Any) -> dict[str, Any]:
    raw = copy.deepcopy(GOOD)
    raw.update(changes)
    return raw


def test_parse_good_spec() -> None:
    m = cm.parse(GOOD)
    assert m.id == "TEST-1"
    assert m.verdict is cm.Verdict.WATCH
    assert len(m.stages) == 4
    assert [lk.basis for lk in m.links] == [cm.Basis.LITERATURE, cm.Basis.ASSUMPTION, cm.Basis.DATA]
    assert cm.broken_links(m) == [2]
    chart = m.stages[3].chart
    assert chart is not None
    assert chart.formatted() == ["+17.35", "−0.50"]
    assert chart.decimals == (2, 2)
    assert m.stages[0].title.get("zh") == "第 1 步"
    assert "+17.35" in list(m.texts("en"))


def test_per_bar_decimals() -> None:
    raw = bad()
    raw["stage"][3]["chart"] = {**CHART, "decimals": [3, 2], "values": [0.441, -0.34]}
    chart = cm.parse(raw).stages[3].chart
    assert chart is not None
    assert chart.formatted() == ["+0.441", "−0.34"]


def test_unknown_language() -> None:
    with pytest.raises(cm.CausalMapError, match="language"):
        cm.parse(GOOD).title.get("fr")


@pytest.mark.parametrize(
    ("raw", "match"),
    [
        (bad(id="eom one"), "id"),
        (bad(verdict="maybe"), "verdict"),
        (bad(stage=[stage(1), stage(2), stage(3)], link=[link(), link()]), "4-6"),
        (bad(link=[link(), link()]), "one \\[\\[link\\]\\]"),
        (bad(sources=[]), "sources"),
        (bad(title_zh=""), "title_zh"),
        (bad(link=[link("hunch"), link(), link()]), "basis"),
        (bad(link=[link(), link(), {**link(), "broken": "yes"}]), "broken"),
    ],
)
def test_parse_rejects(raw: dict[str, Any], match: str) -> None:
    with pytest.raises(cm.CausalMapError, match=match):
        cm.parse(raw)


@pytest.mark.parametrize(
    ("chart", "match"),
    [
        ({**CHART, "values": [1.0]}, "1 values for 2 labels"),
        ({**CHART, "labels_zh": ["开发"]}, "equal-length"),
        ({**CHART, "emphasis": [5]}, "emphasis"),
        ({**CHART, "decimals": [2]}, "decimals"),
        ({**CHART, "decimals": 7}, "decimals"),
        ({**CHART, "values": ["big", 1.0]}, "numbers"),
        ({k: v for k, v in CHART.items() if k != "unit_zh"}, "unit_zh"),
    ],
)
def test_chart_rejects(chart: dict[str, Any], match: str) -> None:
    raw = bad()
    raw["stage"][3]["chart"] = chart
    with pytest.raises(cm.CausalMapError, match=match):
        cm.parse(raw)


def write_spec(root: Path, folder: str, text: str) -> Path:
    path = root / folder / cm.SPEC_NAME
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return path


def toml_of(raw: dict[str, Any]) -> str:
    """A tiny TOML writer for the spec shape used here (strings, numbers, lists, tables)."""

    def val(v: Any) -> str:
        match v:
            case bool():
                return "true" if v else "false"
            case int() | float():
                return repr(v)
            case str():
                return '"' + v.replace('"', '\\"') + '"'
            case list():
                return "[" + ", ".join(val(x) for x in v) + "]"
            case _:
                raise TypeError(v)

    lines = [f"{k} = {val(v)}" for k, v in raw.items() if k not in {"stage", "link"}]
    for s in raw["stage"]:
        lines.append("[[stage]]")
        lines += [f"{k} = {val(v)}" for k, v in s.items() if k != "chart"]
        if "chart" in s:
            lines.append("[stage.chart]")
            lines += [f"{k} = {val(v)}" for k, v in s["chart"].items()]
    for lk in raw["link"]:
        lines.append("[[link]]")
        lines += [f"{k} = {val(v)}" for k, v in lk.items()]
    return "\n".join(lines) + "\n"


def test_load_round_trip_and_folder_check(tmp_path: Path) -> None:
    text = toml_of(GOOD)
    assert tomllib.loads(text)["stage"][3]["chart"]["values"] == [17.35, -0.5]
    good = write_spec(tmp_path, "TEST-1", text)
    assert cm.load(good) == cm.parse(GOOD)
    assert cm.spec_paths(tmp_path) == [good]
    assert [m.id for m in cm.load_all(tmp_path)] == ["TEST-1"]
    wrong = write_spec(tmp_path, "OTHER-1", text)
    with pytest.raises(cm.CausalMapError, match="folder"):
        cm.load(wrong)
    broken = write_spec(tmp_path, "BAD-1", "id = [")
    with pytest.raises(cm.CausalMapError, match="TOML"):
        cm.load(broken)


def test_numbers_must_come_from_sources(tmp_path: Path) -> None:
    (tmp_path / "source.md").write_text("The rule earns +17.35 in development and −0.50 later.")
    assert cm.numbers_not_in_sources(cm.parse(GOOD), tmp_path) == []

    raw = bad()
    raw["stage"][0]["evidence"] = "It earned 4.17 in 2019, over 3 days"  # 3 is a small count
    raw["stage"][0]["evidence_zh"] = "赚了 4.17"
    problems = cm.numbers_not_in_sources(cm.parse(raw), tmp_path)
    assert problems == ["TEST-1: 2019 is in no source file", "TEST-1: 4.17 is in no source file"]

    raw = bad()
    raw["stage"][0]["evidence_zh"] = "赚了 99.9"
    assert cm.numbers_not_in_sources(cm.parse(raw), tmp_path) == [
        "TEST-1: Chinese 99.9 is not in the English text"
    ]

    raw = bad(sources=["missing.md"])
    assert "does not exist" in cm.numbers_not_in_sources(cm.parse(raw), tmp_path)[0]


def test_numbers_normalise_sign_and_commas() -> None:
    assert cm.numbers("−10.6 and +2,101 days, t 4.17") == {"10.6", "2101", "4.17"}


# --------------------------------------------------------------------------- the real specs

PAGES = sorted(
    p for p in (cm.REPO / "website" / "signals").glob("*.md") if p.stem not in {"index", "queue"}
)


def test_every_signal_page_has_a_spec_and_includes_it() -> None:
    specs = {m.id.lower(): m for m in cm.load_all()}
    assert PAGES, "no signal pages found"
    for page in PAGES:
        assert page.stem in specs, f"{page.name} has no causal_map.toml"
        include = f'--8<-- "_gen/causal_map_{page.stem}.md"'
        assert include in page.read_text(), f"{page.name} does not include its causal map"
        zh = cm.REPO / "website_zh" / "signals" / page.name
        assert include in zh.read_text(), f"website_zh/signals/{page.name} lacks its causal map"


def test_real_specs_are_sourced_and_match_the_registry() -> None:
    reg = tomllib.loads((cm.SIGNALS / "registry.toml").read_text())
    status = {r["id"]: r["status"] for r in overlay(list(reg["signal"]))}
    for m in cm.load_all():
        assert cm.numbers_not_in_sources(m) == []
        assert status[m.id] == m.verdict.value, f"{m.id}: verdict differs from the registry"
        for name in ("causal_map.png", "causal_map.svg", "causal_map_zh.png", "causal_map_zh.svg"):
            assert (cm.SIGNALS / m.id / name).is_file(), f"{m.id}: {name} not drawn"
