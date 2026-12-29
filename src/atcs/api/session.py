"""API side of the live simulation: starts the worker process, keeps its newest snapshot."""

from __future__ import annotations

import json
import multiprocessing as mp
import queue
import threading
from typing import Any

from atcs.api.worker import worker_main

IDLE = json.dumps(
    {
        "status": "idle",
        "speed": 5.0,
        "run_id": 0,
        "config": {},
        "log": [],
        "view": None,
        "final": None,
    }
)


class Session:
    def __init__(self) -> None:
        self._ctx = mp.get_context("spawn")
        self._lock = threading.Lock()
        self._proc: Any = None
        self._commands: Any = None
        self.latest = IDLE
        self.seq = 0

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.is_alive()

    def send(self, op: str, **args: Any) -> None:
        """Queue a command; never waits for the simulation."""
        with self._lock:
            if not self.alive:
                if op != "start":
                    raise RuntimeError("no simulation is running")
                self._spawn()
            self._commands.put({"op": op, **args})

    def state(self) -> dict[str, Any]:
        out: dict[str, Any] = json.loads(self.latest)
        return out

    def _spawn(self) -> None:
        self._commands = self._ctx.Queue()
        snapshots = self._ctx.Queue(maxsize=2)
        self._proc = self._ctx.Process(
            target=worker_main, args=(self._commands, snapshots), daemon=True, name="atcs-sim"
        )
        self._proc.start()
        threading.Thread(target=self._read, args=(self._proc, snapshots), daemon=True).start()

    def _set(self, snapshot: str) -> None:
        self.latest = snapshot
        self.seq += 1

    def _read(self, proc: Any, snapshots: Any) -> None:
        while True:
            try:
                self._set(snapshots.get(timeout=0.5))
            except queue.Empty:
                if proc.is_alive():
                    continue
                if proc is self._proc and proc.exitcode != 0:  # libsumo can crash the process
                    state = self.state()
                    state["status"] = "error"
                    state["log"].append(
                        {
                            "n": (state["log"][-1]["n"] if state["log"] else 0) + 1,
                            "t": None,
                            "action": "simulation",
                            "text": f"The simulation process ended (code {proc.exitcode}). "
                            "Start a simulation to continue.",
                            "ok": False,
                        }
                    )
                    self._set(json.dumps(state))
                return

    def close(self) -> None:
        with self._lock:
            if self.alive:
                self._commands.put({"op": "quit"})
                self._proc.join(5)
                if self._proc.is_alive():
                    self._proc.terminate()
                    self._proc.join(5)
