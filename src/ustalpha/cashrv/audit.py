"""D0 clock, quote and spike diagnostics with counts and distributions only."""

from collections.abc import Collection, Sequence
from datetime import date
from typing import cast

import pandas as pd

from ustalpha.cashrv.curve import HEDGE_ROOTS
from ustalpha.cashrv.marks import read_profile_bars
from ustalpha.cashrv.windows import settle_days
from ustalpha.data import cash

type Aggregate = dict[str, str | int | float | bool]
_COMPARATORS = {"ZT": 2, "ZF": 5, "ZN": 10, "ZB": 30}


def _matched_basket(rows: pd.DataFrame, sessions: Sequence[date], column: str) -> pd.DataFrame:
    # The audit helper takes one yield series. Cumulate the same-CUSIP mean changes,
    # assigning a new segment whenever there is no matched change to prevent bridging.
    dates = pd.Index(list(sessions))
    levels = rows.pivot_table(index="date", columns="cusip", values=column).reindex(dates)
    change = levels.diff().mean(axis=1)
    return pd.DataFrame(
        {
            "date": pd.DatetimeIndex(dates),
            "cusip": change.isna().cumsum().astype(str).to_numpy(),
            "yield_pct": change.fillna(0.0).cumsum().to_numpy(),
        }
    )


def _peak(
    root: str,
    year: int,
    price: str,
    rows: pd.DataFrame,
    bars: pd.DataFrame,
    *,
    selection: str,
) -> Aggregate:
    profile = cash.snapshot_time_profile(rows, bars, min_days=50).dropna(subset=["r2"])
    result: Aggregate = {"selection": selection, "root": root, "year": year, "price": price}
    if profile.empty:
        return result | {"n_days": 0, "clock": "insufficient", "covered": False}
    best = cast("pd.Series", profile.loc[cast("int", profile["r2"].idxmax())])
    clock = str(best["time_et"])
    metrics: Aggregate = {
        "n_days": int(best["n_days"]),
        "clock": clock,
        "covered": True,
        "r2": float(best["r2"]),
        "inside": "15:00" <= clock <= "16:00",
    }
    return result | metrics


def timing(
    survey: pd.DataFrame,
    prices: pd.DataFrame,
    auctions: pd.DataFrame,
    sessions: Sequence[date],
    holidays: Collection[date],
    *,
    sample: str,
) -> list[Aggregate]:
    """Estimate BUY, SELL and EOD clocks within each bucket-year and in the 2018 OTR audit."""
    names = ("buy_px", "sell_px", "eod_px")
    clean = prices.loc[prices["call_date"].isna() & prices["coupon_pct"].notna()]
    otr_prices = clean.loc[
        pd.DatetimeIndex(clean["date"]).year == 2018,
        ["date", "cusip", "maturity", "coupon_pct", *names],
    ]
    otc_parts = []
    dates = pd.DatetimeIndex(list(sessions))
    for root in HEDGE_ROOTS:
        bars = read_profile_bars(root, sample=sample)
        local_year = bars["ts"].dt.tz_convert(cash.EASTERN).dt.year
        off = survey.loc[~survey["stale"] & survey["root"].eq(root)]
        for year in sorted(dates.year.unique()):
            year_days = tuple(dates[dates.year == year].date)
            year_bars = bars.loc[local_year.eq(year)]
            year_off = off.loc[off["date"].isin(year_days)]
            for source in names:
                basket = _matched_basket(year_off, year_days, source.replace("_px", "_yield_pct"))
                otc_parts.append(
                    _peak(root, int(year), source, basket, year_bars, selection="eligible")
                )
        if root not in _COMPARATORS:
            continue
        on = cash.on_the_run_panel(
            dates[dates.year == 2018], _COMPARATORS[root], auction_table=auctions
        )
        on = on.merge(otr_prices, on=["date", "cusip"], how="left", validate="one_to_one")
        settle = pd.Series(settle_days(pd.DatetimeIndex(on["date"]).date, holidays), index=on.index)
        for source in names:
            values = cash.yield_from_price(on[source], on["coupon_pct"], on["maturity"], settle)
            rows = on[["date", "cusip"]].assign(yield_pct=values)
            otc_parts.append(
                _peak(
                    root,
                    2018,
                    source,
                    rows,
                    bars.loc[local_year.eq(2018)],
                    selection="2018 on-the-run",
                )
            )
    return otc_parts


def execution_quotes(survey: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Attach EOD and SELL yields in percent for D0 after survey eligibility is frozen."""
    source = prices[["date", "cusip", "eod_px", "sell_px"]].assign(
        date=pd.DatetimeIndex(prices["date"]).date
    )
    out = survey.merge(source, on=["date", "cusip"], validate="one_to_one")
    return out.rename(columns={"yield_pct": "buy_yield_pct"}).assign(
        eod_yield_pct=cash.yield_from_price(
            out["eod_px"], out["coupon_pct"], out["maturity"], out["settle"]
        ),
        sell_yield_pct=cash.yield_from_price(
            out["sell_px"], out["coupon_pct"], out["maturity"], out["settle"]
        ),
    )


def quality(survey: pd.DataFrame) -> list[Aggregate]:
    """Return pre-filter stale shares and eligible yield-spike counts and gap quantiles."""
    year = pd.DatetimeIndex(survey["date"]).year
    eligible = survey.loc[~survey["stale"]]
    spikes = {
        source: cash.yield_outliers(eligible, source)
        for source in ("buy_yield_pct", "eod_yield_pct")
    }
    records: list[Aggregate] = []
    for (root, label), group in survey.groupby([survey["root"], year]):
        material = int(group["material_move"].sum())
        stale = int(group["stale"].sum())
        rows = group.loc[~group["stale"]]
        gap = (100 * (rows["eod_yield_pct"] - rows["buy_yield_pct"]).abs()).dropna()
        count = len(gap)
        records.append(
            {
                "root": str(root),
                "year": int(cast("int", label)),
                "eligible_before_filter": len(group),
                "stale": stale,
                "stale_share": stale / len(group),
                "observed_pairs": int(group["observed"].sum()),
                "material_move_pairs": material,
                **({"stale_given_material": stale / material} if material else {}),
                "eligible_after_filter": len(rows),
                "gap_pairs": count,
                "gap_above_10_bp": int(gap.gt(10).sum()),
                "buy_spikes": len(rows.index.intersection(spikes["buy_yield_pct"].index)),
                "eod_spikes": len(rows.index.intersection(spikes["eod_yield_pct"].index)),
                **{
                    f"gap_p{p}_bp": float(gap.quantile(p / 100))
                    for p in (50, 90, 95, 99, 100)
                    if count
                },
            }
        )
    return records
