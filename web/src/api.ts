import { useEffect, useState } from "react";

export type Pt = [number, number];
export type Mode = "green" | "yellow" | "all_red";

export interface Catalog {
  scenarios: { id: string; label: string; group: string; tuned: Record<string, string | null> }[];
  controllers: { id: string; label: string }[];
  max_seed: number;
}
export interface SignalGeom {
  id: string;
  name: string;
  x: number;
  y: number;
  links: { from: Pt[]; to: Pt[] }[];
  phases: number[][];
}
export interface Place {
  name: string;
  x: number;
  y: number;
}
/** Real surroundings from OpenStreetMap; shapes are flat x, y lists in metres. */
export interface Basemap {
  osm_base: string;
  areas: Record<string, number[][]>;
  roads: [number, string, number[]][];
  rail: number[][];
  labels: ["place" | "station" | "poi" | "green", string, number, number][];
}
export interface Network {
  scenario: string;
  places: Place[];
  bbox: [number, number, number, number];
  edges: { id: string; name: string; lanes: { shape: Pt[]; width: number }[] }[];
  junctions: Pt[][];
  signals: SignalGeom[];
}
export interface SignalState {
  state: string;
  mode: Mode;
  phase: number;
  target: number;
  source: "controller" | "override" | "emergency";
  hold: number | null;
  /** since when, mode, phase; oldest first, covering the last 90 s */
  history: [number, Mode, number][];
}
/** x, y, angle (0 = north, clockwise), kind, number of the vehicle in this run */
export type Vehicle = [number, number, number, number, number];
export interface View {
  t: number;
  vehicles: Vehicle[];
  signals: Record<string, SignalState>;
  metrics: {
    scheduled: number;
    due: number;
    arrived: number;
    in_network: number;
    waiting_to_enter: number;
    halting: number;
    mean_time_in_system: number | null;
  };
  /** percent full per road, roads sorted by id; null when no forecaster is installed */
  forecast: { now: number[] | null; ahead: [number[], number[], number[]] | null } | null;
  events: { kind: "accident" | "emergency"; edge: string; state: "active" | "waiting" | "over" }[];
}
export interface LogEntry {
  n: number;
  t: number | null;
  action: string;
  text: string;
  ok: boolean;
}
export interface Snapshot {
  status: "idle" | "loading" | "running" | "paused" | "finished" | "error";
  speed: number;
  run_id: number;
  config: { scenario?: string; controller?: string; seed?: number };
  log: LogEntry[];
  view: View | null;
  final: Record<string, number | boolean | null> | null;
}
export interface ResultTable {
  file: string;
  meta: {
    split?: string | null;
    seeds?: number[] | null;
    git_sha?: string | null;
    git_dirty?: boolean | null;
    created_utc?: string | null;
  };
  metrics: { key: string; label: string; unit: string }[];
  rows: {
    scenario: string;
    controller: string;
    n: number;
    values: Record<string, [number | null, number | null, number | null]>;
  }[];
  /** seconds per vehicle compared with the best conventional controller, paired; final test only */
  comparisons: { scenario: string; controller: string; best: string; diff: [number, number, number] }[];
}

async function failure(r: Response): Promise<Error> {
  const body = (await r.json().catch(() => null)) as { detail?: unknown } | null;
  const d = body?.detail;
  if (typeof d === "string") return new Error(d);
  if (Array.isArray(d)) return new Error(d.map((e: { msg: string }) => e.msg).join("; "));
  return new Error(`The server answered ${r.status}.`);
}

export async function get<T>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) throw await failure(r);
  return (await r.json()) as T;
}

export async function send(op: string, body: object = {}): Promise<void> {
  const r = await fetch(`/api/sim/${op}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw await failure(r);
}

export function useGet<T>(path: string | null): { data: T | null; error: string | null } {
  const [res, setRes] = useState<{ path: string | null; data: T | null; error: string | null }>({
    path: null,
    data: null,
    error: null,
  });
  useEffect(() => {
    if (path === null) return;
    let live = true;
    get<T>(path).then(
      (data) => live && setRes({ path, data, error: null }),
      (e: Error) => live && setRes({ path, data: null, error: e.message }),
    );
    return () => {
      live = false;
    };
  }, [path]);
  return res.path === path ? res : { data: null, error: null };
}

/** Newest snapshot from the server; reconnects after a lost connection. */
export function useSnapshot(): { snap: Snapshot | null; connected: boolean } {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [connected, setConnected] = useState(false);
  useEffect(() => {
    let ws: WebSocket;
    let timer = 0;
    let closed = false;
    const open = () => {
      ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
      ws.onopen = () => setConnected(true);
      ws.onmessage = (e: MessageEvent<string>) => setSnap(JSON.parse(e.data) as Snapshot);
      ws.onclose = () => {
        if (closed) return;
        setConnected(false);
        timer = window.setTimeout(open, 1000);
      };
    };
    open();
    return () => {
      closed = true;
      clearTimeout(timer);
      ws.close();
    };
  }, []);
  return { snap, connected };
}

export const clock = (t: number) =>
  `${Math.floor(t / 3600)}:${String(Math.floor(t / 60) % 60).padStart(2, "0")}:${String(Math.floor(t) % 60).padStart(2, "0")}`;
