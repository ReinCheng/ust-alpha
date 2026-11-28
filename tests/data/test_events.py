from __future__ import annotations

import pandas as pd
import pytest

from ustalpha.data.events import load_events


def test_events_dst_and_filter() -> None:
    ev = load_events(["empsit", "fomc"])
    assert set(ev["event"]) == {"empsit", "fomc"}
    assert str(ev["time_utc"].dt.tz) == "UTC"
    nfp = ev.set_index("time_utc")
    # 2026-01-09 NFP 08:30 EST = 13:30 UTC; 2026-06-05 08:30 EDT = 12:30 UTC
    assert pd.Timestamp("2026-01-09 13:30", tz="UTC") in nfp.index
    assert pd.Timestamp("2026-06-05 12:30", tz="UTC") in nfp.index
    assert pd.Timestamp("2026-03-18 18:00", tz="UTC") in nfp.index  # FOMC 14:00 EDT


def test_unknown_kind_raises() -> None:
    with pytest.raises(ValueError, match="unknown event kinds"):
        load_events(["nope"])
