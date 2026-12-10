"""Independent per-event recomputation of two held cells (2013-2024 data only).

ppi/W2/UB: entry = UB 15:00 mark on D-1 (tm.mark_px of the contract held into D), exit = last
close of a bar starting 07:30-08:28 New York on D of the same contract, read straight from the
rates_1m panel with pandas (not the frozen SQL); bp via the previous session's GSW DV01.
month_end/W1/ZF: sum of tm.long_ret_bp over the two returns into ME-2 and ME-1.
Prints only the count compared and the largest absolute difference (bp).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redteam as R

F = R.F
cfg = F.make_config(None, post_pass=False)
inp = F.load_inputs(cfg)
cal, slots = inp.cal, inp.slots
cells = {c.key: c for c in F.build_cells(inp.clocks, inp.bases, cal.n, slots)}
tm = F.load_treasury_marks(cfg)

# ppi/W2/UB
c = cells["ppi/W2/UB"]
ub = tm.loc[tm.root.eq("UB")].set_index("session_date")
v = F.marks.store.latest_version("rates_1m", F.DATA_DIR)
panel = pd.read_parquet(
    F.DATA_DIR / "panels" / "rates_1m" / str(v) / "root=UB",
    columns=["session_date", "instrument_id", "ts", "close"],
)
panel["ts"] = pd.to_datetime(panel["ts"], utc=True).dt.tz_convert("America/New_York")
panel["session_date"] = pd.to_datetime(panel["session_date"]).dt.date
panel = panel.loc[panel.ts.dt.date == panel.session_date]
m = panel.ts.dt.hour * 60 + panel.ts.dt.minute
diffs = []
for k in np.flatnonzero(c.valid):
    d = cal.days[c.sp.d[k]]
    if d.year > 2024:
        continue
    row = ub.loc[d]
    t = F.Slots.array.fget(slots)[c.sp.slot[k]]
    sub = panel.loc[
        (panel.session_date == d)
        & (panel.instrument_id == row.instrument_id)
        & (m >= t - 60)
        & (m <= t - 2)
    ]
    if sub.empty:
        continue
    px = sub.sort_values("ts").close.iloc[-1]
    prev_dv01 = ub["dv01_bp"].shift(1).loc[d]
    g = (px - row.prev_px) * 100.0 / prev_dv01
    diffs.append(abs(g - c.gross[k]))
print("ppi/W2/UB events compared", len(diffs), "max abs diff bp", float(np.max(diffs)))

# month_end/W1/ZF
c = cells["month_end/W1/ZF"]
zf = tm.loc[tm.root.eq("ZF")].set_index("session_date")["long_ret_bp"]
diffs = []
for k in np.flatnonzero(c.valid):
    a, b = c.sp.a[k], c.sp.b[k]
    g = sum(zf.get(cal.days[j], np.nan) for j in range(a + 1, b + 1))
    diffs.append(abs(g - c.gross[k]))
print("month_end/W1/ZF events compared", len(diffs), "max abs diff bp", float(np.nanmax(diffs)))
