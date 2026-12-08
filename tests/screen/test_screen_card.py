import json

import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.screen import run_card, treasury
from ustalpha.screen.reference import eom_last3

pytestmark = pytest.mark.skipif(
    not (DATA_DIR / "panels" / "rates_1m").is_dir()
    or not (DATA_DIR / "private" / "execution_cost_desk.toml").is_file(),
    reason="local data tree or desk cost table absent",
)


def test_eom_proxy_end_to_end_on_both_windows():
    r = run_card(eom_last3, {"ZN": treasury("ZN")}, "TEST-1/H1/eom3")
    dev, val = r.dev.verdict, r.val.verdict
    assert dev.trades > 95
    assert val.trades > 40
    assert dev.nw_t_net > 2.5  # the book ledger's EOM-1 H1 has development NW t 3.79
    assert dev.corr_eom1_booked > 0.9  # same month-end trades as the ledger's sleeve
    assert r.admission is not None
    names = {c.name for c in r.admission.checks}
    assert "corr_eom1_lt_0.3" in names
    assert r.admission.book_candidate is False
    rows = r.trial_rows()
    assert {row["sample"] for row in rows} == {"development", "validation"}
    json.dumps(r.to_json(), allow_nan=False)
    assert pd.Index(r.val.simulation.daily.index).max() <= pd.Timestamp("2022-12-31").date()
