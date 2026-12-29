# Greater Noida OpenStreetMap extract

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL)
https://www.openstreetmap.org/copyright. Derived networks in `data/networks/greater_noida/` are
also ODbL.

- `raw_main_roads.osm`: Overpass API, main roads (motorway…tertiary incl. links), bbox
  28.435,77.465,28.525,77.550, `osm_base` 2026-12-27T21:34:50Z, downloaded without user metadata.
- Query: `way["highway"~"^(motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link)$"](28.435,77.465,28.525,77.550);(._;>;);out body;`
- Rebuild the networks: `uv run atcs build-osm` (config `configs/networks/greater_noida.yaml`).
- `basemap.json.gz`: background of the dashboard map (display only, never simulated). Overpass API,
  `osm_base` 2026-12-28T10:42:06Z, bbox 28.435,77.460,28.530,77.550, `[out:json]`, `out tags geom`:
  ways with building, highway, landuse, leisure, natural, waterway, railway or amenity; nodes with
  place, railway=station, shop=mall, and named hospitals, universities, colleges and police.
  Compacted with `uv run atcs build-basemap <extract.json>`; relations are left out.
