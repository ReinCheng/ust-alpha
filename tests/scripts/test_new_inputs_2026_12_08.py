import csv
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import pytest

from scripts import extract_clevelandfed_nowcast as ncw
from scripts import fetch_cftc_cot as cot


@pytest.mark.parametrize(
    ("label", "target", "expected"),
    [("11/30", (2021, 11), date(2021, 11, 30)), ("01/12", (2022, 12), date(2023, 1, 12))],
)
def test_nowcast_label_year(label: str, target: tuple[int, int], expected: date) -> None:
    assert ncw.label_date(label, *target) == expected


def _series(name: str, values: list[str]) -> dict[str, object]:
    return {"seriesname": name, "data": [{"value": v} for v in values]}


def test_nowcast_release_uses_last_vintage_strictly_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cats = [{"label": "12/09"}, {"label": "12/10"}, {"label": "CPI Nov", "vline": "true"}]
    blank = ["", ""]
    record = {
        "chart": {"subcaption": "2021-11"},
        "categories": [{"category": cats}],
        "dataset": [
            _series("CPI Inflation", ["0.5", "0.6"]),
            _series("Actual CPI Inflation", ["", "0.8"]),
            *(
                _series(n, blank)
                for n in ncw.MEASURES
                if n not in {"CPI Inflation", "Actual CPI Inflation"}
            ),
        ],
    }
    (tmp_path / "nowcast_month.json").write_text(json.dumps([record]))
    monkeypatch.setattr(ncw, "OUT", tmp_path)
    monkeypatch.setattr("sys.argv", ["x", "--raw", str(tmp_path)])
    assert ncw.main() == 0
    rows = list(csv.DictReader((tmp_path / "clevelandfed_nowcast_releases.csv").open()))
    assert rows == [
        {
            "target_month": "2021-11",
            "measure": "cpi",
            "release_date": "2021-12-10",
            "actual_pct": "0.8",
            "nowcast_pct": "0.5",
            "nowcast_date": "2021-12-09",
        }
    ]


def test_cot_rows_keep_positions() -> None:
    header = [*cot.KEYS.values(), *cot.COUNTS.values()]
    line = ["2024-01-02", "10-YEAR U.S. TREASURY NOTES - CHICAGO BOARD OF TRADE", "043602"]
    line += [str(i) for i in range(len(cot.COUNTS))]
    text = io.StringIO()
    csv.writer(text).writerows([header, line])
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as z:
        z.writestr("annual.txt", text.getvalue())
    (row,) = cot.rows(blob.getvalue())
    assert row[:3] == tuple(line[:3])
    assert row[3:] == tuple(range(len(cot.COUNTS)))
