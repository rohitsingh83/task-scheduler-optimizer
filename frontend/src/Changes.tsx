import { useState } from "react";
import type { Change, Scenario, Task } from "./api";
import { clock, dayOf, label, moment } from "./time";

/** A change in words, for the list of changes. */
export function describe(c: Change, s: Scenario, tasks: Map<string, Task>): string {
  const person = s.people.find((p) => p.res_id === c.person)?.name ?? String(c.person ?? "");
  const task = label(tasks.get(String(c.task))) || String(c.task ?? "");
  const day = c.day === undefined ? "" : dayOf(s, Number(c.day)).name;
  switch (c.type) {
    case "away": return `${person} is away on ${day}`;
    case "leave": return `${person} works on ${day}`;
    case "hours": return `${person} works ${clock(Number(c.start_h))} to ${Number(c.end_h) === 24 ? "24:00" : clock(Number(c.end_h))}${day ? ` on ${day}` : " every day"}`;
    case "add_person": return `${(c.person as { name: string }).name} joins`;
    case "add_task": return `New: ${(c.task as Task).name}`;
    case "remove_task": return `Without “${task}”`;
    case "duration": return `“${task}” takes ${c.duration_h} h`;
    case "deadline": return `“${task}” due ${moment(s, Number(c.deadline_h), true)}`;
    case "pin": return c.start_h === null ? `“${task}” is free to move` : `“${task}” fixed at ${moment(s, Number(c.start_h))}`;
    default: return c.type;
  }
}

type Props = {
  scenario: Scenario; days: number[]; state: Change[]; busy: boolean; tasks: Map<string, Task>;
  onAdd: (c: Change[]) => void; onRemove: (i: number) => void;
};

export default function Changes({ scenario: s, days, state, busy, tasks, onAdd, onRemove }: Props) {
  const [kind, setKind] = useState<"person" | "task">("person");
  const [person, setPerson] = useState(s.people[0]?.res_id ?? "");
  const [day, setDay] = useState(days[Math.min(1, days.length - 1)] ?? 0);
  const [what, setWhat] = useState("away");
  const skills = [...new Set(s.people.flatMap((p) => p.skills))].sort();
  const [t, setT] = useState({ name: "", hours: 2, skill: skills[0] ?? "", priority: 3, due: 18 });
  const who = s.people.find((p) => p.res_id === person) ?? s.people[0];
  const at = days.includes(day) ? day : days[0];

  function addPerson() {
    const [a, b] = [who.shift_start_h, who.shift_end_h];
    if (what === "away") onAdd([{ type: "away", person: who.res_id, day: at }]);
    else if (what === "longer") onAdd([{ type: "hours", person: who.res_id, day: at, start_h: a, end_h: Math.min(24, b + 2) }]);
    else onAdd([{ type: "hours", person: who.res_id, day: at, start_h: Math.min(a + 3, b), end_h: b }]);
  }
  function addTask() {
    const id = `new${Date.now().toString(36)}`;
    onAdd([{ type: "add_task", task: { task_id: id, name: t.name.trim() || "New task", duration_h: t.hours, deadline_h: at * 24 + t.due, priority: t.priority, skills: t.skill ? [t.skill] : [] } }]);
    setT({ ...t, name: "" });
  }
  const Days = <select aria-label="Day" value={at} onChange={(e) => setDay(+e.target.value)}>{days.map((d) => <option key={d} value={d}>{dayOf(s, d).name}</option>)}</select>;

  return (
    <section className="card">
      <h2>What if</h2>
      <div className="choice small" role="group" aria-label="What changes">
        <button aria-pressed={kind === "person"} onClick={() => setKind("person")}>Someone’s hours</button>
        <button aria-pressed={kind === "task"} onClick={() => setKind("task")}>A new task</button>
      </div>
      {kind === "person" ? (
        <form onSubmit={(e) => { e.preventDefault(); addPerson(); }}>
          <select aria-label="Person" value={who?.res_id} onChange={(e) => setPerson(e.target.value)}>{s.people.map((p) => <option key={p.res_id} value={p.res_id}>{p.name || p.res_id}</option>)}</select>
          <select aria-label="Change" value={what} onChange={(e) => setWhat(e.target.value)}>
            <option value="away">is away on</option><option value="longer">stays 2 hours longer on</option><option value="later">comes 3 hours late on</option>
          </select>
          {Days}
          <button disabled={busy}>Plan again</button>
        </form>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); addTask(); }}>
          <input aria-label="Name" placeholder="Name of the task" maxLength={60} value={t.name} onChange={(e) => setT({ ...t, name: e.target.value })} />
          <label>needs <input type="number" min={s.slot / 60} max={24} step={s.slot / 60} value={t.hours} onChange={(e) => setT({ ...t, hours: +e.target.value })} /> hours of</label>
          <select aria-label="Skill" value={t.skill} onChange={(e) => setT({ ...t, skill: e.target.value })}>{skills.map((k) => <option key={k}>{k}</option>)}</select>
          <label>by <input type="number" aria-label="Hour" min={1} max={24} value={t.due} onChange={(e) => setT({ ...t, due: +e.target.value })} />:00 on</label>
          {Days}
          <label>priority <select value={t.priority} onChange={(e) => setT({ ...t, priority: +e.target.value })}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}{n === 5 ? ", the highest" : ""}</option>)}</select></label>
          <button disabled={busy}>Plan again</button>
        </form>
      )}
      {state.length > 0 && <ul className="changes">{state.map((c, i) => (
        <li key={i}>{describe(c, s, tasks)} <button className="plain" disabled={busy} onClick={() => onRemove(i)} aria-label={`Take back: ${describe(c, s, tasks)}`}>Take back</button></li>
      ))}</ul>}
    </section>
  );
}
