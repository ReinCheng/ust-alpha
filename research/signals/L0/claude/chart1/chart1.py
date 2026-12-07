"""L0 screen, lane B (Claude): CHART-1, chart images read by a convolutional network.

Card and fixed rules: ``research/signals/L0/batch_2026-12-07_ta3.md`` (sections "Data and clock",
"Card B", "What is reported"). Method: Jiang, Kelly and Xiu, "(Re-)Imag(in)ing Price Trends",
Journal of Finance 78(6), 2023. Data layer, clock and image format: ``chart1_data.py``.

Run (PyTorch is not a project dependency; a throwaway overlay leaves pyproject and uv.lock as they
are)::

    USTALPHA_DATA_DIR=<repo>/data/studies/l0b10 CHART1_CACHE=<scratch dir> \
        uv run --locked --with torch python research/signals/L0/claude/chart1/chart1.py

Writes ``results.json``, ``trials.jsonl`` and ``impulse_zn.png`` (a statistic, not a price chart)
next to this file. ``CHART1_CACHE`` (optional, outside the repository) keeps each fitted seed's
probabilities so a rerun skips finished fits; the cached numbers are the ones a fresh fit gives
(the run refits one seed and checks it bit for bit).

Readings fixed before any result (the card leaves them open):

- **Sample unit.** One image per (root, session) of the root's front chain (six roots pooled);
  "contract" in the card is read as the root's continuous front series built from same-contract
  returns, so a 20-day window never mixes two contracts' price levels.
- **Labels.** y = 1 if the sum of the next 5 (20) per-interval P&Ls from the fill of session i is
  > 0 (yield bp, held contract h, rolls at the fill of the session before the switch).
- **Walk-forward.** Test year Y in 2014..2018; training rows: session year < Y and label end
  (fill of session i+H) before Y (purge). Early stopping: the chronologically last 20% of the
  training rows are validation; fit rows must end their label before the first validation date.
- **Network.** JKX's 20-day CNN: three blocks of conv 5x3 (64, 128, 256 channels; the first with
  stride (3, 1), dilation (2, 1), padding (12, 1); then padding (2, 1)), batch norm, leaky ReLU
  0.01, max pool (2, 1); dropout 0.5 and a linear layer to two classes (708,866 weights, as JKX's
  I20). Xavier-uniform weights, zero biases, Adam lr 1e-5, batch 128, cross-entropy, stop after 2
  epochs without a lower validation loss (at most ``MAX_EPOCHS``), best epoch kept. Ensemble = mean
  probability of 5 seeds (0..4). Intraday: the same three blocks on 64 x 180 images, 1 seed.
- **Benchmark (B).** The identical pipeline (same rows, labels, walk-forward, optimiser, early
  stopping, dropout, ensemble) with an MLP 40-64-64-2 (batch norm, leaky ReLU) on the vector of the
  last 20 close-to-close returns (divided by their sd) and volumes (divided by their maximum).
  Also a logistic regression on the same vector (scikit-learn, C = 1), reported.
- **IC.** Spearman correlation of the out-of-sample probability with the realised 5-session P&L.
  The pass criterion compares ZN's IC (the trading contract) with the benchmark's ZN IC; the pooled
  IC is reported. t of an IC uses n / H effective observations.
- **Threshold m.** The 70th percentile of |p - 0.5| of the ensemble's in-sample probabilities on
  the root's own training rows (pooled rows if the root has fewer than 100, i.e. TN in 2016-17).
- **H1 trade.** Each session i of 2014-2018 with a probability opens a 1/5-unit tranche (long if
  p > 0.5 + m, short if p < 0.5 - m) from the fill of i to the fill of i+5; a tranche whose exit
  would fall after 2018-12-31 is not opened. A trade = one tranche read per unit. Costs per tranche:
  2 desk orders at USD 3k DV01 plus 2 per roll inside the hold (no netting across tranches; netting
  is a reported variant). Daily net series = sum of tranches / 5 per interval (entry order booked
  on the entry interval, exit order on the last, roll orders on the roll interval), NW t lag 10,
  the decision statistic. Sub-periods by interval year: 2014-15, 2016-17, 2018.
- **Stress cost.** One tick + USD 2.50 per contract per round trip (rolls count a round trip).
- **Learning-rate sensitivity (reported only, declared after the first fits showed early stopping
  at epoch 1-3 and before any out-of-sample statistic was read).** JKX's lr 1e-5 was set for
  hundreds of thousands of images; on about 5-10 thousand the network stops almost untrained. The
  same pipeline at lr 1e-4 (images and benchmark) shows whether that changes the reading.
"""

import hashlib
import importlib.util
import json
import math
import os
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from torch import nn

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost


def _load_data_module() -> ModuleType:
    path = Path(__file__).with_name("chart1_data.py")
    spec = importlib.util.spec_from_file_location("chart1_data", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


CD: Final = _load_data_module()

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261207"
SAMPLE: Final = "development"
COST_ID: Final = "desk-v1"
DECISION_K: Final = 3.0
TEST_YEARS: Final = (2014, 2015, 2016, 2017, 2018)
SUBPERIODS: Final = {"2014-15": (2014, 2015), "2016-17": (2016, 2017), "2018": (2018, 2018)}
REGIMES: Final = {"2014-15": (2014, 2015), "2016-18": (2016, 2018)}
SEEDS: Final = (0, 1, 2, 3, 4)
INTRA_SEEDS: Final = (0,)  # subsampled: one seed (run time under machine memory load)
HOLD: Final = 5
LONG_H: Final = 20
BATCH: Final = 128
LR: Final = 1e-5
LR_SENSITIVITY: Final = 1e-4  # reported variant only
PATIENCE: Final = 2
MAX_EPOCHS: Final = 60
VAL_SHARE: Final = 0.2
M_QUANTILE: Final = 0.70
M_MIN_ROWS: Final = 100
NW_LAG_DAILY: Final = 10
NW_LAG_TRADE: Final = 4
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
IMPULSE: Final = (-20, 10)
CACHE: Final = Path(os.environ["CHART1_CACHE"]) if os.environ.get("CHART1_CACHE") else None


def log(msg: str) -> None:
    """Progress line on stderr (scripts only; not library code)."""
    sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
    sys.stderr.flush()


# ---------------------------------------------------------------------------------------------
# Data assembly
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Pooled sample rows of one input kind (daily or intraday), aligned arrays."""

    x_img: npt.NDArray[np.uint8]
    x_vec: FloatArray
    root: npt.NDArray[np.str_]
    sess_idx: IntArray  # index into the root's chain
    day: IntArray  # session date as an ordinal
    year: IntArray
    fwd: Mapping[int, FloatArray]  # horizon -> realised P&L (bp per unit) from the fill
    end_day: Mapping[int, IntArray]  # horizon -> ordinal of the label's exit session


def build_panels(
    chains: Mapping[str, Any], bars: Mapping[str, pd.DataFrame]
) -> tuple[Panel, Panel]:
    """Daily (labels 5 and 20) and intraday (label 14:00 -> mark) panels pooled over the roots."""
    parts_d: list[dict[str, Any]] = []
    parts_i: list[dict[str, Any]] = []
    for root, ch in chains.items():
        n = len(ch.sessions)
        ords = np.asarray([d.toordinal() for d in ch.sessions], dtype=np.int64)
        fwd = {h: CD.forward_sum(ch.r_bp, h) for h in (HOLD, LONG_H)}
        end = {h: np.where(np.arange(n) + h < n, ords[np.minimum(np.arange(n) + h, n - 1)],
                           np.iinfo(np.int64).max) for h in (HOLD, LONG_H)}  # fmt: skip
        im, idx, vec = CD.daily_images(ch)
        parts_d.append({"img": im, "vec": vec, "root": np.full(len(idx), root), "idx": idx,
                        "day": ords[idx], "fwd": {h: f[idx] for h, f in fwd.items()},
                        "end": {h: e[idx] for h, e in end.items()}})  # fmt: skip
        ii, iidx, ivec = CD.intraday_images(bars[root], ch)
        parts_i.append({"img": ii, "vec": ivec, "root": np.full(len(iidx), root), "idx": iidx,
                        "day": ords[iidx], "fwd": {1: ch.r_intra_bp[iidx]},
                        "end": {1: ords[iidx]}})  # fmt: skip
        log(f"{root}: {n} sessions, {len(idx)} daily images, {len(iidx)} intraday images")

    def cat(parts: list[dict[str, Any]], hs: tuple[int, ...]) -> Panel:
        day = np.concatenate([p["day"] for p in parts])
        order = np.lexsort((np.concatenate([p["root"] for p in parts]), day))
        years = np.asarray([pd.Timestamp.fromordinal(int(d)).year for d in day], dtype=np.int64)
        return Panel(
            x_img=np.concatenate([p["img"] for p in parts])[order],
            x_vec=np.concatenate([p["vec"] for p in parts])[order],
            root=np.concatenate([p["root"] for p in parts])[order],
            sess_idx=np.concatenate([p["idx"] for p in parts])[order],
            day=day[order], year=years[order],
            fwd={h: np.concatenate([p["fwd"][h] for p in parts])[order] for h in hs},
            end_day={h: np.concatenate([p["end"][h] for p in parts])[order] for h in hs},
        )  # fmt: skip

    return cat(parts_d, (HOLD, LONG_H)), cat(parts_i, (1,))


# ---------------------------------------------------------------------------------------------
# Networks and the walk-forward
# ---------------------------------------------------------------------------------------------


def _block(c_in: int, c_out: int, *, first: bool) -> list[nn.Module]:
    conv = (nn.Conv2d(c_in, c_out, (5, 3), stride=(3, 1), dilation=(2, 1), padding=(12, 1))
            if first else nn.Conv2d(c_in, c_out, (5, 3), padding=(2, 1)))  # fmt: skip
    return [conv, nn.BatchNorm2d(c_out), nn.LeakyReLU(0.01), nn.MaxPool2d((2, 1))]


def cnn(width: int) -> nn.Module:
    """JKX 20-day CNN for 64 x ``width`` images (three blocks, dropout 0.5, two classes)."""
    body = nn.Sequential(*_block(1, 64, first=True), *_block(64, 128, first=False),
                         *_block(128, 256, first=False), nn.Flatten())  # fmt: skip
    with torch.no_grad():
        flat = int(body(torch.zeros(1, 1, CD.IMG_H, width)).shape[1])
    return nn.Sequential(body, nn.Dropout(0.5), nn.Linear(flat, 2))


def mlp(n_in: int) -> nn.Module:
    """Benchmark network on the lagged-return vector (same head: dropout 0.5, two classes)."""
    return nn.Sequential(nn.Linear(n_in, 64), nn.BatchNorm1d(64), nn.LeakyReLU(0.01),
                         nn.Linear(64, 64), nn.BatchNorm1d(64), nn.LeakyReLU(0.01),
                         nn.Dropout(0.5), nn.Linear(64, 2))  # fmt: skip


def _xavier(m: nn.Module) -> None:
    if isinstance(m, nn.Conv2d | nn.Linear):
        nn.init.xavier_uniform_(m.weight)
        if m.bias is not None:
            nn.init.zeros_(m.bias)


def device() -> torch.device:
    """MPS when available (checked deterministic run to run in ``main``), else CPU."""
    return torch.device("mps" if torch.backends.mps.is_available() else "cpu")


@dataclass(frozen=True, slots=True, kw_only=True)
class FitOut:
    """Probabilities of "up" for the test rows and the training rows of one fit."""

    p_test: FloatArray
    p_train: FloatArray
    epochs: int
    best_epoch: int
    capped: bool


def fit_one(
    make: Callable[[], nn.Module], x: torch.Tensor, y: npt.NDArray[np.int64], *,
    fit_rows: IntArray, val_rows: IntArray, pred_rows: IntArray, seed: int, lr: float = LR,
) -> tuple[FloatArray, int, int, bool]:  # fmt: skip
    """Train one seed with early stopping; probabilities for ``pred_rows`` from the best epoch."""
    dev = x.device
    torch.manual_seed(seed)
    net = make()
    net.apply(_xavier)
    net = net.to(dev)
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    gen = torch.Generator().manual_seed(seed)
    yt = torch.as_tensor(y, dtype=torch.long, device=dev)
    fit_t = torch.as_tensor(fit_rows, dtype=torch.long)
    val_t = torch.as_tensor(val_rows, dtype=torch.long, device=dev)
    loss_fn = nn.CrossEntropyLoss()

    def feed(rows: torch.Tensor) -> torch.Tensor:
        return x[rows].float()

    def evaluate(rows: torch.Tensor) -> tuple[float, torch.Tensor]:
        net.eval()
        with torch.no_grad():
            logits = torch.cat([net(feed(rows[k : k + 1024])) for k in range(0, len(rows), 1024)])
        return float(loss_fn(logits, yt[rows]).item()) if len(rows) else math.nan, logits

    best, best_state, best_ep, bad, ep = math.inf, None, 0, 0, 0
    while ep < MAX_EPOCHS and bad < PATIENCE:
        ep += 1
        net.train()
        perm = fit_t[torch.randperm(len(fit_t), generator=gen)].to(dev)
        for k in range(0, len(perm), BATCH):
            rows = perm[k : k + BATCH]
            if len(rows) < 2:
                continue
            opt.zero_grad()
            loss_fn(net(feed(rows)), yt[rows]).backward()
            opt.step()
        vl, _ = evaluate(val_t)
        if vl < best - 1e-12:
            best, best_ep, bad = vl, ep, 0
            best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
    if best_state is not None:
        net.load_state_dict(best_state)
    _, logits = evaluate(torch.as_tensor(pred_rows, dtype=torch.long, device=dev))
    p = torch.softmax(logits, dim=1)[:, 1].cpu().numpy().astype(np.float64)
    return p, ep, best_ep, bool(ep >= MAX_EPOCHS and bad < PATIENCE)


def split_rows(
    pan: Panel, h: int, test_year: int, mask: npt.NDArray[np.bool_]
) -> tuple[IntArray, IntArray, IntArray, IntArray]:
    """(fit, validation, all training-year, test) row indices of one walk-forward year."""
    y0 = pd.Timestamp(test_year, 1, 1).toordinal()
    lab_ok = np.isfinite(pan.fwd[h])
    train = np.flatnonzero(mask & (pan.year < test_year) & lab_ok & (pan.end_day[h] < y0))
    cut = int(np.sort(pan.day[train])[int(len(train) * (1 - VAL_SHARE))])
    fit = train[(pan.day[train] < cut) & (pan.end_day[h][train] < cut)]
    val = train[pan.day[train] >= cut]
    in_years = np.flatnonzero(mask & (pan.year < test_year))
    test = np.flatnonzero(mask & (pan.year == test_year))
    return fit, val, in_years, test


def walk_forward(
    name: str, pan: Panel, h: int, *, kind: str, mask: npt.NDArray[np.bool_],
    seeds: tuple[int, ...], dev: torch.device, lr: float = LR,
) -> dict[str, Any]:  # fmt: skip
    """Ensemble probabilities out of sample (and in-sample per test year) for one variant."""
    y = (pan.fwd[h] > 0).astype(np.int64)
    if kind == "cnn":
        x = torch.as_tensor(pan.x_img[:, None, :, :], device=dev)
        width = pan.x_img.shape[2]

        def make() -> nn.Module:
            return cnn(width)
    else:
        x = torch.as_tensor(pan.x_vec, dtype=torch.float32, device=dev)
        n_in = pan.x_vec.shape[1]

        def make() -> nn.Module:
            return mlp(n_in)

    p_oos = np.full(len(y), np.nan)
    p_in: dict[int, FloatArray] = {}
    fits: list[dict[str, Any]] = []
    for ty in TEST_YEARS:
        fit, val, in_years, test = split_rows(pan, h, ty, mask)
        pred = np.concatenate([test, in_years])
        ps = []
        for s in seeds:
            key = CACHE / f"{name}_{ty}_{s}.npz" if CACHE else None
            if key is not None and key.is_file():
                z = np.load(key)
                p, ep, bep, cap = z["p"], int(z["ep"]), int(z["bep"]), bool(z["cap"])
            else:
                t0 = time.time()
                p, ep, bep, cap = fit_one(make, x, y, fit_rows=fit, val_rows=val, pred_rows=pred,
                                          seed=s, lr=lr)  # fmt: skip
                log(f"{name} {ty} seed {s}: {ep} epochs (best {bep}), {time.time() - t0:.0f}s")
                if key is not None:
                    key.parent.mkdir(parents=True, exist_ok=True)
                    np.savez(key, p=p, ep=ep, bep=bep, cap=cap)
            ps.append(p)
            fits.append({"year": ty, "seed": s, "epochs": ep, "best_epoch": bep, "capped": cap,
                         "fit_rows": len(fit), "val_rows": len(val)})  # fmt: skip
        pm = np.mean(ps, axis=0)
        p_oos[test] = pm[: len(test)]
        full = np.full(len(y), np.nan)
        full[in_years] = pm[len(test) :]
        p_in[ty] = full
    return {"p_oos": p_oos, "p_in": p_in, "fits": fits}


def logistic_walk_forward(pan: Panel, h: int, mask: npt.NDArray[np.bool_]) -> FloatArray:
    """Logistic regression (C = 1) on the benchmark vector, same walk-forward rows (fit + val)."""
    y = (pan.fwd[h] > 0).astype(np.int64)
    out = np.full(len(y), np.nan)
    for ty in TEST_YEARS:
        fit, val, _, test = split_rows(pan, h, ty, mask)
        tr = np.concatenate([fit, val])
        lr = LogisticRegression(C=1.0, max_iter=2000).fit(pan.x_vec[tr], y[tr])
        out[test] = lr.predict_proba(pan.x_vec[test])[:, 1]
    return out


# ---------------------------------------------------------------------------------------------
# Classification statistics
# ---------------------------------------------------------------------------------------------


def class_stats(p: FloatArray, fwd: FloatArray, years: IntArray, h: int) -> dict[str, Any]:
    """Accuracy, ICs and their overlap-adjusted t, by year too, on rows with p and a label."""
    ok = np.isfinite(p) & np.isfinite(fwd)
    p, fwd, years = p[ok], fwd[ok], years[ok]
    n = len(p)
    if n < 10:
        return {"n": n}
    up = fwd > 0
    acc = float(np.mean((p > 0.5) == up))
    ic = CD.spearman(p, fwd)
    n_eff = n / h
    out: dict[str, Any] = {
        "n": n, "n_eff": n_eff, "share_up": float(up.mean()),
        "share_pred_up": float((p > 0.5).mean()), "accuracy": acc,
        "accuracy_t_vs_half": (acc - 0.5) / math.sqrt(0.25 / n_eff),
        "accuracy_majority_class": float(max(up.mean(), 1 - up.mean())),
        "ic_spearman": ic, "ic_pearson": CD.pearson(p, fwd),
        "ic_t": ic * math.sqrt(max(n_eff - 2, 1)) / math.sqrt(max(1 - ic**2, 1e-12)),
        "p_mean": float(p.mean()), "p_sd": float(p.std()),
    }  # fmt: skip
    out["by_year"] = {
        str(yv): {"n": int((years == yv).sum()),
                  "accuracy": float(np.mean((p[years == yv] > 0.5) == up[years == yv])),
                  "ic_spearman": CD.spearman(p[years == yv], fwd[years == yv])}
        for yv in TEST_YEARS if (years == yv).sum() >= 10
    }  # fmt: skip
    return out


# ---------------------------------------------------------------------------------------------
# H1 trade rule
# ---------------------------------------------------------------------------------------------


def thresholds(
    pan: Panel, wf: Mapping[str, Any], root: str, mask: npt.NDArray[np.bool_]
) -> dict[int, float]:
    """Threshold m per test year: 70th percentile of |p - 0.5| on the root's training-year rows."""
    out: dict[int, float] = {}
    for ty in TEST_YEARS:
        pin = wf["p_in"][ty]
        own = mask & (pan.root == root) & np.isfinite(pin)
        rows = own if own.sum() >= M_MIN_ROWS else (mask & np.isfinite(pin))
        out[ty] = float(np.quantile(np.abs(pin[rows] - 0.5), M_QUANTILE))
    return out


def positions(
    ch: Any, pan: Panel, p_oos: FloatArray, m: Mapping[int, float], root: str
) -> FloatArray:
    """Signal s_i in {-1, 0, 1} on the root's calendar (0 where no out-of-sample probability)."""
    n = len(ch.sessions)
    s = np.zeros(n)
    rows = np.flatnonzero((pan.root == root) & np.isfinite(p_oos))
    for r in rows:
        i = int(pan.sess_idx[r])
        mm = m[ch.sessions[i].year]
        if p_oos[r] > 0.5 + mm:
            s[i] = 1.0
        elif p_oos[r] < 0.5 - mm:
            s[i] = -1.0
    return s


def stress_round_trip_bp(ch: Any, i: int) -> float:
    """One tick + USD 2.50 per contract per round trip at the held contract's fill, bp per unit."""
    pts = CD.TICK_POINTS[ch.root] + CD.FEE_USD_RT / CD.POINT_USD[ch.root]
    return float(pts / ch.fill_px[i] * 1e4 / CD.DURATION[ch.root])


def simulate(
    ch: Any, s: FloatArray, order_bp: float, *, r_bp: FloatArray | None = None,
    stress: bool = False, netted: bool = False,
) -> dict[str, Any]:  # fmt: skip
    """Tranches and the daily net series of the H1 rule on one root (see the module docstring)."""
    r = ch.r_bp if r_bp is None else r_bp
    n = len(ch.sessions)
    years = np.asarray([d.year for d in ch.sessions])
    first = int(np.searchsorted(years, TEST_YEARS[0]))
    f5 = CD.forward_sum(r, HOLD)
    tr: list[dict[str, Any]] = []
    s_eff = np.zeros(n)
    cost_day = np.zeros(n)
    for i in range(first, n):
        if s[i] == 0 or not math.isfinite(f5[i]):
            continue
        s_eff[i] = s[i]
        rolls = int(ch.switch[i + 1 : i + HOLD].sum())
        rt = stress_round_trip_bp(ch, i) if stress else 2.0 * order_bp
        cost = rt * (1 + rolls)
        tr.append({"i": i, "year": int(years[i]), "side": s[i], "gross": s[i] * f5[i],
                   "cost": cost, "rolls": rolls})  # fmt: skip
        if not netted:
            cost_day[i] += rt / 2 / HOLD
            cost_day[i + HOLD - 1] += rt / 2 / HOLD
            for k in range(i + 1, i + HOLD):
                if ch.switch[k]:
                    cost_day[k] += rt / HOLD
    w = np.zeros(n)
    for k in range(HOLD):
        w[k:] += s_eff[: n - k] / HOLD
    if netted:  # trade only the change of the summed position; a roll moves |w| twice
        prev = np.concatenate([[0.0], w[:-1]])
        unit_order = (stress_round_trip_bp(ch, first) / 2) if stress else order_bp
        cost_day = unit_order * np.where(ch.switch, np.abs(prev) + np.abs(w), np.abs(w - prev))
    gross_day = w * np.nan_to_num(r)
    net_day = gross_day - cost_day
    last = max((t["i"] + HOLD - 1 for t in tr), default=first)
    span = slice(first, last + 1)
    return {"trades": pd.DataFrame(tr), "w": w, "gross_day": gross_day[span],
            "net_day": net_day[span], "day_year": years[span], "first": first}  # fmt: skip


def _mean(x: FloatArray) -> float:
    return float(x.mean()) if len(x) else math.nan


def _side_stats(t: pd.DataFrame) -> dict[str, Any]:
    if t.empty:
        return {"n": 0}
    g, net = t["gross"].to_numpy(), (t["gross"] - t["cost"]).to_numpy()
    return {"n": len(t), "mean_gross_bp": float(g.mean()), "mean_net_bp": float(net.mean()),
            "hit_rate_net": float((net > 0).mean()),
            "nw_t_net_trade": CD.nw_t(net, NW_LAG_TRADE)}  # fmt: skip


def trade_report(sim: Mapping[str, Any], order_bp: float) -> dict[str, Any]:
    """Every statistic the card asks for, from one simulation."""
    t: pd.DataFrame = sim["trades"]
    nd, gd, yrs = sim["net_day"], sim["gross_day"], sim["day_year"]
    if t.empty:
        return {"trades": 0}
    net = (t["gross"] - t["cost"]).to_numpy()
    g = t["gross"].to_numpy()
    rt = 2.0 * order_bp
    sub = {}
    for k, (a, b) in SUBPERIODS.items():
        sel = (yrs >= a) & (yrs <= b)
        tsel = (t["year"] >= a) & (t["year"] <= b)
        sub[k] = {
            "days": int(sel.sum()),
            "mean_net_day_bp": _mean(nd[sel]),
            "nw_t_net_day": CD.nw_t(nd[sel], NW_LAG_DAILY),
            "trades": int(tsel.sum()),
            "mean_net_trade_bp": float(net[tsel.to_numpy()].mean()) if tsel.any() else None,
        }
    reg = {k: {"mean_net_day_bp": _mean(nd[(yrs >= a) & (yrs <= b)]),
               "nw_t_net_day": CD.nw_t(nd[(yrs >= a) & (yrs <= b)], NW_LAG_DAILY)}
           for k, (a, b) in REGIMES.items()}  # fmt: skip
    total = float(nd.sum())
    order = np.argsort(net)[::-1]
    k1 = max(1, math.ceil(0.01 * len(net)))
    loyo = {str(yv): float(nd[yrs != yv].mean()) for yv in TEST_YEARS}
    return {
        "trades": len(t), "holding_sessions": HOLD, "days": len(nd),
        "trades_per_year": len(t) / len(TEST_YEARS),
        "share_sessions_in_market": float(np.mean(np.abs(sim["w"][sim["first"]:]) > 0)),
        "mean_gross_bp_per_trade": float(g.mean()), "mean_net_bp_per_trade": float(net.mean()),
        "sd_gross_bp_per_trade": float(g.std(ddof=1)),
        "mde_bp_per_trade_t2": 2 * float(g.std(ddof=1)) / math.sqrt(len(nd) / HOLD),
        "nw_t_gross_trade": CD.nw_t(g, NW_LAG_TRADE), "nw_t_net_trade": CD.nw_t(net, NW_LAG_TRADE),
        "mean_net_day_bp": float(nd.mean()), "mean_gross_day_bp": float(gd.mean()),
        "nw_t_net_day": CD.nw_t(nd, NW_LAG_DAILY), "nw_t_gross_day": CD.nw_t(gd, NW_LAG_DAILY),
        "usd_per_day_at_3k": float(nd.mean()) * 1000 * DECISION_K,
        "sharpe_annual_net": float(nd.mean() / nd.std(ddof=1) * math.sqrt(252)),
        "mean_rolls_per_trade": float(t["rolls"].mean()),
        "gross_over_round_trip": float(g.mean() / rt) if rt > 0 else None,
        "long": _side_stats(t.loc[t["side"] > 0]), "short": _side_stats(t.loc[t["side"] < 0]),
        "subperiods": sub, "regimes": reg,
        "concentration": {
            "best_day_share_of_net": float(nd.max() / total) if total > 0 else None,
            "best_trade_share_of_net": float(net.max() / net.sum()) if net.sum() > 0 else None,
            "leave_one_year_out_mean_net_day_bp": loyo,
            "without_best_1pct_trades_mean_net_bp": float(np.delete(net, order[:k1]).mean()),
        },
    }  # fmt: skip


def rules(rep: Mapping[str, Any], ic_img: float, ic_bench: float) -> dict[str, Any]:
    """The card's four pass criteria."""
    pos = sum(1 for v in rep["subperiods"].values() if v["mean_net_day_bp"] > 0)
    neg = sum(1 for v in rep["subperiods"].values() if v["mean_net_day_bp"] < 0)
    sign = 1 if rep["mean_net_day_bp"] > 0 else -1
    same = pos if sign > 0 else neg
    out = {
        "net_nw_t_ge_2": bool(rep["nw_t_net_day"] >= T_GATE),
        "sign_in_2_of_3_subperiods": bool(sign > 0 and pos >= 2),
        "subperiods_with_overall_sign": same,
        "gross_ge_3x_round_trip": bool((rep["gross_over_round_trip"] or 0) >= GROSS_MULTIPLE),
        "ic_above_benchmark": bool(ic_img > ic_bench),
    }
    keys = ("net_nw_t_ge_2", "sign_in_2_of_3_subperiods", "gross_ge_3x_round_trip",
            "ic_above_benchmark")  # fmt: skip
    out["all_pass"] = all(out[k] for k in keys)
    return out


def impulse(ch: Any, s: FloatArray) -> dict[str, Any]:
    """Mean cumulative P&L path (bp per unit, unsigned) around long and short entries, +-2 se."""
    r = np.nan_to_num(ch.r_bp)
    cs = np.concatenate([[0.0], np.cumsum(r)])
    lo, hi = IMPULSE
    ks = np.arange(lo, hi + 1)
    out: dict[str, Any] = {"k_sessions": ks.tolist()}
    for name, side in (("long", 1.0), ("short", -1.0)):
        idx = [i for i in np.flatnonzero(s == side) if i + lo >= 0 and i + hi <= len(r)]
        paths = np.array([[cs[i + k] - cs[i] for k in ks] for i in idx])
        if len(paths) < 2:
            out[name] = {"n": len(paths)}
            continue
        se = paths.std(axis=0, ddof=1) / math.sqrt(len(paths) / HOLD)
        out[name] = {"n": len(paths), "mean": paths.mean(axis=0).tolist(),
                     "band_2se": (2 * se).tolist()}  # fmt: skip
    return out


def plot_impulse(imp: Mapping[str, Any], path: Path) -> None:
    """The one statistic figure: mean cumulative ZN P&L around long and short image signals."""
    fig, ax = plt.subplots(figsize=(7, 4))
    ks = np.asarray(imp["k_sessions"])
    for name, col in (("long", "#1f6feb"), ("short", "#d1242f")):
        d = imp[name]
        if "mean" not in d:
            continue
        m, b = np.asarray(d["mean"]), np.asarray(d["band_2se"])
        ax.plot(ks, m, color=col, label=f"{name} signals (n={d['n']})")
        ax.fill_between(ks, m - b, m + b, color=col, alpha=0.15)
    ax.axvline(0, color="grey", lw=0.8)
    ax.axvline(HOLD, color="grey", lw=0.8, ls=":")
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_title("CHART-1 H1, ZN 2014-2018: mean path around image signals (+-2 se)")
    ax.set_xlabel("sessions from the signal's 15:00 fill (hold = 0..5)")
    ax.set_ylabel("price change from the fill to session k\n(yield bp per unit, long-bond sign)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 5)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def trial(cand: str, metric: str, value: float, *, unit: str, n_obs: int, code: str,
          note: str, cost_id: str = COST_ID) -> dict[str, Any]:  # fmt: skip
    """One trials.jsonl row."""
    ok = math.isfinite(value)
    return {"candidate_id": cand, "run_id": RUN_ID, "sample": SAMPLE, "metric": metric,
            "value": round(value, 6) if ok else None, "unit": unit, "n_obs": int(n_obs),
            "cost_id": cost_id, "code": code, "status": "ok" if ok else "failed",
            "note": note}  # fmt: skip


def main() -> int:  # noqa: PLR0915
    """Build the panels, fit every variant, score H1 and the reported variants, write outputs."""
    t_start = time.time()
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    code_data = hashlib.sha256(Path(__file__).with_name("chart1_data.py").read_bytes()).hexdigest()
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(6)
    dev = device()
    desk = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    order = {r: desk[r].order_cost_bp(DECISION_K) for r in CD.ROOTS}
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    bars = {r: CD.read_root(DATA_DIR, r) for r in CD.ROOTS}
    chains = {r: CD.build_chain(r, CD.daily_table(bars[r]), rolls) for r in CD.ROOTS}
    daily, intra = build_panels(chains, bars)
    del bars
    all_d = np.ones(len(daily.day), dtype=bool)
    zn_d = daily.root == "ZN"
    all_i = np.ones(len(intra.day), dtype=bool)

    specs = (("img5", daily, HOLD, "cnn", all_d, SEEDS),
             ("vec5", daily, HOLD, "mlp", all_d, SEEDS),
             ("img5_zn", daily, HOLD, "cnn", zn_d, SEEDS),
             ("vec5_zn", daily, HOLD, "mlp", zn_d, SEEDS),
             ("img20", daily, LONG_H, "cnn", all_d, SEEDS),
             ("vec20", daily, LONG_H, "mlp", all_d, SEEDS),
             ("intra_img", intra, 1, "cnn", all_i, INTRA_SEEDS),
             ("intra_vec", intra, 1, "mlp", all_i, INTRA_SEEDS),
             ("img5_lr1e-4", daily, HOLD, "cnn", all_d, SEEDS),
             ("vec5_lr1e-4", daily, HOLD, "mlp", all_d, SEEDS))  # fmt: skip
    wf: dict[str, dict[str, Any]] = {
        name: walk_forward(
            name,
            pan,
            h,
            kind=kind,
            mask=mask,
            seeds=seeds,
            dev=dev,
            lr=LR_SENSITIVITY if name.endswith("lr1e-4") else LR,
        )
        for name, pan, h, kind, mask, seeds in specs
    }
    p_logit = logistic_walk_forward(daily, HOLD, all_d)

    # Determinism: refit one cached seed from scratch and compare bit for bit.
    fit, val, in_years, test = split_rows(daily, HOLD, TEST_YEARS[0], all_d)
    x_chk = torch.as_tensor(daily.x_img[:, None, :, :], device=dev)
    y_chk = (daily.fwd[HOLD] > 0).astype(np.int64)
    ck = CACHE / f"img5_{TEST_YEARS[0]}_{SEEDS[0]}.npz" if CACHE else None
    refits = 1 if ck is not None and ck.is_file() else 2
    p_ref = [fit_one(lambda: cnn(daily.x_img.shape[2]), x_chk, y_chk, fit_rows=fit, val_rows=val,
                     pred_rows=np.concatenate([test, in_years]), seed=SEEDS[0])[0]
             for _ in range(refits)]  # fmt: skip
    p_first = np.load(ck)["p"] if refits == 1 and ck is not None else p_ref[-1]
    determinism = {"device": str(dev), "check": "img5, 2014, seed 0 refitted from scratch",
                   "identical": bool(np.array_equal(p_ref[0], p_first))}  # fmt: skip
    del x_chk

    # Classification statistics.
    cls: dict[str, Any] = {}
    yrs_d = daily.year
    for name, h, pan in (("img5", HOLD, daily), ("vec5", HOLD, daily), ("img5_zn", HOLD, daily),
                         ("vec5_zn", HOLD, daily), ("img20", LONG_H, daily),
                         ("vec20", LONG_H, daily), ("intra_img", 1, intra),
                         ("intra_vec", 1, intra), ("img5_lr1e-4", HOLD, daily),
                         ("vec5_lr1e-4", HOLD, daily)):  # fmt: skip
        p = wf[name]["p_oos"]
        cls[name] = {"pooled": class_stats(p, pan.fwd[h], pan.year, h),
                     "by_root": {r: class_stats(np.where(pan.root == r, p, np.nan), pan.fwd[h],
                                                pan.year, h) for r in CD.ROOTS}}  # fmt: skip
    cls["logit5"] = {"pooled": class_stats(p_logit, daily.fwd[HOLD], yrs_d, HOLD),
                     "by_root": {r: class_stats(np.where(daily.root == r, p_logit, np.nan),
                                                daily.fwd[HOLD], yrs_d, HOLD)
                                 for r in CD.ROOTS}}  # fmt: skip
    cls["img5_vs_20session_return"] = {
        "ZN": class_stats(
            np.where(zn_d, wf["img5"]["p_oos"], np.nan), daily.fwd[LONG_H], yrs_d, LONG_H
        )
    }

    # H1 and the trade variants.
    trade: dict[str, Any] = {}
    sig: dict[str, FloatArray] = {}
    m_used: dict[str, Any] = {}
    for root in CD.ROOTS:
        m = thresholds(daily, wf["img5"], root, all_d)
        s = positions(chains[root], daily, wf["img5"]["p_oos"], m, root)
        sig[root] = s
        m_used[root] = m
        trade[root] = trade_report(simulate(chains[root], s, order[root]), order[root])
    zn = chains["ZN"]
    s_zn = sig["ZN"]
    ic_img = cls["img5"]["by_root"]["ZN"]["ic_spearman"]
    ic_b = cls["vec5"]["by_root"]["ZN"]["ic_spearman"]
    h1 = trade["ZN"]
    verdict_rules = rules(h1, ic_img, ic_b)
    variants: dict[str, Any] = {
        "stress_tick_fee": trade_report(simulate(zn, s_zn, order["ZN"], stress=True),
                                        order["ZN"]),
        "entry_one_bar_later": trade_report(simulate(zn, s_zn, order["ZN"], r_bp=zn.r_bp_late),
                                            order["ZN"]),
        "netted_positions": trade_report(simulate(zn, s_zn, order["ZN"], netted=True),
                                         order["ZN"]),
    }  # fmt: skip
    m_zn_only = thresholds(daily, wf["img5_zn"], "ZN", zn_d)
    s_zn_only = positions(zn, daily, wf["img5_zn"]["p_oos"], m_zn_only, "ZN")
    variants["zn_only_model"] = trade_report(simulate(zn, s_zn_only, order["ZN"]), order["ZN"])
    m_lr = thresholds(daily, wf["img5_lr1e-4"], "ZN", all_d)
    s_lr = positions(zn, daily, wf["img5_lr1e-4"]["p_oos"], m_lr, "ZN")
    variants["lr_1e-4_model"] = trade_report(simulate(zn, s_lr, order["ZN"]), order["ZN"])
    m_b = thresholds(daily, wf["vec5"], "ZN", all_d)
    s_b = positions(zn, daily, wf["vec5"]["p_oos"], m_b, "ZN")
    variants["benchmark_lagged_returns_rule"] = trade_report(simulate(zn, s_b, order["ZN"]),
                                                             order["ZN"])  # fmt: skip
    pooled_days = np.concatenate([simulate(chains[r], sig[r], order[r])["net_day"]
                                  for r in CD.ROOTS])  # fmt: skip

    # Intraday variant (reported): long/short on p > 0.5 at 14:01, exit at the mark; desk cost.
    intra_rep: dict[str, Any] = {}
    for r in CD.ROOTS:
        sel = (intra.root == r) & np.isfinite(wf["intra_img"]["p_oos"]) & np.isfinite(intra.fwd[1])
        side = np.where(wf["intra_img"]["p_oos"][sel] > 0.5, 1.0, -1.0)
        g = side * intra.fwd[1][sel]
        intra_rep[r] = {"trades": int(sel.sum()), "mean_gross_bp": float(g.mean()),
                        "nw_t_gross": CD.nw_t(g, 5),
                        "mean_net_bp": float((g - 2 * order[r]).mean()),
                        "nw_t_net": CD.nw_t(g - 2 * order[r], 5),
                        "gross_over_round_trip": float(g.mean() / (2 * order[r]))}  # fmt: skip

    # Trend reference: TREND-1 H1 forecast and a 20-session return sign on the same ZN sessions.
    f_trend = CD.trend1_forecast(zn.ret_cc * 1e4 / CD.DURATION["ZN"])
    tr20 = pd.Series(np.nan_to_num(zn.ret_cc)).rolling(20).sum().to_numpy()
    rows_zn = np.flatnonzero(zn_d & np.isfinite(wf["img5"]["p_oos"]))
    ii = daily.sess_idx[rows_zn]
    p_zn = wf["img5"]["p_oos"][rows_zn]
    s_on = s_zn[ii]
    active = s_on != 0
    trend = {
        "sessions": len(ii),
        "corr_position_vs_trend1_sign": CD.pearson(s_on, np.sign(f_trend[ii])),
        "corr_position_vs_trend1_sign_active_only": CD.pearson(s_on[active],
                                                               np.sign(f_trend[ii][active])),
        "agreement_active_vs_trend1_sign": float(np.mean(s_on[active]
                                                         == np.sign(f_trend[ii][active]))),
        "corr_p_vs_trend1_forecast": CD.pearson(p_zn - 0.5, f_trend[ii]),
        "corr_position_vs_20d_return_sign": CD.pearson(s_on, np.sign(tr20[ii])),
        "corr_p_vs_20d_return": CD.pearson(p_zn - 0.5, tr20[ii]),
        "corr_position_vs_last_day_return_sign": CD.pearson(s_on, np.sign(zn.ret_cc[ii])),
        "corr_p_benchmark_vs_p_image": CD.pearson(p_zn, wf["vec5"]["p_oos"][rows_zn]),
    }  # fmt: skip
    imp = impulse(zn, s_zn)
    plot_impulse(imp, OUT / "impulse_zn.png")

    fits = {k: {"n_fits": len(v["fits"]), "capped": sum(f["capped"] for f in v["fits"]),
                "mean_epochs": float(np.mean([f["epochs"] for f in v["fits"]])),
                "mean_best_epoch": float(np.mean([f["best_epoch"] for f in v["fits"]])),
                "rows": [{"year": f["year"], "fit_rows": f["fit_rows"], "val_rows": f["val_rows"]}
                         for f in v["fits"] if f["seed"] == 0]} for k, v in wf.items()}  # fmt: skip
    results = {
        "run_id": RUN_ID, "sample": SAMPLE, "window": [CD.DEV_START.isoformat(),
                                                       CD.DEV_END.isoformat()],
        "out_of_sample_years": list(TEST_YEARS), "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K, "code_sha256": code,
        "chart1_data_py_sha256": code_data,
        "model": {"library": f"torch {torch.__version__}", "device": str(dev),
                  "cnn_weights_daily": sum(p.numel() for p in cnn(60).parameters()),
                  "seeds": list(SEEDS), "intraday_seeds": list(INTRA_SEEDS),
                  "lr": LR, "batch": BATCH, "patience": PATIENCE, "max_epochs": MAX_EPOCHS},
        "determinism": determinism,
        "units": "yield bp per unit of USD 3k DV01 (bp = price ratio x 1e4 / duration; ZT 1.9, "
                 "ZF 4.4, ZN 6.3, TN 8.0, ZB 15, UB 22); USD = 3,000 x bp",
        "data": {"chains": CD.per_root_counts(chains),
                 "daily_images": {r: int((daily.root == r).sum()) for r in CD.ROOTS},
                 "intraday_images": {r: int((intra.root == r).sum()) for r in CD.ROOTS}},
        "fits": fits,
        "classification": cls,
        "threshold_m": {r: {str(k): v for k, v in m.items()} for r, m in m_used.items()},
        "H1_ZN": h1, "rules": verdict_rules,
        "verdict": "passes to L1" if verdict_rules["all_pass"] else "stops at L0",
        "H1_other_roots": {r: trade[r] for r in CD.ROOTS if r != "ZN"},
        "H1_pooled_six_roots_daily": {"mean_net_day_bp": float(pooled_days.mean()),
                                      "nw_t_net_day": CD.nw_t(pooled_days, NW_LAG_DAILY)},
        "ZN_variants": variants, "intraday": intra_rep, "trend_overlap": trend,
        "impulse_zn": imp, "runtime_s": time.time() - t_start,
    }  # fmt: skip
    (OUT / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")

    rows: list[dict[str, Any]] = []
    gt = h1["gross_over_round_trip"]
    rows.append(trial("CHART-1/H1/zn", "nw_t", h1["nw_t_net_day"], unit="t", n_obs=h1["days"],
                      code=code,
                      note=f"daily net NW t (lag 10), 2014-2018 walk-forward OOS; {h1['trades']} "
                      f"tranches, net {h1['mean_net_bp_per_trade']:.3f} bp/trade, gross "
                      f"{h1['mean_gross_bp_per_trade']:.3f} bp/trade ({gt:.1f}x round trip); "
                      f"pooled CNN ensemble of 5; {results['verdict']}"))  # fmt: skip
    rows.append(trial("CHART-1/H1/zn", "gross_mean_bp", h1["mean_gross_bp_per_trade"], unit="bp",
                      n_obs=h1["trades"], code=code,
                      note=f"gross register: gross NW t (trade, lag 4) "
                      f"{h1['nw_t_gross_trade']:.2f}, gross/round trip {gt:.2f}"))  # fmt: skip
    for r in CD.ROOTS:
        if r == "ZN" or not trade[r].get("trades"):
            continue
        rep = trade[r]
        rows.append(trial(f"CHART-1/H1/{r.lower()}", "nw_t", rep["nw_t_net_day"], unit="t",
                          n_obs=rep["days"], code=code,
                          note=f"replication root, same pooled model; net "
                          f"{rep['mean_net_bp_per_trade']:.3f} bp/trade, gross "
                          f"{rep['mean_gross_bp_per_trade']:.3f} bp/trade"))  # fmt: skip
    for k, rep in variants.items():
        rows.append(trial(f"CHART-1/H1-{k}/zn", "nw_t", rep["nw_t_net_day"], unit="t",
                          n_obs=rep["days"], code=code,
                          note=f"reported variant; net {rep['mean_net_bp_per_trade']:.3f} "
                          f"bp/trade, gross {rep['mean_gross_bp_per_trade']:.3f}",
                          cost_id="tick-v1" if k == "stress_tick_fee" else COST_ID))  # fmt: skip
    for name, cand in (("img5", "CHART-1/I5/images"), ("vec5", "CHART-1/B/lagged_returns"),
                       ("logit5", "CHART-1/B/lagged_returns_logit"),
                       ("img5_zn", "CHART-1/I5/images_zn_only"),
                       ("vec5_zn", "CHART-1/B/lagged_returns_zn_only"),
                       ("img20", "CHART-1/I20/images"), ("vec20", "CHART-1/B20/lagged_returns"),
                       ("intra_img", "CHART-1/intraday/images"),
                       ("intra_vec", "CHART-1/intraday/lagged_returns"),
                       ("img5_lr1e-4", "CHART-1/I5-lr1e-4/images"),
                       ("vec5_lr1e-4", "CHART-1/B-lr1e-4/lagged_returns")):  # fmt: skip
        st = cls[name]["by_root"]["ZN"]
        pl = cls[name]["pooled"]
        rows.append(trial(f"{cand}/zn", "ic_spearman", st["ic_spearman"], unit="corr",
                          n_obs=st["n"], code=code,
                          note=f"OOS 2014-2018; ZN accuracy {st['accuracy']:.4f}, IC t "
                          f"{st['ic_t']:.2f}; pooled IC {pl['ic_spearman']:.4f}, accuracy "
                          f"{pl['accuracy']:.4f} (n {pl['n']})", cost_id="none"))  # fmt: skip
    for r, rep in intra_rep.items():
        rows.append(trial(f"CHART-1/intraday-trade/{r.lower()}", "gross_mean_bp",
                          rep["mean_gross_bp"], unit="bp", n_obs=rep["trades"], code=code,
                          note=f"14:01 -> 15:00 mark, side = sign(p - 0.5); gross t "
                          f"{rep['nw_t_gross']:.2f}, net {rep['mean_net_bp']:.3f} bp"))  # fmt: skip
    with (OUT / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(row) + "\n" for row in rows)
    log(f"done in {time.time() - t_start:.0f}s: {results['verdict']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
