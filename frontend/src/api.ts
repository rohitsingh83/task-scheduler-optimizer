export type Task = {
  task_id: string; duration_h: number; deadline_h: number; priority: number; skills: string[]; depends_on: string[];
  name: string; earliest_h: number; place: string; hard: boolean; pause: boolean;
  pin_start_h: number | null; pin_people: string[] | null;
};
export type Person = {
  res_id: string; skills: string[]; shift_start_h: number; shift_end_h: number; max_hours_per_day: number; name: string;
  rate: number; overtime_h: number; days_off: number[]; breaks: number[][]; days: Record<string, number[]>;
};
export type Scenario = {
  tasks: Task[]; people: Person[]; name: string; start_date: string; horizon_days: number; slot: number;
  travel: Record<string, number>; now_h: number; notes: string;
};
export type Row = { task_id: string; people: string[]; start_h: number; end_h: number; segments: number[][]; done?: boolean };
export type Kpis = {
  tasks: number; planned: number; on_time: number; on_time_pct: number; total_lateness_h: number; overtime_h: number;
  pay: number; late_fee: number; finish_h: number; cost: number; moved: number; late_by: Record<string, number>;
  utilization: Record<string, { worked_h: number; shift_h: number; used_pct: number }>;
};
export type Snap = {
  plan: Row[]; kpis: Kpis; left_out: string[]; cost: number; bound: number | null; by: string; proved: boolean;
  gap_pct: number | null; t: number;
};
export type Result = Snap & {
  goal: { late: number; finish: number; moved: number }; scenario: Scenario; why: Record<string, { kind: string; text: string; blocker: string | null }>; chain: string[];
  calendar: Record<string, number[][]>; prices: number[][] | null; errors: string[]; took: number; nodes: number; rounds: number;
  options: number; days: number; trace: { t: number; cost: number; bound: number | null; by: string }[];
  greedy: { plan: Row[]; kpis: Kpis; left_out: string[]; cost: number };
};
export type Change = { type: string; [key: string]: unknown };
export type Suggestion = { changes: Change[]; text: string; saves: number; late_h: number; on_time_pct: number; fits: number };
export type Risk = {
  tasks: Record<string, { on_time_pct: number; likely_h: number; bad_day_h: number; planned_h: number }>;
  runs: number; all_on_time_pct: number; firm_pct: number | null; firm: string[]; finish_likely_h: number; finish_bad_h: number;
};

async function fail(r: Response): Promise<never> {
  let text = `The server answered with ${r.status}.`;
  try {
    const d = (await r.json()).detail;
    if (typeof d === "string") text = d;
    else if (Array.isArray(d) && d[0]?.msg) text = `${d[0].loc?.slice(-1)[0] ?? "Input"}: ${d[0].msg}`;
  } catch { /* the answer was not JSON */ }
  throw new Error(text);
}

export async function get<T>(path: string): Promise<T> {
  const r = await fetch(path);
  return r.ok ? r.json() : fail(r);
}

export async function post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  return r.ok ? r.json() : fail(r);
}

export async function postText(path: string, body: unknown): Promise<string> {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.ok ? r.text() : fail(r);
}

/** Plans, and calls `onPlan` for every better plan while the solver works. */
export async function solve(body: object, onPlan: (s: Snap) => void, signal: AbortSignal): Promise<Result> {
  const r = await fetch("/api/solve", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, stream: true }), signal,
  });
  if (!r.ok || !r.body) return fail(r);
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) throw new Error("The connection ended before the plan was ready. Try again.");
    const lines = (rest + value).split("\n");
    rest = lines.pop()!;
    for (const line of lines) {
      const message = JSON.parse(line);
      if (message.type === "done") return message;
      if (message.type === "error") throw new Error(message.detail);
      onPlan(message);
    }
  }
}

export function download(name: string, text: string, type = "text/csv") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
