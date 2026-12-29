"""Signal layer: the single path from any controller to SUMO's traffic lights.

    controller request ─┐
    emergency priority ─┼─► arbitration (override > emergency > controller) ─► Shield ─► SUMO
    manual override ────┘

Plugged into ``SimRunner`` as a ``StepHook``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import numpy as np

from atcs.config import ShieldSpec, SimSpec
from atcs.controllers.base import Controller, ControllerContext
from atcs.scenarios.demand import EMERGENCY_TYPE
from atcs.signals.network_signals import NetworkSignals, load_network_signals
from atcs.signals.observation import IntersectionObs, ObservationBuilder
from atcs.signals.override import ManualOverride
from atcs.signals.priority import EmergencyPriority
from atcs.signals.shield import Mode, Shield, waiting_per_phase
from atcs.sim.runner import SimRunner


class SignalLayer:
    def __init__(
        self,
        controller: Controller,
        sim: SimSpec,
        shield: ShieldSpec,
        seed: int,
        override: ManualOverride | None = None,
        emergency_range: float = 200.0,
        record: bool = False,
        on_decision: Callable[[SignalLayer, float], None] | None = None,
    ) -> None:
        self.controller = controller
        self.sim = sim
        self.shield_spec = shield
        self.seed = seed
        self.override = override or ManualOverride()
        self.emergency_range = emergency_range
        self.record = record
        self.on_decision = on_decision
        self.trace: list[tuple[float, str, str, int | None, str, bool]] = []
        self.latencies: list[float] = []
        self.requests: dict[str, int] = {}
        self.source: dict[str, str] = {}
        self.last_state: dict[str, str] = {}
        self.next_decision = 0.0

    # ------------------------------------------------------------------ StepHook
    def on_start(self, runner: SimRunner) -> None:
        self.runner = runner
        self.conn: Any = runner.conn
        self.ns: NetworkSignals = load_network_signals(runner.net_file)
        self.shield_specs = {tid: self.shield_spec for tid in self.ns.tls}
        if self.shield_spec.all_red_mode == "geometric":
            from atcs.signals.clearance import all_red_times

            times = all_red_times(runner.net_file, self.ns, self.shield_spec.all_red)
            self.shield_specs = {
                tid: self.shield_spec.model_copy(update={"all_red": times[tid]})
                for tid in self.ns.tls
            }
        self.shields = {
            tid: Shield(info, self.shield_specs[tid]) for tid, info in self.ns.tls.items()
        }
        self.obs_builder = ObservationBuilder(self.conn, self.ns, self.sim.detector_range)
        self.emergency = EmergencyPriority(
            self.ns, self.emergency_range, enabled=self.sim.emergency_priority
        )
        self.ev_type: dict[str, bool] = {}
        ctx = ControllerContext(self.sim, self.shield_spec, self.seed, runner.net_file)
        self.controller.reset(self.ns, ctx)
        self.forecaster: Any = None
        if self.controller.forecast_checkpoint is not None:
            from atcs.forecast.model import LiveForecaster

            self.forecaster = LiveForecaster(self.controller.forecast_checkpoint, runner.net_file)
            index = self.forecaster.road.index
            self.link_roads = {
                tid: np.array(
                    [
                        [index[ln.rsplit("_", 1)[0]] for ln in (ls[0].in_lane, ls[0].out_lane)]
                        for ls in info.links
                    ]
                )
                for tid, info in self.ns.tls.items()
            }
        self.requests = {tid: 0 for tid in self.ns.tls}

    def _is_emergency(self, vid: str) -> bool:
        if vid not in self.ev_type:
            self.ev_type[vid] = self.conn.vehicle.getTypeID(vid) == EMERGENCY_TYPE
        return self.ev_type[vid]

    def observations(self) -> dict[str, IntersectionObs]:
        out = {}
        t = self.runner.time
        ahead = self.forecaster.ahead() if self.forecaster is not None else None
        for tid, info in self.ns.tls.items():
            sh = self.shields[tid]
            in_tr = sh.mode is not Mode.GREEN
            out[tid] = self.obs_builder.build(
                info,
                sh.target if in_tr else sh.phase,
                in_tr,
                sh.time_in_phase(t),
                self.last_state.get(tid, sh.state()),
            )
            if ahead is not None:
                out[tid].forecast = ahead[self.link_roads[tid]]
        return out

    def on_step(self, runner: SimRunner) -> None:
        t = runner.time
        self.obs_builder.refresh()
        if self.forecaster is not None:
            self.forecaster.step(self.conn, t)
        if self.sim.emergency_priority:
            self.emergency.track(
                list(self.conn.simulation.getDepartedIDList()),
                list(self.conn.simulation.getArrivedIDList()),
                self._is_emergency,
            )
        if t + 1e-9 >= self.next_decision:
            obs = self.observations()
            t0 = time.perf_counter()
            req = self.controller.act(obs, t)
            self.latencies.append((time.perf_counter() - t0) * 1000.0)
            self.requests.update(req)
            self.next_decision += self.sim.decision_interval
            if self.on_decision is not None:
                self.on_decision(self, t)
        current = {tid: sh.phase for tid, sh in self.shields.items()}
        ev_req = self.emergency.requests(self.conn, current) if self.sim.emergency_priority else {}
        for tid, sh in self.shields.items():
            ov = self.override.request(tid)
            request: int | None
            if ov is not None:
                request, src = ov, "override"
            elif tid in ev_req:
                request, src = ev_req[tid], "emergency"
            else:
                request, src = self.requests.get(tid), "controller"
            self.source[tid] = src
            info = self.ns.tls[tid]
            wpp: np.ndarray | list[float] = [0.0] * info.n_phases
            if self.record or sh.needs_waiting(t):
                wpp = waiting_per_phase(info, self.obs_builder.link_waiting(info), sh.phase)
            phase_before = sh.phase
            st = sh.step(t, request, wpp)
            if self.record:
                others = bool(any(wpp[q] > 0 for q in range(info.n_phases) if q != phase_before))
                self.trace.append((t, tid, st, request, src, others))
            if self.last_state.get(tid) != st:
                self.conn.trafficlight.setRedYellowGreenState(tid, st)
                self.last_state[tid] = st

    # ------------------------------------------------------------------ summary
    def stats(self) -> dict[str, float]:
        lat = np.asarray(self.latencies) if self.latencies else np.zeros(1)
        return {
            "decision_latency_ms_mean": float(lat.mean()),
            "decision_latency_ms_p95": float(np.percentile(lat, 95)),
            "forced_switches": float(sum(s.forced_switches for s in self.shields.values())),
            "emergency_activations": float(self.emergency.activations),
        }
