import pandas as pd

from ustalpha.config import CONFIG_DIR


def test_quality_csv_parses_with_known_actions() -> None:
    q = pd.read_csv(CONFIG_DIR / "data_quality.csv")
    assert list(q.columns) == [
        "date_from",
        "date_to",
        "root",
        "schema",
        "action",
        "reason",
        "source",
    ]
    assert set(q["action"]) <= {"exclude", "separate", "flag"}
    assert (pd.to_datetime(q["date_from"]) <= pd.to_datetime(q["date_to"])).all()
