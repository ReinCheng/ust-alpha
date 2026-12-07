from datetime import date

import pandas as pd
from scripts.build_book_ledger import Sleeve, build_daily

from ustalpha.book.ledger import window_set

SECTION = {
    "declared": "2026-12-01",
    "development": ["2015-01-01", "2016-12-31"],
    "validation": ["2017-01-01", "2017-12-31"],
    "holdout": ["2018-01-01", "2018-12-31"],
    "forward": ["2019-06-01", "2019-12-31"],
}


def test_spent_holdout_trades_never_count_as_open():
    """MTM review M8: open trades for sizing come from development and validation only."""
    ws = window_set("x", SECTION, holdout_run=True)
    days = [date(2016, 3, 1), date(2017, 2, 1), date(2018, 2, 1)]
    trades = pd.DataFrame(
        {
            "entry_day": days,
            "exit_day": days,
            "gross_bp": [1.1, 1.1, 1.1],
            "net_bp": [1.0, 1.0, 1.0],
            "study_window": ["development", "validation", "holdout"],
        }
    )
    sleeve = Sleeve(
        name="X",
        signal="X",
        variant="H1",
        window_key="x",
        roots=("ZN",),
        cost_id="desk-v1",
        preregistered=True,
        selection="test",
        source="test",
        trades=trades,
    )
    streams = build_daily(sleeve, ws)
    assert streams.open.get(date(2018, 2, 1), 0) == 0
    assert streams.open.loc[date(2016, 3, 1)] == 1
    assert streams.book.loc[date(2018, 2, 1), "window"] == "holdout_spent"
