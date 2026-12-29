"""Forecasting experiment: collect episodes, train the GRU, compare it with two baselines.

``uv run python -m atcs.forecast.experiment collect|train|report``

Split by episode, never by row: train seeds 8000+ (not used by any policy), validation seeds
12000+ (early stopping), test seeds 22000+ (only ``report`` reads them). Baselines: persistence
(the road stays as it is) and the historical average (mean of the training episodes for the same
scenario, road and minute). Greater Noida is only a transfer check: no training episode, so no
historical average there.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import yaml

from atcs.config import ShieldSpec, SimSpec, load_scenario
from atcs.controllers.baselines import make_controller
from atcs.evaluation.compare import bootstrap_ci
from atcs.evaluation.episode import prepare
from atcs.evaluation.runner import git_info
from atcs.forecast.model import ForecastGRU, load_model, save_model
from atcs.forecast.roads import HORIZONS, WINDOW, RoadMap, RoadRecorder, features
from atcs.networks.build import build_network
from atcs.seeds import seeds_for
from atcs.signals.layer import SignalLayer
from atcs.sim.runner import SimRunner

DATA = Path("runs/forecast/data")
MODEL = Path("results/policies/forecast_gru.pt")
OUT = Path("results/forecast")
TRAIN_CONFIG = Path("configs/train/pilot_ippo.yaml")  # same networks as the policies
TRANSFER = [f"configs/scenarios/greater_noida/{v}_signalized.yaml" for v in ("normal", "high")]
SEEDS = {
    "train": seeds_for("train", 4, 8_000),
    "validation": seeds_for("validation", 1, 2_000),
    "test": seeds_for("test", 2, 2_000),
}
DRIVERS = ("actuated", "max_pressure")  # alternate by seed, so the model sees both


def scenarios() -> list[str]:
    return list(yaml.safe_load(TRAIN_CONFIG.read_text(encoding="utf-8"))["env"]["scenarios"])


def _file(split: str, scenario: str, seed: int) -> Path:
    return DATA / split / f"{load_scenario(scenario).name}__{seed}.npy"


def collect_one(job: tuple[str, str, int]) -> str:
    split, path, seed = job
    out = _file(split, path, seed)
    if out.exists():
        return str(out)
    sc = load_scenario(path)
    work = DATA / "work" / f"{sc.name}_{seed}"
    net_file, demand = prepare(sc, seed, work)
    sim = SimSpec(gridlock_requires_standstill=sc.network.kind == "file")
    runner = SimRunner(net_file, demand, sim, seed, work, demand_duration=sc.demand.duration)
    layer = SignalLayer(
        make_controller(DRIVERS[seed % len(DRIVERS)], {}, sc.name), sim, ShieldSpec(), seed
    )
    rec = RoadRecorder(RoadMap(net_file))
    runner.start()
    try:
        layer.on_start(runner)
        while not runner.done:
            layer.on_step(runner)
            runner.step()
            rec.step(runner.conn, runner.time)
    finally:
        runner.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.npy")
    np.save(tmp, np.stack(rec.minutes))
    tmp.replace(out)
    return str(out)


def collect(workers: int = 10) -> None:
    jobs = [(sp, p, s) for sp in SEEDS for p in scenarios() for s in SEEDS[sp]]
    jobs += [("test", p, s) for p in TRANSFER for s in SEEDS["test"]]
    for p in {j[1] for j in jobs}:
        build_network(load_scenario(p).network)
    with mp.get_context("spawn").Pool(workers, maxtasksperchild=10) as pool:
        for i, f in enumerate(pool.imap_unordered(collect_one, jobs), 1):
            print(f"{i}/{len(jobs)} {f}", flush=True)


def windows(road: RoadMap, minutes: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """All windows of one episode: x [N, WINDOW, F], y [N, 3] and the minute of the last input."""
    x = features(road, minutes)
    fill = minutes[..., 0]
    last = np.arange(WINDOW - 1, len(minutes) - max(HORIZONS))
    if len(last) == 0:
        return np.zeros((0, WINDOW, x.shape[-1]), np.float32), np.zeros((0, 3), np.float32), last
    xs = np.stack([x[t - WINDOW + 1 : t + 1].transpose(1, 0, 2) for t in last])  # [W, E, T, F]
    ys = np.stack([np.stack([fill[t + h] for h in HORIZONS], -1) for t in last])  # [W, E, 3]
    return xs.reshape(-1, WINDOW, x.shape[-1]), ys.reshape(-1, 3), last


def _split(split: str) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = [], []
    for p in scenarios():
        road = RoadMap(build_network(load_scenario(p).network))
        for s in SEEDS[split]:
            x, y, _ = windows(road, np.load(_file(split, p, s)))
            xs.append(x)
            ys.append(y)
    return np.concatenate(xs), np.concatenate(ys)


def train(epochs: int = 40, batch: int = 4096, patience: int = 6) -> None:
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    x, y = (torch.from_numpy(a) for a in _split("train"))
    vx, vy = (torch.from_numpy(a).to(dev) for a in _split("validation"))
    model = ForecastGRU().to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=2e-3)
    best, wait, hist = float("inf"), 0, []

    def val() -> float:
        with torch.no_grad():
            err = [(model(a) - b).abs().mean(0) * len(a) for a, b in _chunks(vx, vy)]
        return float(torch.stack(err).sum(0).mean() / len(vx))

    for ep in range(epochs):
        order = torch.from_numpy(rng.permutation(len(x)))
        tot = 0.0
        for i in range(0, len(x), batch):
            idx = order[i : i + batch]
            loss = (model(x[idx].to(dev)) - y[idx].to(dev)).abs().mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += float(loss.detach()) * len(idx)
        v = val()
        hist.append({"epoch": ep + 1, "train_mae": tot / len(x), "validation_mae": v})
        print(hist[-1], flush=True)
        if v < best - 1e-5:
            best, wait = v, 0
            meta = {**git_info(), "samples": len(x), "validation_mae": v, "epoch": ep + 1}
            save_model(model, MODEL, meta)
        else:
            wait += 1
            if wait >= patience:
                break
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(hist).to_csv(OUT / "training.csv", index=False)


def _chunks(x: torch.Tensor, y: torch.Tensor, n: int = 65_536) -> Any:
    for i in range(0, len(x), n):
        yield x[i : i + n], y[i : i + n]


def historical_average(scenario: str) -> np.ndarray:
    """[T, E]: mean fill of the training episodes; a finished episode counts as empty roads."""
    eps = [np.load(_file("train", scenario, s))[..., 0] for s in SEEDS["train"]]
    t = max(len(e) for e in eps)
    return np.mean([np.pad(e, ((0, t - len(e)), (0, 0))) for e in eps], axis=0)


def report() -> str:
    model = load_model(MODEL)
    rows = []
    for p in scenarios() + TRANSFER:
        sc = load_scenario(p)
        road = RoadMap(build_network(sc.network))
        transfer = p in TRANSFER
        hist = None if transfer else historical_average(p)
        for s in SEEDS["test"]:
            m = np.load(_file("test", p, s))
            x, y, last = windows(road, m)
            if len(last) == 0:
                continue
            with torch.no_grad():
                gru = model(torch.from_numpy(x)).clamp(0, 1).numpy()
            pred = {"gru": gru, "persistence": np.repeat(x[:, -1, :1], 3, 1)}
            if hist is not None:
                at = np.minimum(last[:, None] + np.array(HORIZONS), len(hist) - 1)  # [W, 3]
                past = np.where(
                    (last[:, None] + np.array(HORIZONS) < len(hist))[..., None], hist[at], 0.0
                )
                pred["historical_average"] = past.transpose(0, 2, 1).reshape(-1, 3)
            busy = y.max(1) >= 0.3  # roads that really fill up
            for k, v in pred.items():
                for j, h in enumerate(HORIZONS):
                    e = v[:, j] - y[:, j]
                    rows.append(
                        {
                            "group": "greater_noida" if transfer else "training networks",
                            "scenario": sc.name,
                            "seed": s,
                            "model": k,
                            "minutes": h,
                            "mae": float(np.abs(e).mean()),
                            "rmse": float(np.sqrt((e**2).mean())),
                            "mae_busy": float(np.abs(e[busy]).mean()) if busy.any() else np.nan,
                        }
                    )
    df = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "episodes.csv", index=False)
    rng = np.random.default_rng(12345)
    lines = [
        "# Congestion forecast: GRU against two baselines",
        "",
        "Generated by `uv run python -m atcs.forecast.experiment report`. Fill of a road (0 empty,",
        f"1 full). Test episodes (seeds {SEEDS['test'][0]}-{SEEDS['test'][-1]}), split by episode.",
        "Busy = roads at least 30 % full at one of the three horizons. Difference = GRU minus",
        "baseline, mean over episodes with a 95 % bootstrap interval; negative means the GRU is",
        "better.",
        "",
        "| Networks | Minutes ahead | Model | Mean error | Mean error, busy roads | RMSE "
        "| GRU minus this |",
        "|---|---|---|---|---|---|---|",
    ]
    summary: dict[str, Any] = {}
    for key, d in df.groupby(["group", "minutes"], sort=False):
        g, minutes = key
        w = d.pivot(index=["scenario", "seed"], columns="model", values="mae")
        for k in ("gru", "persistence", "historical_average"):
            if k not in w:
                continue
            e = d[d.model == k]
            diff = ""
            if k != "gru":
                m, lo, hi = bootstrap_ci((w.gru - w[k]).to_numpy(), rng)
                diff = f"{m:+.4f} [{lo:+.4f}, {hi:+.4f}]"
                summary[f"{g}/{minutes}/{k}"] = {"diff": m, "lo": lo, "hi": hi}
            lines.append(
                f"| {g} | {minutes} | {k.replace('_', ' ')} | {e.mae.mean():.4f} "
                f"| {e.mae_busy.mean():.4f} | {e.rmse.mean():.4f} | {diff} |"
            )
    text = "\n".join(lines) + "\n"
    (OUT / "forecast.md").write_text(text, encoding="utf-8")
    (OUT / "forecast.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return text


if __name__ == "__main__":
    for step in sys.argv[1:] or ["collect", "train", "report"]:
        if step == "collect":
            collect()
        elif step == "train":
            train()
        elif step == "report":
            print(report())
        else:
            raise SystemExit(f"unknown step {step}")
