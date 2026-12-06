"""Status and month-code probe. Not a deliverable. No prices."""

from __future__ import annotations

import pandas as pd

from ustalpha.studies import ops1

ops = ops1.fed_tsy_ops()
print("STATUS", ops["auctionStatus"].value_counts().to_dict())
coupon = ops[ops["operationType"].isin(["Outright Coupon Purchase", "Outright Coupon Sale"])]
print("COUPON_STATUS", coupon["auctionStatus"].value_counts().to_dict())
par = pd.to_numeric(coupon["totalParAmtAccepted"], errors="coerce")
big = coupon[par >= 100_000_000]
print("BIG_STATUS", big["auctionStatus"].value_counts().to_dict())
print("DIR_MISMATCH")
m = ((big["operationType"].str.contains("Purchase")) & (big["operationDirection"] != "P")) | (
    (big["operationType"].str.contains("Sale")) & (big["operationDirection"] != "S")
)
print(int(m.sum()))
print(
    "PAR_MIN_BIG",
    float(par[par >= 100_000_000].min()),
    "PAR_MAX_SMALL",
    float(par[par < 100_000_000].max()),
)

inst = ops1.instruments()
fut = inst[inst["instrument_class"].eq("F") & inst["root"].isin(list(ops1.ROOTS))].copy()
code = {
    "F": 1,
    "G": 2,
    "H": 3,
    "J": 4,
    "K": 5,
    "M": 6,
    "N": 7,
    "Q": 8,
    "U": 9,
    "V": 10,
    "X": 11,
    "Z": 12,
}
exp = pd.to_datetime(fut["expiration"], utc=True)
fut = fut.assign(exp_month=exp.dt.month, letter=fut["raw_symbol"].str[2])
fut = fut.assign(code_month=fut["letter"].map(code))
bad = fut[fut["exp_month"] != fut["code_month"]]
print("MONTH_MISMATCH", len(bad), "OF", len(fut))
if len(bad):
    print(bad.groupby("root").size().to_dict())
print("EXP_TZ", exp.dt.tz)
rolls = ops1.rolls()
print("ROLL_DTYPE", rolls["session_date"].dtype, "ROLLED", rolls["rolled"].dtype)
print("SECOND_NA", int(rolls["second_id"].isna().sum()))
