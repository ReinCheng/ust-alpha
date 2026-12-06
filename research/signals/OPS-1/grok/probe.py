"""Second schema probe for OPS-1. Not a deliverable."""

from __future__ import annotations

import datetime as dt

import pandas as pd

from ustalpha.eval.desk_cost import load
from ustalpha.studies import ops1

MIN_PAR = 100_000_000.0
DEV = (dt.date(2010, 8, 1), dt.date(2018, 12, 31))
VAL = (dt.date(2019, 1, 1), dt.date(2022, 12, 31))


def window_of(day: dt.date) -> str:
    """Label a date as development, validation, or outside."""
    if DEV[0] <= day <= DEV[1]:
        return "development"
    if VAL[0] <= day <= VAL[1]:
        return "validation"
    return "outside"


ops = ops1.fed_tsy_ops()
coupon = ops[ops["operationType"].isin(["Outright Coupon Purchase", "Outright Coupon Sale"])].copy()
coupon["par"] = pd.to_numeric(coupon["totalParAmtAccepted"], errors="coerce")
coupon["day"] = pd.to_datetime(coupon["operationDate"]).dt.date
coupon["win"] = coupon["day"].map(window_of)
print("COUPON_N", len(coupon), "BAD_PAR", int(coupon["par"].isna().sum()))
print("DIR_VS_TYPE")
print(coupon.groupby(["operationType", "operationDirection"], observed=True).size())
print(
    "PAR_LT", int((coupon["par"] < MIN_PAR).sum()), "PAR_GE", int((coupon["par"] >= MIN_PAR).sum())
)
big = coupon[coupon["par"] >= MIN_PAR]
print("BIG_BY_WIN")
print(big.groupby("win", observed=True).size())
print("BIG_DAYS_BY_WIN")
print(big.groupby("win", observed=True)["day"].nunique())
print("OPS_PER_DAY_MAX", int(big.groupby("day").size().max()))
print(
    "RANGE_NA",
    int(coupon["maturityRangeStart"].isna().sum()),
    int(coupon["maturityRangeEnd"].isna().sum()),
)
print(
    "EMPTY_RANGE",
    int((coupon["maturityRangeStart"] == "").sum()),
    int((coupon["maturityRangeEnd"] == "").sum()),
)
print("DUP_ID", int(coupon["operationId"].duplicated().sum()))

ambs = ops1.fed_ambs_ops()
tba = ambs[ambs["operationType"].eq("Outright TBA Purchase")].copy()
tba["par"] = pd.to_numeric(tba["totalAmtAcceptedPar"], errors="coerce")
tba["day"] = pd.to_datetime(tba["operationDate"]).dt.date
tba["win"] = tba["day"].map(window_of)
big_m = tba[tba["par"] >= MIN_PAR]
print("TBA_N", len(tba), "TBA_GE", len(big_m))
dec = big_m[big_m["day"].map(lambda d: dt.date(2013, 12, 1) <= d <= DEV[1])]
print("TBA_DEV_DAYS", dec["day"].nunique(), "TBA_DEV_OPS", len(dec))
print("TBA_BEFORE_DEC2013", int((big_m["day"] < dt.date(2013, 12, 1)).sum()))

costs = load(ops1.study_dir() / "desk_cost.toml")
print("COST_KEYS", sorted(k for k in costs if k in {"ZT", "ZF", "ZN", "TN", "ZB", "UB"}))

rolls = ops1.rolls()
rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
print("ROLL_MIN")
for root, g in rolls.groupby("root"):
    print(
        f"  {root} {g['session_date'].min()} {g['session_date'].max()} n={len(g)} rolled={int(g['rolled'].sum())}"
    )
print("SYMBOL_SAMPLES")
for root, g in rolls.groupby("root"):
    print(f"  {root}", g["front_symbol"].drop_duplicates().head(6).tolist())

inst = ops1.instruments()
fut = inst[inst["instrument_class"].eq("F") & inst["root"].isin(list(ops1.ROOTS))].copy()
print("FUT_N", len(fut), "SEC", fut["security_type"].value_counts().to_dict())
print("DISPLAY", fut.groupby("root")["display_factor"].nunique().to_dict())
print("MULT", {r: sorted(set(g["contract_multiplier"].tolist())) for r, g in fut.groupby("root")})
print("EXP_NA", int(fut["expiration"].isna().sum()))
exp = pd.to_datetime(fut["expiration"], utc=True)
print(
    "EXP_HOUR_UNIQUE",
    sorted(exp.dt.hour.dropna().unique().tolist())[:8],
    "NHOUR",
    exp.dt.hour.nunique(),
)
print("SEEN_TZ", fut["first_seen"].dtype, "EXP_TZ", fut["expiration"].dtype)
zt = fut[fut["root"].eq("ZT")]
print("ZT_TICK_BY_YEAR")
zt = zt.assign(year=pd.to_datetime(zt["first_seen"], utc=True).dt.year)
for (year, tick), n in zt.groupby(["year", "min_price_increment"], observed=True).size().items():
    print(f"  {year} {tick} {n}")

sessions = ops1.sessions()
print("SESS_DATE_SAMPLE", sessions["session_date"].head(3).tolist())
print("FIRST_BAR_SAMPLE", sessions["first_bar_ny"].head(2).tolist())
print("LAST_BAR_SAMPLE", sessions["last_bar_ny"].head(2).tolist())
print(
    "HAS_LAST_FALSE",
    int((~sessions["has_last_hour"]).sum()),
    "HAS_FIRST_FALSE",
    int((~sessions["has_first_hour"]).sum()),
)

# Delivery-month check: month code versus expiration month, no prices.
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
fronts = rolls[["root", "front_symbol"]].drop_duplicates()
merged = fronts.merge(
    fut, left_on=["root", "front_symbol"], right_on=["root", "raw_symbol"], how="left"
)
print("FRONT_MATCHED", int(merged["expiration"].notna().sum()), "OF", len(merged))
sample = merged[merged["expiration"].notna()].head(12)
for row in sample.itertuples(index=False):
    symbol = str(row.front_symbol)
    letter = symbol[-2] if symbol[-1].isdigit() and len(symbol) >= 2 else "?"
    exp_day = pd.Timestamp(row.expiration).date()
    print(f"  {row.root} {symbol} letter={letter} exp={exp_day} code_month={code.get(letter)}")
