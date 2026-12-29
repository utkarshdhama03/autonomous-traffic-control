import { useState } from "react";
import { type ResultTable, useGet } from "./api";

type Kind = "ai" | "conventional" | "untrained";
/** Names match src/atcs/api/catalog.py, which names the controllers on the live page. */
const CONTROLLERS: Record<string, [string, Kind]> = {
  fixed_time: ["Fixed timer", "conventional"],
  fixed_time_untuned30: ["Fixed timer, untuned (30 s)", "conventional"],
  actuated: ["Sensor-based (actuated)", "conventional"],
  max_pressure: ["Queue balancing (max-pressure)", "conventional"],
  max_pressure_untuned: ["Queue balancing, untuned", "conventional"],
  max_pressure_space: ["Queue balancing with space check", "conventional"],
  random: ["Random choice", "conventional"],
  ippo: ["AI: independent (IPPO)", "ai"],
  ippo_vn: ["AI: independent, value normalisation", "ai"],
  mappo: ["AI: team-trained (MAPPO)", "ai"],
  gat: ["AI: neighbour-aware (graph attention)", "ai"],
  untrained: ["AI before training", "untrained"],
  untrained_ippo: ["IPPO before training", "untrained"],
  untrained_mappo: ["MAPPO before training", "untrained"],
  untrained_gat: ["Graph attention before training", "untrained"],
};
const KINDS: Record<Kind, [string, string]> = {
  ai: ["AI controller", "--c1"],
  conventional: ["Conventional controller", "--c0"],
  untrained: ["AI before training", "--c2"],
};
/** "ippo_s0" = IPPO, training seed 0 */
const family = (c: string) => c.replace(/_s\d+$/, "");
/** The training seed is shown only when there are several to tell apart. */
const label = (c: string, all: string[]) => {
  const name = CONTROLLERS[family(c)]?.[0] ?? c;
  const several = all.filter((x) => family(x) === family(c)).length > 1;
  return several && family(c) !== c ? `${name}, training ${Number(c.slice(family(c).length + 2)) + 1}` : name;
};
const kind = (c: string): Kind => CONTROLLERS[family(c)]?.[1] ?? "conventional";
const colour = (c: string) => `var(${KINDS[kind(c)][1]})`;

const TRAFFIC: Record<string, string> = {
  low: "Light traffic", normal: "Normal traffic", surge: "Sudden surge", rush: "Rush hour", high: "Rush hour",
  morning_rush: "Morning rush hour", evening_rush: "Evening rush hour", accident: "Accident", bad_weather: "Bad weather",
  construction: "Road works", public_event: "Public event", emergency: "Emergency vehicles", stress: "Overload",
};
const PLACES: [RegExp, string][] = [
  [/^gn_(.+)_signalized$/, ""],
  [/^gn_(.+)_current$/, ", as today without signals"],
  [/^heldout_grid6x6_(.+)$/, ""],
  [/^heldout_irr46_(.+)$/, ", irregular network"],
  [/^g4_(.+)$/, ""],
];
const scen = (s: string) => {
  if (s === "ALL") return "Average of all";
  for (const [re, where] of PLACES) {
    const level = re.exec(s)?.[1];
    if (level && TRAFFIC[level]) return TRAFFIC[level] + where;
  }
  return TRAFFIC[s] ?? s;
};
const LEVELS = Object.values(TRAFFIC);
const scenRank = (s: string) => (s === "ALL" ? -1 : (LEVELS.findIndex((l) => scen(s).startsWith(l)) + LEVELS.length + 1) % (LEVELS.length + 1));

const RESULTS: Record<string, [string, string]> = {
  final_greater_noida: ["Final test: Greater Noida road", "Nine junctions with what-if signals, from Surajpur through Pari Chowk to the Honda factory area. The AI was never trained on this road."],
  final_grid6x6: ["Final test: large city grid (6x6)", "A larger version of the 4x4 grids the AI was trained on, so it tests size, not a new road layout."],
  policy_check: ["Learning check: training grid (4x4)", "Did the AI learn anything? Compared with the same networks before training. Sensor-based control was tuned before a detector fix here, so beating it does not count."],
  heldout_check: ["Road check: can the test networks clear?", "One run each with one conventional controller. The irregular network locked up by itself and was dropped from the final test."],
};
const MAIN = "results:final_greater_noida";
const NOTES: Record<string, string> = {
  mean_time_in_system: "From the planned start of a trip to its end, including waiting to enter the road. Vehicles that never arrive count until the two-hour limit.",
  gridlock_rate: "Runs in which traffic locked up or vehicles were still left at the time limit.",
  decision_latency_ms_mean: "How long the computer needs to choose the next signals.",
};
/** These stop counting when a locked-up run is stopped, so they flatter such controllers. */
const CUT_SHORT = new Set(["mean_waiting", "max_waiting", "mean_queue", "mean_stops", "co2_kg", "fuel_kg"]);

type Row = ResultTable["rows"][number];
type Metric = ResultTable["metrics"][number];

function digits(max: number) {
  return max < 2 ? 3 : max < 100 ? 1 : 0;
}
function ticks(max: number): number[] {
  if (max <= 0) return [0];
  const raw = max / 6;
  const p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw)!;
  return Array.from({ length: Math.ceil(max / step - 1e-9) + 1 }, (_, i) => i * step);
}

function Verdict({ t }: { t: ResultTable }) {
  const rows = t.comparisons.filter((c) => kind(c.controller) === "ai");
  if (rows.length === 0) return null;
  const scenarios = [...new Set(rows.map((r) => r.scenario))].sort((a, b) => scenRank(a) - scenRank(b));
  const ais = [...new Set(rows.map((r) => r.controller))];
  // an interval that includes zero is no clear difference
  const result = ([, lo, hi]: [number, number, number]) => (hi < 0 ? "faster" : lo > 0 ? "slower" : "same");
  const count = (k: string) => rows.filter((r) => result(r.diff) === k).length;
  return (
    <section className="verdict">
      <h2>
        AI against the best conventional control: faster in {count("faster")} of {rows.length} comparisons, slower in {count("slower")}
        {count("same") > 0 && `, no clear difference in ${count("same")}`}
      </h2>
      <div className="scroll" tabIndex={0} role="region" aria-label="AI compared with the best conventional controller">
        <table>
          <thead>
            <tr><th scope="col">Traffic</th><th scope="col">Best conventional</th>{ais.map((c) => <th scope="col" key={c}>{label(c, ais)}</th>)}</tr>
          </thead>
          <tbody>
            {scenarios.map((s) => {
              const best = rows.find((r) => r.scenario === s)!.best;
              const time = t.rows.find((r) => r.scenario === s && r.controller === best)?.values.mean_time_in_system?.[0];
              return (
                <tr key={s}>
                  <th scope="row">{scen(s)}</th>
                  <td>{time?.toFixed(0)} s<small>{label(best, [])}</small></td>
                  {ais.map((c) => {
                    const r = rows.find((x) => x.scenario === s && x.controller === c);
                    if (!r) return <td key={c}>–</td>;
                    const k = result(r.diff);
                    const [d, lo, hi] = r.diff;
                    const sign = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}`;
                    return (
                      <td key={c} data-result={k}>
                        <strong>{k === "same" ? "No clear difference" : `${Math.abs(d).toFixed(d > -10 && d < 10 ? 1 : 0)} s ${k}`}</strong>
                        <small>{sign(lo)} to {sign(hi)} s</small>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="hint">
        Average trip time per vehicle, over the same {t.meta.seeds?.length ?? ""} test runs for every controller. Small print: 95% interval of the difference. Each AI was trained only once, so this does not rank the AI types, and wins of a few seconds are weak evidence.
      </p>
    </section>
  );
}

function Chart({ rows, scenario, metric }: { rows: Row[]; scenario: string; metric: Metric }) {
  const [tip, setTip] = useState<{ row: Row; x: number; y: number } | null>(null);
  const value = (r: Row) => r.values[metric.key]?.[0] ?? null;
  const more = metric.key === "throughput"; // the only measure where more is better
  const sorted = [...rows].sort((a, b) => (more ? -1 : 1) * ((value(a) ?? Infinity) - (value(b) ?? Infinity)));
  const all = rows.map((r) => r.controller);
  const top = Math.max(0, ...rows.flatMap((r) => (r.values[metric.key] ?? []).map((v) => v ?? 0)));
  const ax = ticks(top);
  const end = ax.at(-1) || 1;
  const pct = (v: number) => `${(v / end) * 100}%`;
  const d = metric.unit === "%" ? 0 : digits(top);
  const unit = metric.unit === "%" ? "%" : metric.unit && ` ${metric.unit}`;
  const fmt = (v: number | null | undefined) => (v == null ? "no value" : `${v.toFixed(d)}${unit}`);
  return (
    <div className="chart" onPointerLeave={() => setTip(null)}>
      {sorted.map((row) => {
        const [v, lo, hi] = row.values[metric.key] ?? [null, null, null];
        const name = label(row.controller, all);
        return (
          <div
            key={row.controller}
            className="group hit"
            tabIndex={0}
            role="img"
            aria-label={`${scen(scenario)}, ${name}: ${fmt(v)}`}
            onPointerMove={(e) => setTip({ row, x: e.clientX, y: e.clientY })}
            onFocus={(e) => {
              const b = e.currentTarget.getBoundingClientRect();
              setTip({ row, x: b.left + 40, y: b.bottom });
            }}
            onBlur={() => setTip(null)}
          >
            <div className="glabel">{name}</div>
            <div className="plot">
              {ax.map((x) => <i key={x} className="grid" style={{ left: pct(x) }} />)}
              {v !== null && <b style={{ width: pct(v), background: colour(row.controller) }} />}
              {lo !== null && hi !== null && hi > lo && <em style={{ left: pct(lo), width: pct(hi - lo) }} />}
            </div>
            <div className="value">{fmt(v)}</div>
          </div>
        );
      })}
      <div className="group axis" aria-hidden="true">
        <div className="glabel" />
        <div className="plot">
          {ax.map((v) => <span key={v} style={{ left: pct(v) }}>{Number(v.toPrecision(6)).toLocaleString("en-GB")}</span>)}
        </div>
      </div>
      {tip && (
        <div className="tip" style={{ left: Math.min(tip.x + 14, innerWidth - 270), top: Math.min(tip.y + 14, innerHeight - 130) }}>
          <strong>{fmt(value(tip.row))}</strong>
          <span><i style={{ background: colour(tip.row.controller) }} />{label(tip.row.controller, all)}</span>
          {tip.row.values[metric.key]?.[1] != null && (
            <span>95% interval {fmt(tip.row.values[metric.key]![1])} to {fmt(tip.row.values[metric.key]![2])}</span>
          )}
          <span>{tip.row.n} runs, {tip.row.values.gridlock_rate?.[0]?.toFixed(0) ?? "unknown"}% did not clear</span>
        </div>
      )}
    </div>
  );
}

function Comparison({ t }: { t: ResultTable }) {
  const [key, setKey] = useState("mean_time_in_system");
  const [pick, setPick] = useState("ALL");
  const metric = t.metrics.find((m) => m.key === key) ?? t.metrics[0]!;
  // the best conventional controller is named in the table above, so it needs no row of its own
  const data = t.rows.filter((r) => r.controller !== "best_baseline");
  const scenarios = [...new Set(data.map((r) => r.scenario))].sort((a, b) => scenRank(a) - scenRank(b));
  const scenario = scenarios.includes(pick) ? pick : scenarios[0]!;
  const order = Object.keys(CONTROLLERS);
  const controllers = [...new Set(data.map((r) => r.controller))].sort((a, b) => order.indexOf(family(a)) - order.indexOf(family(b)));
  const kinds = (Object.keys(KINDS) as Kind[]).filter((k) => controllers.some((c) => kind(c) === k));
  const rows = data.filter((r) => r.scenario === scenario);
  const d = metric.unit === "%" ? 0 : digits(Math.max(0, ...data.map((r) => r.values[metric.key]?.[0] ?? 0)));
  const stopped = data.some((r) => (r.values.gridlock_rate?.[0] ?? 0) > 0);
  const seeds = t.meta.seeds;
  return (
    <>
      <Verdict t={t} />
      <h2>{metric.label}{metric.unit && ` (${metric.unit})`}: {scen(scenario).toLowerCase()}</h2>
      <div className="filters">
        <label>
          What to compare
          <select value={metric.key} onChange={(e) => setKey(e.target.value)}>
            {t.metrics.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
          </select>
        </label>
        <div className="row" role="group" aria-label="Traffic">
          {scenarios.map((s) => <button key={s} type="button" aria-pressed={s === scenario} onClick={() => setPick(s)}>{scen(s)}</button>)}
        </div>
      </div>
      <p className="better">{metric.key === "throughput" ? "Longer bar = better" : "Shorter bar = better"}. The best is on top.</p>
      <ul className="legend">
        {kinds.map((k) => <li key={k}><i style={{ background: `var(${KINDS[k][1]})` }} />{KINDS[k][0]}</li>)}
        <li><i className="whisker" />95% interval: the true average is probably in this range</li>
      </ul>
      <Chart rows={rows} scenario={scenario} metric={metric} />
      {NOTES[metric.key] && <p className="hint">{NOTES[metric.key]}</p>}
      {stopped && CUT_SHORT.has(metric.key) && <p className="hint">A run that locks up is stopped early and stops counting here, so controllers with such runs look better than they are. Compare the average trip time instead.</p>}
      <details>
        <summary>All numbers as a table</summary>
        <div className="scroll" tabIndex={0} role="region" aria-label="Table of the same numbers">
          <table>
            <thead>
              <tr><th scope="col">Controller</th>{scenarios.map((s) => <th scope="col" key={s}>{scen(s)}</th>)}</tr>
            </thead>
            <tbody>
              {controllers.map((c) => (
                <tr key={c}>
                  <th scope="row">{label(c, controllers)}</th>
                  {scenarios.map((s) => {
                    const [v, lo, hi] = data.find((r) => r.scenario === s && r.controller === c)?.values[metric.key] ?? [null, null, null];
                    return (
                      <td key={s}>
                        {v === null ? "–" : v.toFixed(d)}
                        {lo !== null && hi !== null && <small>{lo.toFixed(d)} to {hi.toFixed(d)}</small>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="hint">
          Read from {t.file}.
          {t.meta.split && ` ${t.meta.split[0]!.toUpperCase()}${t.meta.split.slice(1)} seeds`}
          {seeds?.length ? ` ${Math.min(...seeds)} to ${Math.max(...seeds)}.` : t.meta.split ? "." : ""}
          {t.meta.git_sha && ` Code version ${t.meta.git_sha.slice(0, 7)}${t.meta.git_dirty ? " with uncommitted changes" : ""}.`}
          {t.meta.created_utc && ` Created ${t.meta.created_utc.replace(/^(\d{4})(\d\d)(\d\d).*/, "$1-$2-$3")}.`}
        </p>
      </details>
    </>
  );
}

export function ResultsPage() {
  const list = useGet<{ id: string; name: string; source: string }[]>("/api/results");
  const [pick, setPick] = useState(MAIN);
  const id = list.data?.some((r) => r.id === pick) ? pick : list.data?.[0]?.id;
  const table = useGet<ResultTable>(id ? `/api/results/${encodeURIComponent(id)}` : null);
  const error = list.error ?? table.error;
  const about = id?.startsWith("results:") ? RESULTS[id.slice(8)]?.[1] : undefined;
  return (
    <main className="results">
      <label>
        Test
        <select value={id ?? ""} onChange={(e) => setPick(e.target.value)}>
          {[["results", "Saved results"], ["runs", "Your own runs, newest first"]].map(([src, head]) => {
            const items = list.data?.filter((r) => r.source === src) ?? [];
            return items.length ? (
              <optgroup key={src} label={head}>{items.map((r) => <option key={r.id} value={r.id}>{(src === "results" && RESULTS[r.name]?.[0]) || r.name}</option>)}</optgroup>
            ) : null;
          })}
        </select>
      </label>
      {about && <p className="about">{about}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {list.data?.length === 0 && <p className="hint">No results yet. Run atcs evaluate to create some.</p>}
      {table.data && <Comparison key={id} t={table.data} />}
    </main>
  );
}
