from ustalpha.ideas.review import parse_retag_lines, parse_review_lines


def test_parse_review_lines() -> None:
    text = """intro
```review
CX-105|K|-|
GK-200|D|CX-105|same as CX-105
- GM-131 | M | - | weak source
bad line
GK-200|M|-|changed my mind
```
CL-001|K|-|outside the fence is ignored
"""
    rows = {r["id"]: r for r in parse_review_lines(text)}
    assert set(rows) == {"CX-105", "GK-200", "GM-131"}
    assert rows["GK-200"] == {
        "id": "GK-200",
        "vote": "maybe",
        "dup_of": "",
        "reason": "changed my mind",
    }
    assert rows["GM-131"]["vote"] == "maybe"
    assert rows["CX-105"]["dup_of"] == ""


def test_parse_without_fence_and_dup() -> None:
    rows = parse_review_lines("GM-140|D|GK-170|duplicate\n")
    assert rows == [{"id": "GM-140", "vote": "drop", "dup_of": "GK-170", "reason": "duplicate"}]


def test_parse_retag_lines() -> None:
    text = (
        '```retag\nGK-010|multiday|"2-5 days"|turn trade\n'
        "GK-011|conditioner|-|gate only\nGK-012|bogus|-|x\n```"
    )
    rows = {r["id"]: r for r in parse_retag_lines(text)}
    assert rows["GK-010"] == {
        "id": "GK-010",
        "horizon_class": "multiday",
        "horizon_min": "2-5 days",
        "note": "turn trade",
    }
    assert rows["GK-011"]["horizon_class"] == ""
    assert rows["GK-011"]["horizon_min"] == ""
    assert "GK-012" not in rows
    assert parse_retag_lines("no fence") == []
