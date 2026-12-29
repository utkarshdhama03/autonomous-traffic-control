"""One small GRU shared by all roads: ten minutes of a road's state -> its fill 5, 10, 15 min ahead.

The network predicts the change from the last value, so an output of zero is the persistence
baseline. Nothing depends on the number of roads: the same weights run on any map.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn

from atcs.forecast.roads import HORIZONS, N_FEATURES, WINDOW, RoadMap, RoadRecorder, features


class ForecastGRU(nn.Module):
    def __init__(self, hidden: int = 48) -> None:
        super().__init__()
        self.hidden = hidden
        self.gru = nn.GRU(N_FEATURES, hidden, batch_first=True)
        self.head = nn.Linear(hidden, len(HORIZONS))
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """[B, WINDOW, F] -> [B, 3] fill."""
        _, h = self.gru(x)
        out: torch.Tensor = x[:, -1, :1] + self.head(h[-1])
        return out


def save_model(model: ForecastGRU, path: Path, meta: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"hidden": model.hidden, "model": model.state_dict(), "meta": meta}, path)


def load_model(path: str | Path) -> ForecastGRU:
    state = torch.load(path, map_location="cpu", weights_only=True)
    model = ForecastGRU(state["hidden"])
    model.load_state_dict(state["model"])
    model.eval()
    return model


class LiveForecaster:
    """Runs the GRU inside a simulation: ``step`` every second, a new forecast every minute."""

    def __init__(self, checkpoint: str | Path, net_file: str | Path) -> None:
        self.model = load_model(checkpoint)
        self.road = RoadMap(net_file)
        self.recorder = RoadRecorder(self.road)
        self.forecast: np.ndarray | None = None  # [E, 3], None in the first ten minutes

    def step(self, conn: Any, t: float) -> bool:
        if not self.recorder.step(conn, t):
            return False
        last = self.recorder.minutes[-WINDOW:]
        if len(last) == WINDOW:
            x = features(self.road, np.stack(last)).transpose(1, 0, 2)
            with torch.no_grad():
                y = self.model(torch.from_numpy(x))
            self.forecast = y.clamp(0, 1).numpy()
        return True

    @property
    def now(self) -> np.ndarray | None:
        """Fill of every road in the last full minute."""
        return self.recorder.minutes[-1][:, 0] if self.recorder.minutes else None

    def ahead(self, horizon: int = 0) -> np.ndarray:
        """Best available estimate: the forecast, else the current fill, else empty."""
        if self.forecast is not None:
            out: np.ndarray = self.forecast[:, horizon]
            return out
        return self.now if self.now is not None else np.zeros(len(self.road.ids), np.float32)
