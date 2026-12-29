"""Environment check: SUMO, libsumo, traci, GPU."""

from __future__ import annotations

import importlib.metadata as md
import platform
import subprocess
import time


def _ok(flag: bool) -> str:
    return "OK  " if flag else "FAIL"


def run_doctor() -> int:
    failures = 0
    print(f"python   {platform.python_version()} on {platform.platform()}")
    for pkg in ("eclipse-sumo", "libsumo", "traci", "sumolib", "torch", "pettingzoo", "gymnasium"):
        try:
            print(f"pkg      {pkg}=={md.version(pkg)}")
        except md.PackageNotFoundError:
            print(f"FAIL     {pkg} not installed")
            failures += 1

    from atcs import sumo_paths

    try:
        home = sumo_paths.sumo_home()
        print(f"{_ok(True)} SUMO_HOME {home}")
        for b in ("sumo", "netgenerate", "netconvert", "duarouter"):
            p = sumo_paths.binary(b)
            print(f"{_ok(True)} binary {b}: {p.name}")
        try:
            print(f"{_ok(True)} binary sumo-gui: {sumo_paths.binary('sumo-gui').name}")
        except FileNotFoundError:
            print("INFO sumo-gui not available (headless install)")
        out = subprocess.run(
            [str(sumo_paths.binary("sumo")), "--version"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines()[0]
        print(f"{_ok(True)} {out}")
    except Exception as exc:
        print(f"FAIL SUMO: {exc}")
        failures += 1

    try:
        import libsumo

        print(f"{_ok(True)} libsumo import ({libsumo.__name__})")
    except Exception as exc:
        print(f"FAIL libsumo: {exc}")
        failures += 1
    try:
        import traci

        print(f"{_ok(True)} traci import ({traci.__name__})")
    except Exception as exc:
        print(f"FAIL traci: {exc}")
        failures += 1

    try:
        import torch

        if torch.cuda.is_available():
            dev = torch.device("cuda")
            a = torch.randn(512, 512, device=dev)
            t0 = time.perf_counter()
            s = (a @ a).sum().item()
            torch.cuda.synchronize()
            dt = (time.perf_counter() - t0) * 1000
            name = torch.cuda.get_device_name(0)
            mem = torch.cuda.get_device_properties(0).total_memory / 2**30
            print(
                f"{_ok(s == s)} GPU {name}, {mem:.1f} GiB, CUDA {torch.version.cuda}, "
                f"matmul ok ({dt:.1f} ms)"
            )
        else:
            print("INFO GPU not available to torch; CPU build or no CUDA device")
    except Exception as exc:
        print(f"FAIL torch: {exc}")
        failures += 1
    print("doctor: all checks passed" if failures == 0 else f"doctor: {failures} failure(s)")
    return 0 if failures == 0 else 1
