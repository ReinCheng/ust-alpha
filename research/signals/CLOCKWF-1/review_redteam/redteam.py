"""Red-team recomputations of the frozen CLOCKWF-1 machine (read-only on the frozen script).

Run from the repo root:
    uv run --locked python research/signals/CLOCKWF-1/review_redteam/redteam.py            # 2013-2024
    uv run --locked python research/signals/CLOCKWF-1/review_redteam/redteam.py --post-pass  # re-verify 2025-2026

The frozen module is imported unchanged; its OUT folder is redirected here and nothing is written
next to it. Output: aggregates only (Sharpe, NW t, counts), never a price level or a cost parameter.
"""

import argparse
import importlib.util
import json
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
FROZEN = HERE.parents[1] / "L0" / "claude" / "b42_recon" / "clockwf1_frozen.py"
spec = importlib.util.spec_from_file_location("clockwf1_frozen_rt", FROZEN)
F = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = F
spec.loader.exec_module(F)
F.OUT = HERE  # never write next to the frozen script

TICK_PTS = {"ZT": 1 / 256, "ZF": 1 / 128, "ZN": 1 / 64, "TN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}


def ledger_v(bases, legs, n, slots, cost_fn):
    """Copy of F.ledger with a pluggable per-order cost; cost_fn(bi, base, q, sess, time)."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb, tc, tt, tq = [], [], [], []
    smin = slots.array

    def add(bi, contracts, time, qty) -> None:
        width = contracts.shape[1]
        for j in range(width):
            tb.append(np.full(len(time), bi, dtype=np.int64))
            tc.append(contracts[:, j])
            tt.append(time)
            tq.append(qty / width)

    for bi, base in enumerate(bases):
        m = legs.base == bi
        if not m.any():
            continue
        r0 = np.nan_to_num(base.r)
        mm = m & (legs.kind == F.KIND_MM)
        if mm.any():
            a, b, s = legs.a[mm], legs.b[mm], legs.size[mm]
            for off in range(1, int((b - a).max()) + 1):
                keep = a + off <= b
                np.add.at(gross, (a + off)[keep], s[keep] * r0[(a + off)[keep]])
                inner = keep & (a + off < b)
                inner &= base.has_mark[np.minimum(a + off, n - 1)]
                if inner.any():
                    j = (a + off)[inner]
                    add(bi, base.into[j], j * F.DAY + F.MARK_MIN, -s[inner])
                    add(bi, base.after[j], j * F.DAY + F.MARK_MIN, s[inner])
            add(bi, base.after[a], a * F.DAY + F.MARK_MIN, s)
            add(bi, base.into[b], b * F.DAY + F.MARK_MIN, -s)
        pre = m & (legs.kind == F.KIND_PRE)
        if pre.any():
            a, d, sl, s = legs.a[pre], legs.d[pre], legs.slot[pre], legs.size[pre]
            np.add.at(gross, d, s * base.pre[sl, d])
            add(bi, base.after[a], a * F.DAY + F.MARK_MIN, s)
            add(bi, base.into[d], d * F.DAY + smin[sl] - 1, -s)
        post = m & (legs.kind == F.KIND_POST)
        if post.any():
            d, sl, s = legs.d[post], legs.slot[post], legs.size[post]
            np.add.at(gross, d, s * base.post[sl, d])
            add(bi, base.into[d], d * F.DAY + smin[sl] + 1, s)
            add(bi, base.into[d], d * F.DAY + F.MARK_MIN, -s)
    if tb:
        trades = pd.DataFrame(
            {
                "base": np.concatenate(tb),
                "contract": np.concatenate(tc),
                "time": np.concatenate(tt),
                "qty": np.concatenate(tq),
            }
        )
        net = trades.groupby(["base", "contract", "time"], sort=False)["qty"].sum().reset_index()
        q = net["qty"].abs().to_numpy()
        time = net["time"].to_numpy()
        sess = (time // F.DAY).astype(np.int64)
        bidx = net["base"].to_numpy()
        c = np.zeros(len(net))
        for bi, base in enumerate(bases):
            sel = (bidx == bi) & (q > 1e-12)
            c[sel] = cost_fn(bi, base, q[sel], sess[sel], time[sel])
        np.add.at(cost, sess, c)
    return gross, cost


def linear_cost(bi, base, q, sess, time):
    return q * base.side[sess]


def stats(net, cal, years):
    m = np.isin(cal.year, list(years))
    x = net[m]
    t10 = F.newey_west_t(x, 10)
    return {
        "sharpe": round(F.sharpe(x), 3),
        "nw_t10": round(float(t10), 2),
        "yrs_pos": int(sum(net[cal.year == y].sum() > 0 for y in years)),
        "by_year": {int(y): round(F.sharpe(net[cal.year == y]), 2) for y in years},
    }


def book(held_by_year, bases_l, cal, slots, *, drop=frozenset(), mask_fn=None, cost_fn=linear_cost):
    every = []
    for hs in held_by_year.values():
        for h in hs:
            if mask_fn is not None:
                h = replace(h, test=h.test & ~mask_fn(h))
            every.append(h)
    g, c = ledger_v(bases_l, F.book_legs(every, drop), cal.n, slots, cost_fn)
    return g - c, g, c


def true_month_ends(cal):
    """Month-end sessions, dropping the data's last session when its month is not over."""
    me = F.month_end_sessions(cal)
    last = cal.days[-1]
    bdays = pd.bdate_range(last, (pd.Timestamp(last) + pd.offsets.MonthEnd(0)))
    if len(bdays) > 1:  # a weekday after the last session is still in the month
        me = me[me != cal.n - 1]
    return me


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--post-pass", action="store_true")
    args = ap.parse_args()
    cfg = F.make_config(None, post_pass=args.post_pass)
    years = cfg.test_years
    per = F.periods_for(years)
    inp = F.load_inputs(cfg)
    cal, slots = inp.cal, inp.slots
    bases_l = [inp.bases[b] for b in F.BASES]
    out = {
        "post_pass_read": cfg.post_pass,
        "last_session": cal.days[-1].isoformat(),
        "latest_loaded": max(F.LOADED.values()),
    }

    def run(clocks, lag="auto"):
        cells = F.build_cells(clocks, inp.bases, cal.n, slots)
        return {y: F.select_year(cells, cal, y, lag, inp.footprints) for y in years}

    held = run(inp.clocks)
    net0, g0, c0 = book(held, bases_l, cal, slots)
    netF = F.run_machine(
        inp.clocks, inp.bases, cal, slots=slots, years=years, lag="auto", footprints=inp.footprints
    ).net["full"]
    out["reproduce_max_abs_diff_vs_frozen_ledger"] = float(np.abs(net0 - netF).max())
    out["primary"] = {p: stats(net0, cal, ys) for p, ys in per.items()}
    out["gross_only_sharpe"] = {p: stats(g0, cal, ys)["sharpe"] for p, ys in per.items()}

    # 1. month-end flag on the data's last session (post-pass: 2026-11-25 is not November's end)
    me_frozen = F.month_end_sessions(cal)
    me_true = true_month_ends(cal)
    out["last_session_flagged_month_end"] = bool(cal.n - 1 in set(me_frozen.tolist()))
    out["last_session_is_true_month_end"] = bool(cal.n - 1 in set(me_true.tolist()))
    if len(me_true) != len(me_frozen):
        clocks2 = dict(inp.clocks)
        for nm in ("month_end", "quarter_end"):
            c = clocks2[nm]
            keep = np.isin(c.d, me_true)
            clocks2[nm] = F.Clock(name=nm, d=c.d[keep], slot=c.slot[keep])
        held2 = run(clocks2)
        net2, _, _ = book(held2, bases_l, cal, slots)
        out["fix_fake_month_end"] = {p: stats(net2, cal, ys) for p, ys in per.items()}
        out["fix_fake_month_end_ex_me"] = {
            p: stats(book(held2, bases_l, cal, slots, drop=frozenset({"month_end"}))[0], cal, ys)
            for p, ys in per.items()
        }

    # 2. month-end gaps in 2013-2024: month-end sessions that are not the last weekday of the month
    gaps = []
    for i in me_true:
        d = cal.days[i]
        later = pd.bdate_range(
            pd.Timestamp(d) + pd.Timedelta(days=1), pd.Timestamp(d) + pd.offsets.MonthEnd(0)
        )
        if len(later) and d.year >= 2012:
            gaps.append((d.isoformat(), [x.date().isoformat() for x in later]))
    out["month_end_not_last_weekday"] = gaps

    # 3. strict ex-month-end: drop every traded event whose holding interval overlaps the returns
    #    into ME-2, ME-1, ME (mark ME-3 .. mark ME) of a true month-end
    zs = (me_true - 3) * F.DAY + F.MARK_MIN
    ze = me_true * F.DAY + F.MARK_MIN

    def me_mask(h):
        sp = h.cell.sp
        o = np.zeros(len(sp.d), dtype=bool)
        for s, e in zip(zs, ze, strict=True):
            o |= (sp.entry_t < e) & (sp.exit_t > s)
        return o

    out["ex_month_end_cells_as_reported"] = {
        p: stats(book(held, bases_l, cal, slots, drop=frozenset({"month_end"}))[0], cal, ys)
        for p, ys in per.items()
    }
    out["ex_month_quarter_end_cells"] = {
        p: stats(
            book(held, bases_l, cal, slots, drop=frozenset({"month_end", "quarter_end"}))[0],
            cal,
            ys,
        )
        for p, ys in per.items()
    }
    out["strict_ex_month_end_window"] = {
        p: stats(book(held, bases_l, cal, slots, mask_fn=me_mask)[0], cal, ys)
        for p, ys in per.items()
    }
    # which held cells lose events to the strict rule
    share = {}
    for hs in held.values():
        for h in hs:
            k = int(h.test.sum())
            if k:
                share.setdefault(h.cell.key, []).append(float(me_mask(h)[h.test].mean()))
    out["share_of_test_events_in_me_zone"] = {
        k: round(float(np.mean(v)), 2) for k, v in sorted(share.items()) if np.mean(v) > 0.3
    }
    ism = inp.clocks["ism_mfg"].d
    out["ism_mfg_D_minus_1_is_month_end"] = round(float(np.isin(ism - 1, me_true).mean()), 3)

    # 3b. vendor data holes: weekdays with no ZN 15:00 mark that are not holidays or scheduled
    #     early closes. The master calendar skips them, so month-end moves earlier and
    #     session-counted windows (D-3, D+2, D-1) are dated with hindsight.
    from pandas.tseries.holiday import USFederalHolidayCalendar

    lo_d, hi_d = cal.days[0], cal.days[-1]
    hol = set(USFederalHolidayCalendar().holidays(lo_d, hi_d).date)
    sess = set(cal.days)
    known_closures = {date(2012, 10, 29), date(2012, 10, 30), date(2018, 12, 5), date(2025, 1, 9)}
    cand = []
    for x in pd.bdate_range(lo_d, hi_d).date:
        if x in sess or x in hol or x in known_closures:
            continue
        gf = pd.Timestamp(x) == pd.Timestamp(x.year, 1, 1) + pd.offsets.Easter() - pd.Timedelta(
            days=2
        )
        bf = x.month == 11 and x.weekday() == 4 and 23 <= x.day <= 29
        if gf or bf or (x.month == 12 and x.day == 24) or x < date(2010, 7, 1):
            continue
        cand.append(x)
    out["data_holes"] = [x.isoformat() for x in cand]
    hole_i = np.array(
        [np.searchsorted(np.array(cal.days, dtype=object), x) for x in cand], dtype=np.int64
    )

    def hole_mask(h):
        sp = h.cell.sp
        lo = np.minimum(sp.a, sp.d)
        hi = np.maximum(sp.b, sp.d)
        o = np.zeros(len(sp.d), dtype=bool)
        for x, k in zip(cand, hole_i, strict=True):  # hole x sits between sessions k-1 and k
            o |= (lo < k) & (hi >= k)  # a session-counted window crosses the hole
            if h.cell.clock in ("month_end", "quarter_end") and cal.days[k - 1].month == x.month:
                o |= sp.d == k - 1  # month-end placed before a missing last session
        return o

    hm = {
        y: [
            (h.cell.key, int((hole_mask(h) & h.test).sum()))
            for h in hs
            if (hole_mask(h) & h.test).any()
        ]
        for y, hs in held.items()
    }
    out["held_events_misdated_by_holes"] = {y: v for y, v in hm.items() if v}
    out["drop_misdated_by_holes"] = {
        p: stats(book(held, bases_l, cal, slots, mask_fn=hole_mask)[0], cal, ys)
        for p, ys in per.items()
    }

    # 4. desk cost at each netted order's actual size (not the 3k rate)
    desk = F.desk_cost.load()

    def size_cost(bi, base, q, sess, time):
        if base.name == "PACK":
            return q * base.side[sess]
        m = desk[base.name]
        per_bp = np.array([m.order_cost_bp(3.0 * x, extrapolate=True) for x in q])
        return q * per_bp

    net_s, _, c_s = book(held, bases_l, cal, slots, cost_fn=size_cost)
    out["cost_at_actual_order_size"] = {p: stats(net_s, cal, ys) for p, ys in per.items()}
    sel = np.isin(cal.year, list(years))
    out["cost_ratio_actual_size_vs_3k"] = round(float(c_s[sel].sum() / c0[sel].sum()), 3)
    out["cost_share_of_gross"] = round(float(c0[sel].sum() / g0[sel].sum()), 3)

    # 5. extra slippage on release-adjacent orders (not at a 15:00 mark): h ticks per order
    tm = F.load_treasury_marks(cfg)
    tick_bp = {}
    for r in F.TREASURY:
        rows = tm.loc[tm["root"].eq(r)]
        idx = rows["session_date"].map(cal.pos)
        ok = idx.notna().to_numpy()
        arr = np.full(cal.n, np.nan)
        arr[idx.to_numpy()[ok].astype(np.int64)] = (
            TICK_PTS[r] * 100.0 / rows["dv01_bp"].to_numpy(dtype=float)[ok]
        )
        tick_bp[r] = pd.Series(arr).ffill().bfill().to_numpy()
    for h_ticks in (0.25, 0.5, 1.0):

        def slip(bi, base, q, sess, time, h_ticks=h_ticks):
            c = q * base.side[sess]
            if base.name == "PACK":
                return c
            off = (time % F.DAY) != F.MARK_MIN
            return c + off * q * h_ticks * tick_bp[base.name][sess]

        net_h, _, _ = book(held, bases_l, cal, slots, cost_fn=slip)
        out[f"release_minute_slippage_{h_ticks}_tick"] = {
            p: stats(net_h, cal, ys) for p, ys in per.items()
        }

    # 6. constant risk scale across years (weight 1/sd, no per-year r): sizing-fork sensitivity
    held_c = {y: [replace(h, weight=1.0 / h.sd) for h in hs] for y, hs in held.items()}
    out["constant_scale_1_over_sd"] = {
        p: stats(book(held_c, bases_l, cal, slots)[0], cal, ys) for p, ys in per.items()
    }

    name = "redteam_postpass.json" if cfg.post_pass else "redteam_2013_2024.json"
    (HERE / name).write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
