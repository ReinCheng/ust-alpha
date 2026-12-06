"""Tick, id and calendar probe. Not a deliverable. No prices or cost parameters."""

from __future__ import annotations

import datetime as dt

import pandas as pd

from ustalpha.studies import ops1

inst = ops1.instruments()
fut = inst[inst["instrument_class"].eq("F") & inst["root"].isin(list(ops1.ROOTS))].copy()
print("ID_SYM_DUP", int(fut.duplicated(["instrument_id", "raw_symbol"]).sum()))
print("ID_DUP", int(fut.duplicated(["instrument_id"]).sum()))
print("SEEN_NA", int(fut["first_seen"].isna().sum()), int(fut["last_seen"].isna().sum()))
zt = fut[fut["root"].eq("ZT")].copy()
zt["seen"] = pd.to_datetime(zt["first_seen"], utc=True)
zt["exp"] = pd.to_datetime(zt["expiration"], utc=True)
for tick, g in zt.groupby("min_price_increment"):
    print(
        "ZT_TICK",
        float(tick),
        "n",
        len(g),
        "seen",
        str(g["seen"].min().date()),
        str(g["seen"].max().date()),
        "exp",
        str(g["exp"].min().date()),
        str(g["exp"].max().date()),
    )

rolls = ops1.rolls()
rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
print(
    "FRONT_ID_NA",
    int(rolls["front_id"].isna().sum()),
    "SECOND_NA",
    int(rolls["second_id"].isna().sum()),
)
print("ROLLED_TRUE_SHARE", float(rolls["rolled"].mean()))

bars = ops1.bars_1m("ZT")
print("ZT_SESSION_TYPE", type(bars["session_date"].iloc[0]).__name__)
print("ZT_SYMBOL_SAMPLE", bars["symbol"].drop_duplicates().head(3).tolist())
front = rolls[rolls["root"].eq("ZT")][["session_date", "front_symbol", "front_id"]]
b = bars.loc[bars["is_front"], ["session_date", "symbol", "instrument_id"]].drop_duplicates()
b["session_date"] = b["session_date"].map(
    lambda v: v if isinstance(v, dt.date) else pd.Timestamp(v).date()
)
merged = front.merge(b, on="session_date", how="left")
print("ZT_FRONT_MATCH_ROWS", len(merged), "SYMBOL_MISS", int(merged["symbol"].isna().sum()))
print(
    "ZT_SYMBOL_NE",
    int((merged["symbol"].notna() & merged["symbol"].ne(merged["front_symbol"])).sum()),
)
id_ne = merged["instrument_id"].notna() & (
    merged["instrument_id"].astype("float64") != merged["front_id"]
)
print("ZT_ID_NE", int(id_ne.sum()))

ops = ops1.fed_tsy_ops()
coupon = ops[ops["operationType"].isin(["Outright Coupon Purchase", "Outright Coupon Sale"])].copy()
coupon["day"] = pd.to_datetime(coupon["operationDate"]).dt.date
coupon["par"] = pd.to_numeric(coupon["totalParAmtAccepted"])
big = coupon[coupon["par"] >= 100_000_000]
print("BEFORE_WINDOW", int((big["day"] < dt.date(2010, 8, 1)).sum()))
print(
    "IN_DEV",
    int(((big["day"] >= dt.date(2010, 8, 1)) & (big["day"] <= dt.date(2018, 12, 31))).sum()),
)
print(
    "IN_VAL",
    int(((big["day"] >= dt.date(2019, 1, 1)) & (big["day"] <= dt.date(2022, 12, 31))).sum()),
)
print("AFTER_VAL", int((big["day"] > dt.date(2022, 12, 31)).sum()))
print(
    "DEV_DAYS",
    big[(big["day"] >= dt.date(2010, 8, 1)) & (big["day"] <= dt.date(2018, 12, 31))][
        "day"
    ].nunique(),
)
print(
    "VAL_DAYS",
    big[(big["day"] >= dt.date(2019, 1, 1)) & (big["day"] <= dt.date(2022, 12, 31))][
        "day"
    ].nunique(),
)
print("CLOSE_HOUR_COUNTS")
hh = big["closeTime"].str.slice(0, 2)
print(hh.value_counts().sort_index().to_dict())
print("CLOSE_GE_1500", int((big["closeTime"] >= "15:00").sum()))
sess = {
    pd.Timestamp(v).date() if not isinstance(v, dt.date) else v
    for v in ops1.sessions()["session_date"]
}
print("OPS_NOT_IN_SESSIONS", int((~big["day"].isin(sess)).sum()))
print(
    "SMALL_DATES",
    sorted(coupon.loc[coupon["par"] < 100_000_000, "operationDate"].unique().tolist()),
)
tn = rolls[rolls["root"].eq("TN")]
print("TN_SESS_BEFORE_LAUNCH", int((tn["session_date"] < dt.date(2016, 1, 11)).sum()))
print(
    "TN_FIRST_ON_OR_AFTER",
    str(tn.loc[tn["session_date"] >= dt.date(2016, 1, 11), "session_date"].min()),
)
print("DONE")
