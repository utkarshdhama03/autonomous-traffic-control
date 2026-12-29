"""Command line interface: ``atcs <command>``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    parser = argparse.ArgumentParser(prog="atcs", description="Autonomous traffic control system")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="check SUMO, libsumo and GPU")

    b = sub.add_parser("bench", help="simulation steps/s for 1, 2, 4 workers")
    b.add_argument("--scenario", default="configs/scenarios/normal.yaml")
    b.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4])
    b.add_argument("--episodes-per-worker", type=int, default=2)
    b.add_argument("--out", default="results/bench.json")

    t = sub.add_parser("tune", help="tune baselines on validation seeds")
    t.add_argument("--scenarios", nargs="+", default=None)
    t.add_argument("--seeds", type=int, default=3)
    t.add_argument("--seed-offset", type=int, default=0)
    t.add_argument("--workers", type=int, default=10)
    t.add_argument("--only", nargs="+", default=None, help="re-tune only these controllers")
    t.add_argument("--out", default="results/tuning", help="output folder")
    t.add_argument(
        "--all-red",
        choices=["geometric", "fixed"],
        default="geometric",
        help="all-red mode; must match the evaluation configs that use this tuning",
    )

    tr = sub.add_parser("train", help="train a PPO policy (resumes from its last checkpoint)")
    tr.add_argument("config")
    tr.add_argument("--iterations", type=int, default=None, help="stop after this many more")
    tr.add_argument("--seed", type=int, default=None, help="override training seed")
    tr.add_argument("--name", default=None, help="override run name")

    bp = sub.add_parser("bench-ppo", help="time PPO updates on CPU and GPU")
    bp.add_argument("--samples", type=int, default=50_000)
    bp.add_argument("--out", default="results/bench_ppo.json")

    e = sub.add_parser("evaluate", help="run an evaluation config and compare controllers")
    e.add_argument("config")
    e.add_argument("--allow-test", action="store_true", help="permit the test seed split")
    e.add_argument("--workers", type=int, default=None)
    e.add_argument("--n-seeds", type=int, default=None)
    e.add_argument("--run-dir", help="fixed run folder; an interrupted run there is continued")

    sub.add_parser("gn-scenarios", help="write the Greater Noida scenarios from the base scan")

    rp = sub.add_parser("report", help="rebuild the final tables and plots from results/final")
    rp.add_argument("--runs", nargs="+", help="first copy these finished test runs there")

    k = sub.add_parser("continual", help="fine-tune a copy of the active policy and check it")
    k.add_argument("config")
    k.add_argument("--candidate", help="skip training: check this checkpoint instead")
    k.add_argument("--rollback", action="store_true", help="return to the previous version")

    c = sub.add_parser("compare", help="recompute the comparison of an existing run folder")
    c.add_argument("run_dir")
    c.add_argument("--reference", default="fixed_time")

    g = sub.add_parser("gui", help="watch a scenario in sumo-gui (traci backend)")
    g.add_argument("--scenario", default="configs/scenarios/normal.yaml")
    g.add_argument("--controller", default="max_pressure")
    g.add_argument("--seed", type=int, default=0)
    g.add_argument("--end", type=float, default=7200.0)
    g.add_argument("--tuned", default=None, help="tuned.yaml to take parameters from")

    bm = sub.add_parser("build-basemap", help="compact an Overpass extract for the dashboard map")
    bm.add_argument("raw", type=Path)
    sv = sub.add_parser("serve", help="dashboard on http://127.0.0.1 (this computer only)")
    sv.add_argument("--port", type=int, default=8000)
    sv.add_argument("--host", default="127.0.0.1", help="change only inside a container")

    oj = sub.add_parser("osm-junctions", help="list main-road junction candidates in an OSM file")
    oj.add_argument("osm")
    oj.add_argument("--out", default="results/greater_noida/junction_candidates.csv")

    ob = sub.add_parser("build-osm", help="build the Greater Noida current/signalized networks")
    ob.add_argument("--config", default="configs/networks/greater_noida.yaml")

    sub.add_parser("osm-check", help="route-check trips on both Greater Noida versions")
    sub.add_parser("osm-screenshots", help="sumo-gui screenshots of both Greater Noida versions")

    sub.add_parser("gn-calibrate", help="scale Greater Noida demand to counts; write scenarios")

    args = parser.parse_args(argv)
    if args.cmd == "doctor":
        from atcs.doctor import run_doctor

        return run_doctor()
    if args.cmd == "bench":
        from atcs.evaluation.bench import benchmark

        rows = benchmark(
            args.scenario, args.workers, args.episodes_per_worker, Path("cache") / "bench"
        )
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"wrote {out}")
        return 0
    if args.cmd == "build-basemap":
        from atcs.networks.basemap import compact

        print(compact(args.raw))
        return 0
    if args.cmd == "serve":
        import uvicorn

        from atcs.api.app import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port, log_level="warning")
        return 0
    if args.cmd == "tune":
        import glob

        from atcs.config import ShieldSpec
        from atcs.evaluation.tune import tune

        scen = args.scenarios or sorted(glob.glob("configs/scenarios/*.yaml"))
        print(
            tune(
                scen,
                args.seeds,
                args.seed_offset,
                args.workers,
                out_dir=Path(args.out),
                families=args.only,
                shield=ShieldSpec(all_red_mode=args.all_red),
            )
        )
        return 0
    if args.cmd == "train":
        from atcs.config import load_train
        from atcs.rl.ppo import PPOTrainer

        tspec = load_train(args.config)
        upd2: dict[str, object] = {}
        if args.seed is not None:
            upd2["seed"] = args.seed
        if args.name is not None:
            upd2["name"] = args.name
        if upd2:
            tspec = tspec.model_copy(update=upd2)
        PPOTrainer(tspec).train(max_iterations=args.iterations)
        return 0
    if args.cmd == "bench-ppo":
        from atcs.rl.bench import bench_updates

        rows = bench_updates(args.samples)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(json.dumps(rows, indent=2))
        return 0
    if args.cmd == "evaluate":
        from atcs.config import load_eval
        from atcs.evaluation.runner import evaluate

        spec = load_eval(args.config)
        upd: dict[str, int] = {}
        if args.workers:
            upd["workers"] = args.workers
        if args.n_seeds:
            upd["n_seeds"] = args.n_seeds
        if upd:
            spec = spec.model_copy(update=upd)
        fixed = Path(args.run_dir) if args.run_dir else None
        run_dir = evaluate(spec, allow_test=args.allow_test, run_dir=fixed)
        print((run_dir / "comparison.md").read_text(encoding="utf-8"))
        print(f"run folder: {run_dir}")
        return 0
    if args.cmd == "gui":
        from atcs.config import ShieldSpec, SimSpec, load_scenario
        from atcs.controllers.baselines import make_controller
        from atcs.evaluation.episode import run_episode
        from atcs.signals.layer import SignalLayer

        sc = load_scenario(args.scenario)
        sim = SimSpec(end_cap=args.end)
        params = {"tuned": args.tuned} if args.tuned else {}
        layer = SignalLayer(
            make_controller(args.controller, params, sc.name), sim, ShieldSpec(), args.seed
        )
        res = run_episode(sc, args.seed, sim, Path("cache") / "gui", hook=layer, gui=True)
        print(json.dumps({k: res.summary[k] for k in ("mean_time_in_system", "gridlock")}))
        return 0
    if args.cmd == "osm-junctions":
        from atcs.networks.osm_junctions import junction_candidates

        df = junction_candidates(Path(args.osm), {})
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
        print(f"{len(df)} candidates -> {out}")
        return 0
    if args.cmd == "build-osm":
        from atcs.networks.osm import build_greater_noida

        rep = build_greater_noida(Path(args.config))
        out = Path("results/greater_noida/build_report.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
        print(json.dumps(rep, indent=2))
        return 0
    if args.cmd == "osm-check":
        from atcs.networks.osm import greater_noida_check

        print(json.dumps(greater_noida_check(), indent=2))
        return 0
    if args.cmd == "osm-screenshots":
        from atcs.networks.osm import greater_noida_screenshots

        for p in greater_noida_screenshots():
            print(p)
        return 0
    if args.cmd == "gn-scenarios":
        from atcs.evaluation.gn_demand import write_scenarios

        print(json.dumps(write_scenarios(), indent=2))
        return 0
    if args.cmd == "report":
        from atcs.evaluation.report import collect, report

        if args.runs:
            collect([Path(r) for r in args.runs])
        print(report())
        return 0
    if args.cmd == "gn-calibrate":
        from atcs.evaluation.gn_demand import calibrate_greater_noida

        print(json.dumps(calibrate_greater_noida(), indent=2))
        return 0
    if args.cmd == "continual":
        import yaml

        from atcs.config import ContinualSpec
        from atcs.rl.continual import ContinualLearner

        with open(args.config, encoding="utf-8") as fh:
            learner = ContinualLearner(ContinualSpec.model_validate(yaml.safe_load(fh)))
        if args.rollback:
            decision: object = {"active": learner.registry.rollback()}
        elif args.candidate:
            decision = learner.check_and_decide(Path(args.candidate))
        else:
            decision = learner.run()
        print(json.dumps(decision, indent=2))
        return 0
    if args.cmd == "compare":
        from atcs.evaluation.compare import compare_run

        compare_run(Path(args.run_dir), args.reference)
        print((Path(args.run_dir) / "comparison.md").read_text(encoding="utf-8"))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
