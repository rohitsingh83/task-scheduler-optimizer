import { useEffect, useState } from "react";
import { get, type Row, type Scenario } from "./api";
import { hours, label } from "./time";

type GreedyFrame = { heap: string[]; task: string; not_before: number; plan: Row[]; cost: number; opened: string[] };
type PriceFrame = { prices: number[][]; picks: Row[]; bound: number; best_bound: number };
type Node = { id: number; parent: number | null; text: string; bound?: number; best: number; found: boolean; split: boolean; options: number };
type LabData = {
  greedy: { scenario: Scenario; frames: GreedyFrame[] };
  prices: { scenario: Scenario; frames: PriceFrame[]; best: number };
  tree: { scenario: Scenario; nodes: Node[]; best: number; first: number; plan: Row[] };
};

export default function Lab() {
  const [data, setData] = useState<LabData | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { get<LabData>("/api/lab").then(setData, (e) => setError(e.message)); }, []);
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p className="page">Preparing the examples</p>;
  const s = data.greedy.scenario;
  return (
    <div className="page lab">
      <section className="paper">
        <h1>Six jobs, two people, one morning</h1>
        <p>The same solver plans the wedding. Here the problem is small enough to follow by hand. Every late hour costs the priority of the job.</p>
        <div className="scroll"><table className="jobs">
          <thead><tr><th /><th>Job</th><th>Hours</th><th>Due</th><th>Priority</th><th>Needs</th><th>After</th></tr></thead>
          <tbody>{s.tasks.map((t) => <tr key={t.task_id}><th scope="row">{t.task_id}</th><td>{t.name}</td><td>{t.duration_h}</td><td>{t.deadline_h}:00</td><td>{t.priority}</td><td>{t.skills.join(" and ")}</td><td>{t.depends_on.join(" and ")}</td></tr>)}</tbody>
        </table></div>
        <p>Anu can paint. Vik can wire and paint. Both work from 8 to 16.</p>
      </section>
      <Greedy {...data.greedy} />
      <Prices {...data.prices} />
      <Tree {...data.tree} />
    </div>
  );
}

function Steps({ at, last, onStep, name }: { at: number; last: number; onStep: (n: number) => void; name: string }) {
  return (
    <div className="steps">
      <button onClick={() => onStep(at - 1)} disabled={at === 0}>Back</button>
      <button onClick={() => onStep(at + 1)} disabled={at === last}>Next</button>
      <input type="range" min={0} max={last} value={at} onChange={(e) => onStep(+e.target.value)} aria-label={`Step of ${name}`} />
      <span>{at + 1} of {last + 1}</span>
    </div>
  );
}

function Board({ s, plan, prices, fresh }: { s: Scenario; plan: Row[]; prices?: number[][]; fresh?: string }) {
  const low = 8, high = 16, px = 100 / (high - low);
  const top = Math.max(0.01, ...(prices ?? []).flat());
  const tasks = new Map(s.tasks.map((t) => [t.task_id, t]));
  return (
    <div className="mini" role="img" aria-label={plan.map((r) => `${r.task_id} ${r.start_h} to ${r.end_h} by ${r.people.join(" and ")}`).join(", ")}>
      {s.people.map((q, i) => {
        const mine = plan.filter((r) => r.people.includes(q.res_id)).sort((a, b) => a.start_h - b.start_h);
        const lanes: number[] = [];
        const placed = mine.map((r) => {
          let lane = lanes.findIndex((end) => end <= r.start_h);
          if (lane < 0) lane = lanes.push(0) - 1;
          lanes[lane] = r.end_h;
          return { r, lane, clash: mine.some((o) => o !== r && o.start_h < r.end_h && r.start_h < o.end_h) };
        });
        return (
          <div className="mini-row" key={q.res_id} style={{ height: 14 + Math.max(1, lanes.length) * 34 }}>
            <b>{q.name}</b>
            <div>
              {Array.from({ length: high - low }, (_, h) => {
                const v = prices?.[i]?.[low + h] ?? 0;
                return <i key={h} style={{ left: `${h * px}%`, width: `${px}%`, background: v > 0.005 ? `rgba(226,120,0,${(0.12 + 0.7 * v / top).toFixed(2)})` : undefined }}>{prices && v > 0.005 && <small>{v.toFixed(1)}</small>}</i>;
              })}
              {placed.map(({ r, lane, clash }) => (
                <span key={r.task_id} className={`${clash ? "clash" : ""} ${fresh === r.task_id ? "fresh" : ""}`} title={label(tasks.get(r.task_id))}
                  style={{ left: `${(r.start_h - low) * px}%`, width: `${(r.end_h - r.start_h) * px}%`, top: 3 + lane * 34 }}>{r.task_id}</span>
              ))}
            </div>
          </div>
        );
      })}
      <div className="mini-hours"><b /><div>{Array.from({ length: high - low }, (_, h) => <i key={h} style={{ left: `${h * px}%` }}>{low + h}</i>)}</div></div>
    </div>
  );
}

function Greedy({ scenario: s, frames }: { scenario: Scenario; frames: GreedyFrame[] }) {
  const [at, setAt] = useState(0);
  const f = frames[at];
  const t = s.tasks.find((x) => x.task_id === f.task)!;
  const row = f.plan.find((r) => r.task_id === f.task)!;
  const late = Math.max(0, row.end_h - t.deadline_h);
  return (
    <section className="paper">
      <h2>1. Greedy: the highest priority goes first</h2>
      <div className="two">
        <div>
          <p>Jobs that wait for nothing sit in a <b>heap</b>. The top one is taken and gets the earliest place that is still free. It never moves again.</p>
          <HeapPicture items={f.heap} s={s} />
        </div>
        <div>
          <Board s={s} plan={f.plan} fresh={f.task} />
          <p><b>{t.task_id}</b> is on top, with priority {t.priority}. It goes to {row.people.map((q) => s.people.find((p) => p.res_id === q)!.name).join(" and ")} at {row.start_h}:00.
            {late ? ` It ends ${hours(late)} late, which costs ${late} × ${t.priority} = ${late * t.priority}.` : " It is on time."}
            {f.opened.length > 0 && ` Now ${f.opened.join(" and ")} may join the heap.`}</p>
          <p className="sum">Cost so far: {f.cost}</p>
          <Steps at={at} last={frames.length - 1} onStep={setAt} name="greedy" />
        </div>
      </div>
    </section>
  );
}

function HeapPicture({ items, s }: { items: string[]; s: Scenario }) {
  const spot = (i: number) => { const level = Math.floor(Math.log2(i + 1)); const n = 2 ** level; return [((i + 1 - n + 0.5) / n) * 260 + 10, 24 + level * 56]; };
  return (
    <svg viewBox="0 0 280 162" className="heap" role="img" aria-label={`Heap: ${items.join(", ")}`}>
      {items.map((_, i) => i > 0 && <line key={i} x1={spot(i)[0]} y1={spot(i)[1]} x2={spot((i - 1) >> 1)[0]} y2={spot((i - 1) >> 1)[1]} />)}
      {items.map((id, i) => { const [x, y] = spot(i); const t = s.tasks.find((x) => x.task_id === id)!; return (
        <g key={id} className={i === 0 ? "top" : ""}><circle cx={x} cy={y} r={20} /><text x={x} y={y + 5}>{id}</text><text x={x + 25} y={y - 6} className="pr">{t.priority}</text></g>); })}
    </svg>
  );
}

function Prices({ scenario: s, frames, best }: { scenario: Scenario; frames: PriceFrame[]; best: number }) {
  const [at, setAt] = useState(0);
  const f = frames[at];
  const met = Math.ceil(f.best_bound - 1e-6) >= best;
  const clashes = s.people.reduce((n, q) => { const mine = f.picks.filter((r) => r.people.includes(q.res_id)); let c = 0;
    for (let h = 8; h < 16; h++) if (mine.filter((r) => r.start_h <= h && h < r.end_h).length > 1) c++; return n + c; }, 0);
  return (
    <section className="paper">
      <h2>2. Prices: how good can any plan be?</h2>
      <div className="two">
        <div>
          <p>Forget for a moment that nobody can do two jobs at once. Each job simply picks its favourite place. That costs less than any real plan, so it gives a <b>lower bound</b>.</p>
          <p>Then put a price on every hour that two jobs want. The jobs pick again. Prices rise until they spread out, and the bound climbs with them.</p>
          <div className="meter" role="img" aria-label={`Bound ${f.best_bound} of ${best}`}><i style={{ width: `${Math.min(100, (100 * Math.max(0, f.best_bound)) / best)}%` }} /><span>{f.best_bound.toFixed(1)}</span><em>{best}</em></div>
          <p>{met ? <>The cost of a plan is a whole number, so a bound of {f.best_bound.toFixed(1)} means at least {Math.ceil(f.best_bound - 1e-6)}. The best plan costs {best}. <b>That is the proof.</b></> : `The best plan costs ${best}. The bound has reached ${f.best_bound.toFixed(1)}.`}</p>
        </div>
        <div>
          <Board s={s} plan={f.picks} prices={f.prices} />
          <p>{clashes ? `${clashes} ${clashes === 1 ? "hour is" : "hours are"} wanted twice, so ${clashes === 1 ? "it gets" : "they get"} dearer.` : "No hour is wanted twice."} Orange shows the price of an hour.</p>
          <Steps at={at} last={frames.length - 1} onStep={setAt} name="prices" />
        </div>
      </div>
    </section>
  );
}

function Tree({ nodes, first, plan, scenario: s }: LabData["tree"]) {
  const [at, setAt] = useState(0);
  const [pick, setPick] = useState<number | null>(null);
  // The nodes in the order in which the solver looked at them: depth first, newest first.
  const children = new Map<number, Node[]>();
  for (const n of nodes) if (n.parent !== null) children.set(n.parent, [...(children.get(n.parent) ?? []), n]);
  const order: Node[] = [];
  const spots = new Map<number, [number, number]>();
  let leaf = 0, deep = 0;
  const walk = (n: Node, depth: number): number => {
    order.push(n);
    deep = Math.max(deep, depth);
    const kids = [...(children.get(n.id) ?? [])].reverse();
    const xs = kids.map((k) => walk(k, depth + 1));
    const x = xs.length ? (xs[0] + xs[xs.length - 1]) / 2 : leaf++;
    spots.set(n.id, [x, depth]);
    return x;
  };
  walk(nodes[0], 0);
  const W = 900, H = 60 + deep * 58;
  const spot = (id: number) => { const [x, y] = spots.get(id)!; return [((x + 0.5) / leaf) * W, 26 + y * 58]; };
  const seen = new Set(order.slice(0, at + 1).map((n) => n.id));
  const now = pick !== null ? nodes[pick] : order[at];
  const known = Math.min(first, ...order.slice(0, at + 1).map((n) => n.best));
  return (
    <section className="paper">
      <h2>3. Search tree: rule out everything else</h2>
      <p>Split all plans into two halves, then split again. If the bound of a half is not below the best plan found so far, the whole half is thrown away unseen. That is <b>branch and bound</b>.</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="tree" role="img" aria-label={`Search tree with ${nodes.length} nodes`}>
        {nodes.map((n) => !seen.has(n.id) && <circle key={n.id} className="later" cx={spot(n.id)[0]} cy={spot(n.id)[1]} r={5} />)}
        {nodes.map((n) => n.parent !== null && seen.has(n.id) && <line key={n.id} x1={spot(n.id)[0]} y1={spot(n.id)[1]} x2={spot(n.parent)[0]} y2={spot(n.parent)[1]} />)}
        {nodes.map((n) => seen.has(n.id) && (
          <g key={n.id} className={`${n.found ? "found" : n.split ? "split" : "cut"} ${now.id === n.id ? "now" : ""}`} onClick={() => setPick(n.id)}>
            <circle cx={spot(n.id)[0]} cy={spot(n.id)[1]} r={16} />
            <text x={spot(n.id)[0]} y={spot(n.id)[1] + 5}>{n.found ? n.best : n.split ? (n.bound === undefined ? "" : Math.ceil(n.bound - 1e-6)) : "×"}</text>
          </g>
        ))}
      </svg>
      <div className="two">
        <div>
          <p><b>{now.text}.</b> {now.found ? `A better plan, with cost ${now.best}. ` : ""}{now.split ? `Every plan here costs at least ${Math.ceil((now.bound ?? 0) - 1e-6)}, so it is worth a closer look.` : now.found ? "" : "No plan here can beat the best one, so it is cut."}</p>
          <p className="sum">Best plan so far: {known}{at === order.length - 1 ? `. ${nodes.length} nodes were enough to prove it. Greedy had ${first}.` : ""}</p>
          <Steps at={at} last={order.length - 1} onStep={(n) => { setAt(n); setPick(null); }} name="the search tree" />
        </div>
        <div>{at === order.length - 1 ? <Board s={s} plan={plan} /> : <ul className="tree-key"><li className="split">The lowest cost still possible below</li><li className="found">A better plan was found</li><li className="cut">Cut</li></ul>}</div>
      </div>
    </section>
  );
}
