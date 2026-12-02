"""Scratch: where are the windows without any flow row (deleted after use)."""

import sys

import numpy as np

sys.path.insert(0, "research/signals/OFI-1/audit")
import audit as a

days = a.trading_days()
for r in ("ZF", "ZT"):
    fl = a.flow_grid(r, days, "tick")
    x = a.window_flow(fl)
    empty = ~np.isfinite(x)
    per_day = empty.sum(axis=1)
    idx = np.flatnonzero(per_day)
    print(r, "days with empty windows", len(idx))
    for i in idx[np.argsort(-per_day[idx])][:12]:
        cl = a.CLOCKS[empty[i]]
        print(
            " ",
            days["date"].iloc[i].date(),
            per_day[i],
            "first",
            cl.min() + 420,
            "last",
            cl.max() + 420,
            "bars in day 08:25-15:05",
            int(fl.has[i, 85:486].sum()),
        )
pr = a.price_grid("ZF", days)
i = (
    int(np.flatnonzero(days["date"] == "2020-02-28")[0])
    if (days["date"] == "2020-02-28").any()
    else -1
)
print(
    "ZF bars per day around 2020-02",
    [(str(days["date"].iloc[j].date()), int(pr.has[j, 85:486].sum())) for j in range(i - 5, i + 4)],
)
