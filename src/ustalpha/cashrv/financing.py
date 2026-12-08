"""Effective-night ACT/360 GC and same-operation-date SOMA fee accounting."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

import numpy as np
import pandas as pd

from ustalpha.cashrv.windows import ny_clock, resolve_range
from ustalpha.data import funding

SOFR_START: Final = date(2018, 4, 2)
_BP_TO_DAILY: Final = 1 / 3_600_000


def read_rates(*, sample: str) -> pd.DataFrame:
    """Read only in-window effective and published SOFR and EFFR rates in percent."""
    start, end = resolve_range(sample)
    terms = [
        ("date", ">=", pd.Timestamp(start, tz="UTC")),
        ("date", "<=", pd.Timestamp(end, tz="UTC")),
        ("available_at", "<", ny_clock([end + timedelta(days=1)], 0)[0]),
        ("rate_type", "in", ["EFFR", "SOFR"]),
    ]
    rates = pd.concat(
        [
            pd.read_parquet(
                funding.RATES_DIR / f"year={year}" / "part.parquet",
                columns=["date", "available_at", "rate_type", "rate_pct"],
                filters=terms,
            )
            for year in range(start.year, end.year + 1)
        ],
        ignore_index=True,
    )
    if rates.empty or rates.duplicated(["date", "rate_type"]).any():
        msg = "Funding rates must have unique, nonempty effective dates by series"
        raise ValueError(msg)
    return rates


def read_seclending(*, sample: str, scratch: Path) -> pd.DataFrame:
    """Use the standard SOMA reader with only the allowed annual partitions visible."""
    start, end = resolve_range(sample)
    with TemporaryDirectory(dir=scratch) as temp:
        root = Path(temp)
        for year in range(start.year, end.year + 1):
            partition = Path("details") / f"year={year}"
            source = funding.SECLENDING_DIR / partition / "part.parquet"
            if not source.is_file():
                msg = f"Missing SOMA lending partition for {year}"
                raise FileNotFoundError(msg)
            target = root / partition
            target.mkdir(parents=True)
            (target / "part.parquet").symlink_to(source.resolve())
        return funding.seclending_details(start, end, root=root)


@dataclass(frozen=True, slots=True, kw_only=True)
class Financing:
    """Cash return fractions per trade day and mapping of financed nights to repo dates."""

    fractions: pd.DataFrame
    nights: pd.DataFrame


def financing_fractions(
    rates: pd.DataFrame, sessions: Sequence[date], settlements: Sequence[date]
) -> Financing:
    """Assign each financed night to an effective rate and a settlement interval."""
    labels = pd.DatetimeIndex(list(settlements), tz="UTC")
    if labels.empty or len(labels) != len(sessions) or not labels.is_monotonic_increasing:
        msg = "Financing requires ascending settlement dates associated with survey days"
        raise ValueError(msg)
    before = rates["date"].lt(pd.Timestamp(SOFR_START, tz="UTC"))
    keep = (rates["rate_type"].eq("EFFR") & before) | (rates["rate_type"].eq("SOFR") & ~before)
    use = rates.loc[keep].set_index("date").sort_index()
    grid = pd.date_range(labels[0], labels[-1], inclusive="left", freq="D")
    repo = use.index.to_series().reindex(grid, method="ffill", tolerance=pd.Timedelta(days=3))
    values = use["rate_pct"].reindex(repo).to_numpy(dtype=float) / 36_000
    nights = np.diff(labels.to_numpy(dtype="datetime64[D]")).astype(int)
    offsets = np.r_[0, np.cumsum(nights)]
    fractions = np.asarray([0.0, *(values[a:b].sum() for a, b in pairwise(offsets))])
    sofr = (repo >= pd.Timestamp(SOFR_START, tz="UTC")).to_numpy()
    sofr_nights = np.asarray([0, *(sofr[a:b].sum() for a, b in pairwise(offsets))])
    return Financing(
        fractions=pd.DataFrame(
            {"gc_fraction": fractions, "sofr_per_bp_fraction": sofr_nights * _BP_TO_DAILY},
            index=pd.Index(list(sessions), name="date"),
        ),
        nights=pd.DataFrame(
            {
                "effective_date": repo.dt.date.to_numpy(),
                "date": np.repeat(np.asarray(sessions[1:], dtype=object), nights),
            }
        ).dropna(subset=["effective_date"]),
    )


def soma_charges(
    operations: pd.DataFrame, nights: pd.DataFrame, *, cutoff_hour: int, cutoff_minute: int = 0
) -> dict[int, pd.DataFrame]:
    """Map each timely SOMA CUSIP fee to the overnight intervals it actually finances."""
    days = pd.DatetimeIndex(operations["operation_date"])
    availability = pd.DatetimeIndex(operations["available_at"])
    if availability.tz is None:
        msg = "Lending publication timestamps must be timezone-aware"
        raise ValueError(msg)
    eligible = (availability <= ny_clock(days.date, cutoff_hour, cutoff_minute)) & np.isfinite(
        operations["wavg_fee_bp"]
    )
    published = operations.loc[eligible, ["cusip", "wavg_fee_bp"]].assign(
        effective_date=days.date[eligible]
    )
    fees = published.groupby(["effective_date", "cusip"], as_index=False)["wavg_fee_bp"].max()
    matched = nights.merge(fees, on="effective_date", validate="many_to_many")
    return {
        floor: matched.assign(frac=(matched["wavg_fee_bp"] - floor).clip(lower=0) * _BP_TO_DAILY)
        .pivot_table(index="date", columns="cusip", values="frac", aggfunc="sum")
        .sort_index()
        for floor in (0, 5)
    }
