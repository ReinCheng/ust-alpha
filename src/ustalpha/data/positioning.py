"""CFTC Traders in Financial Futures (TFF) positioning for Treasury and short-rate futures.

Source, fields and release timing: ``research/data_reports/cftc_tff.md``. Positions are as of a
Tuesday (close of business) and normally released the following Friday at 15:30 New York. Each row
carries ``available_at`` (UTC); at a decision time ``t`` keep rows with ``available_at <= t``.
Nothing is read at import.
"""

import io
import re
import zipfile
from datetime import date, time
from pathlib import Path
from typing import Final

import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.funding import FEDERAL_BUSINESS_DAY, ny_to_utc, read_table

TFF_DIR: Final = DATA_DIR / "positioning" / "cftc_tff"
COT_RELEASE_TIME: Final = time(15, 30)

# First three characters of the CFTC contract market code (the commodity code) -> group. Every
# market under these codes is kept. Checked against all market names in the 2006-2026 TFF files
# on 2026-12-06; no Treasury, fed funds or SOFR market sits under another code (Eris and
# deliverable swap futures, the one-month Eurodollar and ESTR are left out).
RATES_COMMODITY_GROUPS: Final = {
    "020": "treasury_bond",
    "042": "treasury_2y",
    "043": "treasury_10y",
    "044": "treasury_5y",
    "045": "fed_funds",
    "132": "eurodollar",
    "134": "sofr",
}
# Contract market code -> (CME root or label, group). Codes not listed keep the prefix group and
# an empty ``contract``.
CONTRACTS: Final = {
    "020601": ("ZB", "treasury_bond"),
    "020604": ("UB", "treasury_bond"),
    "042601": ("ZT", "treasury_2y"),
    "043602": ("ZN", "treasury_10y"),
    "043607": ("TN", "treasury_10y"),
    "04360Y": ("10Y_YIELD_MICRO", "treasury_10y"),
    "044601": ("ZF", "treasury_5y"),
    "045601": ("ZQ", "fed_funds"),
    "045L2T": ("GCF_REPO_INDEX_FUT", "repo"),
    "132741": ("GE", "eurodollar"),
    "134741": ("SR3", "sofr"),
    "134742": ("SR1", "sofr"),
    "134FM1": ("SR3_FMX", "sofr"),
}

# Releases moved by lapses in appropriations (as-of date -> release date, 15:30 New York).
# 2025: CFTC press release 9147-25 (2025-12-09), planned catch-up dates.
# https://www.cftc.gov/PressRoom/PressReleases/9147-25
SHUTDOWN_RELEASES: Final = {
    date(2025, 9, 30): date(2025, 11, 19),
    date(2025, 10, 7): date(2025, 11, 21),
    date(2025, 10, 14): date(2025, 11, 25),
    date(2025, 10, 21): date(2025, 12, 2),
    date(2025, 10, 28): date(2025, 12, 5),
    date(2025, 11, 4): date(2025, 12, 9),
    date(2025, 11, 10): date(2025, 12, 10),
    date(2025, 11, 18): date(2025, 12, 12),
    date(2025, 11, 25): date(2025, 12, 15),
    date(2025, 12, 2): date(2025, 12, 17),
    date(2025, 12, 9): date(2025, 12, 19),
    date(2025, 12, 16): date(2025, 12, 23),
}
# Backlogs without a published per-report schedule: every as-of date in the window is dated at
# an upper bound for the end of the catch-up (``release_estimated`` is set).
# 2013: first catch-up report 2013-10-25, back on schedule "by the November 8, 2013 release date"
#   (https://www.cftc.gov/PressRoom/PressReleases/6745-13).
# 2018-19: catch-up from 2019-02-01, two reports a week "until the reports are current"
#   (https://www.cftc.gov/PressRoom/PressReleases/7864-19); the end date is not stated, so the
#   bound assumes that schedule (11 reports, current by 2019-03-08). Unconfirmed.
SHUTDOWN_WINDOWS: Final = (
    (date(2013, 10, 1), date(2013, 10, 29), date(2013, 11, 8)),
    (date(2018, 12, 24), date(2019, 3, 5), date(2019, 3, 8)),
)

_TEXT_COLUMNS: Final = {
    "Market_and_Exchange_Names": "market",
    "CFTC_Contract_Market_Code": "contract_code",
    "CFTC_Market_Code": "exchange_code",
    "CFTC_Region_Code": "region_code",
    "CFTC_Commodity_Code": "commodity_code",
    "Contract_Units": "contract_units",
    "CFTC_SubGroup_Code": "subgroup_code",
}
_DROP_COLUMNS: Final = frozenset(
    {
        "As_of_Date_In_Form_YYMMDD",
        "Report_Date_as_YYYY-MM-DD",
        "Pct_of_Open_Interest_All",
        "CFTC_Contract_Market_Code_Quotes",
        "CFTC_Market_Code_Quotes",
        "CFTC_Commodity_Code_Quotes",
        "FutOnly_or_Combined",
    }
)


def tff_column_name(vendor: str) -> str:
    """Snake-case TFF numeric column with its unit.

    Examples: ``Dealer_Positions_Long_All`` -> ``dealer_long_contracts``,
    ``Change_in_Lev_Money_Short_All`` -> ``chg_lev_money_short_contracts``,
    ``Pct_of_OI_Asset_Mgr_Long_All`` -> ``pct_oi_asset_mgr_long_pct``,
    ``Traders_Tot_All`` -> ``traders_tot_count``,
    ``Conc_Net_LE_4_TDR_Long_All`` -> ``conc_net_le_4_tdr_long_pct``.
    """
    name = vendor.removesuffix("_All").lower()
    if name.startswith("pct_of_oi_"):
        return f"pct_oi_{name.removeprefix('pct_of_oi_')}_pct"
    if name.startswith("traders_"):
        return f"{name}_count"
    if name.startswith("conc_"):
        return f"{name}_pct"
    if name.startswith("change_in_"):
        name = "chg_" + name.removeprefix("change_in_")
    return re.sub(r"_positions_", "_", name) + "_contracts"


def cot_release_date(asof: date) -> tuple[date, bool]:
    """Release date of the COT report for one as-of date, and whether it is an estimate.

    Normal rule (matches the CFTC's 2026 schedule): the Friday of the as-of week; when a federal
    holiday falls after the as-of date up to that Friday, the next federal business day
    after the Friday. For a Monday as-of date this is conservative under the semiweekly schedule
    the CFTC plans (Monday data released Wednesday). Shutdown backlogs use
    ``SHUTDOWN_RELEASES`` or the ``SHUTDOWN_WINDOWS`` bound (estimate).

    Raises:
        ValueError: The as-of date is a Thursday, Friday or weekend day.
    """
    if asof in SHUTDOWN_RELEASES:
        return SHUTDOWN_RELEASES[asof], False
    for first, last, bound in SHUTDOWN_WINDOWS:
        if first <= asof <= last:
            return bound, True
    if asof.weekday() > 2:
        # Positions are as of Tuesday (Monday or Wednesday in holiday weeks; the planned
        # semiweekly reports use Monday and Wednesday). Anything else needs a new rule.
        msg = f"no COT release rule for an as-of date on {asof:%A} ({asof})"
        raise ValueError(msg)
    friday = pd.Timestamp(asof) + pd.Timedelta(days=4 - asof.weekday())
    first_open = pd.Timestamp(asof) + FEDERAL_BUSINESS_DAY
    span = pd.date_range(pd.Timestamp(asof) + pd.Timedelta(days=1), friday, freq="D")
    weekdays = span[span.day_of_week < 5]
    open_days = pd.date_range(first_open, friday, freq=FEDERAL_BUSINESS_DAY)
    holiday_in_week = len(open_days) < len(weekdays)
    release = friday + FEDERAL_BUSINESS_DAY if holiday_in_week else friday
    return release.date(), False


def tff_available_at(asof: pd.Series) -> pd.DataFrame:
    """``available_at`` (UTC, 15:30 New York on the release date) and ``release_estimated``."""
    days = pd.to_datetime(asof).dt.tz_localize(None).dt.normalize()
    unique = {d: cot_release_date(d.date()) for d in days.drop_duplicates()}
    release = days.map(lambda d: pd.Timestamp(unique[d][0]))
    return pd.DataFrame(
        {
            "available_at": ny_to_utc(release, COT_RELEASE_TIME),
            "release_estimated": days.map(lambda d: unique[d][1]).astype(bool),
        },
        index=asof.index,
    )


def parse_tff(text: str, *, report_type: str, rates_only: bool = True) -> pd.DataFrame:
    """Parse one TFF annual text file (comma separated, header row).

    Args:
        text: File contents (``FinFutYY.txt`` or ``FinComYY.txt``).
        report_type: "futures_only" or "combined" (futures and options).
        rates_only: Keep only ``RATES_COMMODITY_GROUPS`` markets.

    Returns:
        One row per (report_date, contract_code): ``report_date`` (UTC midnight, the Tuesday
        positions are as of), ``report_type``, ``group``, text identifiers, positions and changes in
        contracts, percent of open interest, trader counts, concentration ratios (percent),
        ``available_at`` (UTC) and ``release_estimated``.

    Raises:
        ValueError: Unknown report type, missing columns or duplicate keys.
    """
    if report_type not in {"futures_only", "combined"}:
        msg = f"report_type must be 'futures_only' or 'combined', not {report_type!r}"
        raise ValueError(msg)
    raw = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    raw.columns = [c.strip() for c in raw.columns]
    required = {
        *_TEXT_COLUMNS,
        "As_of_Date_In_Form_YYMMDD",
        "Report_Date_as_YYYY-MM-DD",
        "Open_Interest_All",
    }
    if missing := required.difference(raw.columns):
        msg = f"TFF file is missing columns {sorted(missing)}"
        raise ValueError(msg)
    raw = raw.apply(lambda col: col.str.strip())
    code = raw["CFTC_Contract_Market_Code"]
    group = code.str.slice(0, 3).map(RATES_COMMODITY_GROUPS)
    if rates_only:
        raw, code, group = raw.loc[group.notna()], code.loc[group.notna()], group.loc[group.notna()]
    known = code.map(CONTRACTS)
    contract = known.map(lambda v: v[0], na_action="ignore")
    group = known.map(lambda v: v[1], na_action="ignore").fillna(group)
    out = raw.loc[:, list(_TEXT_COLUMNS)].rename(columns=_TEXT_COLUMNS)
    out.insert(0, "contract", contract.astype("str").where(contract.notna()))
    out.insert(0, "group", group)
    out.insert(0, "report_type", report_type)
    report_date = pd.to_datetime(raw["As_of_Date_In_Form_YYMMDD"], format="%y%m%d", utc=True)
    # The long-form column is ISO in recent files and "12/27/2016 12:00:00 AM" in older ones.
    long_form = pd.to_datetime(raw["Report_Date_as_YYYY-MM-DD"], format="mixed").dt.normalize()
    if not (long_form.dt.date == report_date.dt.date).all():
        msg = "TFF as-of date columns disagree"
        raise ValueError(msg)
    out.insert(0, "report_date", report_date)
    numeric = [c for c in raw.columns if c not in _TEXT_COLUMNS and c not in _DROP_COLUMNS]
    values = raw.loc[:, numeric].replace({"": None, ".": None})
    values = values.apply(pd.to_numeric).astype("float64")
    values.columns = [tff_column_name(c) for c in numeric]
    out = pd.concat([out, values], axis=1)
    if out.duplicated(["report_date", "contract_code"]).any():
        msg = "TFF file repeats a (report_date, contract_code)"
        raise ValueError(msg)
    out = pd.concat([out, tff_available_at(out["report_date"])], axis=1)
    result: pd.DataFrame = out.sort_values(["report_date", "contract_code"], ignore_index=True)
    return result


def read_tff_zip(blob: bytes) -> str:
    """The single text file inside a CFTC annual zip (Latin-1)."""
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        names = archive.namelist()
        if len(names) != 1:
            msg = f"expected one file in the CFTC zip, got {names}"
            raise ValueError(msg)
        return archive.read(names[0]).decode("latin-1")


def tff(
    report_type: str = "futures_only",
    *,
    groups: tuple[str, ...] | None = None,
    start: date | None = None,
    end: date | None = None,
    root: Path = TFF_DIR,
) -> pd.DataFrame:
    """TFF positioning for Treasury, fed funds, SOFR and Eurodollar futures.

    Args:
        report_type: "futures_only" or "combined".
        groups: Keep these groups (``CONTRACTS`` and ``RATES_COMMODITY_GROUPS`` values; all when
            None).
        start: First report date (inclusive).
        end: Last report date (inclusive).
        root: Table directory.

    Returns:
        One row per (report_date, contract_code) with ``available_at`` (UTC).

    Raises:
        ValueError: Unknown report type.
    """
    if report_type not in {"futures_only", "combined"}:
        msg = f"report_type must be 'futures_only' or 'combined', not {report_type!r}"
        raise ValueError(msg)
    frame = read_table(root)
    keep = frame["report_type"].eq(report_type)
    if groups is not None:
        keep &= frame["group"].isin(list(groups))
    if start is not None:
        keep &= frame["report_date"] >= pd.Timestamp(start, tz="UTC")
    if end is not None:
        keep &= frame["report_date"] <= pd.Timestamp(end, tz="UTC")
    return frame.loc[keep].sort_values(["report_date", "contract_code"], ignore_index=True)
