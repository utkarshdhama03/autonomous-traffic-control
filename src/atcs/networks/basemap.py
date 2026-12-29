"""Background map for the dashboard: buildings, streets, green areas, water and names from OSM.

Display only. Nothing here reaches the simulation, which uses the built SUMO networks.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from atcs.networks.geo import lonlat_to_xy

BASEMAP = Path("data/osm/greater_noida/basemap.json.gz")
ROADS = {  # OSM highway value -> drawing class (0 = widest)
    **dict.fromkeys(("motorway", "trunk", "primary"), 0),
    **dict.fromkeys(("motorway_link", "trunk_link", "primary_link", "secondary"), 1),
    **dict.fromkeys(("secondary_link", "tertiary", "tertiary_link"), 2),
    **dict.fromkeys(("residential", "unclassified", "living_street"), 3),
    "service": 4,
}
GREEN = {
    "landuse": {"grass", "recreation_ground", "forest", "village_green"},
    "leisure": {"park", "pitch", "golf_course", "garden", "playground", "stadium"},
    "natural": {"wood", "scrub", "grassland"},
}
PLACES = {"suburb", "village", "neighbourhood", "hamlet", "quarter"}
POI = {"hospital", "university", "college", "police"}


def _kind(tags: dict[str, str]) -> str | None:
    if "building" in tags:
        return "building"
    if tags.get("natural") == "water" or tags.get("landuse") == "basin":
        return "water"
    if any(tags.get(k) in v for k, v in GREEN.items()):
        return "green"
    if tags.get("amenity") in POI or tags.get("landuse") in ("industrial", "commercial"):
        return "campus"
    return None


def _name(tags: dict[str, str]) -> str:
    return tags.get("name:en") or tags.get("name", "")


def compact(raw: Path, out: Path = BASEMAP) -> dict[str, int]:
    """Overpass JSON (``out tags geom``) -> the small file kept in the repository."""
    data = json.loads(raw.read_text(encoding="utf-8"))
    areas: dict[str, list[list[int]]] = {"building": [], "water": [], "green": [], "campus": []}
    roads: list[list[Any]] = []
    rail: list[list[int]] = []
    labels: list[list[Any]] = []

    def flat(geom: list[dict[str, float]]) -> list[int]:
        return [round(p[k] * 1e6) for p in geom for k in ("lat", "lon")]

    for e in data["elements"]:
        tags = e.get("tags", {})
        name = _name(tags)
        if e["type"] == "node":
            kind = "place" if tags.get("place") in PLACES else "station"
            if kind != "place" and tags.get("railway") != "station":
                kind = "poi"
            if name and (kind != "poi" or tags.get("amenity") in POI or "shop" in tags):
                labels.append([kind, name, round(e["lat"] * 1e6), round(e["lon"] * 1e6)])
            continue
        geom = e.get("geometry", [])
        if len(geom) < 2:
            continue
        if tags.get("highway") in ROADS:
            roads.append([ROADS[tags["highway"]], name, flat(geom)])
        elif tags.get("railway") in ("rail", "subway"):
            rail.append(flat(geom))
        elif geom[0] == geom[-1] and (area := _kind(tags)):
            areas[area].append(flat(geom[:-1]))
            if name and area != "building":
                lat = sum(p["lat"] for p in geom[:-1]) / (len(geom) - 1)
                lon = sum(p["lon"] for p in geom[:-1]) / (len(geom) - 1)
                kind = "green" if area == "green" else "poi"
                labels.append([kind, name, round(lat * 1e6), round(lon * 1e6)])
    doc = {
        "osm_base": data["osm3s"]["timestamp_osm_base"],
        "areas": areas,
        "roads": roads,
        "rail": rail,
        "labels": labels,
    }
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    out.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    return {**{k: len(v) for k, v in areas.items()}, "roads": len(roads), "labels": len(labels)}


def load(net_file: Path, path: Path = BASEMAP) -> dict[str, Any]:
    """The background map in the coordinates (metres) of a SUMO network."""
    doc: dict[str, Any] = json.loads(gzip.decompress(path.read_bytes()))

    def project(flat: list[int]) -> list[float]:
        out: list[float] = []
        for lat, lon in zip(flat[::2], flat[1::2], strict=True):
            x, y = lonlat_to_xy(net_file, lat / 1e6, lon / 1e6)
            out += [round(x, 1), round(y, 1)]
        return out

    return {
        "osm_base": doc["osm_base"],
        "areas": {k: [project(a) for a in v] for k, v in doc["areas"].items()},
        "roads": [[c, name, project(p)] for c, name, p in doc["roads"]],
        "rail": [project(p) for p in doc["rail"]],
        "labels": [[k, name, *project([lat, lon])] for k, name, lat, lon in doc["labels"]],
    }
