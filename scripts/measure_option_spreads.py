#!/usr/bin/env python3
"""Measure the effective half-spread of Treasury futures options from Globex trades.

Usage: uv run --locked python scripts/measure_option_spreads.py [--roots ZN ZF]

We hold no option quotes, only Globex trades with the aggressor side (``data/norm/v1/trades``,
2025-11-30 onward). Two estimators, both in option ticks of 1/64 (OZF is measured on the same 1/64
grid as ``opt-v1``):

- **Paired (primary).** Two consecutive outright trades in one contract, opposite aggressor sides,
  at most ``PAIR_GAP_S`` apart. The later trade's signed price change, after removing the futures
  move times the prior settlement delta, is a full spread; half of it is the half-spread. It needs
  only a delta, not an implied volatility level.
- **Model.** The trade price against a Black-76 mid valued at the futures quote mid of that second
  with the prior session's settlement IV (``prior``) or that session's own settlement IV (``same``,
  known only after the close: a measurement, not a signal). Half-spread = (mean deviation of buyer-
  initiated trades - mean of seller-initiated) / 2 per bucket, which cancels a common IV error.

Buckets: absolute prior-settlement delta, calendar days to expiry, regular hours (07:20-14:00
Chicago) or not. Spread legs (``UD:`` symbols) and trades without a side are dropped. Output:
``research/data_reports/option_spreads.md`` (aggregates only, no prices).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

import numpy as np
import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.factors.option_iv import ACT_DAYS_PER_YEAR, black76_price

DATA = REPO_ROOT / "data"
CHAIN = DATA / "features" / "v1" / "option_chain"
TRADES = DATA / "norm" / "v1" / "trades"
BBO = DATA / "norm" / "v1" / "bbo-1s"
REPORT = REPO_ROOT / "research" / "data_reports" / "option_spreads.md"
TICK = 1 / 64
PAIR_GAP_S = 60
QUOTE_STALE_S = 2
FUT_TICK = {"ZN": 1 / 64, "ZF": 1 / 128}  # one futures tick: the widest quote used as a mid
DELTA_EDGES = (0.0, 0.05, 0.12, 0.25, 0.40, 0.60, 1.01)
DELTA_LABELS = ("<5", "5-12", "12-25 (20d)", "25-40", "40-60 (ATM)", ">60")
DTE_EDGES = (0, 7, 15, 30, 60, 10_000)
DTE_LABELS = ("1-7", "8-15", "16-30", "31-60", ">60")

TRADES_SQL = """
WITH t AS (
    SELECT ts_recv, ts_event, instrument_id, side, price, size, session_date::DATE AS session_date
    FROM read_parquet('{trades}/root={opt}/*/*.parquet')
    WHERE side IN ('A', 'B') AND symbol NOT LIKE 'UD:%' AND isfinite(price) AND price >= 0
), c AS (
    SELECT instrument_id, trade_date, strike_px, side AS cp, expiry_at, underlying, iv_ann,
        futures_delta, option_root, family
    FROM read_parquet('{chain}/root={root}/year=*/part.parquet')
    WHERE option_root = '{opt}' AND family IN ('quarterly', 'serial_monthly')
)
SELECT t.*, prior.strike_px, prior.cp, prior.expiry_at, prior.underlying,
    prior.iv_ann AS iv_prior, prior.futures_delta AS delta_prior, prior.family,
    same.iv_ann AS iv_same
FROM t
ASOF JOIN c AS prior ON t.instrument_id = prior.instrument_id AND t.session_date > prior.trade_date
LEFT JOIN c AS same ON t.instrument_id = same.instrument_id AND t.session_date = same.trade_date
"""

QUOTES_SQL = """
WITH q AS (
    SELECT ts_recv::TIMESTAMPTZ AS q_ts, symbol, (bid_px_00 + ask_px_00) / 2 AS fut_mid
    FROM read_parquet('{bbo}/root={root}/*/*.parquet')
    WHERE ask_px_00 - bid_px_00 BETWEEN 0 AND {max_width} AND symbol IN ({symbols})
)
SELECT t.*, q.fut_mid, q.q_ts
FROM (SELECT * REPLACE (ts_recv::TIMESTAMPTZ AS ts_recv) FROM trades_tbl) AS t
ASOF JOIN q ON t.underlying = q.symbol AND t.ts_recv >= q.q_ts
"""


READING = """
## Reading (Claude, 2026-12-07)

- The Globex outright market in monthly and quarterly `OZN` and `OZF` options is one half-tick
  (1/128) to one tick (1/64) wide for small prints. Consecutive buyer- and seller-initiated trades in
  one contract within five minutes differ by 0, 1/128 or 1/64 in 89-97% of pairs; steps of two
  ticks or more are about 1-2%.
- Every estimator puts the effective half-spread at 0.05-0.25 tick of 1/64 near 20 delta and at the
  money. Quotes move between the two trades, so the paired estimator understates the effective
  half-spread; a market one half-tick to one tick wide bounds it at 0.25-0.5 tick. `opt-m1` takes
  the upper end, half a tick per crossing; `opt-v1` (two ticks) is four times that.
- A VRP-1 leg is about 43 contracts. Median prints are 3 (at the money) to 21 (20 delta) contracts,
  but over 90% of contracts trade in prints of 40 or more, so a 43-lot is an ordinary print size.
- Limits: one year (2025-12..2026-11) of Globex trades only; no quotes, no depth, no floor or block
  trades; the 2010-2022 market may have been wider. The model estimator uses settlement IV and a
  1-second futures quote mid, so its level carries IV noise; its sign confirms that side `B` is the
  buyer-initiated trade.
"""


def load(root: str) -> pd.DataFrame:
    """Outright option trades of one root with prior settlement fields and the futures mid."""
    con = connect_utc()
    opt = f"OZ{root[1]}"
    trades = con.sql(TRADES_SQL.format(trades=TRADES, chain=CHAIN, root=root, opt=opt)).df()
    trades = trades.dropna(subset=["underlying", "delta_prior"])
    con.register("trades_tbl", trades)
    symbols = ", ".join(f"'{s}'" for s in sorted(trades["underlying"].unique()))
    out = con.sql(
        QUOTES_SQL.format(bbo=BBO, root=root, symbols=symbols, max_width=FUT_TICK[root] + 1e-9)
    ).df()
    for col in ("ts_recv", "ts_event", "expiry_at", "q_ts"):
        if out[col].dt.tz is None:
            out[col] = out[col].dt.tz_localize("UTC")
        else:
            out[col] = out[col].dt.tz_convert("UTC")
    stale = (out["ts_recv"] - out["q_ts"]).dt.total_seconds() > QUOTE_STALE_S
    return out.loc[~stale].sort_values(["instrument_id", "ts_recv"]).reset_index(drop=True)


def add_buckets(frame: pd.DataFrame) -> pd.DataFrame:
    """Delta, days-to-expiry and session buckets."""
    local = frame["ts_event"].dt.tz_convert("America/Chicago")
    minutes = local.dt.hour * 60 + local.dt.minute
    dte = frame["expiry_at"].dt.tz_convert("America/Chicago").dt.normalize() - local.dt.normalize()
    return frame.assign(
        abs_delta=frame["delta_prior"].abs(),
        delta_bucket=pd.cut(
            frame["delta_prior"].abs(), DELTA_EDGES, labels=DELTA_LABELS, right=False
        ),
        dte_days=dte.dt.days,
        dte_bucket=pd.cut(dte.dt.days, DTE_EDGES, labels=DTE_LABELS, right=True),
        rth=minutes.between(7 * 60 + 20, 14 * 60 - 1),
        buy=frame["side"].eq("B"),
    )


def paired(frame: pd.DataFrame, max_gap_s: float = PAIR_GAP_S) -> pd.DataFrame:
    """Half-spread in ticks from consecutive opposite-side trades in one contract."""
    g = frame.groupby("instrument_id", sort=False)
    prev_side = g["side"].shift()
    gap = (frame["ts_recv"] - g["ts_recv"].shift()).dt.total_seconds()
    move = frame["price"] - g["price"].shift()
    hedge = frame["delta_prior"] * (frame["fut_mid"] - g["fut_mid"].shift())
    sign = np.where(frame["buy"], 1.0, -1.0)
    keep = prev_side.notna() & prev_side.ne(frame["side"]) & gap.le(max_gap_s)
    half = sign * (move - hedge) / 2 / TICK
    return frame.loc[keep].assign(half_ticks=half[keep])


def model(frame: pd.DataFrame) -> pd.DataFrame:
    """Trade price minus the Black-76 mid in ticks, with prior and same-session IV."""
    years = (frame["expiry_at"] - frame["ts_event"]).dt.total_seconds() / 86_400 / ACT_DAYS_PER_YEAR
    ok = years.gt(0)
    out = frame.loc[ok].copy()
    for name in ("prior", "same"):
        iv = out[f"iv_{name}"]
        valid = iv.gt(0)
        mid = pd.Series(np.nan, index=out.index)
        mid[valid] = black76_price(
            out.loc[valid, "fut_mid"],
            out.loc[valid, "strike_px"],
            years[ok][valid],
            iv[valid],
            out.loc[valid, "cp"].eq("C"),
        )
        out[f"dev_{name}"] = (out["price"] - mid) / TICK
    return out


def summarise_paired(pairs: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Median, mean and 10%-trimmed mean of the paired half-spread."""

    def trimmed(x: pd.Series) -> float:
        lo, hi = x.quantile([0.1, 0.9])
        return float(x[x.between(lo, hi)].mean())

    return (
        pairs.groupby(list(by), observed=True)["half_ticks"]
        .agg(pairs="size", median="median", mean="mean", trimmed=trimmed)
        .round(2)
    )


def summarise_model(dev: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """(buyer mean - seller mean) / 2 for each IV choice; medians likewise."""
    rows = []
    for key, part in dev.groupby(list(by), observed=True):
        row = dict(zip(by, key if isinstance(key, tuple) else (key,), strict=True))
        row["trades"] = len(part)
        for name in ("prior", "same"):
            d = part[f"dev_{name}"]
            b, s = d[part["buy"]].dropna(), d[~part["buy"]].dropna()
            row[f"{name}_mean"] = round((b.mean() - s.mean()) / 2, 2)
            row[f"{name}_median"] = round((b.median() - s.median()) / 2, 2)
        rows.append(row)
    return pd.DataFrame(rows).set_index(list(by))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--roots", nargs="+", default=["ZN", "ZF"])
    args = parser.parse_args(argv)
    sections = [
        "# Effective half-spread of Treasury futures options (Globex trades)\n",
        "Generated by `scripts/measure_option_spreads.py`. Units: option ticks of 1/64 point "
        "(USD 15.625 a contract); a crossing pays one half-spread. `opt-v1` assumes 2 ticks per "
        "crossing and `opt-v1.5` 3. Paired estimator is primary (see the script docstring). Only "
        "Globex outright trades with an aggressor side; floor, block and spread-leg trades are "
        "excluded. No prices are reported.\n",
        READING,
    ]
    for root in args.roots:
        raw = add_buckets(load(root))
        pairs = paired(raw)
        dev = model(raw)
        span = f"{raw['session_date'].min():%Y-%m-%d} to {raw['session_date'].max():%Y-%m-%d}"
        sections.append(
            f"\n## OZ{root[1]} ({span}; {len(raw):,} trades, {len(pairs):,} opposite-side pairs)\n"
        )
        for title, by in (
            ("By delta bucket", ["delta_bucket"]),
            ("By delta and days to expiry", ["delta_bucket", "dte_bucket"]),
            ("By delta and session (rth = 07:20-14:00 Chicago)", ["delta_bucket", "rth"]),
        ):
            sections.append(f"\n### Paired, {title.lower()}\n\n")
            sections.append(summarise_paired(pairs, by).to_markdown() + "\n")
            sections.append(f"\n### Model, {title.lower()}\n\n")
            sections.append(summarise_model(dev, by).to_markdown() + "\n")
        sections.append(
            "\n### Paired, by delta bucket and the largest gap between the two trades\n\n"
        )
        gaps = pd.concat(
            {f"<= {g} s": summarise_paired(paired(raw, g), ["delta_bucket"]) for g in (5, 60, 300)},
            axis=1,
        )
        sections.append(gaps.to_markdown() + "\n")
        sections.append(
            "\n### Paired (<= 300 s): share of pairs by full signed price step, in ticks\n\n"
        )
        steps = (paired(raw, 300)["half_ticks"] * 4).round().div(2).clip(-2, 2)  # half-tick steps
        table = pd.crosstab(paired(raw, 300)["delta_bucket"], steps, normalize="index")
        sections.append(table.round(3).to_markdown() + "\n")
        sections.append("\n### Trade size (contracts) by delta bucket\n\n")
        sizes = raw.groupby("delta_bucket", observed=True)["size"].describe(
            percentiles=[0.5, 0.9, 0.99]
        )
        heavy = raw.loc[raw["size"].ge(40)].groupby("delta_bucket", observed=True)["size"].sum()
        sizes["share_in_prints_ge_40"] = (
            heavy / raw.groupby("delta_bucket", observed=True)["size"].sum()
        )
        sections.append(sizes.round(2).to_markdown() + "\n")
        month = pairs.assign(month=pairs["ts_event"].dt.strftime("%Y-%m"))
        sections.append("\n### Paired, 12-25 and 40-60 delta, by month\n\n")
        focus = month.loc[month["delta_bucket"].isin(["12-25 (20d)", "40-60 (ATM)"])]
        sections.append(summarise_paired(focus, ["delta_bucket", "month"]).to_markdown() + "\n")
    REPORT.write_text("".join(sections))
    print(REPORT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
