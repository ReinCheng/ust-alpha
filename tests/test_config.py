from datetime import date

from ustalpha.config import load_data_sources


def test_data_sources_load_and_expand() -> None:
    src = load_data_sources().databento_signal_research
    assert src.symbols == ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
    assert src.consumed_holdout == (date(2026, 10, 1), date(2026, 11, 20))
    assert "~" not in str(src.path("panel_1m"))
