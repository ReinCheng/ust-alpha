import pytest

from ustalpha.data.audit import window_volume_share


@pytest.mark.parametrize(
    ("name", "bounds"),
    [('x" AS y; --', (900, 905)), ("ok", (905, 900)), ("ok", (0, 1440)), ("", (1, 2))],
)
def test_window_names_and_bounds_are_validated(name: str, bounds: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match="bad window"):
        window_volume_share({name: bounds})
