import pytest

from tests.screen._helpers import leg, sessions
from ustalpha.screen.reference import eom1_on_marks


def test_eom_proxy_from_supplied_marks_holds_three_completed_intervals():
    days = sessions(7, start="2018-05-23")
    result = eom1_on_marks(leg(days, [0, 1, 2, 3, 4, 5, 6]), sample="development")
    assert result.daily["units_ZN"].tolist() == [0, 0, 0, 1, 1, 1, 0]
    assert result.daily["gross_bp"].tolist() == [0, 0, 0, 0, 4, 5, 6]
    assert result.daily["net_bp"].sum() == pytest.approx(14.8)
