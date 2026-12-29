import { useEffect, useRef, useState } from "react";
import { type Basemap, type Catalog, clock, type Network, send, type Snapshot, useGet, useSnapshot } from "./api";
import { KINDS, MapCanvas } from "./MapCanvas";
import { ForecastPanel, type Horizon, roadFill } from "./ForecastPanel";
import { SignalPanel } from "./SignalPanel";

const SPEEDS = [1, 2, 5, 10, 20, 50, 100];
const STATUS: Record<Snapshot["status"], string> = {
  idle: "Not started",
  loading: "Loading",
  running: "Running",
  paused: "Paused",
  finished: "Finished",
  error: "Stopped by an error",
};
const ABOUT: Record<string, string> = {
  actuated: "Keeps a green light while vehicles keep coming, then moves on.",
  fixed_time: "Follows a fixed timetable and ignores the traffic.",
  max_pressure: "Gives green where the queue is longest compared with the queue on the road ahead.",
  max_pressure_space: "Like queue balancing, but avoids sending vehicles into a road that is nearly full.",
  ippo: "A trained network. Each junction uses local information only.",
  mappo: "A trained network. Each junction decides from local information, but training looked at the whole network.",
  gat: "A trained network. Each junction also looks at its neighbours.",
};
const num = (v: number) => v.toLocaleString("en-GB");
const sec = (v: unknown) => (typeof v === "number" ? `${v.toFixed(1)} s` : "–");

export function LivePage() {
  const cat = useGet<Catalog>("/api/catalog");
  const { snap, connected } = useSnapshot();
  const [scenario, setScenario] = useState("greater_noida/normal_signalized");
  const [controller, setController] = useState("actuated");
  const [seed, setSeed] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [colour, setColour] = useState<Horizon | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const synced = useRef(false);

  const config = snap?.config;
  useEffect(() => {
    if (synced.current || !snap) return;
    synced.current = true; // page opened while a simulation exists: show its settings
    if (config?.scenario) {
      setScenario(config.scenario);
      setController(config.controller!);
      setSeed(config.seed!);
    }
  }, [snap, config]);

  const shown = config?.scenario ?? scenario;
  const net = useGet<Network>(`/api/network?scenario=${encodeURIComponent(shown)}`);
  const base = useGet<Basemap | null>(`/api/basemap?scenario=${encodeURIComponent(shown)}`);
  useEffect(() => setSelected(null), [shown]);

  const act = (op: string, body?: object) => {
    setProblem(null);
    send(op, body).catch((e: Error) => setProblem(e.message));
  };

  const scenarios = cat.data?.scenarios ?? [];
  const groups = [...new Set(scenarios.map((s) => s.group))];
  const name = (id?: string) => {
    const s = scenarios.find((x) => x.id === id);
    return s ? `${s.group}: ${s.label.toLowerCase()}` : id;
  };
  const road = (id: string) => {
    const n = net.data?.edges.find((e) => e.id === id)?.name ?? "";
    return n === "" || n === `road ${id}` ? "unnamed road, marked on the map" : n;
  };
  const cname = (id?: string) => cat.data?.controllers.find((c) => c.id === id)?.label ?? id;
  const tuned = scenarios.find((s) => s.id === scenario)?.tuned[controller];

  const status = snap?.status ?? "idle";
  const active = connected && (status === "running" || status === "paused");
  const view = snap?.view ?? null;
  const m = view?.metrics;
  const failed = snap?.log.at(-1)?.ok === false ? snap.log.at(-1)!.text : null;
  const error = !connected && snap ? "Lost the connection to the server. Check that atcs serve is running." : (problem ?? failed ?? cat.error ?? net.error);
  const pending = config?.scenario && (config.scenario !== scenario || config.controller !== controller || config.seed !== seed);

  return (
    <main className="live">
      <form
        className="controls"
        onSubmit={(e) => {
          e.preventDefault();
          act("start", { scenario, controller, seed });
        }}
      >
        <label>
          Road and traffic
          <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {groups.map((g) => (
              <optgroup key={g} label={g}>
                {scenarios.filter((s) => s.group === g).map((s) => (
                  <option key={s.id} value={s.id}>{name(s.id)}</option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label>
          Signal control
          <select value={controller} onChange={(e) => setController(e.target.value)}>
            {cat.data?.controllers.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
        </label>
        <label>
          Traffic pattern
          <input type="number" title="Each number gives a different random mix of vehicles. The same number always gives the same traffic." min={0} max={cat.data?.max_seed} value={seed} onChange={(e) => setSeed(Number(e.target.value))} required />
        </label>
        <button type="submit" className="primary" disabled={!connected || status === "loading"}>
          {config?.scenario ? "Start new run" : "Start"}
        </button>
        <span className="gap" />
        {status === "paused" ? (
          <button type="button" onClick={() => act("resume")} disabled={!connected}>Resume</button>
        ) : (
          <button type="button" onClick={() => act("pause")} disabled={!active}>Pause</button>
        )}
        <button type="button" onClick={() => act("reset")} disabled={!connected || !config?.scenario || status === "loading"}>Reset</button>
        <label>
          Speed
          <select value={snap?.speed ?? 5} onChange={(e) => act("speed", { value: Number(e.target.value) })} disabled={!active}>
            {SPEEDS.map((s) => <option key={s} value={s}>{s}x</option>)}
          </select>
        </label>
        <p className="note">{ABOUT[controller]}</p>
        {cat.data && tuned === null && !scenario.endsWith("_current") && <p className="note">{cname(controller)} is not tuned for this scenario and runs on default settings.</p>}
        {pending && <p className="note">These settings apply when you start a new run.</p>}
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      <div className="stage">
        <div className="mapcol">
          <div className="running">
            <strong>{config?.scenario ? name(config.scenario) : name(scenario)}</strong>
            <span>{config?.scenario ? `${cname(config.controller)}, traffic pattern ${config.seed}` : "Press Start to run the traffic"}</span>
            <span className="clock">{view ? clock(view.t) : ""}</span>
            <span className="status" data-status={status}>{STATUS[status]}</span>
          </div>
          {m && (
            <dl className="stats">
              <div title="Every vehicle due so far, also those still driving or waiting to enter"><dt>Average trip time</dt><dd>{sec(m.mean_time_in_system)}</dd></div>
              <div><dt>Standing still now</dt><dd>{num(m.halting)}</dd></div>
              <div><dt>On the road</dt><dd>{num(m.in_network)}</dd></div>
              <div><dt>Waiting to enter</dt><dd>{num(m.waiting_to_enter)}</dd></div>
              <div><dt>Arrived</dt><dd>{num(m.arrived)} <small>of {num(m.scheduled)}</small></dd></div>
            </dl>
          )}
          {net.data ? <MapCanvas net={net.data} base={base.data} view={view} runId={snap?.run_id ?? 0} speed={snap?.speed ?? 5} selected={selected} onSelect={setSelected} fill={colour === null ? null : roadFill(view, colour)} /> : <div className="map loading">Loading the road network</div>}
          <p className="hint">Simulation. Traffic amounts are provisional, not measured delays.{shown.startsWith("greater_noida") && " Greater Noida runs with less traffic than the published count, because the simulated road cannot carry more."}</p>
          <ul className="legend">
            {shown.endsWith("_signalized") && <li>Traffic runs on the grey roads. Roundabouts are modelled as signalled crossroads.</li>}
            {shown.endsWith("_current") && <li>Traffic runs on the grey roads, with the real roundabouts.</li>}
            {KINDS.map(([label, , , colour]) => (
              <li key={label}><i style={{ background: colour }} />{label}</li>
            ))}
          </ul>
        </div>

        <aside>
          {snap?.final && (
              <section>
                <h2>Final result</h2>
                <dl>
                  <dt>Average trip time</dt><dd>{sec(snap.final.mean_time_in_system)}</dd>
                  <dt>Average waiting time</dt><dd>{sec(snap.final.mean_waiting)}</dd>
                  <dt>Longest waiting time</dt><dd>{sec(snap.final.max_waiting)}</dd>
                  <dt>Vehicles left over</dt><dd>{String(snap.final.n_unfinished)}</dd>
                  <dt>Traffic cleared</dt><dd>{snap.final.gridlock ? "No" : "Yes"}</dd>
                </dl>
                <p className="hint">One run only. Use the Results page to compare controllers.</p>
              </section>
          )}

          {net.data && <SignalPanel net={net.data} view={view} active={active} selected={selected} onSelect={setSelected} act={act} />}

          {net.data && view && <ForecastPanel net={net.data} view={view} shown={colour} onShow={setColour} />}

          <section>
            <h2>Events</h2>
            <div className="row">
              <button type="button" disabled={!active} onClick={() => act("accident", { duration: 600 })}>Add an accident</button>
              <button type="button" disabled={!active} onClick={() => act("emergency")}>Add an emergency vehicle</button>
            </div>
            {view && view.events.length > 0 && (
              <ul className="plain">
                {view.events.map((e, i) => (
                  <li key={i}>
                    {e.kind === "accident" ? `Accident (${road(e.edge)})` : `Emergency vehicle (${road(e.edge)})`}: {{ active: e.kind === "accident" ? "blocking a lane" : "driving", waiting: "waiting for a gap", over: e.kind === "accident" ? "cleared" : "arrived" }[e.state]}
                  </li>
                ))}
              </ul>
            )}
            <p className="hint">An accident blocks one lane for 10 minutes. Added vehicles are not counted in the numbers; the delay they cause is.</p>
          </section>

          <section>
            <h2>Action log</h2>
            {snap && snap.log.length > 0 ? (
              <ol className="log" tabIndex={0} aria-label="Action log, newest first">
                {[...snap.log].reverse().map((l) => (
                  <li key={l.n} className={l.ok ? "" : "bad"}>
                    <time>{l.t === null ? "" : clock(l.t)}</time>
                    <span>{l.ok ? l.text : `Failed: ${l.text}`}</span>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="hint">Every action you take is listed here.</p>
            )}
          </section>
        </aside>
      </div>
    </main>
  );
}
