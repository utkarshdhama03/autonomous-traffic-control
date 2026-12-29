import "@fontsource-variable/overpass/wght.css";
import "./style.css";
import { useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { LivePage } from "./LivePage";
import { ResultsPage } from "./ResultsPage";

const onHash = (cb: () => void) => {
  addEventListener("hashchange", cb);
  return () => removeEventListener("hashchange", cb);
};

function App() {
  const page = useSyncExternalStore(onHash, () => location.hash) === "#results" ? "results" : "live";
  return (
    <>
      <header className="gantry">
        <h1>Traffic signal control</h1>
        <nav aria-label="Pages">
          <a href="#live" aria-current={page === "live" ? "page" : undefined}>Live simulation</a>
          <a href="#results" aria-current={page === "results" ? "page" : undefined}>Results</a>
        </nav>
      </header>
      {page === "live" ? <LivePage /> : <ResultsPage />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
