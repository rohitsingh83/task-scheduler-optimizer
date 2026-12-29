import { useLayoutEffect, useMemo, useRef, useState } from "react";
import type { Result, Risk, Row, Scenario, Task } from "./api";
import { clock, dayIndex, dayOf, hours, label, rupees, span } from "./time";

export type Mode = "plan" | "prices" | "risk";
type Props = {
  colour: ReturnType<typeof groups>;
  scenario: Scenario; tasks: Map<string, Task>; plan: Row[]; before: Row[] | null; calendar: Record<string, number[][]>;
  prices: number[][] | null; risk: Risk | null; mode: Mode; selected: string | null; chain: string[]; days: number[];
  busy: boolean; tearing: number | null; result: Result | null;
  onSelect: (task: string | null) => void; onMove: (task: string, start: number, people: string[]) => void; onTear: () => void;
};

const NAMES = 146, ROW = 46, HEAD = 104;

/** Tasks are grouped by place, or by first skill if there are no places. Red is kept for "late". */
export function groups(tasks: Iterable<Task>) {
  const all = [...tasks];
  const byPlace = all.some((t) => t.place);
  const key = (t: Task) => (byPlace ? t.place : t.skills[0]) || "Other";
  const names = [...new Set(all.map(key))];
  return { names, of: (t: Task) => names.indexOf(key(t)) % 8 };
}

export default function Sheet(p: Props) {
  const { scenario: s, tasks, plan } = p;
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(1000);
  const [drag, setDrag] = useState<{ task: string; dx: number; dy: number; row: number } | null>(null);
  const [tip, setTip] = useState<{ task: string; x: number; y: number } | null>(null);
  useLayoutEffect(() => {
    const el = box.current!;
    const watch = new ResizeObserver(() => setWidth(el.clientWidth));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  // One window of hours for every day, just wide enough for all shifts and all work.
  const [low, high] = useMemo(() => {
    let a = 24, b = 0;
    for (const q of s.people) { a = Math.min(a, q.shift_start_h); b = Math.max(b, q.shift_end_h); }
    for (const list of Object.values(p.calendar)) for (const [x, y] of list) if (y > x) { a = Math.min(a, x); b = Math.max(b, y); }
    for (const r of plan) for (const [x, y] of r.segments) {
      a = Math.min(a, x % 24); b = Math.max(b, y % 24 || 24);
      if (dayIndex(x) !== dayIndex(y, true)) { a = 0; b = 24; }
    }
    return a < b ? [Math.floor(a), Math.ceil(b)] : [0, 24];
  }, [s, plan, p.calendar]);
  const days = p.days;
  const per = Math.max((width - NAMES) / (days.length * (high - low)), days.length > 5 ? 11 : 17);
  const dayW = per * (high - low);
  const x = (h: number, end = false) => {
    const d = dayIndex(h, end);
    return days.indexOf(d) * dayW + (Math.min(Math.max(h - d * 24, low), high) - low) * per;
  };
  const shown = (h: number) => days.includes(dayIndex(h));
  const { colour } = p;
  const rows = s.people;
  const nobody = plan.some((r) => !r.people.length);
  const height = (rows.length + (nobody ? 1 : 0)) * ROW;
  const where = useMemo(() => new Map(plan.map((r) => [r.task_id, r])), [plan]);
  const old = useMemo(() => new Map((p.before ?? []).map((r) => [r.task_id, r])), [p.before]);
  const top = Math.max(1, ...(p.prices ?? []).flat());
  const linked = p.selected ? new Set(p.chain) : null;

  const pieces = (r: Row) => (r.people.length ? r.people.map((q) => rows.findIndex((o) => o.res_id === q)) : [rows.length])
    .flatMap((row) => r.segments.map(([a, b], n) => ({ row, a, b, n })).filter((v) => shown(v.a)));

  function down(e: React.PointerEvent, r: Row, row: number) {
    if (e.button) return;
    const el = e.currentTarget as HTMLElement;
    const x0 = e.clientX, y0 = e.clientY;
    let moved = false;
    setTip(null);
    const move = (v: PointerEvent) => {
      if (!moved && Math.hypot(v.clientX - x0, v.clientY - y0) < 6) return;
      moved = true;
      setDrag({ task: r.task_id, dx: v.clientX - x0, dy: v.clientY - y0, row });
    };
    const finish = (v: PointerEvent) => {
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", finish);
      el.removeEventListener("pointercancel", cancel);
      setDrag(null);
      if (!moved) return p.onSelect(p.selected === r.task_id ? null : r.task_id);
      const at = Math.max(0, x(r.start_h) + v.clientX - x0);
      const d = Math.min(days.length - 1, Math.floor(at / dayW));
      const step = s.slot / 60;
      const start = days[d] * 24 + low + Math.round((at - d * dayW) / per / step) * step;
      const to = rows[row + Math.round((v.clientY - y0) / ROW)];
      const people = to && !r.people.includes(to.res_id) ? r.people.map((q) => (q === rows[row]?.res_id ? to.res_id : q)) : r.people;
      if (start !== r.start_h || people !== r.people) p.onMove(r.task_id, Math.max(start, s.now_h), people);
    };
    const cancel = () => { setDrag(null); el.removeEventListener("pointermove", move); el.removeEventListener("pointerup", finish); };
    el.setPointerCapture(e.pointerId);
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", finish);
    el.addEventListener("pointercancel", cancel);
  }

  const selected = p.selected ? tasks.get(p.selected) : undefined;
  const links = linked && p.chain.length > 1 ? p.chain.slice(1).map((id, n) => [p.chain[n], id]) : [];
  const hovered = tip && where.get(tip.task);

  return (
    <div className={`sheet ${p.busy ? "busy" : ""}`} ref={box} onScroll={() => setTip(null)}>
      <div className="grid" style={{ width: NAMES + dayW * days.length, height: HEAD + height }}>
        <div className="side" style={{ width: NAMES, height: HEAD + height }}>
        <div className="corner" style={{ height: HEAD }}>
          <b>{dayOf(s, days[0] ?? 0).month.split(" ")[0]}</b>
          <span>{dayOf(s, days[0] ?? 0).month.split(" ")[1]}</span>
        </div>
        {rows.map((q, i) => (
          <div key={q.res_id} className="who" style={{ top: HEAD + i * ROW, height: ROW }}>
            <b>{q.name || q.res_id}</b>
            <span>{p.mode === "plan" && p.result ? `${Math.round(p.result.kpis.utilization[q.res_id]?.used_pct ?? 0)}% of shift` : q.skills.join(", ")}</span>
          </div>
        ))}
        {nobody && <div className="who" style={{ top: HEAD + rows.length * ROW, height: ROW }}><b>No one needed</b></div>}
        </div>
        {days.map((d, n) => {
          const day = dayOf(s, d);
          return (
            <div key={d} className={`day ${day.sunday ? "red" : ""} ${p.tearing === d ? "tearing" : ""}`}
              style={{ left: NAMES + n * dayW, width: dayW, height: HEAD }}>
              <div className="number">{day.number}</div>
              <div className="names"><b>{day.hindi}</b><span>{dayW > 125 ? day.name : day.short}</span></div>
              {n === 0 && !p.busy && dayW > 90 && (
                <button className="tear" onClick={p.onTear} title="Move the clock to the end of this day">Tear off</button>
              )}
              <div className="ticks">
                {Array.from({ length: high - low }, (_, i) => low + i).filter((h) => h % (per > 24 ? 2 : per > 14 ? 3 : 6) === 0 && h > low).map((h) => (
                  <i key={h} style={{ left: (h - low) * per }}>{h}</i>
                ))}
              </div>
            </div>
          );
        })}
        <div className="board" style={{ left: NAMES, top: HEAD, width: dayW * days.length, height }}>
          {/* the working hours of everyone */}
          {rows.map((q, i) => days.map((d, n) => {
            const [a, b, c] = p.calendar[q.res_id]?.[d] ?? [q.shift_start_h, q.shift_end_h, q.shift_end_h];
            return (
              <div key={`${q.res_id}${d}`} className={`cell ${b <= a ? "off" : ""}`} style={{ left: n * dayW, width: dayW, top: i * ROW, height: ROW }}>
                {b <= a ? <span>Off</span> : (
                  <>
                    <div className="shift" style={{ left: (a - low) * per, width: (b - a) * per }} />
                    {c > b && <div className="late-hours" style={{ left: (b - low) * per, width: (c - b) * per }} title="Overtime" />}
                    {q.breaks.map(([u, v]) => <div key={u} className="rest" style={{ left: (u - low) * per, width: (v - u) * per }} />)}
                  </>
                )}
              </div>
            );
          }))}
          {p.mode === "prices" && p.prices && rows.map((q, i) => p.prices![i]?.map((v, h) => v > top * 0.01 && shown(h) && (
            <div key={`${q.res_id}${h}`} className="price" title={`One more hour here would save up to ${rupees(v)}`}
              style={{ left: x(h), width: per, top: i * ROW, height: ROW, background: `rgba(226,120,0,${(0.12 + 0.75 * Math.sqrt(v / top)).toFixed(2)})` }}>
              {per > 26 && v >= top * 0.05 ? (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : Math.round(v)) : ""}
            </div>
          )))}
          {days.map((d, n) => n > 0 && <div key={d} className="midnight" style={{ left: n * dayW, height }} />)}

          {/* where moved tasks were before */}
          {p.before && plan.map((r) => {
            const o = old.get(r.task_id);
            if (!o || (o.start_h === r.start_h && o.people.join() === r.people.join())) return null;
            return pieces(o).map((v) => (
              <div key={`old${r.task_id}${v.row}${v.n}`} className="ghost" style={{ left: x(v.a), width: x(v.b, true) - x(v.a), top: v.row * ROW + 5, height: ROW - 10 }} />
            ));
          })}

          <svg className="links" width={dayW * days.length} height={height} aria-hidden>
            {links.map(([a, b]) => {
              const from = where.get(a), to = where.get(b);
              if (!from || !to) return null;
              const u = pieces(from).at(-1), v = pieces(to)[0];
              if (!u || !v) return null;
              const x1 = x(u.b, true), y1 = (u.row + 0.5) * ROW, x2 = x(v.a), y2 = (v.row + 0.5) * ROW;
              return <path key={a + b} d={`M${x1} ${y1} C${x1 + 26} ${y1}, ${x2 - 26} ${y2}, ${x2} ${y2}`} />;
            })}
          </svg>

          {plan.flatMap((r) => {
            const t = tasks.get(r.task_id);
            if (!t) return [];
            const late = r.end_h - t.deadline_h;
            const chance = p.risk?.tasks[r.task_id];
            const all = pieces(r);
            const widest = Math.max(...all.map((v) => v.b - v.a));
            const moving = drag?.task === r.task_id;
            const first = all.find((v) => v.b - v.a === widest)?.n;
            return all.map((v) => {
              const w = x(v.b, true) - x(v.a);
              const text = v.n === first && w > 30;
              return (
                <button key={`${r.task_id}/${r.people.length ? rows[v.row].res_id : ""}/${v.n}`}
                  className={["task", `g${colour.of(t)}`, late > 1e-6 && p.mode !== "risk" ? "late" : "", t.hard ? "hard" : "",
                    p.selected === r.task_id ? "chosen" : linked ? (linked.has(r.task_id) ? "linked" : "dim") : "",
                    t.pin_start_h !== null ? "pinned" : "", moving ? "moving" : "", p.mode].join(" ")}
                  style={{
                    left: x(v.a), width: w - 1.5, top: v.row * ROW + 4, height: ROW - 8,
                    transform: moving ? `translate(${drag.dx}px, ${v.row === drag.row ? drag.dy : 0}px)` : undefined,
                    ...(p.mode === "risk" && chance ? { background: chanceColour(chance.on_time_pct), color: chance.on_time_pct < 35 ? "#fff" : undefined } : {}),
                  }}
                  aria-label={`${label(t)}, ${span(s, r.start_h, r.end_h)}${late > 1e-6 ? `, ${hours(late)} late` : ""}`}
                  onPointerDown={(e) => down(e, r, v.row)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); p.onSelect(p.selected === r.task_id ? null : r.task_id); } }}
                  onPointerEnter={(e) => { if (e.pointerType === "mouse" && !drag) { const b = e.currentTarget.getBoundingClientRect(); setTip({ task: r.task_id, x: b.left, y: b.top }); } }}
                  onPointerLeave={() => setTip(null)}>
                  {text && <span lang="en" className={w < 74 ? "small" : ""}>{p.mode === "risk" && chance ? <><b>{Math.round(chance.on_time_pct)}%</b> {w > 90 && label(t)}</> : label(t)}</span>}
                </button>
              );
            });
          })}
          {selected && shown(selected.deadline_h - 1e-6) && (
            <div className="due" style={{ left: x(selected.deadline_h, true), height }}><span>Due {clock(selected.deadline_h)}</span></div>
          )}
        </div>
      </div>
      {hovered && tip && !drag && (
        <div className="tip" style={{ left: Math.min(tip.x, window.innerWidth - 250), top: tip.y - 8 }}>
          <b>{label(tasks.get(tip.task))}</b>
          <span>{span(s, hovered.start_h, hovered.end_h)}</span>
          {hovered.end_h > tasks.get(tip.task)!.deadline_h + 1e-6 && <em>{hours(hovered.end_h - tasks.get(tip.task)!.deadline_h)} late</em>}
          {p.mode === "risk" && p.risk?.tasks[tip.task] && <span>On time in {p.risk.tasks[tip.task].on_time_pct}% of {p.risk.runs} trials</span>}
        </div>
      )}
    </div>
  );
}

/** Red to amber to green, but also dark to light, so it can be read without seeing the hue. */
export const CHANCES: [number, string][] = [[90, "#bfe5c0"], [65, "#fbd267"], [35, "#f08c3a"], [0, "#b3131f"]];
const chanceColour = (pct: number) => CHANCES.find(([least]) => pct >= least)![1];
