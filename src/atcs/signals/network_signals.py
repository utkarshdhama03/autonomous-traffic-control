"""Static signal model read from a SUMO network file.

For every traffic light: its links (signal link index -> connection), the explicit mapping from
signal link index to the junction's request index, the link x link foe/response matrices from the
junction's ``<request>`` rows, and the green phases derived from the network's own programs.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

GREEN = frozenset("Gg")


@dataclass(frozen=True)
class Link:
    index: int  # signal link index (position in the state string)
    junction: str
    request_index: int  # index in the junction's <request> numbering
    from_edge: str
    to_edge: str
    in_lane: str
    out_lane: str
    via: str | None
    direction: str


@dataclass
class TLSInfo:
    id: str
    n_links: int
    links: list[list[Link]]  # per signal index (a signal index may control several connections)
    foes: np.ndarray  # bool [n_links, n_links]: the two links conflict
    yields: np.ndarray  # bool [n_links, n_links]: [i, j] = link i must yield to link j
    phases: list[str]  # green phase states, each a string of length n_links
    phase_links: np.ndarray  # bool [n_phases, n_links]: link is green (G or g) in phase
    always_off: np.ndarray  # bool [n_links]: link is 'O'/'o' in every program phase
    junctions: list[str] = field(default_factory=list)
    _checked: dict[str, list[tuple[int, int]]] = field(default_factory=dict, repr=False)

    @property
    def n_phases(self) -> int:
        return len(self.phases)

    def in_lanes(self) -> list[str]:
        return sorted({c.in_lane for cs in self.links for c in cs})

    def out_lanes(self) -> list[str]:
        return sorted({c.out_lane for cs in self.links for c in cs})

    def conflicts(self, state: str) -> list[tuple[int, int]]:
        """Pairs of conflicting links that are both protected green ('G'). A signal shows few
        distinct states, so each one is checked once and remembered."""
        if state not in self._checked:
            g = np.array([ch == "G" for ch in state])
            bad = np.argwhere(np.triu(self.foes & g[:, None] & g[None, :], 1))
            self._checked[state] = [(int(i), int(j)) for i, j in bad]
        return self._checked[state]


@dataclass
class NetworkSignals:
    tls: dict[str, TLSInfo]
    lane_length: dict[str, float]
    lefthand: bool
    edge_nodes: dict[str, tuple[str, str]] = field(default_factory=dict)  # edge -> (from, to)
    # signal in-lane -> lanes further upstream on the same road, as (lane, metres from the end of
    # that lane to the stop line, length of that lane)
    upstream: dict[str, list[tuple[str, float, float]]] = field(default_factory=dict)

    def neighbors(self) -> dict[str, list[str]]:
        """Signals directly connected by a road (either direction)."""
        owner = {j: tid for tid, info in self.tls.items() for j in info.junctions}
        nb: dict[str, set[str]] = {tid: set() for tid in self.tls}
        for tid, info in self.tls.items():
            for links in info.links:
                for ln in links:
                    nodes = self.edge_nodes.get(ln.to_edge)
                    other = owner.get(nodes[1]) if nodes else None
                    if other is not None and other != tid:
                        nb[tid].add(other)
                        nb[other].add(tid)
        return {tid: sorted(v) for tid, v in nb.items()}

    @property
    def ids(self) -> list[str]:
        return sorted(self.tls)


def _request_indices(
    inc_lanes: list[str], lane_conns: dict[str, list[tuple[str, str]]]
) -> dict[tuple[str, str], int]:
    """SUMO numbers a junction's links by walking ``incLanes`` in order and, for each lane, its
    outgoing connections in file order. Returns (from lane, to lane) -> request index."""
    out: dict[tuple[str, str], int] = {}
    idx = 0
    for lane in inc_lanes:
        for key in lane_conns.get(lane, []):
            out[key] = idx
            idx += 1
    return out


UPSTREAM_REACH = 500.0  # metres; longer than any detector range in use
SHORTEST_ROAD = 7.5  # metres; a shorter road cannot hold a queued vehicle


def _upstream(root: ET.Element, in_lanes: set[str]) -> dict[str, list[tuple[str, float, float]]]:
    """Follow every signal approach upstream through nodes where the road is only split (one
    incoming road, no signal). netgenerate cuts a road just before the signal to add a turn
    lane, which can leave less than a metre between that cut and the stop line. A road between two
    parts of a joined junction can be just as short; vehicles then wait for it inside the junction,
    so the junction lanes leading into it are added."""
    length = {ln.get("id", ""): float(ln.get("length", "0")) for ln in root.iter("lane")}
    from_node: dict[str, str] = {}
    n_in: dict[str, int] = {}
    for e in root.iter("edge"):
        if e.get("function") != "internal":
            from_node[e.get("id", "")] = e.get("from", "")
            n_in[e.get("to", "")] = n_in.get(e.get("to", ""), 0) + 1
    feeders: dict[str, list[tuple[str, str | None]]] = {}
    signal_nodes = {
        j.get("id") for j in root.iter("junction") if "traffic_light" in j.get("type", "")
    }
    inside: dict[str, dict[str, float]] = {}  # lane -> junction lanes into it, metres to its start
    for c in root.iter("connection"):
        if c.get("from", "").startswith(":"):
            into = inside.setdefault(f"{c.get('to')}_{c.get('toLane')}", {})
            via = c.get("via")
            into[f"{c.get('from')}_{c.get('fromLane')}"] = length[via] if via else 0.0
        else:
            to = f"{c.get('to')}_{c.get('toLane')}"
            feeders.setdefault(to, []).append(
                (f"{c.get('from')}_{c.get('fromLane')}", c.get("via"))
            )
    out: dict[str, list[tuple[str, float, float]]] = {}
    for start in in_lanes:
        segs: dict[str, tuple[float, float]] = {}
        stack = [(start, length[start])]
        while stack:
            lane, dist = stack.pop()
            node = from_node[lane.rsplit("_", 1)[0]]
            if dist >= UPSTREAM_REACH or n_in.get(node, 0) != 1 or node in signal_nodes:
                if dist < SHORTEST_ROAD:
                    for ln, d in inside.get(lane, {}).items():
                        segs[ln] = (dist + d, length[ln])
                continue
            for feeder, via in feeders.get(lane, []):
                d = dist
                if via is not None:
                    segs[via] = (d, length[via])
                    d += length[via]
                if feeder not in segs and feeder != start:
                    segs[feeder] = (d, length[feeder])
                    stack.append((feeder, d + length[feeder]))
        if segs:
            out[start] = [(ln, d, n) for ln, (d, n) in sorted(segs.items())]
    return out


def load_network_signals(net_file: str | Path) -> NetworkSignals:
    root = ET.parse(net_file).getroot()
    lefthand = root.get("lefthand", "false") == "true"
    lane_length: dict[str, float] = {}
    edge_to_node: dict[str, str] = {}
    edge_nodes: dict[str, tuple[str, str]] = {}
    for e in root.iter("edge"):
        if e.get("function") == "internal":
            continue
        eid = e.get("id", "")
        edge_to_node[eid] = e.get("to", "")
        edge_nodes[eid] = (e.get("from", ""), e.get("to", ""))
        for ln in e.iter("lane"):
            lane_length[ln.get("id", "")] = float(ln.get("length", "0"))

    junctions: dict[str, ET.Element] = {
        j.get("id", ""): j for j in root.iter("junction") if j.get("type") != "internal"
    }
    # connections of normal edges, in file order, per from-lane
    lane_conns: dict[str, list[tuple[str, str]]] = {}
    tl_conns: dict[str, list[ET.Element]] = {}
    for c in root.iter("connection"):
        frm = c.get("from", "")
        if frm.startswith(":"):
            continue
        in_lane = f"{frm}_{c.get('fromLane')}"
        out_lane = f"{c.get('to')}_{c.get('toLane')}"
        lane_conns.setdefault(in_lane, []).append((in_lane, out_lane))
        if c.get("tl"):
            tl_conns.setdefault(c.get("tl", ""), []).append(c)

    req_cache: dict[str, dict[tuple[str, str], int]] = {}
    rows_cache: dict[str, dict[int, tuple[str, str]]] = {}

    def junction_tables(jid: str) -> tuple[dict[tuple[str, str], int], dict[int, tuple[str, str]]]:
        if jid not in req_cache:
            j = junctions[jid]
            inc = (j.get("incLanes") or "").split()
            inc = [ln for ln in inc if not ln.startswith(":")]
            req_cache[jid] = _request_indices(inc, lane_conns)
            rows_cache[jid] = {
                int(r.get("index", "0")): (r.get("foes", ""), r.get("response", ""))
                for r in j.iter("request")
            }
        return req_cache[jid], rows_cache[jid]

    programs: dict[str, list[list[str]]] = {}
    for tl in root.iter("tlLogic"):
        programs.setdefault(tl.get("id", ""), []).append(
            [p.get("state", "") for p in tl.iter("phase")]
        )

    out: dict[str, TLSInfo] = {}
    for tid, conns in tl_conns.items():
        n = max(int(c.get("linkIndex", "0")) for c in conns) + 1
        links: list[list[Link]] = [[] for _ in range(n)]
        for c in conns:
            frm = c.get("from", "")
            in_lane = f"{frm}_{c.get('fromLane')}"
            out_lane = f"{c.get('to')}_{c.get('toLane')}"
            jid = edge_to_node[frm]
            req, _ = junction_tables(jid)
            link = Link(
                index=int(c.get("linkIndex", "0")),
                junction=jid,
                request_index=req[(in_lane, out_lane)],
                from_edge=frm,
                to_edge=c.get("to", ""),
                in_lane=in_lane,
                out_lane=out_lane,
                via=c.get("via"),
                direction=c.get("dir", ""),
            )
            links[link.index].append(link)
            for extra in ("linkIndex2",):
                if c.get(extra) is not None:
                    i2 = int(c.get(extra, "0"))
                    if i2 >= n:
                        links.extend([] for _ in range(i2 - n + 1))
                        n = i2 + 1
                    links[i2].append(link)
        foes = np.zeros((n, n), dtype=bool)
        yields = np.zeros((n, n), dtype=bool)
        for i in range(n):
            for j in range(n):
                if i == j:
                    continue
                for a in links[i]:
                    for b in links[j]:
                        if a.junction != b.junction:
                            continue
                        _, rows = junction_tables(a.junction)
                        f_a, r_a = rows[a.request_index]
                        k = len(f_a) - 1 - b.request_index
                        if f_a[k] == "1":
                            foes[i, j] = True
                        if r_a[len(r_a) - 1 - b.request_index] == "1":
                            yields[i, j] = True
        foes = foes | foes.T
        phases, off = _green_phases(programs.get(tid, []), n, foes, yields)
        phase_links = np.array([[ch in GREEN for ch in p] for p in phases], dtype=bool)
        out[tid] = TLSInfo(
            id=tid,
            n_links=n,
            links=links,
            foes=foes,
            yields=yields,
            phases=phases,
            phase_links=phase_links.reshape(len(phases), n),
            always_off=off,
            junctions=sorted({ln.junction for cs in links for ln in cs}),
        )
    upstream = _upstream(root, {ln for info in out.values() for ln in info.in_lanes()})
    return NetworkSignals(out, lane_length, lefthand, edge_nodes, upstream)


def _green_phases(
    programs: list[list[str]], n: int, foes: np.ndarray, yields: np.ndarray
) -> tuple[list[str], np.ndarray]:
    """Distinct green phases of the network's own programs, normalised to G/g/r.

    A phase qualifies if it has at least one green link and no yellow ('y'/'u'). If two
    conflicting links are both 'G', the one that must yield is demoted to 'g'."""
    all_states = [s for prog in programs for s in prog if len(s) == n]
    off = np.array(
        [bool(all_states) and all(s[i] in "Oo" for s in all_states) for i in range(n)], dtype=bool
    )
    seen: list[str] = []
    for s in all_states:
        if not any(ch in GREEN for ch in s) or any(ch in "yYu" for ch in s):
            continue
        chars = [ch if ch in GREEN else "r" for ch in s]
        for i in range(n):
            for j in range(n):
                if chars[i] == "G" and chars[j] == "G" and foes[i, j] and yields[i, j]:
                    chars[i] = "g"
        norm = "".join(chars)
        if norm not in seen:
            seen.append(norm)
    return seen, off
