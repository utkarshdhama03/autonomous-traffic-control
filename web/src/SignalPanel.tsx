import type { Network, SignalGeom, SignalState, View } from "./api";

const SPAN = 90; // seconds of history shown

/** The movements a phase lets through, drawn from the network's own geometry. */
function PhaseIcon({ sig, phase }: { sig: SignalGeom; phase: number }) {
  const ends = sig.links.flatMap((l) => [l.from[1]!, l.to[0]!]);
  const r = Math.max(...ends.map(([x, y]) => Math.max(Math.abs(x - sig.x), Math.abs(y - sig.y))), 1);
  const p = ([x, y]: [number, number]) => `${((x - sig.x) / r) * 17 + 20} ${(-(y - sig.y) / r) * 17 + 20}`;
  const green = new Set(sig.phases[phase]);
  return (
    <svg viewBox="0 0 40 40" width="40" height="40" aria-hidden="true">
      {sig.links.map((l, i) =>
        green.has(i) ? (
          <path key={i} d={`M${p(l.from[1]!)} Q20 20 ${p(l.to[0]!)}`} fill="none" stroke="currentColor" strokeWidth="2" />
        ) : null,
      )}
      {sig.links.map((l, i) =>
        green.has(i) ? (
          <circle key={i} cx={p(l.to[0]!).split(" ")[0]} cy={p(l.to[0]!).split(" ")[1]} r="2.4" fill="currentColor" />
        ) : null,
      )}
    </svg>
  );
}

function describe(s: SignalState): string {
  if (s.mode === "green") return `Phase ${s.phase + 1} is green`;
  const next = `changing to phase ${s.target + 1}`;
  return s.mode === "yellow" ? `Yellow, ${next}` : `All red, ${next}`;
}

const WHO = {
  controller: "Decided by the controller",
  override: "Decided by your hold",
  emergency: "Decided by emergency priority",
};

interface Props {
  net: Network;
  view: View | null;
  active: boolean;
  selected: string | null;
  onSelect: (id: string | null) => void;
  act: (op: string, body?: object) => void;
}

export function SignalPanel({ net, view, active, selected, onSelect, act }: Props) {
  const sig = net.signals.find((s) => s.id === selected);
  const st = selected ? view?.signals[selected] : undefined;

  if (net.signals.length === 0)
    return (
      <section>
        <h2>Junction</h2>
        <p className="hint">This network has no traffic signals, so there is nothing to hold and the controller has no effect.</p>
      </section>
    );

  const now = view?.t ?? 0;
  const spans = (st?.history ?? []).map(([t, mode, phase], i, all) => {
    const from = Math.max(t, now - SPAN);
    return { from, x: (from - now + SPAN) * 4, w: ((all[i + 1]?.[0] ?? now) - from) * 4, mode, phase };
  });
  return (
    <section>
      <div className="row between">
        <h2 id="sig-h">Junction</h2>
        <select aria-labelledby="sig-h" value={selected ?? ""} onChange={(e) => onSelect(e.target.value || null)}>
          <option value="">Choose</option>
          {net.signals.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
              {view?.signals[s.id]?.hold != null ? " (held)" : ""}
            </option>
          ))}
        </select>
      </div>
      {!sig ? (
        <p className="hint">Click a junction on the map to hold one of its phases.</p>
      ) : !st || !view ? (
        <p className="hint">Start the simulation to control {sig.name}.</p>
      ) : (
        <>
          <p className="now" data-mode={st.mode}>
            <i aria-hidden="true" />
            <span>
              <strong>{describe(st)}</strong>
              <br />
              {WHO[st.source]}
            </span>
          </p>
          <svg className="strip" viewBox={`0 0 ${SPAN * 4} 34`} preserveAspectRatio="none" role="img" aria-label={`States of ${sig.name} in the last ${SPAN} seconds`}>
            <rect width={SPAN * 4} height="16" className="empty" />
            {spans.map((s) => <rect key={s.from} x={s.x} width={s.w} height="16" className={s.mode} />)}
            {spans.map((s) => s.mode === "green" && s.w >= 12 && <text key={s.from} x={s.x} y="30">{s.phase + 1}</text>)}
          </svg>
          <p className="hint">Last {SPAN} s, with phase numbers. Now is on the right.</p>
          <div className="phases">
            {sig.phases.map((_, i) => (
              <button key={i} type="button" disabled={!active} aria-pressed={st.hold === i} onClick={() => act("hold", { tls: sig.id, phase: i })}>
                <PhaseIcon sig={sig} phase={i} />
                Hold phase {i + 1}
              </button>
            ))}
          </div>
          <button type="button" className="wide" disabled={!active || st.hold === null} onClick={() => act("auto", { tls: sig.id })}>
            Return to automatic
          </button>
          {st.hold !== null && (
            <p className="hint">Safety rule: after 60 s of green, waiting traffic on another phase gets a turn. Then your phase comes back.</p>
          )}
        </>
      )}
    </section>
  );
}
