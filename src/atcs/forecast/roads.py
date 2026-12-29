"""Per-road measurements, sampled the same way for training data, live forecasts and policies.

Congestion of a road = how full it is: vehicles on it divided by the vehicles that fit
(lanes x length / 7.5 m), 0 empty to 1 full. Every value is the mean of six samples in one minute.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import sumolib

from atcs.signals.observation import VEHICLE_SPACING

SAMPLE_EVERY = 10.0  # s
MINUTE = 60.0
HORIZONS = (5, 10, 15)  # minutes ahead
WINDOW = 10  # minutes of history the model sees
N_DYNAMIC = 3  # fill, standing share, relative speed


class RoadMap:
    """Roads (non-internal edges) of a network and which roads feed which."""

    def __init__(self, net_file: str | Path) -> None:
        net = sumolib.net.readNet(str(net_file))
        edges = sorted((e for e in net.getEdges(False)), key=lambda e: e.getID())
        self.ids = [e.getID() for e in edges]
        self.index = {e: i for i, e in enumerate(self.ids)}
        n = len(edges)
        lanes = np.array([e.getLaneNumber() for e in edges], float)
        length = np.array([e.getLength() for e in edges], float)
        self.capacity = np.maximum(1.0, lanes * length / VEHICLE_SPACING)
        self.speed = np.array([max(e.getSpeed(), 0.1) for e in edges], float)
        self.up = np.zeros((n, n), np.float32)  # row i averages the roads that feed road i
        self.down = np.zeros((n, n), np.float32)
        for i, e in enumerate(edges):
            for o in e.getOutgoing():
                j = self.index.get(o.getID())
                if j is not None:
                    self.down[i, j] = 1
                    self.up[j, i] = 1
        entry, leave = self.up.sum(1) == 0, self.down.sum(1) == 0
        self.up /= np.maximum(self.up.sum(1, keepdims=True), 1)
        self.down /= np.maximum(self.down.sum(1, keepdims=True), 1)
        self.static = np.stack(
            [np.log(length) / 7.0, lanes / 4.0, entry.astype(float), leave.astype(float)], 1
        ).astype(np.float32)


def features(road: RoadMap, minutes: np.ndarray) -> np.ndarray:
    """[T, E, 3] minute means -> [T, E, F]: own state, neighbours' and network mean fill."""
    fill = minutes[..., 0]
    t, e = fill.shape
    parts = [
        minutes,
        (fill @ road.up.T)[..., None],
        (fill @ road.down.T)[..., None],
        np.broadcast_to(fill.mean(1, keepdims=True), (t, e))[..., None],
        np.broadcast_to(road.static, (t, *road.static.shape)),
    ]
    return np.concatenate(parts, -1).astype(np.float32)


N_FEATURES = N_DYNAMIC + 3 + 4


class RoadRecorder:
    """Samples every road through a SUMO connection; ``minutes`` holds one [E, 3] row a minute."""

    def __init__(self, road: RoadMap) -> None:
        self.road = road
        self.minutes: list[np.ndarray] = []
        self._sum = np.zeros((len(road.ids), N_DYNAMIC))
        self._n = 0
        self._next = SAMPLE_EVERY

    def step(self, conn: Any, t: float) -> bool:
        """Call once per simulation step; True when a new minute was completed."""
        if t + 1e-9 < self._next:
            return False
        self._next += SAMPLE_EVERY
        edge = conn.edge
        for i, e in enumerate(self.road.ids):
            n = edge.getLastStepVehicleNumber(e)
            if n:
                self._sum[i, 0] += n / self.road.capacity[i]
                self._sum[i, 1] += edge.getLastStepHaltingNumber(e) / n
                self._sum[i, 2] += min(edge.getLastStepMeanSpeed(e) / self.road.speed[i], 1.5)
            else:
                self._sum[i, 2] += 1.0  # an empty road is a free road
        self._n += 1
        if self._n < round(MINUTE / SAMPLE_EVERY):
            return False
        self.minutes.append((self._sum / self._n).astype(np.float32))
        self._sum[:] = 0
        self._n = 0
        return True
