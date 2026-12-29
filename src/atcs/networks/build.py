"""Build SUMO networks (cached by spec hash)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
from pathlib import Path

from atcs import sumo_paths
from atcs.config import NetworkSpec

CACHE_DIR = Path("cache") / "networks"


def spec_hash(spec: NetworkSpec) -> str:
    raw = json.dumps(spec.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def _common_args(spec: NetworkSpec) -> list[str]:
    args = [
        "--default.lanenumber",
        str(spec.lanes),
        "--default.speed",
        str(spec.speed),
        "--tls.guess",
        "true",
        "--tls.default-type",
        "static",
        "--no-turnarounds",
        "true",
        "--seed",
        str(spec.rand_seed),
    ]
    if spec.lefthand:
        args += ["--lefthand", "true"]
    args += ["--tls.layout", spec.tls_layout]
    if spec.turn_lanes:
        args += ["--turn-lanes", str(spec.turn_lanes)]
    if spec.tls_join:
        args += ["--tls.join", "true", "--tls.join-dist", "60"]
    return args


def build_network(spec: NetworkSpec, cache_dir: Path | None = None) -> Path:
    """Return the path of the network file for ``spec``, building it if needed."""
    if spec.kind == "file":
        assert spec.path is not None
        path = Path(spec.path)
        if not path.exists():
            raise FileNotFoundError(path)
        return path
    out_dir = cache_dir or CACHE_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{spec.kind}_{spec_hash(spec)}.net.xml"
    if out.exists():
        return out
    cmd = [str(sumo_paths.binary("netgenerate"))]
    if spec.kind == "grid":
        cmd += [
            "--grid",
            "--grid.x-number",
            str(spec.cols),
            "--grid.y-number",
            str(spec.rows),
            "--grid.length",
            str(spec.block_length),
        ]
        if spec.attach_roads:
            cmd += ["--grid.attach-length", str(spec.block_length)]
    else:  # irregular
        cmd += [
            "--rand",
            "--rand.iterations",
            str(spec.rand_iterations),
            "--rand.min-distance",
            str(spec.rand_min_distance or max(80.0, spec.block_length * 0.5)),
            "--rand.max-distance",
            str(spec.block_length * 1.5),
            "--rand.min-angle",
            "60",
            "--rand.neighbor-dist5",
            "0",
            "--rand.neighbor-dist6",
            "0",
        ]
    cmd += _common_args(spec)
    # unique per process and thread: parallel builds
    tmp = out.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp.xml")
    cmd += ["-o", str(tmp)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"netgenerate failed: {proc.stderr}")
    try:
        tmp.replace(out)
    except PermissionError:
        # another process or thread finished the same (deterministic) build first and holds the file
        if not out.exists():
            raise
        tmp.unlink(missing_ok=True)
    return out
