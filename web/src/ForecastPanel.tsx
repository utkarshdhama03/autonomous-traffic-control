import type { Network, View } from "./api";

/** 0 = now, 1 to 3 = 5, 10, 15 minutes ahead */
export type Horizon = 0 | 1 | 2 | 3;
const WHEN = ["Now", "In 5 min", "In 10 min", "In 15 min"];

export function roadFill(view: View | null, at: Horizon): number[] | null {
  const f = view?.forecast;
  return at === 0 ? (f?.now ?? null) : (f?.ahead?.[at - 1] ?? null);
}

interface Props {
  net: Network;
  view: View;
  shown: Horizon | null;
  onShow: (h: Horizon | null) => void;
}

export function ForecastPanel({ net, view, shown, onShow }: Props) {
  const f = view.forecast;
  if (!f) return null;
  const roads = [...net.edges].sort((a, b) => (a.id < b.id ? -1 : 1));
  const last = f.ahead?.[2];
  const top = last ? last.map((v, i) => [v, i] as const).sort((a, b) => b[0] - a[0]).slice(0, 5) : [];
  return (
    <section>
      <div className="row between">
        <h2 id="fc-h">Forecast</h2>
        <select
          aria-label="Colour the roads by how full they are"
          value={shown ?? ""}
          onChange={(e) => onShow(e.target.value === "" ? null : (Number(e.target.value) as Horizon))}
        >
          <option value="">Map colours off</option>
          {WHEN.map((w, i) => (
            <option key={w} value={i}>Colour roads: {w.toLowerCase()}</option>
          ))}
        </select>
      </div>
      {!f.now || !f.ahead ? (
        <p className="hint">The first forecast appears after 10 simulated minutes.</p>
      ) : (
        <table className="forecast">
          <caption>Roads expected to be fullest in 15 minutes</caption>
          <thead>
            <tr><th>Road</th>{["Now", "5 min", "10 min", "15 min"].map((w) => <th key={w}>{w}</th>)}</tr>
          </thead>
          <tbody>
            {top.map(([, i]) => (
              <tr key={i}>
                <td>{roads[i]?.name}</td>
                {[f.now!, ...f.ahead!].map((v, n) => <td key={n}>{v[i]}%</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="hint">How full a road is: 0% is empty, 100% is bumper to bumper. Predicted by a small trained network, updated every simulated minute. On the Greater Noida map it is on average no more accurate than assuming that nothing changes.</p>
    </section>
  );
}
