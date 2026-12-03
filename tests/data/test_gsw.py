import csv
from math import exp
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.data.gsw import GSW_PATH, carry_rolldown_bp, load_gsw_curve, zero_yield
from ustalpha.eval.lookahead import assert_causal

ZERO_COLUMNS = [f"SVENY{i:02d}" for i in range(1, 31)]
PAR_COLUMNS = [f"SVENPY{i:02d}" for i in range(1, 31)]
PARAMETERS = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]


def _write_csv(tmp_path: Path, rows: pd.DataFrame) -> Path:
    path = tmp_path / "feds200628.csv"
    columns = ["Date", *PARAMETERS, *PAR_COLUMNS, *ZERO_COLUMNS, "SVENF01"]
    with path.open("w", encoding="utf-8-sig", newline="") as source:
        source.write("Federal Reserve staff research,nominal curve\n\nYields in percent\n")
        rows.reindex(columns=columns).to_csv(
            source, index=False, na_rep="NA", quoting=csv.QUOTE_ALL
        )
    return path


def test_parse_preamble_dates_and_missing_values(tmp_path: Path) -> None:
    rows = pd.DataFrame(
        {
            "Date": ["2026-03-09", "2026-03-06", "2026-03-10"],
            "SVENY01": [3.25, 3.0, np.nan],
            "SVENPY30": [np.nan, 4.2, np.nan],
            "BETA0": [4.0, 4.1, np.nan],
            "SVENF01": [3.75, 3.5, np.nan],
        }
    )
    curve = load_gsw_curve(_write_csv(tmp_path, rows))

    assert list(curve) == ["date", *ZERO_COLUMNS, *PAR_COLUMNS, *PARAMETERS, "available_at"]
    assert list(curve["date"]) == list(
        pd.to_datetime(["2026-03-06", "2026-03-09", "2026-03-10"], utc=True)
    )
    assert list(curve["available_at"]) == list(
        pd.to_datetime(["2026-03-20", "2026-03-23", "2026-03-24"], utc=True)
    )
    assert curve["available_at"].is_monotonic_increasing
    assert (curve["available_at"] > curve["date"]).all()
    np.testing.assert_equal(curve["SVENY01"].to_numpy(), [3.0, 3.25, np.nan])
    np.testing.assert_equal(curve["SVENPY30"].to_numpy(), [4.2, np.nan, np.nan])
    assert curve.loc[2, PARAMETERS].isna().all()


@pytest.mark.parametrize(
    ("contents", "error"),
    [
        ("unexpected response\n", "missing a Date header"),
        ("Notes\nDate,SVENY01\n2026-03-06,3.0\n", "missing columns"),
    ],
)
def test_rejects_invalid_schema(tmp_path: Path, contents: str, error: str) -> None:
    path = tmp_path / "feds200628.csv"
    path.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        load_gsw_curve(path)


def test_zero_yield_short_limit_and_second_hump() -> None:
    frame = pd.DataFrame(
        [[4.0, -2.0, 1.0, 0.0, 1.0, -999.99], [4.0, -2.0, 1.0, 1.0, 1.0, 1.0]],
        columns=PARAMETERS,
    )
    np.testing.assert_allclose(zero_yield(frame, 0), [2.0, 2.0], rtol=0, atol=1e-12)
    np.testing.assert_allclose(zero_yield(frame, 1), [3.0, 4.0 - 2 * exp(-1)], rtol=0, atol=1e-12)


def test_funded_zero_carry_on_flat_and_sloped_curves() -> None:
    frame = pd.DataFrame(
        [
            [4.0, 0.0, 0.0, 0.0, 1.0, -999.99],
            [4.0, -2.0, 0.0, 0.0, 1.0, -999.99],
            [np.nan] * len(PARAMETERS),
        ],
        columns=PARAMETERS,
        index=[2, 5, 9],
    )
    carry = carry_rolldown_bp(frame, 2, 6)
    assert carry.index.equals(frame.index)
    expected_bp = 100 * (1 - exp(-0.5)) * (1 - exp(-1.5))
    np.testing.assert_allclose(carry, [0.0, expected_bp, np.nan], rtol=0, atol=1e-12)
    np.testing.assert_allclose(carry_rolldown_bp(frame, 2, 24), [0.0, 0.0, np.nan])


@pytest.mark.parametrize("maturity_years", [-1.0, np.nan, np.inf])
def test_zero_yield_rejects_invalid_maturities(maturity_years: float) -> None:
    with pytest.raises(ValueError, match="maturity_years"):
        zero_yield(pd.DataFrame(), maturity_years)


@pytest.mark.parametrize("horizon_months", [0.0, -1.0, 25.0, np.nan, np.inf])
def test_carry_rejects_invalid_horizons(horizon_months: float) -> None:
    with pytest.raises(ValueError, match="horizon_months"):
        carry_rolldown_bp(pd.DataFrame(), 2.0, horizon_months)


def test_curve_helpers_are_causal_on_availability_clock(tmp_path: Path) -> None:
    dates = pd.bdate_range("2026-03-02", periods=15, tz="UTC")
    rows = pd.DataFrame(
        {
            "Date": dates.strftime("%Y-%m-%d"),
            "BETA0": np.linspace(3.5, 4.5, len(dates)),
            "BETA1": np.linspace(-2.5, -0.5, len(dates)),
            "BETA2": 1.0,
            "BETA3": 0.6,
            "TAU1": 1.0,
            "TAU2": 4.0,
        }
    )
    curve = load_gsw_curve(_write_csv(tmp_path, rows)).set_index("available_at")
    assert_causal(lambda data: zero_yield(data, 7.5), curve[PARAMETERS])
    assert_causal(lambda data: carry_rolldown_bp(data, 7.5, 3), curve[PARAMETERS])


@pytest.mark.localdata
def test_svensson_matches_fed_published_zero_yields() -> None:
    if not GSW_PATH.is_file():
        pytest.skip("local Federal Reserve GSW CSV not present")
    curve = load_gsw_curve()
    for maturity_years, column in enumerate(ZERO_COLUMNS, start=1):
        published = curve[column].notna()
        assert published.any()
        fitted = zero_yield(curve, maturity_years)
        # A 0.05 bp absolute tolerance allows for the precision of the published inputs.
        np.testing.assert_allclose(
            fitted[published], curve.loc[published, column], rtol=0, atol=0.0005
        )
