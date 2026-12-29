import type { Result } from "./api";
import { rupees } from "./time";

/** The best plan comes down and the lower bound comes up. When they meet, the plan is proved. */
export default function Race({ result: r }: { result: Result }) {
  const W = 300, H = 128, end = Math.max(r.took, 0.05);
  const costs = r.trace.map((p) => p.cost).filter((c) => c < 1e7);
  const bounds = r.trace.filter((p) => p.bound !== null && p.bound < 1e7);
  if (!costs.length || r.left_out.length) return null;
  const high = Math.max(...costs), low = Math.min(...bounds.slice(1).map((p) => p.bound!), r.cost, r.bound ?? r.cost);
  const pad = (high - low || 1) * 0.08;
  const x = (t: number) => 6 + (Math.min(t, end) / end) * (W - 12);
  const y = (c: number) => 8 + ((high + pad - Math.min(Math.max(c, low - pad), high)) / (high - low + 2 * pad)) * (H - 16);
  const steps = (list: { t: number; v: number }[]) => {
    let d = "";
    list.forEach((p, i) => { d += i ? `H${x(p.t)}V${y(p.v)}` : `M${x(p.t)} ${y(p.v)}`; });
    return d + `H${x(end)}`;
  };
  return (
    <section className="card">
      <h2>How it was found</h2>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Cost fell from ${rupees(costs[0])} to ${rupees(r.cost)} while the lower bound rose to ${rupees(r.bound ?? 0)}`}>
        <path className="fall" d={steps(r.trace.filter((p) => p.cost < 1e7).map((p) => ({ t: p.t, v: p.cost })))} />
        {bounds.length > 0 && <path className="rise" d={steps(bounds.map((p) => ({ t: p.t, v: p.bound! })))} />}
      </svg>
      <ul className="key">
        <li className="fall">Best plan so far: {costs[0] > r.cost && `${rupees(costs[0])} down to `}{rupees(r.cost)}</li>
        {r.bound !== null && <li className="rise">No plan can cost less than {rupees(r.bound)}</li>}
      </ul>
      <p>The cost is {rupees(r.kpis.pay)} in pay{r.kpis.late_fee > 0 && <> and {rupees(r.kpis.late_fee)} for being late</>}{r.cost - r.kpis.pay - r.kpis.late_fee > 0.5 && <> and {rupees(r.cost - r.kpis.pay - r.kpis.late_fee)} for {r.goal.moved ? "tasks that moved" : r.goal.finish ? "the time it takes" : "unpaid overtime"}</>}.</p>
      <p>{r.proved ? "The two lines met, so this plan is the best possible." : "The lines have not met yet. A better plan may exist between them."} {r.rounds.toLocaleString("en-IN")} plans tried, {r.nodes.toLocaleString("en-IN")} groups of plans judged, {r.took.toFixed(1)} s.</p>
    </section>
  );
}
