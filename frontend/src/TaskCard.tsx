import { useState } from "react";
import type { Change, Row, Scenario, Task } from "./api";
import { dayIndex, dayOf, hours, label, moment, span } from "./time";

type Props = {
  task: Task; row: Row | null; scenario: Scenario; tasks: Map<string, Task>; why?: { kind: string; text: string; blocker: string | null };
  chain: string[]; busy: boolean; onSelect: (id: string | null) => void; onChange: (c: Change[]) => void;
};

export default function TaskCard({ task: t, row, scenario: s, tasks, why, chain, busy, onSelect, onChange }: Props) {
  const name = (id: string) => s.people.find((p) => p.res_id === id)?.name || id;
  const start = row?.start_h ?? Math.max(s.now_h, t.earliest_h);
  const [at, setAt] = useState<{ id: string; day: number; hour: number }>({ id: t.task_id, day: dayIndex(start), hour: start % 24 });
  const [length, setLength] = useState({ id: t.task_id, h: t.duration_h });
  const when = at.id === t.task_id ? at : { id: t.task_id, day: dayIndex(start), hour: start % 24 };
  const long = length.id === t.task_id ? length.h : t.duration_h;
  const late = row ? row.end_h - t.deadline_h : 0;
  const step = s.slot / 60;
  const last = Math.max(dayIndex(t.deadline_h), dayIndex(row?.end_h ?? 0)) + 1;
  const first = dayIndex(s.now_h);

  return (
    <section className="card task-card">
      <button className="plain back" onClick={() => onSelect(null)}>Back</button>
      <h2>{label(t)}</h2>
      {row ? <p className="when">{span(s, row.start_h, row.end_h)}</p> : <p className="when">Not in the plan</p>}
      <dl>
        {row && row.people.length > 0 && <><dt>Who</dt><dd>{row.people.map(name).join(" and ")}</dd></>}
        {t.place && <><dt>Where</dt><dd>{t.place}</dd></>}
        <dt>Work</dt><dd>{hours(t.duration_h)}{t.pause ? ", may pause overnight" : ""}</dd>
        <dt>Due</dt><dd>{moment(s, t.deadline_h, true)}{t.hard ? ", must be met" : ""}{late > 1e-6 && <b className="is-late"> {hours(late)} late</b>}</dd>
        <dt>Priority</dt><dd>{t.priority} of 5</dd>
        {t.depends_on.length > 0 && <><dt>After</dt><dd>{t.depends_on.map((d) => <button className="plain" key={d} onClick={() => onSelect(d)}>{label(tasks.get(d)) || d}</button>)}</dd></>}
      </dl>
      {why && <><h3>Why here?</h3><p>{why.text}</p></>}
      {!row && <p>No place is left that keeps every rule. Something it waits for may not fit either.</p>}
      {chain.length > 1 && (
        <><p>This chain leads to it. To start earlier, something on it has to change.</p>
          <ol className="chain">{chain.map((id) => <li key={id}><button className="plain" aria-current={id === t.task_id} onClick={() => onSelect(id)}>{label(tasks.get(id))}</button></li>)}</ol></>
      )}
      <h3>Change it</h3>
      <form onSubmit={(e) => { e.preventDefault(); onChange([{ type: "pin", task: t.task_id, start_h: when.day * 24 + when.hour, people: null }]); }}>
        <label>Start <select aria-label="Day" value={when.day} onChange={(e) => setAt({ ...when, day: +e.target.value })}>
          {Array.from({ length: Math.max(1, last - first + 1) }, (_, i) => first + i).map((d) => <option key={d} value={d}>{dayOf(s, d).name}</option>)}</select></label>
        <select aria-label="Time" value={when.hour} onChange={(e) => setAt({ ...when, hour: +e.target.value })}>
          {Array.from({ length: 24 / step }, (_, i) => i * step).map((h) => <option key={h} value={h}>{`${String(Math.floor(h)).padStart(2, "0")}:${String((h % 1) * 60).padStart(2, "0")}`}</option>)}</select>
        <button disabled={busy}>Fix it here</button>
      </form>
      {t.pin_start_h !== null && <button className="plain" disabled={busy} onClick={() => onChange([{ type: "pin", task: t.task_id, start_h: null, people: null }])}>Let it move again</button>}
      <form onSubmit={(e) => { e.preventDefault(); onChange([{ type: "duration", task: t.task_id, duration_h: long }]); }}>
        <label>Takes <input type="number" min={step} max={100} step={step} value={long} onChange={(e) => setLength({ id: t.task_id, h: +e.target.value })} /> hours</label>
        <button disabled={busy || long === t.duration_h || !(long > 0)}>Plan again</button>
      </form>
      <button className="plain danger" disabled={busy} onClick={() => { onChange([{ type: "remove_task", task: t.task_id }]); onSelect(null); }}>Take it out of the plan</button>
    </section>
  );
}
