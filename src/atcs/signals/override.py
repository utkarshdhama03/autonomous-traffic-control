"""Manual override: hold a phase at an intersection, or return it to automatic control."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ManualOverride:
    holds: dict[str, int] = field(default_factory=dict)
    log: list[dict[str, Any]] = field(default_factory=list)

    def hold(self, tls: str, phase: int, t: float, source: str = "user") -> None:
        self.holds[tls] = phase
        self.log.append({"t": t, "tls": tls, "action": "hold", "phase": phase, "source": source})

    def release(self, tls: str, t: float, source: str = "user") -> None:
        if self.holds.pop(tls, None) is not None:
            self.log.append({"t": t, "tls": tls, "action": "auto", "phase": None, "source": source})

    def request(self, tls: str) -> int | None:
        return self.holds.get(tls)
