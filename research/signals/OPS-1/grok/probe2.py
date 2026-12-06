"""Format probe for OPS-1. Not a deliverable. Prints no prices or volumes."""

from __future__ import annotations

import datetime as dt

import pandas as pd

from ustalpha.studies import ops1

ops = ops1.fed_tsy_ops()
print("TSY_COLS", list(ops.columns))
print("DATE_SAMPLE", ops["operationDate"].head(3).tolist())
print("CLOSE_SAMPLE", ops["closeTime"].drop_duplicates().head(30).tolist())
print("N_CLOSE", ops["closeTime"].nunique())
print("RELEASE_SAMPLE", ops["releaseTime"].drop_duplicates().head(15).tolist())
print("RANGE_SAMPLE", ops[["maturityRangeStart", "maturityRangeEnd"]].head(8).to_dict("records"))
print("DIR", ops["operationDirection"].value_counts().to_dict())
print("TYPES", ops["operationType"].value_counts().to_dict())
coupon = ops[ops["operationType"].isin(["Outright Coupon Purchase", "Outright Coupon Sale"])]
par = pd.to_numeric(coupon["totalParAmtAccepted"], errors="coerce")
small = coupon[par < 100_000_000]
print("SMALL_N", len(small))
print("SMALL_DATES", sorted(small["operationDate"].unique().tolist()))
print("SMALL_TYPES", small["operationType"].value_counts().to_dict())

ambs = ops1.fed_ambs_ops()
print("AMBS_COLS", list(ambs.columns))
print("AMBS_TYPES", ambs["operationType"].value_counts().to_dict())
print("AMBS_CLOSE", ambs["closeTime"].drop_duplicates().head(20).tolist())
print("AMBS_DATE", ambs["operationDate"].head(2).tolist(), ambs["operationDate"].max())

rolls = ops1.rolls()
print("ROLL_COLS", list(rolls.columns))
print("TN_2016", int((pd.to_datetime(rolls["session_date"]) >= "2016-01-11").sum()))
tn = rolls[rolls["root"].eq("TN")]
tn_day = pd.to_datetime(tn["session_date"])
print("TN_BEFORE_LAUNCH_SESSIONS", int((tn_day < "2016-01-11").sum()))
print("TN_FROM_LAUNCH", int((tn_day >= "2016-01-11").sum()))

inst = ops1.instruments()
fut = inst[inst["instrument_class"].eq("F") & inst["root"].isin(list(ops1.ROOTS))]
print("INST_COLS", list(inst.columns))
print("DISPLAY_VAL", fut.groupby("root")["display_factor"].agg(lambda s: sorted(set(s))).to_dict())
print(
    "TICK_VAL", fut.groupby("root")["min_price_increment"].agg(lambda s: sorted(set(s))).to_dict()
)
print("DUP_ID_SYM", int(fut.duplicated(["instrument_id", "raw_symbol"]).sum()))
# ZT tick change: first_seen date of the 1/256 contracts.
zt = fut[fut["root"].eq("ZT")].copy()
zt["seen"] = pd.to_datetime(zt["first_seen"], utc=True)
fine = zt[zt["min_price_increment"] < 0.005]
coarse = zt[zt["min_price_increment"] >= 0.005]
print("ZT_FINE_SEEN_MIN", fine["seen"].min(), "N", len(fine))
print("ZT_COARSE_SEEN_MAX", coarse["seen"].max(), "N", len(coarse))

bars = ops1.bars_1m("ZN")
print("BAR_COLS", list(bars.columns))
print("BAR_N", len(bars))
print("TS_DTYPE", bars["ts"].dtype)
print("SESS_DTYPE", bars["session_date"].dtype)
print("IS_FRONT_DTYPE", bars["is_front"].dtype)
print("ID_DTYPE", bars["instrument_id"].dtype)
ny = bars["ts"].dt.tz_convert("America/New_York")
print("NY_HOUR_COUNTS")
print(ny.dt.hour.value_counts().sort_index().to_dict())
close = bars["close"]
print("PRICE_BAND_50_200", bool(((close > 50) & (close < 200)).mean() > 0.99))
print("SYMBOL_N", bars["symbol"].nunique(), "FRONT_SHARE", float(bars["is_front"].mean()))
# One roll day: does the new front have a 14:59 bar on the previous session?
rolls_zn = rolls[rolls["root"].eq("ZN")].copy()
rolls_zn["session_date"] = pd.to_datetime(rolls_zn["session_date"]).dt.date
rolled = rolls_zn[rolls_zn["rolled"].eq(True)].head(3)
print("ROLL_SAMPLE_N", len(rolled))
for row in rolled.itertuples(index=False):
    day = row.session_date
    prev = rolls_zn.loc[rolls_zn["session_date"] < day, "session_date"].max()
    sub = bars[(bars["symbol"].eq(row.front_symbol)) & (bars["session_date"].eq(prev))]
    sub_ny = sub["ts"].dt.tz_convert("America/New_York")
    mins = sub_ny.dt.hour * 60 + sub_ny.dt.minute
    print(
        "ROLL",
        day,
        "prev",
        prev,
        "sym",
        row.front_symbol,
        "bars",
        len(sub),
        "has_1459",
        bool((mins == 14 * 60 + 59).any()),
        "has_14",
        bool(((mins >= 14 * 60) & (mins <= 14 * 60 + 59)).any()),
    )
print("DONE", dt.date.today())
