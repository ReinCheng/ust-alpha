"""PAT-2 part L1 (bounce at a level) and L2 (move after a crossing), Osler-style, screener F.

Events are found on one-minute bars inside each session (rulings 7-11 of ``REPORT.md``): a touch
is a minute whose low (high) comes within one tick of a level the previous close was above
(below); a crossing is a close at least one tick beyond a level the previous close was at or
behind. Outcomes use closes 15-120 minutes after the event minute's close, inside the session.
Each level (real or random) is evaluated once per price per session, with a 30-minute refractory
period. Nothing here reads data after an event except its own outcome.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final

import data_f
import numpy as np
import numpy.typing as npt
import pandas as pd

type I64 = npt.NDArray[np.int64]
type F64 = npt.NDArray[np.float64]
type B = npt.NDArray[np.bool_]

TYPES: Final = (*data_f.PRIOR_TYPES, *data_f.ON_TYPES, "R_HANDLE", "R_HALF")
BIT: Final[dict[str, int]] = {t: 1 << i for i, t in enumerate(TYPES)}
RANDOM_BIT: Final = 1 << len(TYPES)
GROUPS: Final[dict[str, int]] = {
    **BIT,
    "ROUND": BIT["R_HANDLE"] | BIT["R_HALF"],
    "PRIOR": sum(BIT[t] for t in (*data_f.PRIOR_TYPES, *data_f.ON_TYPES)),
    "ALL": sum(BIT.values()),
}
H_BOUNCE: Final = (15, 30)
H_CROSS: Final = (15, 30, 60, 120)
EV_LO: Final = 860  # first event minute starts 08:20, closes 08:21
EV_HI: Final = 1229  # last event minute starts 14:29, closes 14:30
REFRACTORY: Final = 30
N_RANDOM: Final = 50
SEED: Final = 20261208
ROOT_CODE: Final[dict[str, int]] = {"ZN": 1, "ZF": 2, "ZB": 3}


@dataclass(frozen=True, slots=True, kw_only=True)
class Events:
    """Event records of one kind (touch or cross); one row per (level price, event minute)."""

    sess: I64
    mask: I64  # type bits; RANDOM_BIT for random levels
    quiet: B  # event close time outside the quiet-variant windows
    out: F64  # (n, horizons): bounce indicator, or signed move in yield bp
    out_ticks: F64  # (n, horizons): signed move in ticks (crossings), or the bounce indicator
    absmove: F64  # (n, horizons): absolute move in yield bp (crossings), zeros for touches


def session_levels(row: pd.Series, tpp: int, lo: int, hi: int) -> dict[int, int]:
    """Real level prices (ticks) -> type bits for one session, round lines inside ``[lo, hi]``."""
    lv: dict[int, int] = {}
    for t in (*data_f.PRIOR_TYPES, *data_f.ON_TYPES):
        v = row[t]
        if np.isfinite(v):
            lv[int(v)] = lv.get(int(v), 0) | BIT[t]
    half = tpp // 2
    for p in range((lo // half) * half, hi + half + 1, half):
        if lo - 1 <= p <= hi + 1:
            b = BIT["R_HANDLE"] if p % tpp == 0 else BIT["R_HALF"]
            lv[p] = lv.get(p, 0) | b
    return lv


def random_levels(root: str, day: date, glx_lo: float, glx_hi: float) -> I64:
    """Unique random level prices (ticks) for a session from its prior Globex range (ruling 11)."""
    w = glx_hi - glx_lo
    a = int(np.floor(glx_lo - 0.5 * w))
    b = int(np.ceil(glx_hi + 0.5 * w))
    rng = np.random.default_rng([SEED, ROOT_CODE[root], day.toordinal()])
    return np.unique(rng.integers(a, b + 1, N_RANDOM)).astype(np.int64)


def _refractory(cand: B, t: I64) -> I64:
    """Indices of kept events: candidates at least ``REFRACTORY`` minutes after the last kept."""
    idx = np.flatnonzero(cand)
    keep: list[int] = []
    last = -(10**9)
    for i in idx:
        if t[i] >= last + REFRACTORY:
            keep.append(int(i))
            last = int(t[i])
    return np.asarray(keep, dtype=np.int64)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Day:
    prev: I64
    lo: I64
    hi: I64
    c: I64
    t: I64  # event minute offsets
    quiet: B
    close_at: dict[int, I64]  # horizon -> close (ticks) at event close + h


def _day(m: data_f.Minutes, s: int, blocked: Sequence[tuple[int, int]]) -> _Day | None:
    a, b = m.bounds[s]
    off = m.off[a:b]
    c = m.c[a:b]
    ev = np.flatnonzero((off >= EV_LO) & (off <= EV_HI))
    ev = ev[ev >= 1]
    if len(ev) == 0:
        return None
    close_t = off[ev] + 1
    quiet = np.ones(len(ev), dtype=bool)
    for w0, w1 in blocked:
        quiet &= ~((close_t >= w0) & (close_t < w1))
    close_at = {}
    for h in sorted({*H_BOUNCE, *H_CROSS}):
        j = np.searchsorted(off, off[ev] + h, side="right") - 1  # minute ending <= close + h
        close_at[h] = c[j]
    return _Day(
        prev=c[ev - 1],
        lo=m.lo[a:b][ev],
        hi=m.h[a:b][ev],
        c=c[ev],
        t=off[ev],
        quiet=quiet,
        close_at=close_at,
    )


def _touch_rows(d: _Day, levels: I64) -> tuple[I64, I64, F64]:
    """(level column, event row, bounce matrix (n, 2)) for all levels of a session."""
    cols, rows, outs = [], [], []
    for k, lv in enumerate(levels):
        side = np.sign(d.prev - lv)
        cand = ((side > 0) & (d.lo <= lv + 1)) | ((side < 0) & (d.hi >= lv - 1))
        keep = _refractory(cand, d.t)
        if not len(keep):
            continue
        sd = side[keep]
        o = np.stack(
            [(sd * (d.close_at[h][keep] - lv) >= 0).astype(float) for h in H_BOUNCE], axis=1
        )
        cols.append(np.full(len(keep), k))
        rows.append(keep)
        outs.append(o)
    if not cols:
        return np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros((0, len(H_BOUNCE)))
    return np.concatenate(cols), np.concatenate(rows), np.concatenate(outs)


def _cross_rows(d: _Day, levels: I64, dur: float) -> tuple[I64, I64, F64, F64, F64]:
    """(level column, event row, move bp, move ticks, |move| bp) for all levels of a session."""
    cols, rows, bp, tk, ab = [], [], [], [], []
    for k, lv in enumerate(levels):
        up = (d.prev <= lv) & (d.c >= lv + 1)
        dn = (d.prev >= lv) & (d.c <= lv - 1)
        keep = _refractory(up | dn, d.t)
        if not len(keep):
            continue
        sd = np.where(up[keep], 1, -1)
        c0 = d.c[keep].astype(float)
        mv_t = np.stack([sd * (d.close_at[h][keep] - c0) for h in H_CROSS], axis=1)
        mv_bp = np.stack([(d.close_at[h][keep] / c0 - 1.0) * 1e4 / dur for h in H_CROSS], axis=1)
        cols.append(np.full(len(keep), k))
        rows.append(keep)
        bp.append(mv_bp * sd[:, None])
        tk.append(mv_t)
        ab.append(np.abs(mv_bp))
    if not cols:
        z = np.zeros((0, len(H_CROSS)))
        return np.zeros(0, np.int64), np.zeros(0, np.int64), z, z, z
    return (
        np.concatenate(cols),
        np.concatenate(rows),
        np.concatenate(bp),
        np.concatenate(tk),
        np.concatenate(ab),
    )


def find_events(
    m: data_f.Minutes,
    table: pd.DataFrame,
    sessions: Sequence[int],
    fomc: dict[date, int],
    auctions: frozenset[date],
) -> tuple[Events, Events]:
    """Touch and crossing events of real and random levels in the given session indices.

    Sessions without a prior Globex range (first session of a contract) are skipped (ruling 4).
    """
    tpp = data_f.TICKS_PER_POINT[m.root]
    dur = data_f.DURATION[m.root]
    acc: dict[str, list[npt.NDArray[np.generic]]] = {
        k: [] for k in ("ts", "tm", "tq", "to", "cs", "cm", "cq", "cb", "ct", "ca")
    }
    for s in sessions:
        row = table.iloc[s]
        if not (np.isfinite(row["PGLX_H"]) and np.isfinite(row["PGLX_L"])):
            continue
        d = _day(m, s, data_f.blocked_offs(m.dates[s], fomc, auctions))
        if d is None:
            continue
        real = session_levels(row, tpp, int(d.lo.min()), int(d.hi.max()))
        prices = np.array(list(real), dtype=np.int64)
        masks = np.array([real[p] for p in prices], dtype=np.int64)
        rnd = random_levels(m.root, m.dates[s], row["PGLX_L"], row["PGLX_H"])
        lv = np.concatenate([prices, rnd])
        mk = np.concatenate([masks, np.full(len(rnd), RANDOM_BIT, dtype=np.int64)])
        col, r, o = _touch_rows(d, lv)
        acc["ts"].append(np.full(len(col), s))
        acc["tm"].append(mk[col])
        acc["tq"].append(d.quiet[r])
        acc["to"].append(o)
        col, r, bp, tk, ab = _cross_rows(d, lv, dur)
        acc["cs"].append(np.full(len(col), s))
        acc["cm"].append(mk[col])
        acc["cq"].append(d.quiet[r])
        acc["cb"].append(bp)
        acc["ct"].append(tk)
        acc["ca"].append(ab)
    cat = {k: np.concatenate(v) if v else np.zeros(0) for k, v in acc.items()}
    touches = Events(
        sess=cat["ts"].astype(np.int64),
        mask=cat["tm"].astype(np.int64),
        quiet=cat["tq"].astype(bool),
        out=cat["to"].astype(float),
        out_ticks=cat["to"].astype(float),
        absmove=np.zeros_like(cat["to"]),
    )
    crosses = Events(
        sess=cat["cs"].astype(np.int64),
        mask=cat["cm"].astype(np.int64),
        quiet=cat["cq"].astype(bool),
        out=cat["cb"].astype(float),
        out_ticks=cat["ct"].astype(float),
        absmove=cat["ca"].astype(float),
    )
    return touches, crosses


def compare(
    ev: Events,
    group_bits: int,
    sessions: Sequence[int],
    dates: Sequence[date],
    boot_idx: I64,
    *,
    quiet_only: bool = False,
    which: str = "out",
) -> list[dict[str, float]]:
    """Level-group mean minus random-level mean per horizon, with a session-bootstrap SE.

    Args:
        ev: touch or crossing events.
        group_bits: type bits of the group (a row counts once if any bit matches).
        sessions: session indices of the sample (rows of ``boot_idx`` resample their positions).
        dates: session dates of the whole ``Minutes`` (for the month-by-month view).
        boot_idx: (draws, len(sessions)) stationary-bootstrap positions.
        quiet_only: keep only events outside the quiet-variant windows.
        which: ``"out"`` (bounce or signed bp), ``"out_ticks"`` or ``"absmove"``.

    Returns:
        One dict per horizon: n, level mean, random mean, excess, se, z, share of months positive.
    """
    arr = getattr(ev, which)
    pos = np.full(len(dates), -1, dtype=np.int64)
    pos[np.asarray(sessions, dtype=np.int64)] = np.arange(len(sessions))
    in_s = pos[ev.sess] >= 0
    base = in_s & (ev.quiet if quiet_only else True)
    real = base & ((ev.mask & group_bits) != 0)
    rnd = base & ((ev.mask & RANDOM_BIT) != 0)
    sess_pos = np.where(in_s, pos[ev.sess], 0)
    months = np.array([dates[s].year * 12 + dates[s].month for s in sessions])
    out = []
    for h in range(arr.shape[1]):
        v = arr[:, h]
        n = len(sessions)
        nr = np.bincount(sess_pos[real], minlength=n).astype(float)
        sr = np.bincount(sess_pos[real], weights=v[real], minlength=n)
        nq = np.bincount(sess_pos[rnd], minlength=n).astype(float)
        sq = np.bincount(sess_pos[rnd], weights=v[rnd], minlength=n)
        out.append(_stat(nr, sr, nq, sq, idx=boot_idx, months=months))
    return out


def _stat(nr: F64, sr: F64, nq: F64, sq: F64, *, idx: I64, months: I64) -> dict[str, float]:
    n_r, n_q = nr.sum(), nq.sum()
    if n_r == 0 or n_q == 0:
        return {"n": float(n_r), "n_random": float(n_q)}
    lvl, ran = sr.sum() / n_r, sq.sum() / n_q
    with np.errstate(invalid="ignore", divide="ignore"):
        b = sr[idx].sum(1) / nr[idx].sum(1) - sq[idx].sum(1) / nq[idx].sum(1)
    se = float(np.nanstd(b, ddof=1))
    mdf = pd.DataFrame({"m": months, "nr": nr, "sr": sr, "nq": nq, "sq": sq}).groupby("m").sum()
    mdf = mdf.loc[(mdf["nr"] > 0) & (mdf["nq"] > 0)]
    ex_m = mdf["sr"] / mdf["nr"] - mdf["sq"] / mdf["nq"]
    ex = lvl - ran
    return {
        "n": float(n_r),
        "n_random": float(n_q),
        "level": float(lvl),
        "random": float(ran),
        "excess": float(ex),
        "se": se,
        "z": float(ex / se) if se > 0 else float("nan"),
        "months": float(len(ex_m)),
        "months_positive": float((ex_m > 0).mean()) if len(ex_m) else float("nan"),
    }
