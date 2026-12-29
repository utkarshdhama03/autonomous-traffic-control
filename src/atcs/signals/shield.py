"""Safety shield: the only component that produces signal states.

Per traffic light it runs GREEN(p) -> YELLOW -> ALL_RED -> GREEN(q):

* links losing green show yellow for ``yellow`` seconds, then red for ``all_red`` seconds before
  any link gains green; links green in both phases keep their green throughout (they never
  lose it, so they never need a yellow);
* a green phase lasts at least ``min_green``; after ``max_green`` it is ended if another phase
  has waiting vehicles (switching to the requested phase, else the one with most waiting);
* every state written is checked for two conflicting protected greens.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum

import numpy as np

from atcs.config import ShieldSpec
from atcs.signals.network_signals import GREEN, TLSInfo


class Mode(Enum):
    GREEN = "green"
    YELLOW = "yellow"
    ALL_RED = "all_red"


class ShieldViolation(RuntimeError):
    pass


class Shield:
    def __init__(self, info: TLSInfo, spec: ShieldSpec, initial_phase: int = 0) -> None:
        self.info = info
        self.spec = spec
        self.mode = Mode.GREEN
        self.phase = initial_phase
        self.target = initial_phase
        self.mode_start = 0.0
        self.green_start = 0.0
        self.forced_switches = 0
        self._eps = 1e-6

    # ------------------------------------------------------------------ state strings
    def _green_state(self, p: int) -> str:
        return self._with_off(self.info.phases[p])

    def _with_off(self, s: str) -> str:
        if not self.info.always_off.any():
            return s
        return "".join("O" if off else ch for ch, off in zip(s, self.info.always_off, strict=True))

    def _transition_state(self, yellow: bool) -> str:
        cur = self.info.phases[self.phase]
        tgt = self.info.phases[self.target]
        out = []
        for c, t in zip(cur, tgt, strict=True):
            if c in GREEN and t in GREEN:
                out.append(c)  # keeps green through the transition
            elif c in GREEN:
                out.append("y" if yellow else "r")
            else:
                out.append("r")
        return self._with_off("".join(out))

    def state(self) -> str:
        if self.mode is Mode.GREEN:
            return self._green_state(self.phase)
        return self._transition_state(yellow=self.mode is Mode.YELLOW)

    # ------------------------------------------------------------------ stepping
    def time_in_phase(self, t: float) -> float:
        return t - self.green_start if self.mode is Mode.GREEN else 0.0

    def needs_waiting(self, t: float) -> bool:
        """Waiting vehicles only matter for the max-green rule."""
        return self.mode is Mode.GREEN and t - self.green_start + self._eps >= self.spec.max_green

    def step(
        self, t: float, request: int | None, waiting_per_phase: Sequence[float] | np.ndarray
    ) -> str:
        """Advance to time ``t`` and return the state to show during [t, t + step)."""
        sp = self.spec
        if self.mode is Mode.GREEN:
            elapsed = t - self.green_start
            want = self.phase if request is None else int(request)
            if not 0 <= want < self.info.n_phases:
                raise ValueError(f"{self.info.id}: invalid phase request {want}")
            others = [
                q for q in range(self.info.n_phases) if q != self.phase and waiting_per_phase[q] > 0
            ]
            if elapsed + self._eps >= sp.max_green and others and want == self.phase:
                want = max(others, key=lambda q: (waiting_per_phase[q], -q))
                self.forced_switches += 1
            if want != self.phase and elapsed + self._eps >= sp.min_green:
                self.target = want
                self.mode = Mode.YELLOW
                self.mode_start = t
        if self.mode is Mode.YELLOW and t - self.mode_start + self._eps >= sp.yellow:
            self.mode = Mode.ALL_RED
            self.mode_start = t
        if self.mode is Mode.ALL_RED and t - self.mode_start + self._eps >= sp.all_red:
            self.mode = Mode.GREEN
            self.phase = self.target
            self.green_start = t
            self.mode_start = t
        st = self.state()
        bad = self.info.conflicts(st)
        if bad:
            raise ShieldViolation(f"{self.info.id}: conflicting protected greens {bad} in {st}")
        return st


def waiting_per_phase(info: TLSInfo, link_waiting: np.ndarray, current: int) -> np.ndarray:
    """Waiting vehicles that only another phase would serve (per phase)."""
    cur = info.phase_links[current]
    return np.array(
        [float(link_waiting[info.phase_links[q] & ~cur].sum()) for q in range(info.n_phases)]
    )
