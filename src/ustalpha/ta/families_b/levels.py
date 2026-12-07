"""Session levels for the S rules: RTH and overnight ranges, value area, session VWAP.

Every level of a session is built from that session's one-minute bars; a rule reads the levels of
the *prior* session (completed) or the parts of the current session that are complete when it
reads them (the overnight range is complete at 08:20, the opening range at its end, the VWAP up to
the bar close).
"""

import numpy as np
import pandas as pd

from ustalpha.ta.families_b._core import FloatArray, overnight_mask, rth_mask

VALUE_AREA_SHARE = 0.70


def value_area(
    low: FloatArray,
    high: FloatArray,
    volume: FloatArray,
    tick: float,
    share: float = VALUE_AREA_SHARE,
) -> tuple[float, float]:
    """Market Profile value area (VAL, VAH) of one session from its one-minute bars.

    Each minute's volume is spread evenly over the ticks from its low to its high (tick
    resolution). The area starts at the point of control (the tick with the most volume; the
    lowest such tick on a tie) and grows one tick at a time towards the side whose next tick holds
    more volume (both sides on a tie), until it holds at least ``share`` of the session volume.
    Returns NaNs when the session has no volume.
    """
    if len(low) == 0 or float(np.nansum(volume)) <= 0:
        return float("nan"), float("nan")
    lo = np.rint(low / tick).astype(np.int64)
    hi = np.rint(high / tick).astype(np.int64)
    base = int(lo.min())
    n = int(hi.max()) - base + 1
    width = hi - lo + 1
    per_tick = volume / width
    diff = np.zeros(n + 1)
    np.add.at(diff, lo - base, per_tick)
    np.add.at(diff, hi - base + 1, -per_tick)
    profile = np.cumsum(diff)[:n]
    total = float(profile.sum())
    a = b = int(np.argmax(profile))
    held = float(profile[a])
    while held < share * total - 1e-9 * total:
        below = profile[a - 1] if a > 0 else -1.0
        above = profile[b + 1] if b < n - 1 else -1.0
        if above >= below:
            b += 1
            held += float(profile[b])
        if below >= above and a > 0:
            a -= 1
            held += float(profile[a])
    return (base + a) * tick, (base + b) * tick


def session_table(minutes: pd.DataFrame, tick: float | None) -> pd.DataFrame:
    """Per-session levels from one-minute bars (index = session date).

    Columns: ``rth_open, rth_high, rth_low, rth_close`` (RTH 08:20-15:00; close = the 15:00
    settle-time close), ``on_high, on_low`` (overnight 18:00-08:19), ``val, vah`` (RTH value area),
    and ``p_*`` copies of the RTH levels of the prior session that has RTH bars. With
    ``tick=None`` the value area is skipped (NaN).
    """
    rth = minutes.loc[rth_mask(minutes, 1)]
    on = minutes.loc[overnight_mask(minutes)]
    g = rth.groupby("session_date", sort=True)
    table = pd.DataFrame(
        {
            "rth_open": g["open"].first(),
            "rth_high": g["high"].max(),
            "rth_low": g["low"].min(),
            "rth_close": g["close"].last(),
        }
    )
    va = {
        sd: (float("nan"), float("nan"))
        if tick is None
        else value_area(
            grp["low"].to_numpy(float),
            grp["high"].to_numpy(float),
            grp["volume"].to_numpy(float),
            tick,
        )
        for sd, grp in g
    }
    table = table.assign(
        val=pd.Series({k: v[0] for k, v in va.items()}, dtype=float),
        vah=pd.Series({k: v[1] for k, v in va.items()}, dtype=float),
    )
    og = on.groupby("session_date", sort=True)
    sessions = sorted(set(minutes["session_date"]))
    table = table.reindex(sessions).assign(
        on_high=og["high"].max().reindex(sessions), on_low=og["low"].min().reindex(sessions)
    )
    done = table.dropna(subset=["rth_close"])
    # the prior levels of a session with RTH bars are those of the last earlier session with RTH
    prior = done[["rth_open", "rth_high", "rth_low", "rth_close", "val", "vah"]].shift(1)
    prior.columns = [f"p_{c}" for c in prior.columns]
    return table.join(prior)


def session_vwap(minutes: pd.DataFrame) -> pd.DataFrame:
    """Session VWAP from 08:20 and its volume-weighted sd at each RTH one-minute close.

    Uses the typical price (H + L + C) / 3 of each one-minute bar; ``sd`` is the volume-weighted
    standard deviation of those prices about the VWAP. Index = one-minute close time.
    """
    rth = minutes.loc[rth_mask(minutes, 1)]
    p = (rth["high"] + rth["low"] + rth["close"]) / 3.0
    v = rth["volume"].astype(float)
    key = rth["session_date"]
    cv = v.groupby(key).cumsum()
    cpv = (p * v).groupby(key).cumsum()
    cp2v = (p * p * v).groupby(key).cumsum()
    with np.errstate(divide="ignore", invalid="ignore"):
        vwap = cpv / cv
        var = (cp2v / cv - vwap * vwap).clip(lower=0.0)
    return pd.DataFrame(
        {"vwap": vwap.where(cv > 0), "sd": np.sqrt(var).where(cv > 0), "session_date": key}
    )
