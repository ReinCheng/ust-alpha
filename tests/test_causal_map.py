"""Causal-map spec loader and provenance checks (``ustalpha.causal_map``)."""

import copy
import json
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
    in_study = {s["id"] for s in tomllib.loads((cm.SIGNALS / "in_study.toml").read_text())["study"]}
    for m in cm.load_all():
        assert cm.numbers_not_in_sources(m) == []
        assert cm.path_problems(m) == []
        if m.in_study:  # the verdict so far is the study's decision record
            assert m.id in in_study, f"{m.id}: in_study but not listed in in_study.toml"
            decision = json.loads((cm.SIGNALS / m.id / "decision.json").read_text())
            assert decision["verdict"] == m.verdict.value, f"{m.id}: verdict differs from decision"
        else:
            assert status[m.id] == m.verdict.value, f"{m.id}: verdict differs from the registry"
        names = ["causal_map.png", "causal_map.svg", "causal_map_zh.png", "causal_map_zh.svg"]
        if m.path is not None:
            names += [n.replace("causal_map", "causal_map_v2") for n in names]
        for name in names:
            assert (cm.SIGNALS / m.id / name).is_file(), f"{m.id}: {name} not drawn"


# --------------------------------------------------------------------------- version 2

NODES = [
    {"text": "Indices lengthen", "text_zh": "指数拉长久期"},
    {"text": "Funds must buy", "text_zh": "资金必须买入"},
    {"text": "Rule: long ZN", "text_zh": "规则：做多 ZN"},
]
PATH: dict[str, Any] = {
    "y_label": "ZN price change, price bp",
    "y_label_zh": "ZN 价格变化，价格基点",
    "x_label": "Trading days to E",
    "x_label_zh": "距 E 的交易日数",
    "x_ticks": [-3, 0],
    "x_tick_labels": ["E−3", "E"],
    "x_tick_labels_zh": ["E−3", "E"],
    "reference": -3,
    "sample": "Mean of {n} month ends, 95% band",
    "sample_zh": "{n} 个月末的平均，95% 区间",
    "driver": "index buying",
    "driver_zh": "指数买盘",
    "driver_at": [-3, 0],
    "window": [{"from": -3, "to": 0, "role": "trade", "label": "Long", "label_zh": "做多"}],
    "mark": [{"at": 0, "label": "month end", "label_zh": "月末"}],
}


LONG_NODE = "one two three four five six seven eight nine"


LONG_NODE = "one two three four five six seven eight nine"


def v2(**changes: Any) -> dict[str, Any]:
    raw = bad(node=copy.deepcopy(NODES), edge=[{"basis": "literature"}, {"basis": "data"}])
    raw["path"] = copy.deepcopy(PATH)
    raw.update(changes)
    return raw


def test_parse_version_2() -> None:
    m = cm.parse(v2())
    assert [n.text.en for n in m.nodes] == ["Indices lengthen", "Funds must buy", "Rule: long ZN"]
    assert [e.basis for e in m.edges] == [cm.Basis.LITERATURE, cm.Basis.DATA]
    assert m.path is not None
    assert m.path.reference == -3.0
    assert m.path.windows[0].role is cm.Role.TRADE
    assert m.path.marks[0].label.zh == "月末"
    assert "index buying" in list(m.texts("en"))
    assert "规则：做多 ZN" in list(m.texts("zh"))
    assert cm.parse(GOOD).path is None  # version 2 is optional


def _path(**changes: Any) -> dict[str, Any]:
    return {**PATH, **changes}


@pytest.mark.parametrize(
    ("raw", "match"),
    [
        (v2(node=NODES[:2], edge=[{"basis": "data"}]), "3-4"),
        (v2(edge=[{"basis": "data"}]), "one \\[\\[edge\\]\\]"),
        (v2(node=[*NODES[:2], {"text": LONG_NODE, "text_zh": "九"}]), "more than 8 words"),
        (v2(edge=[{"basis": "data"}, {"basis": "hunch"}]), "basis"),
        (v2(path=None), "version 2 needs both"),
        (bad(path=copy.deepcopy(PATH)), "version 2 needs both"),
        (v2(path=_path(window=[{"from": -3, "to": 0, "role": "signal"}])), "role 'trade'"),
        (v2(path=_path(window=[{"from": 0, "to": -3, "role": "trade"}])), "before"),
        (v2(path=_path(window=[{"from": -3, "to": 0, "role": "hold"}])), "role must be"),
        (v2(path=_path(x_ticks=[-3])), "x_ticks for"),
        (v2(path=_path(driver_at=[0])), "driver_at"),
        (v2(path=_path(reference="E-3")), "reference"),
        (v2(path=_path(sample_zh="")), "sample_zh"),
    ],
)
def test_version_2_rejects(raw: dict[str, Any], match: str) -> None:
    with pytest.raises(cm.CausalMapError, match=match):
        cm.parse(raw)


CSV_OK = "offset,mean,lower,upper,n\n-3,0.0,0.0,0.0,40\n-2,1.5,0.5,2.5,40\n0,3.0,1.0,5.0,39\n"


def write_path(root: Path, text: str) -> None:
    path = root / "research" / "signals" / "TEST-1" / cm.PATH_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_read_path_and_problems(tmp_path: Path) -> None:
    m = cm.parse(v2())
    assert cm.path_problems(m, tmp_path) == [
        f"TEST-1: {cm.PATH_NAME} missing (run scripts/build_signal_paths.py)"
    ]
    write_path(tmp_path, CSV_OK)
    d = cm.read_path(tmp_path / "research" / "signals" / "TEST-1" / cm.PATH_NAME)
    assert d.offset == (-3.0, -2.0, 0.0)
    assert d.n == (40, 40, 39)
    assert cm.path_problems(m, tmp_path) == []
    assert cm.path_problems(cm.parse(GOOD), tmp_path) == []  # no panel B, nothing to check


@pytest.mark.parametrize(
    ("text", "spec", "match"),
    [
        ("offset,mean,lo,hi,n\n", PATH, "columns"),
        ("offset,mean,lower,upper,n\n-3,0,0,0,x\n", PATH, "not a number"),
        ("offset,mean,lower,upper,n\n-3,0,0,0,1.5\n", PATH, "whole numbers"),
        (CSV_OK.replace("-2,1.5", "-4,1.5"), PATH, "increase"),
        (CSV_OK.replace("0,3.0,1.0", "0,9.0,1.0"), PATH, "outside its band"),
        (CSV_OK.replace(",39", ",9"), PATH, "fewer than"),
        (CSV_OK.replace("-3,0.0,0.0", "-3,0.5,0.0").replace("0.0,40", "1.0,40"), PATH, "not 0"),
        (CSV_OK, _path(reference=-1), "not an offset"),
        (CSV_OK, _path(x_ticks=[-3, 5]), "outside the path"),
        ("offset,mean,lower,upper,n\n-3,0,0,0,40\n", PATH, "at least 3 rows"),
        (CSV_OK.replace("1.5,0.5", "nan,0.5"), PATH, "finite"),
    ],
)
def test_path_problems(tmp_path: Path, text: str, spec: dict[str, Any], match: str) -> None:
    write_path(tmp_path, text)
    problems = " ".join(cm.path_problems(cm.parse(v2(path=copy.deepcopy(spec))), tmp_path))
    assert match in problems


def test_version_2_numbers_need_sources(tmp_path: Path) -> None:
    (tmp_path / "source.md").write_text("The rule earns +17.35 in development and −0.50 later.")
    write_path(tmp_path, CSV_OK)
    raw = v2()  # "{n}" and "95" (the band) are allowed; 40 and 39 come from the CSV
    raw["path"]["driver"] = "index buying, 40 events"
    raw["path"]["driver_zh"] = "指数买盘，40 次"
    assert cm.numbers_not_in_sources(cm.parse(raw), tmp_path) == []
    raw["path"]["driver"] = "index buying, 41 events"
    raw["path"]["driver_zh"] = "指数买盘，41 次"
    assert cm.numbers_not_in_sources(cm.parse(raw), tmp_path) == ["TEST-1: 41 is in no source file"]
    raw = v2()
    raw["node"][0]["text_zh"] = "指数拉长 2016"
    assert cm.numbers_not_in_sources(cm.parse(raw), tmp_path) == [
        "TEST-1: Chinese 2016 is not in the English text"
    ]


def bucket_spec(**changes: Any) -> dict[str, Any]:
    spec = {k: v for k, v in PATH.items() if k not in {"reference", "mark"}}
    spec.update(
        kind="bucket",
        x_ticks=[0, 1, 2],
        x_tick_labels=["All", "Low", "High"],
        x_tick_labels_zh=["全部", "低", "高"],
        driver_at=[-0.5, 2.5],
        window=[{"from": -0.5, "to": 0.5, "role": "trade"}],
    )
    spec.update(changes)
    return spec


def test_bucket_panel(tmp_path: Path) -> None:
    m = cm.parse(v2(path=bucket_spec()))
    assert m.path is not None
    assert m.path.kind is cm.Kind.BUCKET
    assert m.path.reference is None  # nothing is normalised
    write_path(
        tmp_path, "offset,mean,lower,upper,n\n0,1.0,0.5,1.5,40\n1,2.0,1.0,3.0,20\n2,-1,-2,0,20\n"
    )
    assert cm.path_problems(m, tmp_path) == []
    write_path(
        tmp_path, "offset,mean,lower,upper,n\n0,1.0,0.5,1.5,40\n2,2.0,1.0,3.0,20\n3,-1,-2,0,20\n"
    )
    assert any("0, 1, 2" in p for p in cm.path_problems(m, tmp_path))
    with pytest.raises(cm.CausalMapError, match="kind"):
        cm.parse(v2(path=bucket_spec(kind="pie")))
