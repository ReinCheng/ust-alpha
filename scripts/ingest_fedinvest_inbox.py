#!/usr/bin/env python3
"""Rebuild the FedInvest table from the local manual inbox and HTML manifest.

Run with ``uv run --locked python scripts/ingest_fedinvest_inbox.py``. Append
``--audit-only`` to print the coverage, price quality and snapshot timing audit without
writing Parquet. The inbox and HTML manifest are read-only. Output contains only aggregates.
"""

import argparse
from runpy import run_path
from zipfile import BadZipFile

import pandas as pd
from pandas.tseries.holiday import GoodFriday

from ustalpha.config import REPO_ROOT
from ustalpha.data import store
from ustalpha.data.cash import (
    EASTERN,
    FEDINVEST_RAW_DIR,
    FedInvestParseError,
    FedInvestSources,
    add_yields,
    auctions,
    build_fedinvest_table,
    fill_terms,
    on_the_run_panel,
    read_fedinvest_sources,
    securities,
    snapshot_time_profile,
    yield_outliers,
)
from ustalpha.data.frames import utc_frame
from ustalpha.data.funding import FEDERAL_BUSINESS_DAY

KEY = ["date", "cusip"]
PRICE_COLUMNS = ["buy_px", "sell_px", "eod_px"]
YIELD_COLUMNS = ["buy_yield_pct", "sell_yield_pct", "eod_yield_pct"]
TIMING_PAIRS = ((2, "ZT"), (5, "ZF"), (10, "ZN"), (30, "ZB"))
EOD_ANCHORS = ("15:00", "15:30", "16:00")


def _print_overlap(sources: FedInvestSources) -> None:
    overlap = sorted(sources.manual.keys() & sources.web.keys())
    csv_only = len(sources.manual) - len(overlap)
    html_only = len(sources.web) - len(overlap)
    html_no_prices = len(sources.web_no_prices.intersection(sources.manual))
    print(
        f"## Source comparison\n\n{len(overlap)} overlapping price dates, {csv_only} CSV-only "
        f"and {html_only} HTML-only. HTML reported no prices on {html_no_prices} CSV dates.\n"
    )
    if not overlap:
        return

    manual = pd.concat([sources.manual[day] for day in overlap]).set_index(KEY)
    web = pd.concat([sources.web[day] for day in overlap]).set_index(KEY)
    common = manual.index.intersection(web.index)
    print(
        f"{len(common)} matched keys, {len(manual) - len(common)} CSV-only keys and "
        f"{len(web) - len(common)} HTML-only keys on overlapping dates.\n"
    )
    left, right = manual.loc[common], web.loc[common]
    csv_prices, web_prices = left[PRICE_COLUMNS], right[PRICE_COLUMNS]
    delta = csv_prices.sub(web_prices).abs()
    comparison = pd.DataFrame(
        {
            "Paired prices": delta.notna().sum(),
            "Numeric differences": delta.gt(0).sum(),
            "Max absolute difference per 100 par": delta.max(),
            "CSV missing only": (csv_prices.isna() & web_prices.notna()).sum(),
            "HTML missing only": (web_prices.isna() & csv_prices.notna()).sum(),
        }
    )
    print(comparison.to_markdown(floatfmt=".6f") + "\n")
    terms = ["security_type", "coupon_pct", "maturity", "call_date"]
    different = left[terms].ne(right[terms]) & (left[terms].notna() | right[terms].notna())
    print("Term differences on matched keys\n")
    print(different.sum().rename("Differences").to_frame().to_markdown() + "\n")


def _print_coverage(frame: pd.DataFrame, sources: FedInvestSources) -> None:
    by_day = frame.groupby("date")["cusip"].nunique()
    observed = pd.DatetimeIndex(by_day.index)
    first, last = observed.min(), observed.max()
    weekdays = pd.bdate_range(first, last)
    calendar_script = REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py"
    bond_holidays = run_path(str(calendar_script))["bond_holidays"]
    closures = {day for year in range(first.year, last.year + 1) for day in bond_holidays(year)}
    bond_dates = weekdays.difference(pd.DatetimeIndex(sorted(closures)))
    fed_dates = pd.date_range(first, last, freq=FEDERAL_BUSINESS_DAY)
    fed_bond_dates = fed_dates.difference(GoodFriday.dates(first, last))
    coverage = (
        by_day.groupby(observed.year)
        .agg(["size", "min", "median", "max"])
        .set_axis(["Days", "CUSIPs min", "CUSIPs median", "CUSIPs max"], axis=1)
        .reindex(range(first.year, last.year + 1))
    )
    coverage["Days"] = coverage["Days"].fillna(0).astype("int64")
    for label, dates in (
        ("Missing repo bond days", bond_dates.difference(observed)),
        ("Missing federal + Good Friday days", fed_bond_dates.difference(observed)),
        ("Outside federal + Good Friday calendar", observed.difference(fed_bond_dates)),
    ):
        coverage[label] = pd.Series(dates.year).value_counts().reindex(coverage.index, fill_value=0)
    print(
        f"## Manual coverage\n\n{len(frame)} rows on {len(observed)} dates from {first.date()} to "
        f"{last.date()}. {sources.archives} archives, {sources.loose_files} loose files, "
        f"{sources.duplicate_copies} matching extra copies, "
        f"{frame.duplicated(KEY).sum()} duplicate keys.\n"
    )
    print(coverage.rename_axis("Year").to_markdown(floatfmt=".1f") + "\n")


def _print_missing_prices(table: pd.DataFrame) -> None:
    print("## Missing prices (% of rows by year and type)\n")
    grouped = (
        table[PRICE_COLUMNS]
        .isna()
        .groupby([table["date"].dt.year.rename("Year"), table["security_type"]], dropna=False)
    )
    missing = (100 * grouped.mean()).assign(rows=grouped.size())
    print(missing.reset_index().to_markdown(index=False, floatfmt=".3f") + "\n")


def _print_master_comparison(frame: pd.DataFrame, master: pd.DataFrame) -> None:
    observed = frame[["cusip", "security_type", "maturity", "coupon_pct"]].drop_duplicates()
    terms = observed.merge(
        master[["cusip", "maturity", "coupon_pct"]],
        on="cusip",
        how="left",
        suffixes=("", "_master"),
        validate="many_to_one",
        indicator=True,
    )
    maturity = terms["maturity"].notna() & terms["maturity_master"].notna()
    # FRN rates reset and the printed rate is not a fixed coupon to compare with the master.
    coupon = (
        terms["security_type"].ne("frn")
        & terms["coupon_pct"].notna()
        & terms["coupon_pct_master"].notna()
    )
    maturity_diff = maturity & terms["maturity"].ne(terms["maturity_master"])
    coupon_diff = coupon & terms["coupon_pct"].ne(terms["coupon_pct_master"])
    print(f"## Security master check ({observed['cusip'].nunique()} distinct CSV CUSIPs)\n")
    counts = pd.Series(
        {
            "Absent from master": terms.loc[terms["_merge"].eq("left_only"), "cusip"].nunique(),
            "Maturity compared": terms.loc[maturity, "cusip"].nunique(),
            "Maturity differs": terms.loc[maturity_diff, "cusip"].nunique(),
            "Coupon compared (excluding FRNs)": terms.loc[coupon, "cusip"].nunique(),
            "Coupon differs (excluding FRNs)": terms.loc[coupon_diff, "cusip"].nunique(),
            "Either term differs": terms.loc[maturity_diff | coupon_diff, "cusip"].nunique(),
        },
        name="CUSIPs",
    )
    print(counts.to_frame().to_markdown() + "\n")


def _print_yield_outliers(table: pd.DataFrame) -> None:
    eligible = table.loc[(table["maturity"] - table["date"]).dt.days.gt(30)]
    counts = {
        column: yield_outliers(eligible, column)["date"].dt.year.value_counts()
        for column in YIELD_COLUMNS
    }
    years = sorted(table["date"].dt.year.unique())
    annual = pd.DataFrame(counts).reindex(years).fillna(0).astype("int64")
    print(f"## Yield flags (counts, 25 bp, {len(eligible)} rows over 30 days to maturity)\n")
    print(annual.rename_axis("Year").to_markdown() + "\n")


def _peak(profile: pd.DataFrame) -> str:
    scored = profile.dropna(subset=["r2"])
    if scored.empty:
        return "n/a"
    best = scored.loc[scored["r2"].idxmax()]
    return f"{best['time_et']} ({best['n_days']}, {best['r2']:.3f})"


def _print_timing(table: pd.DataFrame) -> None:
    cash = table.loc[table["date"].dt.year.between(2019, 2026), [*KEY, *YIELD_COLUMNS]]
    auction_table = auctions()
    panel_version = store.latest_version("rates_1m")
    if panel_version is None:
        msg = "snapshot time audit requires the local rates_1m panel"
        raise FileNotFoundError(msg)
    rows = []
    with store.connect(panel_version=panel_version) as con:
        for term, root in TIMING_PAIRS:
            on_run = on_the_run_panel(cash["date"].unique(), term, auction_table=auction_table)
            on_run = on_run.merge(cash, on=KEY, how="left", validate="one_to_one")
            for year, year_cash in on_run.groupby(on_run["date"].dt.year):
                start = pd.Timestamp(year=int(year), month=1, day=1, tz=EASTERN).tz_convert("UTC")
                end = start + pd.DateOffset(years=1)
                futures = utc_frame(
                    con.execute(
                        """
                        SELECT ts, instrument_id, close FROM rates_1m
                        WHERE root = ? AND year BETWEEN ? AND ? AND ts >= ? AND ts < ?
                        ORDER BY ts
                        """,
                        [root, year, year + 1, start, end],
                    ).df()
                )
                profiles = {
                    column: snapshot_time_profile(
                        year_cash[[*KEY, column]].rename(columns={column: "yield_pct"}), futures
                    )
                    for column in YIELD_COLUMNS
                }
                anchors = profiles["eod_yield_pct"].set_index("time_et")["r2"]
                rows.append(
                    {
                        "Year": year,
                        "Tenor": term,
                        "Root": root,
                        "BUY peak": _peak(profiles["buy_yield_pct"]),
                        "SELL peak": _peak(profiles["sell_yield_pct"]),
                        "EOD peak": _peak(profiles["eod_yield_pct"]),
                        **{
                            f"EOD {anchor}": anchors.get(anchor, float("nan"))
                            for anchor in EOD_ANCHORS
                        },
                    }
                )
    print(f"## Snapshot times ({panel_version}, peak ET with day pairs and R²)\n")
    print(
        pd.DataFrame(rows).sort_values(["Year", "Tenor"]).to_markdown(index=False, floatfmt=".3f")
    )


def _audit(sources: FedInvestSources) -> None:
    manual = pd.concat(list(sources.manual.values()), ignore_index=True)
    master = securities()
    _print_coverage(manual, sources)
    _print_master_comparison(manual, master)
    filled = fill_terms(manual, master)
    _print_missing_prices(filled)
    with_yields = add_yields(filled)
    _print_yield_outliers(with_yields)
    _print_timing(with_yields)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--audit-only", action="store_true", help="report without writing Parquet")
    args = parser.parse_args()
    try:
        sources = read_fedinvest_sources(inbox_dir=FEDINVEST_RAW_DIR / "manual_inbox")
        _print_overlap(sources)
        if args.audit_only:
            _audit(sources)
        else:
            print(build_fedinvest_table(sources=sources))
    except (BadZipFile, FedInvestParseError, OSError, UnicodeError) as exc:
        parser.exit(1, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
