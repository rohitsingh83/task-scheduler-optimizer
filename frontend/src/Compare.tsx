import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { get } from "./api";

type Row = {
  tasks: number; people: number; seed: number; greedy: number; muhurat: number; muhurat_bound: number; muhurat_proved: boolean; muhurat_s: number;
  cpsat: number | null; cpsat_bound: number; cpsat_proved: boolean; cpsat_s: number;
};
type Benchmark = { seconds: number; cores: number; ortools: string; rows: Row[] };

const sum = (v: number[]) => v.reduce((a, b) => a + b, 0);

export default function Compare() {
  const [b, setB] = useState<Benchmark>();
  const [error, setError] = useState("");
  useEffect(() => { get<Benchmark>("/api/benchmark").then(setB, (e) => setError(e.message)); }, []);
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!b) return null;
  const sizes = [...new Set(b.rows.map((r) => r.tasks))];
  const cut = 100 * (1 - sum(b.rows.map((r) => r.muhurat)) / sum(b.rows.map((r) => r.greedy)));
  const both = b.rows.filter((r) => r.cpsat !== null);
  const better = both.filter((r) => r.muhurat < r.cpsat!).length, worse = both.filter((r) => r.muhurat > r.cpsat!).length;
  const none = b.rows.length - both.length;
  return (
    <div className="page">
      <section className="paper">
        <h1>{Math.round(cut)}% less lateness than greedy</h1>
        <p>{b.rows.length} random problems with the rules of the project brief, {b.seconds} seconds each on {b.cores} cores. Lateness counts the hours late times the priority. Every plan was checked by a separate program.</p>
        <Chart rows={b.rows} />
      </section>
      <section className="paper">
        <h2>Against Google OR-Tools</h2>
        <p>CP-SAT is a professional solver that many companies use. Muhurat found the same lateness in {both.length - better - worse} of {both.length} problems, less in {better} and more in {worse}.{none > 0 && ` In ${none} CP-SAT found no plan in time.`} CP-SAT proves more plans to be the best, and is quicker at it.</p>
        <div className="scroll"><table className="jobs numbers">
          <thead>
            <tr><th rowSpan={2}>Tasks</th><th rowSpan={2}>People</th><th colSpan={3}>Average lateness</th><th colSpan={2}>Proved best, of 5</th></tr>
            <tr><th>Greedy</th><th>Muhurat</th><th>CP-SAT</th><th>Muhurat</th><th>CP-SAT</th></tr>
          </thead>
          <tbody>{sizes.map((n) => {
            const list = b.rows.filter((r) => r.tasks === n);
            const mean = (k: "greedy" | "muhurat" | "cpsat") => (list.some((r) => r[k] === null) ? "no plan" : Math.round(sum(list.map((r) => r[k]!)) / list.length).toLocaleString("en-IN"));
            return <tr key={n}><td>{n}</td><td>{list[0].people}</td><td>{mean("greedy")}</td><td><b>{mean("muhurat")}</b></td><td>{mean("cpsat")}</td>
              <td>{list.filter((r) => r.muhurat_proved).length}</td><td>{list.filter((r) => r.cpsat_proved).length}</td></tr>;
          })}</tbody>
        </table></div>
        <p>CP-SAT got two different models of each problem, both with the full time, and the better answer counts. The version is {b.ortools}. Run <code>tools/benchmark.py</code> to repeat this.</p>
      </section>
    </div>
  );
}

/** One line for each problem. Greedy is 100%, so the length of the bar is what the search removed. */
function Chart({ rows }: { rows: Row[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  const [near, setNear] = useState<number | null>(null);
  useLayoutEffect(() => {
    const o = new ResizeObserver(([e]) => setW(e.contentRect.width));
    o.observe(box.current!);
    return () => o.disconnect();
  }, []);
  const left = 74, right = 24, line = 15, gap = 14, top = 26;
  const x = (share: number) => left + share * (w - left - right);
  const sizes = [...new Set(rows.map((r) => r.tasks))];
  const y = (r: Row, i: number) => top + i * line + sizes.indexOf(r.tasks) * gap + 8;
  const height = top + rows.length * line + sizes.length * gap;
  const share = (v: number, r: Row) => (r.greedy ? v / r.greedy : v ? 1 : 0);
  const r = near === null ? null : rows[near];
  return (
    <div className="versus" ref={box}>
      <ul className="versus-key"><li className="was">Greedy</li><li className="cp">CP-SAT</li><li className="own">Muhurat</li><li className="low">No plan can be below</li></ul>
      {w > 0 && (
        <svg width={w} height={height} role="img" aria-label="Lateness of each plan as a share of the greedy plan. The table below has the averages.">
          {[0, 0.25, 0.5, 0.75, 1].map((v) => <g key={v}><line x1={x(v)} x2={x(v)} y1={top - 6} y2={height} className="rule" /><text x={x(v)} y={12} textAnchor="middle">{v * 100}%</text></g>)}
          {rows.map((q, i) => (
            <g key={i} className={near === i ? "near" : ""} onPointerEnter={() => setNear(i)} onPointerLeave={() => setNear(null)}>
              <rect x={0} width={w} y={y(q, i) - line / 2} height={line} className="hit" />
              {(i === 0 || rows[i - 1].tasks !== q.tasks) && <text x={0} y={y(q, i) + 5} className="size">{q.tasks} tasks</text>}
              <line x1={x(share(q.muhurat, q))} x2={x(1)} y1={y(q, i)} y2={y(q, i)} className="removed" />
              <circle cx={x(1)} cy={y(q, i)} r={4} className="was" />
              <line x1={x(share(Math.max(q.muhurat_bound, q.cpsat_bound), q))} x2={x(share(Math.max(q.muhurat_bound, q.cpsat_bound), q))} y1={y(q, i) - 6} y2={y(q, i) + 6} className="low" />
              {q.cpsat !== null && share(q.cpsat, q) <= 1.02 && <circle cx={x(share(q.cpsat, q))} cy={y(q, i)} r={6} className="cp" />}
              <circle cx={x(share(q.muhurat, q))} cy={y(q, i)} r={3.6} className="own" />
            </g>
          ))}
        </svg>
      )}
      <p className="readout" aria-live="polite">{r ? `${r.tasks} tasks, seed ${r.seed}: greedy ${r.greedy.toLocaleString("en-IN")}, Muhurat ${r.muhurat.toLocaleString("en-IN")}, CP-SAT ${r.cpsat === null ? "no plan" : r.cpsat.toLocaleString("en-IN")}` : "Point at a line for the numbers."}</p>
    </div>
  );
}
