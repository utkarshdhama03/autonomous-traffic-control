"""Independent checker for signal-state traces produced by the shield (used by tests and audits).

A trace is the sequence of states shown at one traffic light, one per simulation step.
"""

from __future__ import annotations

from collections.abc import Sequence

from atcs.config import ShieldSpec
from atcs.signals.network_signals import TLSInfo

GREEN = "Gg"


def check_trace(
    info: TLSInfo,
    spec: ShieldSpec,
    states: Sequence[str],
    other_waiting: Sequence[bool] | None = None,
    step: float = 1.0,
) -> list[str]:
    """Return a list of violations (empty = trace is safe).

    ``other_waiting[t]`` says whether a phase other than the green one had waiting vehicles at
    step t (needed for the max-green rule)."""
    v: list[str] = []
    yellow = round(spec.yellow / step)
    all_red = round(spec.all_red / step)
    min_g = round(spec.min_green / step)
    max_g = round(spec.max_green / step)
    phase_set = set(info.phases)

    def green_part(s: str) -> str:
        return "".join("r" if ch in "Oo" else ch for ch in s)

    n = info.n_links
    for t, s in enumerate(states):
        if len(s) != n:
            v.append(f"t={t}: state length {len(s)} != {n}")
            continue
        bad = info.conflicts(s)
        if bad:
            v.append(f"t={t}: conflicting protected greens {bad}")
        if green_part(s) in phase_set:
            continue
        # transition state (yellow or all-red): it may keep green only links that are green
        # in both the previous and the next phase
        greens = {k for k, ch in enumerate(s) if ch in GREEN}
        prev = next(
            (states[u] for u in range(t - 1, -1, -1) if green_part(states[u]) in phase_set), None
        )
        nxt = next(
            (states[u] for u in range(t + 1, len(states)) if green_part(states[u]) in phase_set),
            None,
        )
        for ref, name in ((prev, "previous"), (nxt, "next")):
            if ref is None:
                if name == "previous" and greens:
                    v.append(f"t={t}: transition state before any phase")
                continue
            if any(ref[k] not in GREEN for k in greens):
                v.append(f"t={t}: transition keeps a link green that the {name} phase does not")

    # per-link transitions and yellow durations
    for i in range(n):
        run_y = 0
        for t in range(1, len(states)):
            a, b = states[t - 1][i], states[t][i]
            if a in GREEN and b == "r":
                v.append(f"t={t} link {i}: green -> red without yellow")
            if a == "y" and b in GREEN:
                v.append(f"t={t} link {i}: yellow -> green")
            if b == "y":
                run_y = run_y + 1 if a == "y" else 1
            if a == "y" and b != "y" and run_y < yellow:
                v.append(f"t={t} link {i}: yellow lasted {run_y} < {yellow} steps")
            if b in GREEN and a == "r":
                # clearance: no link of this light was yellow in the last all_red steps
                for k in range(1, all_red + 1):
                    if t - k >= 0 and "y" in states[t - k]:
                        v.append(f"t={t} link {i}: green {k} step(s) after a yellow")
                        break

    # green phase durations (segments of identical phase states)
    segs: list[tuple[int, int, str]] = []  # (start, end_exclusive, state)
    t = 0
    while t < len(states):
        s = states[t]
        if "y" in s or green_part(s) not in phase_set:
            t += 1
            continue
        u = t
        while u < len(states) and states[u] == s:
            u += 1
        segs.append((t, u, s))
        t = u
    for g0, g1, _s in segs:
        completed = g1 < len(states)
        if completed and g1 - g0 < min_g:
            v.append(f"green segment at t={g0} lasted {g1 - g0} < {min_g} steps")
        if other_waiting is not None and g1 - g0 > max_g:
            for tt in range(g0 + max_g, g1):
                if other_waiting[tt]:
                    v.append(f"t={tt}: green beyond max ({tt - g0} steps) while others waited")
                    break
    return v
