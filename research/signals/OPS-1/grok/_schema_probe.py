"""Schema probe for OPS-1. Not a deliverable. Prints no prices, volumes, or cost parameters."""

from __future__ import annotations

import datetime as dt
import json

import pandas as pd

from ustalpha.eval.desk_cost import load
from ustalpha.studies import ops1

OUT = ops1.study_dir()
man = ops1.manifest()
summary: dict[str, object] = {
    "manifest_keys": sorted(man.keys()),
    "windows": man.get("windows"),
    "roots": man.get("roots"),
    "row_counts": {
        k: v
        for k, v in man.items()
        if "row" in k.lower() or "count" in k.lower() or k.endswith("_n")
    },
}

ops = ops1.fed_tsy_ops()
summary["tsy_cols"] = list(ops.columns)
summary["tsy_n"] = len(ops)
summary["types"] = ops["operationType"].value_counts().to_dict()
summary["status"] = (
    ops["auctionStatus"].value_counts().to_dict() if "auctionStatus" in ops.columns else None
)
summary["close_nunique"] = int(ops["closeTime"].nunique())
summary["close_samples"] = ops["closeTime"].drop_duplicates().head(40).tolist()
summary["date_samples"] = ops["operationDate"].head(3).tolist()
summary["date_min"] = str(ops["operationDate"].min())
summary["date_max"] = str(ops["operationDate"].max())
summary["range_samples"] = (
    ops[["maturityRangeStart", "maturityRangeEnd"]].head(6).astype(str).to_dict("records")
)

coupon_types = ["Outright Coupon Purchase", "Outright Coupon Sale"]
coupon = ops[ops["operationType"].isin(coupon_types)].copy()
par = pd.to_numeric(coupon["totalParAmtAccepted"], errors="coerce")
summary["coupon_n"] = len(coupon)
summary["par_na"] = int(par.isna().sum())
summary["par_lt"] = int((par < 100_000_000).sum())
summary["par_ge"] = int((par >= 100_000_000).sum())
summary["par_eq"] = int((par == 100_000_000).sum())
small = par[par < 100_000_000]
big = par[par >= 100_000_000]
summary["small_max"] = None if small.empty else float(small.max())
summary["big_min"] = None if big.empty else float(big.min())
summary["dir"] = coupon["operationDirection"].value_counts().to_dict()
summary["dir_mismatch"] = int(
    (
        (coupon["operationType"].str.contains("Purchase") & coupon["operationDirection"].ne("P"))
        | (coupon["operationType"].str.contains("Sale") & coupon["operationDirection"].ne("S"))
    ).sum()
)
if "securityType" in coupon.columns:
    summary["security"] = coupon["securityType"].value_counts().to_dict()
summary["range_empty"] = int(
    (
        (coupon["maturityRangeStart"].fillna("") == "")
        | (coupon["maturityRangeEnd"].fillna("") == "")
    ).sum()
)
summary["dup_id"] = (
    int(coupon["operationId"].duplicated().sum()) if "operationId" in coupon.columns else None
)

ambs = ops1.fed_ambs_ops()
summary["ambs_cols"] = list(ambs.columns)
summary["ambs_types"] = ambs["operationType"].value_counts().to_dict()
summary["ambs_close_samples"] = ambs["closeTime"].drop_duplicates().head(15).tolist()
summary["ambs_n"] = len(ambs)
summary["ambs_date_min"] = str(ambs["operationDate"].min())
summary["ambs_date_max"] = str(ambs["operationDate"].max())
par_col = "totalAmtAcceptedPar" if "totalAmtAcceptedPar" in ambs.columns else "totalParAmtAccepted"
apar = pd.to_numeric(ambs[par_col], errors="coerce")
tba = ambs["operationType"].eq("Outright TBA Purchase")
summary["ambs_par_col"] = par_col
summary["tba_n"] = int(tba.sum())
summary["tba_ge"] = int((tba & (apar >= 100_000_000)).sum())
summary["tba_na"] = int((tba & apar.isna()).sum())

rolls = ops1.rolls()
summary["roll_cols"] = list(rolls.columns)
summary["roll_dtypes"] = {c: str(rolls[c].dtype) for c in rolls.columns}
rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
for root, g in rolls.groupby("root"):
    summary[f"roll_{root}"] = {
        "n": len(g),
        "min": str(g["session_date"].min()),
        "max": str(g["session_date"].max()),
        "rolled": int(g["rolled"].sum()) if "rolled" in g.columns else None,
        "dup_session": int(g["session_date"].duplicated().sum()),
    }

inst = ops1.instruments()
summary["inst_cols"] = list(inst.columns)
fut = inst[inst["instrument_class"].eq("F") & inst["root"].isin(list(ops1.ROOTS))].copy()
summary["fut_n"] = len(fut)
summary["display"] = {
    r: sorted({None if pd.isna(v) else float(v) for v in g["display_factor"]})
    for r, g in fut.groupby("root")
}
summary["ticks"] = {
    r: sorted({float(v) for v in g["min_price_increment"]}) for r, g in fut.groupby("root")
}
summary["mult"] = {
    r: sorted({float(v) for v in g["contract_multiplier"]}) for r, g in fut.groupby("root")
}
exp = pd.to_datetime(fut["expiration"], utc=True)
summary["exp_hours"] = sorted({int(h) for h in exp.dt.hour.dropna().unique()})
summary["exp_tz"] = str(exp.dt.tz)
summary["seen_dtype"] = str(fut["first_seen"].dtype)
summary["id_dtype"] = str(fut["instrument_id"].dtype)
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
letter = fut["raw_symbol"].astype(str).str[2]
mapped = letter.map(code)
summary["month_mismatch"] = int((exp.dt.month.to_numpy() != mapped.to_numpy()).sum())
summary["raw_symbol_samples"] = fut.groupby("root")["raw_symbol"].head(1).tolist()
summary["symbol_vs_raw_differ"] = (
    int((fut["symbol"].astype(str) != fut["raw_symbol"].astype(str)).sum())
    if "symbol" in fut.columns
    else None
)

sess = ops1.sessions()
summary["sess_cols"] = list(sess.columns)
summary["sess_n"] = len(sess)
summary["sess_dtypes"] = {c: str(sess[c].dtype) for c in sess.columns}

costs = load(OUT / "desk_cost.toml")
summary["cost_roots_present"] = sorted(k for k in costs if k in set(ops1.ROOTS))

# One root of bars: schema and coverage, no prices.
bars = ops1.bars_1m("ZN")
summary["bar_cols"] = list(bars.columns)
summary["bar_n_zn"] = len(bars)
summary["bar_dtypes"] = {c: str(bars[c].dtype) for c in bars.columns}
summary["is_front_values"] = sorted({str(v) for v in bars["is_front"].drop_duplicates().head(5)})
ny = bars["ts"].dt.tz_convert("America/New_York")
minute = ny.dt.hour * 60 + ny.dt.minute
summary["zn_has_1459"] = int((minute == 14 * 60 + 59).sum())
summary["zn_session_n"] = int(bars["session_date"].nunique())
summary["zn_symbol_n"] = int(bars["symbol"].nunique())
# Front-switch count: sessions where front symbol changes.
zn_rolls = rolls[rolls["root"].eq("ZN")].sort_values("session_date")
front = zn_rolls["front_symbol"].astype(str)
summary["zn_front_changes"] = int((front != front.shift(1)).sum() - 1)

path = __file__.replace("_schema_probe.py", "_schema.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, default=str)
print("WROTE", path)
print("COUPON", summary["coupon_n"], "GE", summary["par_ge"], "LT", summary["par_lt"])
print("MONTH_MISMATCH", summary["month_mismatch"])
print("BAR_N_ZN", summary["bar_n_zn"])
print("DONE", dt.date.today().isoformat())
