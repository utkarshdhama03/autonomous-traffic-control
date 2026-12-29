"""Is rush hour or surge on Greater Noida "signalized" too heavy to compare controllers?

``uv run python -m atcs.evaluation.gn_load_check`` writes
``results/greater_noida/load_check.{json,md}``. Validation seeds and tuned baselines only; the
learned policies are never run here. The rule is in docs/DECISIONS.md, "Load check".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from atcs.config import EvalSpec, ScenarioSpec, load_scenario
from atcs.evaluation.runner import build_jobs, git_info, run_jobs
from atcs.seeds import seeds_for

CONFIG = Path("configs/eval/test_greater_noida.yaml")
OUT = Path("results/greater_noida/load_check.json")
WORK = Path("cache/gn_load_check")
N_SEEDS, SEED_OFFSET = 5, 200  # 10200-10204: not used for tuning or any other check
# demand relative to the base: the whole hour for "high", the ten-minute peak for "surge"
PLANNED = {"high": 1.5, "surge": 2.0}
SCALES = {"high": (1.4, 1.3, 1.2, 1.1), "surge": (1.8, 1.6, 1.4, 1.2)}

Rows = list[dict[str, Any]]
Locks = dict[str, int]  # controller -> runs that locked up


def too_heavy(locks: Locks, n: int) -> bool:
    """Every baseline locks up in more than half of its runs."""
    return all(2 * k > n for k in locks.values())


def comparable(locks: Locks) -> bool:
    """At least one baseline finishes every run."""
    return any(k == 0 for k in locks.values())


def scaled(sc: ScenarioSpec, level: str, factor: float) -> ScenarioSpec:
    d = sc.demand
    if level == "high":
        base = load_scenario("configs/scenarios/greater_noida/normal_signalized.yaml").demand
        d = d.model_copy(update={"rate_veh_per_hour": round(base.rate_veh_per_hour * factor, 1)})
    else:
        top = max(m for _, m in d.profile)
        d = d.model_copy(update={"profile": [(t, factor if m == top else m) for t, m in d.profile]})
    return sc.model_copy(update={"demand": d})  # same name: fixed-time finds its plan


def baseline_spec() -> EvalSpec:
    """The final test config (same signals, shield and gridlock rule) without the policies."""
    spec = EvalSpec.model_validate(yaml.safe_load(CONFIG.read_text(encoding="utf-8")))
    return spec.model_copy(
        update={
            "controllers": [c for c in spec.controllers if c.name != "ppo"],
            "split": "validation",
            "n_seeds": N_SEEDS,
            "seed_offset": SEED_OFFSET,
        }
    )


def _run(spec: EvalSpec, scenarios: dict[str, ScenarioSpec], factors: dict[str, float]) -> Rows:
    """All baselines and seeds on the given version of each level."""
    WORK.mkdir(parents=True, exist_ok=True)
    level_of = {}
    paths = []
    for level, sc in scenarios.items():
        path = WORK / f"{level}_{factors[level]}.yaml"
        path.write_text(yaml.safe_dump(sc.model_dump(mode="json")), encoding="utf-8")
        paths.append(path.as_posix())
        level_of[sc.name] = level
    seeds = seeds_for("validation", N_SEEDS, SEED_OFFSET)
    jobs = build_jobs(spec.model_copy(update={"scenarios": paths}), seeds, WORK, WORK, False)
    keep = ("controller", "seed", "gridlock", "n_unfinished", "mean_time_in_system")
    return [
        {
            "level": level_of[r["scenario"]],
            "factor": factors[level_of[r["scenario"]]],
            **{k: r[k] for k in keep},
        }
        for r in run_jobs(jobs, spec.workers)
    ]


def _locks(rows: Rows, level: str, factor: float) -> Locks:
    out: Locks = {}
    for r in rows:
        if r["level"] == level and r["factor"] == factor:
            out[r["controller"]] = out.get(r["controller"], 0) + int(r["gridlock"])
    return out


def choose(spec: EvalSpec) -> tuple[Rows, dict[str, dict[str, Any]]]:
    planned = {
        lv: load_scenario(f"configs/scenarios/greater_noida/{lv}_signalized.yaml") for lv in SCALES
    }
    rows = _run(spec, planned, PLANNED)
    verdict: dict[str, dict[str, Any]] = {}
    for lv in SCALES:
        heavy = too_heavy(_locks(rows, lv, PLANNED[lv]), N_SEEDS)
        # "comparable" None: not scaled, so the question was not asked
        verdict[lv] = {"too_heavy": heavy, "factor": PLANNED[lv], "comparable": None}
    todo = [lv for lv in SCALES if verdict[lv]["too_heavy"]]
    for step in range(4):
        if not todo:
            break
        factors = {lv: SCALES[lv][step] for lv in todo}
        rows += _run(spec, {lv: scaled(planned[lv], lv, f) for lv, f in factors.items()}, factors)
        for lv, f in factors.items():
            verdict[lv].update(factor=f, comparable=comparable(_locks(rows, lv, f)))
        todo = [lv for lv in todo if not verdict[lv]["comparable"]]
    return rows, verdict


def main() -> str:
    spec = baseline_spec()
    rows, verdict = choose(spec)
    seeds = seeds_for("validation", N_SEEDS, SEED_OFFSET)
    result = {**git_info(), "seeds": seeds, "verdict": verdict, "rows": rows}
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    names = [c.display for c in spec.controllers]
    lines = [
        '# Greater Noida "signalized": is the traffic too heavy to compare controllers?',
        "",
        "Generated by `uv run python -m atcs.evaluation.gn_load_check`. Tuned baselines only, "
        f"validation seeds {seeds[0]}-{seeds[-1]}. Cells: runs that locked up, of {N_SEEDS}.",
        "Factor: demand relative to the base (rush hour: whole hour, surge: ten-minute peak).",
        "",
        "| Level | Factor | " + " | ".join(names) + " |",
        "|---|---|" + "---|" * len(names),
    ]
    for lv, f in sorted({(r["level"], r["factor"]) for r in rows}, key=lambda x: (x[0], -x[1])):
        locks = _locks(rows, lv, f)
        lines.append(f"| {lv} | {f} | " + " | ".join(str(locks[c]) for c in names) + " |")
    lines.append("")
    for lv, v in verdict.items():
        if not v["too_heavy"]:
            text = "kept as planned"
        else:
            text = f"too heavy as planned, scaled down to {v['factor']} x base"
            if not v["comparable"]:
                text += " (the lowest step; no baseline finishes every run even there)"
        lines.append(f"- {lv}: {text}.")
    out = "\n".join(lines) + "\n"
    OUT.with_suffix(".md").write_text(out, encoding="utf-8")
    return out


if __name__ == "__main__":
    print(main())
