import { useEffect, useState } from "react";
import { get, type Scenario } from "./api";
import Compare from "./Compare";
import Data from "./Data";
import Lab from "./Lab";
import Plan from "./Plan";

const PAGES = ["Plan", "Data", "Lab", "Compare"] as const;
type Page = (typeof PAGES)[number];
export type Sample = { key: string; name: string; tasks: number; people: number; scenario: Scenario };

const fromHash = (): Page => PAGES.find((p) => p.toLowerCase() === location.hash.slice(1)) ?? "Plan";

export default function App() {
  const [page, setPage] = useState<Page>(fromHash);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    const go = () => setPage(fromHash());
    addEventListener("hashchange", go);
    get<Sample[]>("/api/samples").then((list) => { setSamples(list); setScenario(list[0].scenario); })
      .catch(() => setError("The planner is not answering. Start the server and reload the page."));
    return () => removeEventListener("hashchange", go);
  }, []);

  function open(s: Scenario) {
    setScenario(s);
    setVersion((v) => v + 1);            // a new scenario starts a new plan page
    location.hash = "plan";
  }

  return (
    <>
      <header>
        <a className="logo" href="#plan">Muhurat <span lang="hi">मुहूर्त</span></a>
        <nav aria-label="Pages">
          {PAGES.map((p) => <a key={p} href={`#${p.toLowerCase()}`} aria-current={page === p ? "page" : undefined}>{p}</a>)}
        </nav>
        {scenario && (
          <label className="picker">Example
            <select value={samples.find((s) => s.name === scenario.name)?.key ?? ""} onChange={(e) => open(samples.find((s) => s.key === e.target.value)!.scenario)}>
              {!samples.some((s) => s.name === scenario.name) && <option value="">{scenario.name}</option>}
              {samples.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
            </select>
          </label>
        )}
      </header>
      <main>
        {error && <p className="error" role="alert">{error}</p>}
        {scenario && <div hidden={page !== "Plan"}><Plan key={version} initial={scenario} active={page === "Plan"} /></div>}
        {page === "Data" && scenario && <Data scenario={scenario} onOpen={open} />}
        {page === "Lab" && <Lab />}
        {page === "Compare" && <Compare />}
      </main>
    </>
  );
}
