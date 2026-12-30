import { useEffect, useState } from "react";
import { download, post, type Person, type Scenario, type Task } from "./api";

type Saved = { id: number; name: string; saved_at: string; scenario: Scenario };
const KEY = "muhurat-plans";
/** Plans stay in this browser, so nobody else can see them. */
const kept = (): Saved[] => { try { return JSON.parse(localStorage.getItem(KEY) ?? "[]"); } catch { return []; } };
const keep = (plans: Saved[]) => {
  try { localStorage.setItem(KEY, JSON.stringify(plans)); } catch { throw new Error("This browser has no room to save, or does not allow it. Download the tables instead."); }
};
const blankTask = (n: number): Task => ({ task_id: `T${n}`, name: "", duration_h: 2, deadline_h: 24, priority: 3, skills: [], depends_on: [], earliest_h: 0, place: "", hard: false, pause: false, pin_start_h: null, pin_people: null });
const blankPerson = (n: number): Person => ({ res_id: `R${n}`, name: "", skills: [], shift_start_h: 9, shift_end_h: 18, max_hours_per_day: 9, rate: 0, overtime_h: 0, days_off: [], breaks: [], days: {} });
const list = (text: string) => text.split(",").map((x) => x.trim()).filter(Boolean);

export default function Data({ scenario, onOpen }: { scenario: Scenario; onOpen: (s: Scenario) => void }) {
  const [s, setS] = useState<Scenario>(() => structuredClone(scenario));
  const [saved, setSaved] = useState<Saved[]>(kept);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [files, setFiles] = useState<{ tasks?: File; people?: File }>({});
  const change = (plans: Saved[]) => { keep(plans); setSaved(plans); };

  const task = (i: number, change: Partial<Task>) => setS({ ...s, tasks: s.tasks.map((t, n) => (n === i ? { ...t, ...change } : t)) });
  const person = (i: number, change: Partial<Person>) => setS({ ...s, people: s.people.map((p, n) => (n === i ? { ...p, ...change } : p)) });
  const free = (used: string[], letter: string) => { let n = used.length + 1; while (used.includes(`${letter}${n}`)) n++; return n; };
  const attempt = async (job: () => Promise<void>) => { setError(""); setNote(""); try { await job(); } catch (e) { setError((e as Error).message); } };

  return (
    <div className="page">
      <section className="paper">
        <h1>Your own plan</h1>
        <p>Load the two CSV files from the project brief, or edit the tables below. Hours count from midnight of the first day, so 33 is 9:00 on the second day.</p>
        <form className="load" onSubmit={(e) => { e.preventDefault(); attempt(async () => {
          if (!files.tasks || !files.people) throw new Error("Choose both files first.");
          const next = await post<Scenario>("/api/import", { tasks: await files.tasks.text(), people: await files.people.text(), name: "My plan", start_date: new Date().toLocaleDateString("en-CA") });
          setS(next); setNote("Loaded. Check the tables, then plan it.");
        }); }}>
          <label>tasks.csv <input type="file" accept=".csv,text/csv" onChange={(e) => setFiles({ ...files, tasks: e.target.files?.[0] })} /></label>
          <label>resources.csv <input type="file" accept=".csv,text/csv" onChange={(e) => setFiles({ ...files, people: e.target.files?.[0] })} /></label>
          <button>Load files</button>
          <button type="button" className="plain" onClick={() => attempt(async () => { const c = await post<{ tasks: string; people: string }>("/api/csv", s); download("tasks.csv", c.tasks); download("resources.csv", c.people); })}>Download these tables</button>
        </form>
        <div className="load">
          <label>Name <input value={s.name} maxLength={80} onChange={(e) => setS({ ...s, name: e.target.value })} /></label>
          <label>First day <input type="date" value={s.start_date} onChange={(e) => setS({ ...s, start_date: e.target.value })} /></label>
          <button className="main" onClick={() => attempt(async () => { await post("/api/csv", s); onOpen({ ...s, name: s.name || "My plan" }); })}>Plan it</button>
          <button onClick={() => attempt(async () => { await post("/api/csv", s); const name = s.name || "My plan"; change([{ id: Date.now(), name, saved_at: new Date().toISOString(), scenario: { ...s, name } }, ...kept()]); setNote("Saved in this browser."); })}>Save</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {note && <p className="note" role="status">{note}</p>}
        {saved.length > 0 && <ul className="saved">{saved.map((x) => (
          <li key={x.id}><span>{x.name}</span> <small>{new Date(x.saved_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</small>
            <button className="plain" onClick={() => onOpen(x.scenario)}>Open</button>
            <button className="plain danger" onClick={() => attempt(async () => { change(kept().filter((k) => k.id !== x.id)); })}>Delete</button></li>))}</ul>}
      </section>

      <section className="paper">
        <h2>Tasks</h2>
        <div className="scroll"><table className="edit">
          <thead><tr><th>Id</th><th>Name</th><th>Hours</th><th>Due (hour)</th><th>Priority</th><th>Skills</th><th>After</th><th>Earliest</th><th>Place</th><th>Must be met</th><th>May pause</th><th /></tr></thead>
          <tbody>{s.tasks.map((t, i) => (
            <tr key={i}>
              <td><input aria-label="Id" className="w5" value={t.task_id} onChange={(e) => task(i, { task_id: e.target.value })} /></td>
              <td><input aria-label="Name" className="w12" value={t.name} onChange={(e) => task(i, { name: e.target.value })} /></td>
              <td><Num label="Hours" value={t.duration_h} onChange={(v) => task(i, { duration_h: v })} /></td>
              <td><Num label="Due" value={t.deadline_h} onChange={(v) => task(i, { deadline_h: v })} /></td>
              <td><Num label="Priority" value={t.priority} onChange={(v) => task(i, { priority: Math.round(v) })} /></td>
              <td><Words label="Skills" value={t.skills} onChange={(v) => task(i, { skills: v })} /></td>
              <td><Words label="After" value={t.depends_on} onChange={(v) => task(i, { depends_on: v })} /></td>
              <td><Num label="Earliest" value={t.earliest_h} onChange={(v) => task(i, { earliest_h: v })} /></td>
              <td><input aria-label="Place" className="w6" value={t.place} onChange={(e) => task(i, { place: e.target.value })} /></td>
              <td><input aria-label="Must be met" type="checkbox" checked={t.hard} onChange={(e) => task(i, { hard: e.target.checked })} /></td>
              <td><input aria-label="May pause" type="checkbox" checked={t.pause} onChange={(e) => task(i, { pause: e.target.checked })} /></td>
              <td><button className="plain danger" onClick={() => setS({ ...s, tasks: s.tasks.filter((_, n) => n !== i).map((x) => ({ ...x, depends_on: x.depends_on.filter((d) => d !== t.task_id) })) })}>Remove</button></td>
            </tr>))}</tbody>
        </table></div>
        <button onClick={() => setS({ ...s, tasks: [...s.tasks, blankTask(free(s.tasks.map((t) => t.task_id), "T"))] })}>Add a task</button>
      </section>

      <section className="paper">
        <h2>People</h2>
        <div className="scroll"><table className="edit">
          <thead><tr><th>Id</th><th>Name</th><th>Skills</th><th>From</th><th>Until</th><th>Most hours a day</th><th>₹ an hour</th><th>Overtime hours</th><th>Days off</th><th /></tr></thead>
          <tbody>{s.people.map((p, i) => (
            <tr key={i}>
              <td><input aria-label="Id" className="w5" value={p.res_id} onChange={(e) => person(i, { res_id: e.target.value })} /></td>
              <td><input aria-label="Name" className="w12" value={p.name} onChange={(e) => person(i, { name: e.target.value })} /></td>
              <td><Words label="Skills" value={p.skills} onChange={(v) => person(i, { skills: v })} /></td>
              <td><Num label="From" value={p.shift_start_h} onChange={(v) => person(i, { shift_start_h: v })} /></td>
              <td><Num label="Until" value={p.shift_end_h} onChange={(v) => person(i, { shift_end_h: v })} /></td>
              <td><Num label="Most hours a day" value={p.max_hours_per_day} onChange={(v) => person(i, { max_hours_per_day: v })} /></td>
              <td><Num label="Rate" value={p.rate} onChange={(v) => person(i, { rate: v })} /></td>
              <td><Num label="Overtime" value={p.overtime_h} onChange={(v) => person(i, { overtime_h: v })} /></td>
              <td><Words label="Days off" value={p.days_off.map((d) => String(d + 1))} onChange={(v) => person(i, { days_off: v.map((x) => parseInt(x) - 1).filter((n) => n >= 0) })} /></td>
              <td><button className="plain danger" onClick={() => setS({ ...s, people: s.people.filter((_, n) => n !== i) })}>Remove</button></td>
            </tr>))}</tbody>
        </table></div>
        <button onClick={() => setS({ ...s, people: [...s.people, blankPerson(free(s.people.map((p) => p.res_id), "R"))] })}>Add a person</button>
        <p>Separate several skills or tasks with commas. A task with two skills needs two people at the same time. Days off count from 1, the first day.</p>
      </section>
    </div>
  );
}

function Num({ value, onChange, label }: { value: number; onChange: (v: number) => void; label: string }) {
  const [text, setText] = useState(String(value));
  useEffect(() => { if (Number(text) !== value) setText(String(value)); }, [value]); // eslint-disable-line
  return <input aria-label={label} className="w4" inputMode="decimal" value={text} onChange={(e) => { setText(e.target.value); const v = Number(e.target.value); if (e.target.value.trim() && !isNaN(v)) onChange(v); }} onBlur={() => setText(String(value))} />;
}

function Words({ value, onChange, label }: { value: string[]; onChange: (v: string[]) => void; label: string }) {
  const [text, setText] = useState(value.join(", "));
  useEffect(() => { if (list(text).join() !== value.join()) setText(value.join(", ")); }, [value.join()]); // eslint-disable-line
  return <input aria-label={label} className="w8" value={text} onChange={(e) => { setText(e.target.value); onChange(list(e.target.value)); }} />;
}
