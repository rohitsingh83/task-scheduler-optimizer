import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { download, post, postText, solve, type Change, type Result, type Risk, type Row, type Scenario, type Snap, type Suggestion, type Task } from "./api";
import Changes, { describe } from "./Changes";
import Race from "./Race";
import Sheet, { CHANCES, groups, type Mode } from "./Sheet";
import TaskCard from "./TaskCard";
import { dayIndex, dayOf, hours, label, moment, rupees } from "./time";

const GOALS = [["on_time", "On time"], ["soonest", "Finish early"], ["cheapest", "Spend less"]] as const;
type Goal = (typeof GOALS)[number][0];
type State = { scenario: Scenario; changes: Change[]; diary: Row[] };

export default function Plan({ initial, active }: { initial: Scenario; active: boolean }) {
  const [state, setState] = useState<State>({ scenario: initial, changes: [], diary: [] });
  const [past, setPast] = useState<{ state: State; result: Result | null }[]>([]);
  const [goal, setGoal] = useState<Goal>("on_time");
  const [live, setLive] = useState<Snap | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [before, setBefore] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<Mode>("plan");
  const [baseline, setBaseline] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [risk, setRisk] = useState<Risk | null>(null);
  const [worst, setWorst] = useState(1.5);
  const [help, setHelp] = useState<Suggestion[] | null>(null);
  const [helping, setHelping] = useState(false);
  const [tearing, setTearing] = useState<number | null>(null);
  const [took, setTook] = useState<Record<string, number>>({});
  const [message, setMessage] = useState<{ person: string; text: string } | null>(null);
  const abort = useRef<AbortController | null>(null);
  const known = useRef(new Map<string, Task>());

  const run = useCallback(async (next: State, aim: Goal, previous: Result | null) => {
    abort.current?.abort();
    const control = (abort.current = new AbortController());
    setBusy(true); setError(""); setHelp(null); setRisk(null); setBaseline(false); setMessage(null); setTook({});
    try {
      const done = await solve({
        scenario: next.scenario, changes: next.changes, goal: aim, seconds: 5,
        ...(previous ? { previous: previous.plan, keep_close: 100 } : {}),
      }, setLive, control.signal);
      setResult(done); setLive(null); setBefore(previous);
      return done;
    } catch (e) {
      if (!control.signal.aborted) { setError((e as Error).message); setLive(null); }
      return null;
    } finally {
      if (abort.current === control) setBusy(false);
    }
  }, []);

  useEffect(() => { run(state, goal, null); return () => abort.current?.abort(); }, []); // eslint-disable-line

  /** Every change keeps the old plan in mind, so that as little as possible moves. */
  async function change(next: State, remember = true) {
    const old = { state, result };
    setState(next);
    const done = await run(next, goal, result);
    if (done) { if (remember) setPast((p) => [...p, old]); } else if (!abort.current?.signal.aborted) setState(old.state);
  }
  const add = (list: Change[]) => {
    const keep = state.changes.filter((c) => !list.some((n) => n.type === "pin" && c.type === "pin" && c.task === n.task));
    change({ ...state, changes: [...keep, ...list] });
  };
  function undo() {
    const last = past.at(-1);
    if (!last) return;
    abort.current?.abort();
    setPast(past.slice(0, -1)); setState(last.state); setResult(last.result); setBefore(null); setLive(null); setBusy(false);
    setHelp(null); setRisk(null); setError(""); setSelected(null); setMode("plan"); setTook({});
  }

  const scenario = result?.scenario ?? state.scenario;
  const view = baseline && result ? result.greedy : live ?? result;
  const plan = view?.plan ?? [];
  for (const t of [...state.scenario.tasks, ...scenario.tasks]) if (!known.current.has(t.task_id)) known.current.set(t.task_id, t);
  const tasks = useMemo(() => new Map(scenario.tasks.map((t) => [t.task_id, t])), [scenario]);

  const firstDay = dayIndex(scenario.now_h);
  const lastDay = Math.max(firstDay, ...plan.map((r) => dayIndex(r.end_h, true)), ...(before?.plan ?? []).map((r) => dayIndex(r.end_h, true)));
  const days = Array.from({ length: lastDay - firstDay + 1 }, (_, i) => firstDay + i);
  const calendar = result?.calendar ?? Object.fromEntries(scenario.people.map((q) =>
    [q.res_id, Array.from({ length: 31 }, (_, d) => (q.days_off.includes(d) ? [0, 0, 0] : [q.shift_start_h, q.shift_end_h, Math.min(24, q.shift_end_h + q.overtime_h)]))]));

  useEffect(() => {                                   // the odds belong to one plan and one setting
    if (mode !== "risk" || !result || baseline || busy) return;
    let on = true;
    post<Risk>("/api/risk", { scenario: result.scenario, plan: result.plan, worst }).then((r) => on && setRisk(r), (e) => on && setError(e.message));
    return () => { on = false; };
  }, [mode, result, worst, baseline, busy]);

  async function askHelp() {
    setHelping(true); setError("");
    try { setHelp(await post<Suggestion[]>("/api/suggest", { scenario: state.scenario, changes: state.changes, goal })); }
    catch (e) { setError((e as Error).message); }
    setHelping(false);
  }

  const today = plan.filter((r) => dayIndex(r.start_h) === firstDay);
  async function tear() {
    if (!result) return;
    setSelected(null);
    try {
      const next = await post<{ scenario: Scenario; diary: Row[] }>("/api/advance", {
        scenario: result.scenario, plan: result.plan, to_h: (firstDay + 1) * 24, took,
      });
      const diary = [...state.diary];
      for (const r of next.diary) {
        const i = diary.findIndex((d) => d.task_id === r.task_id);
        if (i < 0) diary.push(r);
        else diary[i] = { ...r, start_h: diary[i].start_h, segments: [...diary[i].segments, ...r.segments] };
      }
      const old = { state, result };
      if (!next.scenario.tasks.length) {
        setPast((p) => [...p, old]);
        setState({ scenario: next.scenario, changes: [], diary });
        setResult({ ...result, plan: [], scenario: next.scenario, left_out: [] });
        return;
      }
      setTearing(firstDay);
      await new Promise((r) => setTimeout(r, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 750));
      setTearing(null);
      setPast((p) => [...p, old]);
      setState({ scenario: next.scenario, changes: [], diary });
      await run({ scenario: next.scenario, changes: [], diary }, goal, result);
    } catch (e) { setTearing(null); setError((e as Error).message); }
  }

  // The headline counts finished days too.
  const finished = state.diary.filter((d) => d.done);
  const everything = [...finished, ...plan];
  const onTime = everything.filter((r) => { const t = tasks.get(r.task_id) ?? known.current.get(r.task_id); return t && r.end_h <= t.deadline_h + 1e-6; }).length;
  const left = view?.left_out ?? [];
  const total = everything.length + left.length;
  const lateHours = everything.reduce((sum, r) => sum + Math.max(0, r.end_h - ((tasks.get(r.task_id) ?? known.current.get(r.task_id))?.deadline_h ?? 1e9)), 0);
  const over = result && !plan.length && !busy && !left.length;
  const chainOf = (id: string) => {
    const path: string[] = [];
    for (let at: string | null = id; at && !path.includes(at) && result?.why[at]; at = result.why[at].blocker) path.unshift(at);
    return path;
  };
  const colours = groups(known.current.values());
  const kpis = view?.kpis;
  const old = before?.kpis;
  const settled = !busy && !baseline && result;

  if (!active) return null;
  return (
    <div className="plan">
      <section className="calendar" aria-label="Calendar">
        <div className="strip"><i /><h1>{scenario.name}</h1><i /></div>
        <div className="headline">
          <div>
            {view ? (
              <>
                <p className="big">{over ? "Everything is done." : `${onTime} of ${total} tasks on time`}</p>
                <p>
                  {left.length ? `${left.length === 1 ? "One task does" : `${left.length} tasks do`} not fit. ` : ""}
                  {lateHours > 0 ? `${hours(lateHours)} late in total. ` : left.length ? "" : "Nothing is late. "}
                  {kpis && !over && `${kpis.pay ? `${rupees(kpis.pay)} in pay${kpis.overtime_h ? ", " : ". "}` : ""}${kpis.overtime_h ? `${hours(kpis.overtime_h)} of overtime. ` : ""}Ends ${moment(scenario, kpis.finish_h, true)}.`}
                </p>
              </>
            ) : <p className="big">{busy ? "Planning" : "No plan yet"}</p>}
          </div>
          {settled && !over && !left.length && (
            result.proved ? <div className="stamp" title={`The solver ruled out every other plan in ${result.took.toFixed(1)} s`}>No better plan exists</div>
              : result.gap_pct !== null && <div className="stamp open" title="The solver has not ruled out every other plan">At most {result.gap_pct < 1 ? result.gap_pct.toFixed(1) : Math.ceil(result.gap_pct)}% off the best</div>
          )}
          {settled && result.proved && left.length > 0 && <div className="stamp no">Not everything can fit</div>}
        </div>

        <div className="tools">
          <div className="choice" role="group" aria-label="Goal">
            {GOALS.map(([k, name]) => <button key={k} aria-pressed={goal === k} onClick={() => { setGoal(k); setBefore(null); run(state, k, null); }}>{name}</button>)}
          </div>
          <div className="choice" role="group" aria-label="View">
            {([["plan", "Plan"], ["prices", "Busiest hours"], ["risk", "Will it hold?"]] as const).map(([k, name]) => (
              <button key={k} aria-pressed={mode === k} onClick={() => { setMode(k); setBaseline(false); }}>{name}</button>
            ))}
          </div>
          <label className="check"><input type="checkbox" checked={baseline} disabled={!result || busy} onChange={(e) => { setBaseline(e.target.checked); setMode("plan"); setSelected(null); }} /> Show the greedy plan</label>
          <button className="plain" onClick={undo} disabled={!past.length}>Undo</button>
        </div>
        {mode === "prices" && <p className="note">The darker an hour, the more tasks want it. The number is what one more free hour there could save at most, in rupees. {result && !result.prices?.flat().some((v) => v > 0.5) && "Here nobody has to compete for an hour."}</p>}
        {mode === "risk" && (
          <p className="note">What if tasks overrun?{" "}
            <label>Up to <select value={worst} onChange={(e) => setWorst(+e.target.value)}>{[[1.1, "10%"], [1.25, "25%"], [1.5, "50%"], [2, "100%"]].map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select> longer</label>.{" "}
            {risk && <>Each task shows how often it was on time in {risk.runs} trials.{risk.firm_pct !== null && <> <b>{risk.firm.map((f) => label(tasks.get(f))).join(" and ")}: on time in {risk.firm_pct}%.</b></>}</>}
          </p>
        )}
        {baseline && result && <p className="note">Greedy takes the task with the highest priority first and never changes its mind. It gets {result.greedy.kpis.on_time} on time and costs {rupees(result.greedy.cost - (result.greedy.left_out.length ? 0 : result.cost))} more{result.greedy.left_out.length ? ", with tasks left out" : ""}.</p>}
        {error && <p className="error" role="alert">{error}</p>}

        {over ? <div className="finished"><p>{finished.length} tasks done, {onTime} of them on time.</p><button onClick={undo}>Go back a day</button></div> : (
          <Sheet colour={colours} scenario={scenario} tasks={tasks} plan={plan} before={baseline ? null : before && settled ? before.plan : null}
            calendar={calendar} prices={result?.prices ?? null} risk={mode === "risk" ? risk : null} mode={mode} selected={selected}
            chain={selected && settled ? chainOf(selected) : selected ? [selected] : []} days={days} busy={busy} tearing={tearing}
            result={settled ? result : null} onSelect={setSelected} onTear={tear}
            onMove={(task, start_h, people) => { setBaseline(false); add([{ type: "pin", task, start_h, people }]); }} />
        )}
        {left.length > 0 && <div className="left-out"><b>Does not fit:</b> {left.map((i) => <button key={i} onClick={() => setSelected(i)}>{label(tasks.get(i))}</button>)}</div>}
        {!over && <div className="legend">
          {mode === "risk" ? CHANCES.map(([least, colour], i) => <span key={least}><i style={{ background: colour }} />{i ? `${least}% to ${CHANCES[i - 1][0]}%` : `${least}% or more`}</span>) : <>
            {colours.names.map((n, i) => <span key={n}><i className={`g${i % 8}`} />{n}</span>)}
            <span><i className="late" />Late</span>
          </>}
          <span className="hint">Drag a task to fix it somewhere. Click it to see why it is there.</span>
        </div>}
      </section>

      <aside>
        {selected && tasks.get(selected) ? (
          <TaskCard task={tasks.get(selected)!} row={plan.find((r) => r.task_id === selected) ?? null} scenario={scenario} tasks={tasks}
            why={settled ? result.why[selected] : undefined} chain={settled ? chainOf(selected) : []} onSelect={setSelected} onChange={add} busy={busy} />
        ) : (
          <>
            <Changes scenario={scenario} days={days} state={state.changes} busy={busy} tasks={tasks} onAdd={add}
              onRemove={(i) => change({ ...state, changes: state.changes.filter((_, n) => n !== i) })} />
            {old && kpis && settled && past.length > 0 && !finished.length && (
              <section className="card">
                <h2>What changed</h2>
                <p>{kpis.moved ? `${kpis.moved} ${kpis.moved === 1 ? "task" : "tasks"} moved. The dashed boxes show where they were.` : "No task had to move."}</p>
                <table className="diff"><tbody>
                  <Diff name="On time" a={old.on_time} b={kpis.on_time} good={1} />
                  <Diff name="Hours late" a={old.total_lateness_h} b={kpis.total_lateness_h} good={-1} />
                  <Diff name="Overtime hours" a={old.overtime_h} b={kpis.overtime_h} good={-1} />
                  <Diff name="Pay" a={old.pay} b={kpis.pay} good={-1} money />
                </tbody></table>
              </section>
            )}
            {!over && <section className="card">
              <h2>What would help most?</h2>
              {!help && <button onClick={askHelp} disabled={helping || busy}>{helping ? "Trying changes" : "Find out"}</button>}
              {help && !help.length && <p>No single change that I tried makes this plan better.</p>}
              {help && help.length > 0 && <ul className="help">{help.map((h) => (
                <li key={h.text}>
                  <span>{h.text}</span>
                  <small>{h.fits ? `${h.fits === 1 ? "One more task fits" : `${h.fits} more tasks fit`}` : `Saves ${rupees(h.saves)}`}, {h.late_h ? `${hours(h.late_h)} late` : "nothing late"}</small>
                  <button className="plain" onClick={() => add(h.changes)}>Try it</button>
                </li>))}</ul>}
            </section>}
            {!over && settled && today.length > 0 && (
              <section className="card">
                <h2>End of {dayOf(scenario, firstDay).name}</h2>
                <p>Did something take longer? Say so, then tear off the page. The rest is planned again.</p>
                <Overrun today={today.map((r) => tasks.get(r.task_id)!).filter(Boolean)} took={took} onTook={setTook} />
                <button onClick={tear}>Tear off {dayOf(scenario, firstDay).name}</button>
              </section>
            )}
            {finished.length > 0 && <section className="card"><h2>Done so far</h2><p>{finished.map((d) => label(known.current.get(d.task_id))).join(", ")}.</p></section>}
            {result && settled && !over && <Race result={result} />}
            {result && settled && !over && (
              <section className="card">
                <h2>Share the plan</h2>
                <label>Message for <select value={message?.person ?? ""} onChange={async (e) => {
                  const person = e.target.value;
                  if (!person) return setMessage(null);
                  try { setMessage({ person, text: await postText("/api/export", { scenario, plan: result.plan, kind: "message", person }) }); } catch (x) { setError((x as Error).message); }
                }}><option value="">choose a person</option>{scenario.people.map((q) => <option key={q.res_id} value={q.res_id}>{q.name || q.res_id}</option>)}</select></label>
                {message && <><pre>{message.text}</pre><button onClick={() => navigator.clipboard?.writeText(message.text)}>Copy</button></>}
                <div className="row">
                  {(["csv", "ics"] as const).map((kind) => (
                    <button key={kind} className="plain" onClick={async () => {
                      try { download(`plan.${kind}`, await postText("/api/export", { scenario, plan: result.plan, kind, person: kind === "ics" ? message?.person : undefined }), kind === "ics" ? "text/calendar" : "text/csv"); } catch (x) { setError((x as Error).message); }
                    }}>{kind === "csv" ? "Download table" : "Download for a calendar app"}</button>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </aside>
    </div>
  );
}

function Diff({ name, a, b, good, money }: { name: string; a: number; b: number; good: number; money?: boolean }) {
  const show = (v: number) => (money ? rupees(v) : String(+v.toFixed(2)));
  const d = (b - a) * good;
  return <tr><th scope="row">{name}</th><td>{show(a)}</td><td className={d > 0 ? "up" : d < 0 ? "down" : ""}>{show(b)}</td></tr>;
}

function Overrun({ today, took, onTook }: { today: Task[]; took: Record<string, number>; onTook: (t: Record<string, number>) => void }) {
  const list = Object.entries(took);
  return (
    <div className="overrun">
      {list.map(([id, h]) => {
        const t = today.find((x) => x.task_id === id);
        return t && (
          <label key={id}>{label(t)} took
            <input type="number" min={0.5} max={48} step={0.5} value={h} onChange={(e) => onTook({ ...took, [id]: Math.max(0.5, +e.target.value || 0.5) })} /> hours
          </label>
        );
      })}
      <select aria-label="Task that took longer" value="" onChange={(e) => { const t = today.find((x) => x.task_id === e.target.value); if (t) onTook({ ...took, [t.task_id]: t.duration_h + 2 }); }}>
        <option value="">{list.length ? "Another task took longer" : "Choose a task that took longer"}</option>
        {today.filter((t) => !(t.task_id in took)).map((t) => <option key={t.task_id} value={t.task_id}>{label(t)}</option>)}
      </select>
    </div>
  );
}

export { describe };
