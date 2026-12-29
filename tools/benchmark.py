"""Compares Muhurat with the greedy method of the brief and with Google OR-Tools CP-SAT.

    pip install -r requirements-dev.txt
    python tools/benchmark.py            # about 7 minutes, writes data/benchmark.json

Every problem uses only the rules of the project brief: one skill per task, shifts, a daily limit of
hours and "after" links. The cost is the hours late times the priority. The problems are random and
the seeds are 1 to 5 for every size, chosen before the first run. Every solver gets the same time on
the same machine. CP-SAT gets two models, a common one and a time-indexed one, each with the full time,
and the better answer counts. Every plan is checked and priced by check.py, which shares no code with
any solver.
"""
from __future__ import annotations

import json
import os
import platform
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from muhurat.check import check  # noqa: E402
from muhurat.model import Person, Scenario, Task  # noqa: E402
from muhurat.solve import Solver, compile_scenario, goal_from  # noqa: E402

SECONDS = 5.0                                              # what the app uses
SIZES = [(10, 3), (20, 4), (40, 6), (60, 8), (80, 10), (100, 12)]
SEEDS = [1, 2, 3, 4, 5]


def problem(seed: int, tasks: int, people: int) -> Scenario:
    r = random.Random(seed * 1000 + tasks)
    skills = ["a", "b", "c", "d"][:max(2, people // 2)]
    team = []
    for i in range(people):
        own = {skills[i % len(skills)]} | set(r.sample(skills, r.choice([0, 1])))
        team.append(Person(f"R{i}", sorted(own), r.choice([8, 9, 10]), r.choice([16, 17, 18]), 8))
    load = tasks * 3.0 / people / 8 * 24                     # rough length of the plan in hours
    todo = []
    for i in range(tasks):
        after = r.sample(range(max(0, i - 6), i), min(i, r.choice([0, 0, 1, 1, 2])))
        todo.append(Task(f"T{i}", r.choice([1, 2, 2, 3, 3, 4, 5, 6]), round(r.uniform(0.3, 1.1) * load) + 10,
                         r.randint(1, 5), [r.choice(skills)], [f"T{j}" for j in sorted(after)]))
    return Scenario(todo, team, name=f"{tasks} tasks, seed {seed}")


def lateness(s: Scenario, plan: list[dict]) -> float:
    due = {t.task_id: t for t in s.tasks}
    assert len(plan) == len(due) and not check(s, plan), check(s, plan)
    return sum(max(0.0, r["end_h"] - due[r["task_id"]].deadline_h) * due[r["task_id"]].priority for r in plan)


def cpsat(s: Scenario, days: int, timed: bool):
    """`timed=False`: one yes/no per task, person and day, the usual model for such problems.
    `timed=True`: one yes/no per task, person and start hour, larger but often tighter."""
    from ortools.sat.python import cp_model
    m = cp_model.CpModel()
    start, late = {}, []
    lane = {p.res_id: [] for p in s.people}
    load = {(p.res_id, d): [] for p in s.people for d in range(days)}
    chosen = []
    for t in s.tasks:
        n = int(t.duration_h)
        a = start[t.task_id] = m.new_int_var(0, days * 24, "")
        picks = []
        for p in s.people:
            if not set(t.skills) <= set(p.skills) or n > p.max_hours_per_day:
                continue
            here = []
            for d in range(days):
                low, high = d * 24 + int(p.shift_start_h), d * 24 + int(p.shift_end_h) - n
                if high < low:
                    continue
                for h in range(low, high + 1) if timed else [None]:
                    x = m.new_bool_var("")
                    if timed:
                        m.add(a == h).only_enforce_if(x)
                    else:
                        m.add(a >= low).only_enforce_if(x)
                        m.add(a <= high).only_enforce_if(x)
                    here.append(x)
                    load[p.res_id, d].append(n * x)
                    chosen.append((x, t.task_id, p.res_id))
            if here:
                on = m.new_bool_var("")
                m.add(sum(here) == on)
                lane[p.res_id].append(m.new_optional_interval_var(a, n, a + n, on, ""))
                picks += here
        m.add_exactly_one(picks)
        over = m.new_int_var(0, days * 24, "")
        m.add(over >= a + n - int(t.deadline_h))
        late.append(over * t.priority)
    for t in s.tasks:
        for before in t.depends_on:
            length = next(int(o.duration_h) for o in s.tasks if o.task_id == before)
            m.add(start[t.task_id] >= start[before] + length)
    for p in s.people:
        m.add_no_overlap(lane[p.res_id])
        for d in range(days):
            if load[p.res_id, d]:
                m.add(sum(load[p.res_id, d]) <= int(p.max_hours_per_day))
    m.minimize(sum(late))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = SECONDS
    solver.parameters.num_workers = os.cpu_count() or 4
    began = time.perf_counter()
    status = solver.solve(m)
    took = time.perf_counter() - began
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, solver.best_objective_bound, False, took
    who = {i: q for x, i, q in chosen if solver.value(x)}
    plan = []
    for t in s.tasks:
        a = float(solver.value(start[t.task_id]))
        plan.append({"task_id": t.task_id, "people": [who[t.task_id]], "start_h": a, "end_h": a + t.duration_h,
                     "segments": [[a, a + t.duration_h]]})
    return lateness(s, plan), solver.best_objective_bound, status == cp_model.OPTIMAL, took


def main():
    import ortools
    Solver(problem(9, 12, 3), seconds=2).run()               # compile the code before the clock runs
    rows = []
    for tasks, people in SIZES:
        for seed in SEEDS:
            s = problem(seed, tasks, people)
            days = compile_scenario(s, goal_from("on_time")).days
            while Solver(s, "on_time", "greedy").run().result()["left_out"]:     # long enough for greedy too
                days += 1
                s.horizon_days = days
            mine = Solver(s, "on_time", seconds=SECONDS).run()
            r = mine.result()
            greedy = lateness(s, r["greedy"]["plan"])
            cost = lateness(s, r["plan"])
            a, b = cpsat(s, days, False), cpsat(s, days, True)
            found = [v[0] for v in (a, b) if v[0] is not None]
            row = {"tasks": tasks, "people": people, "seed": seed, "days": days, "greedy": greedy,
                   "muhurat": cost, "muhurat_bound": round((r["bound"] or 0) / 200, 2), "muhurat_proved": r["proved"], "muhurat_s": r["took"],
                   "cpsat": min(found) if found else None, "cpsat_usual": a[0], "cpsat_timed": b[0],
                   "cpsat_bound": max(a[1], b[1]), "cpsat_proved": a[2] or b[2],
                   "cpsat_s": round(min([v[3] for v in (a, b) if v[2]] or [SECONDS]), 3)}
            bounds = max(row["muhurat_bound"], row["cpsat_bound"])
            assert min([cost] + found) >= bounds - 0.02, row   # nobody may beat a proved bound
            rows.append(row)
            print(row, flush=True)
    out = {"seconds": SECONDS, "cores": os.cpu_count(), "python": platform.python_version(),
           "ortools": ortools.__version__, "rows": rows}
    (ROOT / "data" / "benchmark.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
