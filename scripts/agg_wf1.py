"""AGG-WF-1: walk-forward aggregator over the recorded sleeves (research/book/AGG-WF-1.md).

Reads the local ledger streams, picks and weights sleeves each year from earlier sessions only, and
writes aggregate statistics to ``research/book/agg_wf1_results.json``. No daily series is written.
"""

import json
import math
from collections.abc import Callable

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.screen.verdict import newey_west_t

STREAMS = DATA_DIR / "book" / "v1" / "daily_streams.parquet"
OUT = REPO_ROOT / "research" / "book" / "agg_wf1_results.json"
YEARS = range(2013, 2025)
MIN_TRAIN = 500
PERIODS = {
    "2013-2018": (2013, 2018),
    "2019-2022": (2019, 2022),
    "2023-2024": (2023, 2024),
    "2013-2024": (2013, 2024),
}

type Weights = dict[str, float]


def family(sleeve: str) -> str:
    """Family of a sleeve: the study ID before the first space."""
    return sleeve.split(" ", 1)[0]


def load() -> pd.DataFrame:
    """Wide table: sessions x sleeves of net bp; NaN where a sleeve has no row."""
    d = pd.read_parquet(STREAMS, columns=["session_date", "sleeve", "net_bp"])
    d["session_date"] = pd.to_datetime(d["session_date"])
    return d.pivot_table(index="session_date", columns="sleeve", values="net_bp", aggfunc="sum")


def stats(train: pd.DataFrame) -> pd.DataFrame:
    """Per sleeve on training rows: sessions, sd, Sharpe, NW t."""
    rows = {}
    for s in train.columns:
        x = train[s].dropna()
        if len(x) < MIN_TRAIN or float(x.std()) == 0.0:
            continue
        rows[s] = {
            "n": len(x),
            "sd": float(x.std()),
            "sharpe": float(x.mean() / x.std() * math.sqrt(252)),
            "t": float(newey_west_t(x.to_numpy())),
        }
    return pd.DataFrame(rows).T


def best_per_family(st: pd.DataFrame, min_t: float) -> pd.DataFrame:
    """Sleeves with training t >= min_t, the highest-t one per family."""
    ok = st[st["t"] >= min_t].copy()
    if ok.empty:
        return ok
    ok["family"] = [family(s) for s in ok.index]
    return ok.sort_values("t", ascending=False).groupby("family").head(1)


def equal_risk(st: pd.DataFrame) -> Weights:
    """Weights proportional to 1 / sd, summing to one."""
    inv = 1.0 / st["sd"]
    return (inv / inv.sum()).to_dict()


def w1(st: pd.DataFrame) -> Weights:
    """W1: t >= 1, one per family, equal risk."""
    sel = best_per_family(st, 1.0)
    return equal_risk(sel) if len(sel) else {}


def w2(st: pd.DataFrame) -> Weights:
    """W2: every eligible sleeve, equal risk."""
    return equal_risk(st) if len(st) else {}


def w3(st: pd.DataFrame) -> Weights:
    """W3: W1's selection, weights by shrunk Sharpe / sd, 20% risk cap with 5 or more."""
    sel = best_per_family(st, 1.0)
    if sel.empty:
        return {}
    risk = (sel["t"] / (sel["t"] + 2.0)) * sel["sharpe"]
    risk = risk.clip(lower=0.0)
    if risk.sum() <= 0:
        return {}
    share = risk / risk.sum()
    if len(share) >= 5:
        for _ in range(50):
            over = share > 0.2
            if not over.any():
                break
            excess = float((share[over] - 0.2).sum())
            share[over] = 0.2
            under = ~over
            share[under] += excess * share[under] / share[under].sum()
    raw = share / sel["sd"]
    return (raw / raw.sum()).to_dict()


def w4(st: pd.DataFrame) -> Weights:
    """W4: t >= 2, one per family, equal risk."""
    sel = best_per_family(st, 2.0)
    return equal_risk(sel) if len(sel) else {}


RULES: dict[str, Callable[[pd.DataFrame], Weights]] = {"W1": w1, "W2": w2, "W3": w3, "W4": w4}


def summary(x: pd.Series) -> dict[str, float | int]:
    """Aggregate statistics of a daily book stream."""
    x = x.dropna()
    if len(x) < 2 or float(x.std()) == 0.0:
        return {"sessions": len(x)}
    return {
        "sessions": len(x),
        "mean_bp": round(float(x.mean()), 4),
        "sd_bp": round(float(x.std()), 4),
        "sharpe": round(float(x.mean() / x.std() * math.sqrt(252)), 2),
        "nw_t": round(float(newey_west_t(x.to_numpy())), 2),
        "worst_day_bp": round(float(x.min()), 2),
    }


def run() -> dict[str, object]:
    """Walk forward every rule; return aggregates."""
    wide = load()
    out: dict[str, object] = {"sleeves_total": wide.shape[1], "rules": {}}
    for name, rule in RULES.items():
        pieces = []
        holdings = {}
        for y in YEARS:
            train = wide[wide.index < pd.Timestamp(y, 1, 1)]
            test = wide[wide.index.year == y]
            st = stats(train)
            st = st.loc[[s for s in st.index if test[s].notna().any()]]
            w = rule(st)
            holdings[str(y)] = sorted(w)
            if not w:
                continue
            cols = list(w)
            pnl = test[cols].fillna(0.0) @ np.array([w[c] for c in cols])
            active = test[cols].notna().any(axis=1)
            pieces.append(pnl[active])
        stream = pd.concat(pieces) if pieces else pd.Series(dtype=float)
        by_year = {str(y): summary(stream[stream.index.year == y]) for y in YEARS}
        periods = {
            k: summary(stream[(stream.index.year >= a) & (stream.index.year <= b)])
            for k, (a, b) in PERIODS.items()
        }
        out["rules"][name] = {  # type: ignore[index]
            "periods": periods,
            "by_year": by_year,
            "holdings": holdings,
        }
    return out


def main() -> None:
    """Write the results file and print the period table."""
    res = run()
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    for name, r in res["rules"].items():  # type: ignore[attr-defined]
        print(name, {k: (v.get("sharpe"), v.get("nw_t")) for k, v in r["periods"].items()})


if __name__ == "__main__":
    main()
