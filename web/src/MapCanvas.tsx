import { useEffect, useMemo, useRef, useState } from "react";
import type { Basemap, Network, Place, Pt, Vehicle, View } from "./api";

const LAMP: Record<string, string> = { G: "#1fd67f", g: "#1fd67f", y: "#ffc21f", Y: "#ffc21f" };
const RED = "#ff4438";
/** length, width (m) and colour by vehicle kind; see KINDS in src/atcs/api/worker.py */
export const KINDS: [string, number, number, string][] = [
  ["Car", 4.4, 1.8, "#ffffff"],
  ["Two- or three-wheeler", 2.4, 1.1, "#7fd0ff"],
  ["Bus or truck", 10, 2.5, "#ffd166"],
  ["Emergency vehicle", 5.5, 2.2, "#ff5fc4"],
  ["Accident", 4.5, 2.2, "#ff7a1a"],
];
const TILE = 500; // m; background shapes are grouped in tiles so only visible ones are drawn
const ROAD_W = [15, 12, 9, 6.5, 4]; // drawn width (m) of background roads by class
const ROAD_MIN = [2.4, 1.9, 1.4, 0.8, 0.5]; // and the least width in pixels
const ROAD_FROM = [0, 0, 0, 0.13, 0.4]; // zoom (px per m) from which a class is shown

interface Cam {
  x: number;
  y: number;
  k: number; // pixels per metre
}
interface Props {
  net: Network;
  base: Basemap | null;
  view: View | null;
  runId: number;
  speed: number;
  /** percent full per road (sorted by id) to tint the map, or null */
  fill: number[] | null;
  selected: string | null;
  onSelect: (id: string | null) => void;
}

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const shortName = (n: string) => n.split(" (")[0]!;

function path(c: CanvasRenderingContext2D | Path2D, pts: Pt[]) {
  pts.forEach(([x, y], i) => (i ? c.lineTo(x, -y) : c.moveTo(x, -y)));
}

/* ---------------------------------------------------------------- background map */

type Tiles = Map<string, Path2D>;
interface Prepared {
  areas: Record<string, Tiles>;
  roads: Tiles[];
  rail: Tiles;
  names: { text: string; cls: number; x: number; y: number; angle: number; len: number }[];
}

function add(tiles: Tiles, flat: number[], close: boolean) {
  const key = `${Math.floor(flat[0]! / TILE)},${Math.floor(flat[1]! / TILE)}`;
  let p = tiles.get(key);
  if (!p) tiles.set(key, (p = new Path2D()));
  for (let i = 0; i < flat.length; i += 2) {
    if (i) p.lineTo(flat[i]!, -flat[i + 1]!);
    else p.moveTo(flat[i]!, -flat[i + 1]!);
  }
  if (close) p.closePath();
}

function prepare(b: Basemap): Prepared {
  const areas: Record<string, Tiles> = {};
  for (const [k, list] of Object.entries(b.areas)) {
    areas[k] = new Map();
    for (const a of list) add(areas[k]!, a, true);
  }
  const roads: Tiles[] = ROAD_W.map(() => new Map());
  const names: Prepared["names"] = [];
  for (const [cls, name, p] of b.roads) {
    add(roads[cls]!, p, false);
    if (!name) continue;
    // label on the longest straight piece
    let best = 0;
    let at = 0;
    for (let i = 0; i + 3 < p.length; i += 2) {
      const d = Math.hypot(p[i + 2]! - p[i]!, p[i + 3]! - p[i + 1]!);
      if (d > best) [best, at] = [d, i];
    }
    let angle = -Math.atan2(p[at + 3]! - p[at + 1]!, p[at + 2]! - p[at]!);
    if (Math.abs(angle) > Math.PI / 2) angle += Math.PI;
    names.push({ text: name, cls, x: (p[at]! + p[at + 2]!) / 2, y: (p[at + 1]! + p[at + 3]!) / 2, angle, len: best });
  }
  names.sort((a, z) => a.cls - z.cls || z.len - a.len);
  const rail: Tiles = new Map();
  for (const r of b.rail) add(rail, r, false);
  return { areas, roads, rail, names };
}

function each(tiles: Tiles | undefined, box: number[], f: (p: Path2D) => void) {
  const m = TILE * 1.5; // shapes may reach beyond the tile of their first point
  for (const [key, p] of tiles ?? []) {
    const [i, j] = key.split(",").map(Number) as Pt;
    if ((i + 1) * TILE + m > box[0]! && i * TILE - m < box[2]! && (j + 1) * TILE + m > box[1]! && j * TILE - m < box[3]!) f(p);
  }
}

function drawBase(c: CanvasRenderingContext2D, b: Prepared, k: number, box: number[]) {
  const area = (name: string, colour: string) => {
    c.fillStyle = css(colour);
    each(b.areas[name], box, (p) => c.fill(p));
  };
  area("campus", "--map-campus");
  area("green", "--map-green");
  area("water", "--map-water");
  if (k > 0.22) {
    area("building", "--map-building");
    if (k > 0.8) {
      c.strokeStyle = css("--map-building-line");
      c.lineWidth = 0.8 / k;
      each(b.areas.building, box, (p) => c.stroke(p));
    }
  }
  c.lineJoin = c.lineCap = "round";
  const width = (i: number) => Math.max(ROAD_W[i]!, ROAD_MIN[i]! / k);
  for (const casing of [true, false]) {
    if (casing && k < 0.3) continue;
    for (let i = ROAD_W.length - 1; i >= 0; i--) {
      if (k < ROAD_FROM[i]!) continue;
      c.strokeStyle = css(casing ? "--map-casing" : i < 3 ? "--map-main" : "--map-street");
      c.lineWidth = width(i) + (casing ? 2 / k : 0);
      each(b.roads[i], box, (p) => c.stroke(p));
    }
  }
  c.strokeStyle = css("--map-rail");
  c.lineWidth = Math.max(1.5, 1.6 / k);
  c.setLineDash([12 / k, 5 / k]);
  each(b.rail, box, (p) => c.stroke(p));
  c.setLineDash([]);
}

/* ---------------------------------------------------------------- simulated roads */

function drawRoads(c: CanvasRenderingContext2D, net: Network, k: number, real: boolean) {
  c.lineCap = "butt";
  c.lineJoin = "round";
  const pass = (colour: string, extra: number) => {
    c.strokeStyle = c.fillStyle = css(colour);
    for (const e of net.edges)
      for (const l of e.lanes) {
        c.lineWidth = Math.max(l.width + 0.3, (real ? 2.4 : 1.3) / k) + extra;
        c.beginPath();
        path(c, l.shape);
        c.stroke();
      }
    for (const j of net.junctions) {
      c.beginPath();
      path(c, j);
      c.closePath();
      c.fill();
      if (extra) {
        c.lineWidth = extra;
        c.stroke();
      }
    }
  };
  pass("--road-edge", 2.4 / k);
  pass("--road", 0);
  if (k < 1.2) return;
  c.strokeStyle = css("--paint"); // painted lane lines, once they are wide enough to see
  c.lineWidth = 0.18;
  c.setLineDash([3, 4.5]);
  for (const e of net.edges)
    for (let i = 1; i < e.lanes.length; i++) {
      const a = e.lanes[i - 1]!.shape;
      const b = e.lanes[i]!.shape;
      if (a.length !== b.length) continue;
      c.beginPath();
      path(c, a.map(([x, y], n) => [(x + b[n]![0]) / 2, (y + b[n]![1]) / 2] as Pt));
      c.stroke();
    }
  c.setLineDash([]);
}

/** Roads tinted by percent full; roads under 5% keep their normal colour. */
function drawFill(c: CanvasRenderingContext2D, net: Network, fill: number[], k: number) {
  const roads = [...net.edges].sort((a, b) => (a.id < b.id ? -1 : 1));
  c.strokeStyle = "#e0218a";
  c.lineCap = "butt";
  roads.forEach((e, i) => {
    const v = fill[i] ?? 0;
    if (v < 5) return;
    c.globalAlpha = Math.min(1, 0.15 + v / 70);
    for (const l of e.lanes) {
      c.lineWidth = Math.max(l.width + 0.3, 3.5 / k);
      c.beginPath();
      path(c, l.shape);
      c.stroke();
    }
  });
  c.globalAlpha = 1;
}

/* ---------------------------------------------------------------- names */

function drawNames(c: CanvasRenderingContext2D, net: Network, base: Basemap | null, prep: Prepared | null, k: number, screen: (x: number, y: number) => Pt, w: number, h: number) {
  const taken: number[][] = [];
  const free = (x: number, y: number, tw: number, th: number) => {
    const b = [x - tw / 2 - 4, y - th / 2 - 3, x + tw / 2 + 4, y + th / 2 + 3];
    if (b[2]! < 0 || b[0]! > w || b[3]! < 0 || b[1]! > h) return false;
    if (taken.some((t) => b[0]! < t[2]! && b[2]! > t[0]! && b[1]! < t[3]! && b[3]! > t[1]!)) return false;
    taken.push(b);
    return true;
  };
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.lineJoin = "round";
  const text = (s: string, x: number, y: number, colour: string) => {
    c.lineWidth = 3.5;
    c.strokeStyle = css("--map-halo");
    c.strokeText(s, x, y);
    c.fillStyle = css(colour);
    c.fillText(s, x, y);
  };
  // junctions of the simulation first: a road-sign plate beside the junction
  for (const p of net.places) {
    const [x, y] = screen(p.x, p.y);
    const s = shortName(p.name);
    c.font = "700 14px 'Overpass Variable', sans-serif";
    const tw = c.measureText(s).width + 16;
    const cx = x + tw / 2 + Math.max(12, 46 * k);
    const cy = y - Math.max(12, 46 * k);
    if (!free(cx, cy, tw, 22)) continue;
    c.beginPath();
    c.roundRect(cx - tw / 2, cy - 12, tw, 23, 4);
    c.fillStyle = "#006747";
    c.fill();
    c.strokeStyle = "#ffffff";
    c.lineWidth = 1.5;
    c.stroke();
    c.fillStyle = "#ffffff";
    c.fillText(s, cx, cy + 1);
  }
  // then keep the junctions themselves clear of other names
  for (const p of net.places) {
    const [x, y] = screen(p.x, p.y);
    if (k > 0.5) taken.push([x - 40 * k, y - 32 * k, x + 40 * k, y + 32 * k]);
  }
  if (!base || !prep) return;
  const order = { place: 0, station: 1, poi: 2, green: 3 };
  const from = { place: 0, station: 0.12, poi: 0.3, green: 0.7 };
  for (const [kind, name, lx, ly] of [...base.labels].sort((a, b) => order[a[0]] - order[b[0]])) {
    if (k < from[kind]) continue;
    const [x, y] = screen(lx, ly);
    c.font = `${kind === "place" ? "700 14px" : "500 12px"} 'Overpass Variable', sans-serif`;
    const s = kind === "station" ? `${name} metro` : name;
    if (free(x, y, c.measureText(s).width, 13)) text(s, x, y, kind === "green" ? "--map-green-text" : kind === "station" ? "--map-rail" : "--map-text");
  }
  c.font = "500 12px 'Overpass Variable', sans-serif";
  const used = new Map<string, Pt[]>();
  for (const n of prep.names) {
    if (k < (n.cls < 3 ? 0.18 : 1)) continue;
    const tw = c.measureText(n.text).width;
    const [x, y] = screen(n.x, n.y);
    if (n.cls >= 3 && tw > n.len * k * 1.6) continue;
    const seen = used.get(n.text) ?? [];
    if (seen.some(([a, b]) => Math.hypot(a - x, b - y) < 420)) continue; // one road, many OSM pieces
    const cos = Math.abs(Math.cos(n.angle));
    const sin = Math.abs(Math.sin(n.angle));
    if (!free(x, y, tw * cos + 12 * sin, tw * sin + 12 * cos)) continue;
    used.set(n.text, [...seen, [x, y]]);
    c.save();
    c.translate(x, y);
    c.rotate(n.angle);
    text(n.text, 0, 0, "--map-text");
    c.restore();
  }
}

/* ---------------------------------------------------------------- moving parts */

function drawSignals(c: CanvasRenderingContext2D, net: Network, view: View, k: number) {
  for (const s of net.signals) {
    const st = view.signals[s.id];
    if (!st) continue;
    const lanes = new Map<string, number[]>(); // links that share an entry lane share its stop line
    s.links.forEach((l, i) => {
      const key = l.from.join();
      lanes.set(key, [...(lanes.get(key) ?? []), i]);
    });
    for (const idx of lanes.values()) {
      const [a, b] = s.links[idx[0]!]!.from as [Pt, Pt];
      const len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      const nx = (b[1] - a[1]) / len;
      const ny = -(b[0] - a[0]) / len;
      const w = 3.2;
      c.lineWidth = Math.max(0.7, 4 / k);
      // left to right in driving direction: order links by how far right they turn
      const side = (i: number) => {
        const t = s.links[i]!.to[0]!;
        return (t[0] - b[0]) * nx + (t[1] - b[1]) * ny;
      };
      const order = [...idx].sort((p, q) => side(p) - side(q));
      order.forEach((i, n) => {
        const from = -w / 2 + (w * n) / order.length;
        const to = from + w / order.length;
        c.strokeStyle = LAMP[st.state[i] ?? "r"] ?? RED;
        c.beginPath();
        path(c, [
          [b[0] + nx * from, b[1] + ny * from],
          [b[0] + nx * to, b[1] + ny * to],
        ]);
        c.stroke();
      });
    }
  }
}

function drawVehicles(c: CanvasRenderingContext2D, vehicles: Vehicle[], k: number) {
  for (const [x, y, angle, kind] of vehicles) {
    const [, len, wid, colour] = KINDS[kind] ?? KINDS[0]!;
    const w = Math.max(wid, (kind >= 3 ? 5 : 2.4) / k); // stay visible when zoomed out
    const h = Math.max(len, (kind >= 3 ? 8 : 4) / k);
    c.save();
    c.translate(x, -y);
    c.rotate((angle * Math.PI) / 180);
    c.fillStyle = colour;
    if (k < 2) c.fillRect(-w / 2, 0, w, h);
    else {
      c.beginPath();
      c.roundRect(-w / 2, 0, w, h, w * 0.28);
      c.fill();
      if (kind !== 1) {
        c.fillStyle = "#27333a"; // windscreen and rear window
        c.fillRect(-w * 0.38, Math.min(h * 0.24, 1.3), w * 0.76, 0.75);
        if (kind !== 2) c.fillRect(-w * 0.36, h * 0.78, w * 0.72, 0.5);
      }
    }
    if (kind >= 3) {
      c.strokeStyle = colour;
      c.lineWidth = 2.5 / k;
      c.beginPath();
      c.arc(0, len / 2, 13 / k, 0, 2 * Math.PI);
      c.stroke();
    }
    c.restore();
  }
}

/** Positions between the last two received states, so vehicles glide instead of jumping. */
function between(a: View, b: View, f: number): Vehicle[] {
  if (f >= 1) return b.vehicles;
  const old = new Map(a.vehicles.map((v) => [v[4], v]));
  return b.vehicles.map((v) => {
    const o = old.get(v[4]);
    if (!o || Math.hypot(v[0] - o[0], v[1] - o[1]) > 40 * (b.t - a.t)) return v;
    const turn = ((v[2] - o[2] + 540) % 360) - 180;
    return [o[0] + (v[0] - o[0]) * f, o[1] + (v[1] - o[1]) * f, o[2] + turn * f, v[3], v[4]];
  });
}

/* ---------------------------------------------------------------- component */

export function MapCanvas({ net, base, view, runId, speed, selected, onSelect, fill }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const still = useRef<{ key: string; prep: Prepared | null; img: HTMLCanvasElement } | null>(null);
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const motion = useRef<{ run: number; from: View | null; to: View | null; at: number }>({ run: -1, from: null, to: null, at: 0 });
  const [size, setSize] = useState<[number, number]>([0, 0]);
  const [cam, setCam] = useState<Cam | null>(null);
  const [dark, setDark] = useState(() => matchMedia("(prefers-color-scheme: dark)").matches);
  const [fonts, setFonts] = useState(false);
  const prep = useMemo(() => (base ? prepare(base) : null), [base]);

  useEffect(() => {
    const o = new ResizeObserver(([e]) => setSize([e!.contentRect.width, e!.contentRect.height]));
    o.observe(box.current!);
    const m = matchMedia("(prefers-color-scheme: dark)");
    const f = () => setDark(m.matches);
    m.addEventListener("change", f);
    document.fonts.load("700 14px 'Overpass Variable'").then(() => setFonts(true), () => undefined);
    return () => {
      o.disconnect();
      m.removeEventListener("change", f);
    };
  }, []);

  const [w, h] = size;
  const [x0, y0, x1, y1] = net.bbox;
  const fit: Cam = {
    x: (x0 + x1) / 2,
    y: (y0 + y1) / 2,
    k: Math.max(0.01, 0.95 * Math.min(w / (x1 - x0), h / (y1 - y0))),
  };
  const near = (p: Place, k = 1.5): Cam => ({ x: p.x, y: p.y, k });
  // A real map opens between its first two named junctions; a generated grid is shown whole.
  const [p0, p1] = net.places;
  const home: Cam = p0 && p1 ? { x: (p0.x + p1.x) / 2, y: (p0.y + p1.y) / 2, k: Math.min(1, Math.max(0.3, h / 1000)) } : fit;
  const c = cam ?? home;
  const toScreen = (x: number, y: number): Pt => [w / 2 + (x - c.x) * c.k, h / 2 - (y - c.y) * c.k];

  useEffect(() => setCam(null), [net]);

  const draw = (vehicles: Vehicle[]) => {
    const dpr = devicePixelRatio || 1;
    const el = canvas.current!;
    const g = el.getContext("2d")!;
    const place = (ctx: CanvasRenderingContext2D) =>
      ctx.setTransform(c.k * dpr, 0, 0, c.k * dpr, (w / 2 - c.x * c.k) * dpr, (h / 2 + c.y * c.k) * dpr);
    const key = [net.scenario, w, h, c.x, c.y, c.k, dpr, dark, fonts].join();
    if (still.current?.key !== key || still.current.prep !== prep) {
      const img = document.createElement("canvas");
      img.width = w * dpr;
      img.height = h * dpr;
      const r = img.getContext("2d")!;
      place(r);
      const bx = [c.x - w / 2 / c.k, c.y - h / 2 / c.k, c.x + w / 2 / c.k, c.y + h / 2 / c.k];
      if (prep) drawBase(r, prep, c.k, bx);
      drawRoads(r, net, c.k, prep !== null);
      r.setTransform(dpr, 0, 0, dpr, 0, 0);
      drawNames(r, net, base, prep, c.k, toScreen, w, h);
      still.current = { key, prep, img };
    }
    if (el.width !== Math.floor(w * dpr) || el.height !== Math.floor(h * dpr)) {
      el.width = w * dpr;
      el.height = h * dpr;
    }
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, el.width, el.height);
    g.drawImage(still.current.img, 0, 0);
    if (view) {
      place(g);
      if (fill) drawFill(g, net, fill, c.k);
      drawVehicles(g, vehicles, c.k);
      if (c.k >= 0.25) drawSignals(g, net, view, c.k);
    }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (c.k < 0.25)
      for (const s of net.signals) {
        const [sx, sy] = toScreen(s.x, s.y); // stop lines are too small here: one plain dot
        g.beginPath();
        g.arc(sx, sy, 5, 0, 2 * Math.PI);
        g.fillStyle = "#ffffff";
        g.fill();
        g.lineWidth = 2.5;
        g.strokeStyle = "#006747";
        g.stroke();
      }
    for (const s of net.signals) {
      const held = view?.signals[s.id]?.hold != null;
      if (s.id !== selected && !held) continue;
      const [sx, sy] = toScreen(s.x, s.y);
      const r = Math.min(120, Math.max(15, 24 * c.k));
      g.strokeStyle = css("--mark");
      g.lineWidth = s.id === selected ? 4 : 2.5;
      g.beginPath();
      g.arc(sx, sy, r, 0, 2 * Math.PI);
      g.stroke();
      if (held) {
        g.font = "700 13px 'Overpass Variable', sans-serif";
        const tw = g.measureText("Held").width + 12;
        g.fillStyle = css("--mark");
        g.fillRect(sx - tw / 2, sy + r + 3, tw, 19);
        g.fillStyle = css("--on-mark");
        g.fillText("Held", sx - tw / 2 + 6, sy + r + 17);
      }
    }
  };

  useEffect(() => {
    const m = motion.current;
    if (view === m.to || (view && m.to && view.t === m.to.t && runId === m.run)) return;
    motion.current = { run: runId, from: runId === m.run ? m.to : null, to: view, at: performance.now() };
  }, [view, runId]);

  useEffect(() => {
    if (!w || !h) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let id = 0;
    const frame = () => {
      const { from, to, at } = motion.current;
      let f = 1;
      if (!calm && from && to) {
        const ms = Math.min(1000, Math.max(100, ((to.t - from.t) / speed) * 1000));
        f = Math.min(1, (performance.now() - at) / ms);
      }
      draw(view && to ? (from ? between(from, to, f) : to.vehicles) : []);
      if (f < 1) id = requestAnimationFrame(frame);
    };
    frame();
    return () => cancelAnimationFrame(id);
  });

  const zoom = (f: number, px = w / 2, py = h / 2) => {
    const k = Math.min(20, Math.max(fit.k * 0.8, c.k * f));
    const mx = c.x + (px - w / 2) / c.k;
    const my = c.y - (py - h / 2) / c.k;
    setCam({ k, x: mx - (px - w / 2) / k, y: my + (py - h / 2) / k });
  };
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;
  useEffect(() => {
    const el = canvas.current!;
    const wheel = (e: WheelEvent) => {
      e.preventDefault(); // needs a non-passive listener, which React does not add
      zoomRef.current(Math.exp(-e.deltaY * 0.0015), e.offsetX, e.offsetY);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, []);

  const nearest = (px: number, py: number) => {
    let best: string | null = null;
    let d = Math.max(22, 26 * c.k);
    for (const s of net.signals) {
      const [sx, sy] = toScreen(s.x, s.y);
      const r = Math.hypot(sx - px, sy - py);
      if (r < d) [best, d] = [s.id, r];
    }
    return best;
  };
  const go = (p: Place) => {
    setCam(near(p));
    onSelect(net.signals.find((s) => s.name === p.name)?.id ?? null);
  };

  return (
    <div className="mapwrap">
      {net.places.length > 0 && (
        <div className="goto" role="group" aria-label="Go to a junction">
          <button type="button" onClick={() => setCam(fit)}>Whole road</button>
          {net.places.map((p) => (
            <button key={p.name} type="button" title={p.name} onClick={() => go(p)}>{shortName(p.name)}</button>
          ))}
        </div>
      )}
      <div className="map" ref={box}>
        <canvas
          ref={canvas}
          role="img"
          aria-label="Map with vehicles and signal states. Choose a junction in the list beside the map to control it with the keyboard."
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId);
            drag.current = { x: e.clientX, y: e.clientY, moved: false };
          }}
          onPointerMove={(e) => {
            const d = drag.current;
            if (!d) {
              e.currentTarget.style.cursor = nearest(e.nativeEvent.offsetX, e.nativeEvent.offsetY) ? "pointer" : "grab";
              return;
            }
            const dx = e.clientX - d.x;
            const dy = e.clientY - d.y;
            if (!d.moved && Math.hypot(dx, dy) < 4) return;
            drag.current = { x: e.clientX, y: e.clientY, moved: true };
            setCam({ k: c.k, x: c.x - dx / c.k, y: c.y + dy / c.k });
          }}
          onPointerUp={(e) => {
            if (drag.current && !drag.current.moved) onSelect(nearest(e.nativeEvent.offsetX, e.nativeEvent.offsetY));
            drag.current = null;
          }}
          onPointerCancel={() => (drag.current = null)}
        />
        <div className="zoom">
          <button type="button" onClick={() => zoom(1.5)} aria-label="Zoom in">+</button>
          <button type="button" onClick={() => zoom(1 / 1.5)} aria-label="Zoom out">−</button>
        </div>
        {base && (
          <a className="credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a>
        )}
      </div>
    </div>
  );
}
