"""Longitude/latitude -> SUMO network coordinates without pyproj (UTM forward projection).

netconvert stores ``+proj=utm +zone=Z`` and a ``netOffset`` in the network's ``<location>``;
x = UTM easting + offset_x, y = UTM northing + offset_y (northern hemisphere).
"""

from __future__ import annotations

import math
import re
from functools import cache
from pathlib import Path

A = 6_378_137.0
F = 1 / 298.257223563
K0 = 0.9996
E2 = F * (2 - F)
EP2 = E2 / (1 - E2)


def utm_forward(lat: float, lon: float, zone: int) -> tuple[float, float]:
    phi = math.radians(lat)
    lam = math.radians(lon)
    lam0 = math.radians((zone - 1) * 6 - 180 + 3)
    n = A / math.sqrt(1 - E2 * math.sin(phi) ** 2)
    t = math.tan(phi) ** 2
    c = EP2 * math.cos(phi) ** 2
    a = math.cos(phi) * (lam - lam0)
    m = A * (
        (1 - E2 / 4 - 3 * E2**2 / 64 - 5 * E2**3 / 256) * phi
        - (3 * E2 / 8 + 3 * E2**2 / 32 + 45 * E2**3 / 1024) * math.sin(2 * phi)
        + (15 * E2**2 / 256 + 45 * E2**3 / 1024) * math.sin(4 * phi)
        - (35 * E2**3 / 3072) * math.sin(6 * phi)
    )
    x = (
        K0
        * n
        * (a + (1 - t + c) * a**3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * EP2) * a**5 / 120)
    )
    x += 500_000.0
    y = K0 * (
        m
        + n
        * math.tan(phi)
        * (
            a * a / 2
            + (5 - t + 9 * c + 4 * c * c) * a**4 / 24
            + (61 - 58 * t + t * t + 600 * c - 330 * EP2) * a**6 / 720
        )
    )
    return x, y


@cache
def _location(net_file: str) -> tuple[int, float, float]:
    head = Path(net_file).read_text(encoding="utf-8")[:20000]
    m = re.search(r'<location netOffset="([-\d.]+),([-\d.]+)"[^>]*projParameter="([^"]*)"', head)
    if not m:
        raise ValueError(f"{net_file}: no geo-referenced <location>")
    zone_m = re.search(r"\+zone=(\d+)", m.group(3))
    if not zone_m or "+proj=utm" not in m.group(3) or "+south" in m.group(3):
        raise ValueError(f"unsupported projection: {m.group(3)}")
    return int(zone_m.group(1)), float(m.group(1)), float(m.group(2))


def lonlat_to_xy(net_file: Path, lat: float, lon: float) -> tuple[float, float]:
    zone, ox, oy = _location(str(net_file))
    x, y = utm_forward(lat, lon, zone)
    return x + ox, y + oy
