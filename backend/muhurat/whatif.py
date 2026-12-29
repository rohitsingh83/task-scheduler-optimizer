"""Questions that start with "what if": changing the input, moving the clock on, and finding out
which single change would help most."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from .model import Person, Problem, Scenario, Task, validate
from .options import Goal
from .simulate import play
from .solve import Solver


def apply(s: Scenario, changes: list[dict]) -> Scenario:
    """A copy of the scenario with the changes made, in order."""
    s = deepcopy(s)
    for c in changes:
        kind = c.get("type")
        if kind in ("away", "hours", "leave"):
            p = _find(s.people, "res_id", c.get("person"))
            day = c.get("day")
            if kind == "away":
                p.days[int(day)] = [0, 0]
            elif kind == "leave":                      # give up a day off
                p.days_off = [d for d in p.days_off if d != day]
                p.days.pop(int(day), None)
            elif day is None:
                p.shift_start_h, p.shift_end_h = float(c["start_h"]), float(c["end_h"])
                p.max_hours_per_day = max(p.max_hours_per_day, p.shift_end_h - p.shift_start_h)
            else:
                p.days[int(day)] = [float(c["start_h"]), float(c["end_h"])]
                p.max_hours_per_day = max(p.max_hours_per_day, float(c["end_h"]) - float(c["start_h"]))
        elif kind == "add_person":
            s.people.append(Person(**{k: v for k, v in c["person"].items() if k in Person.__dataclass_fields__}))
        elif kind == "remove_person":
            p = _find(s.people, "res_id", c.get("person"))
            s.people.remove(p)
        elif kind == "add_task":
            row = dict(c["task"])
            s.tasks.append(Task(**{k: v for k, v in row.items() if k in Task.__dataclass_fields__}))
        elif kind == "remove_task":
            t = _find(s.tasks, "task_id", c.get("task"))
            s.tasks.remove(t)
            for other in s.tasks:                      # whoever waited for it now waits for what it waited for
                if t.task_id in other.depends_on:
                    other.depends_on = list(dict.fromkeys(
                        [d for d in other.depends_on if d != t.task_id] + t.depends_on))
        elif kind == "deadline":
            _find(s.tasks, "task_id", c.get("task")).deadline_h = float(c["deadline_h"])
        elif kind == "duration":
            _find(s.tasks, "task_id", c.get("task")).duration_h = float(c["duration_h"])
        elif kind == "pin":
            t = _find(s.tasks, "task_id", c.get("task"))
            t.pin_start_h = c.get("start_h")
            t.pin_people = c.get("people")
        else:
            raise Problem(f"Unknown change: {kind}.")
    validate(s)
    return s


def _find(rows, key, value):
    for r in rows:
        if getattr(r, key) == value:
            return r
    raise Problem(f"There is no {'person' if key == 'res_id' else 'task'} {value}.")


def move_on(s: Scenario, plan: list[dict], to_h: float, took: dict[str, float]) -> tuple[Scenario, list[dict]]:
    """Time passes until `to_h`. `took` says how long some tasks really took, in hours.

    Returns the scenario that is left to plan and the diary of what happened. Finished tasks leave
    the problem. A task that is half done stays with the hours that are left and the same people."""
    if to_h <= s.now_h:
        raise Problem("Time only moves forward.")
    hours = {t.task_id: float(took.get(t.task_id, t.duration_h)) for t in s.tasks}
    if any(not 0 < h <= 400 for h in hours.values()):
        raise Problem("A task has to take more than 0 hours.")
    actual = play(s, plan, hours)
    diary, left = [], deepcopy(s)
    left.now_h = to_h
    left.tasks = []
    gone = set()
    for t in s.tasks:
        row = actual.get(t.task_id)
        parts = [[a, min(b, to_h)] for a, b in row["segments"] if a < to_h - 1e-9] if row else []
        if parts:
            diary.append({"task_id": t.task_id, "people": row["people"], "start_h": parts[0][0],
                          "end_h": parts[-1][1], "segments": parts, "done": row["end_h"] <= to_h + 1e-9})
        if parts and row["end_h"] <= to_h + 1e-9:
            gone.add(t.task_id)
            continue
        t = deepcopy(t)
        t.pin_start_h = None if t.pin_start_h is not None and t.pin_start_h < to_h else t.pin_start_h
        if parts:
            step = s.slot / 60
            rest = hours[t.task_id] - sum(b - a for a, b in parts)
            t.duration_h = max(step, round(rest / step) * step)
            t.pin_people, t.earliest_h, t.pause = row["people"], 0.0, True
        elif t.task_id in took:
            t.duration_h = hours[t.task_id]
        left.tasks.append(t)
    for t in left.tasks:
        t.depends_on = [d for d in t.depends_on if d not in gone]
    return left, diary


def join(diary: list[dict], plan: list[dict]) -> list[dict]:
    """The past and the plan as one list, with half-done tasks put back together."""
    rows = {r["task_id"]: {k: v for k, v in r.items() if k != "done"} for r in diary}
    for r in plan:
        old = rows.get(r["task_id"])
        rows[r["task_id"]] = r if not old else {
            **r, "start_h": old["start_h"], "segments": old["segments"] + r["segments"]}
    return list(rows.values())


def suggest(s: Scenario, goal: Goal, now: dict, prices, seconds=0.7, most=6) -> list[dict]:
    """Which single change helps most? The prices of the hours point at candidates, and each is
    then checked by planning again. Only changes that really save something are returned."""
    late = now["kpis"]["late_by"]
    left_out = now["left_out"]
    days = range(int(s.now_h // 24), int(max([r["end_h"] for r in now["plan"]] + [s.now_h + 1]) // 24) + 1)
    worth = [float(prices[i].sum()) if prices is not None else 0.0 for i in range(len(s.people))]
    fee = {t.task_id: late.get(t.task_id, 0) * t.priority * goal.late for t in s.tasks}
    for r in now["plan"]:                              # people on late tasks count as bottlenecks too
        for i, p in enumerate(s.people):
            if p.res_id in r["people"]:
                worth[i] += fee[r["task_id"]]
    ranked = sorted(range(len(s.people)), key=lambda i: -worth[i])
    tried = []
    tasks = {t.task_id: t for t in s.tasks}
    for i in ranked[:4]:
        p = s.people[i]
        if worth[i] <= 0 and not left_out:
            continue
        for day in days:
            if day in p.days_off and day not in p.days:
                tried.append(([{"type": "leave", "person": p.res_id, "day": day}], f"{p.label} comes in on their day off", day))
        a, b = p.shift_start_h, p.shift_end_h
        if b < 24:
            end = min(24, b + 2)
            tried.append(([{"type": "hours", "person": p.res_id, "start_h": a, "end_h": end}],
                          f"{p.label} works {end - b:g} hours longer every day", None))
        twin = {"res_id": f"{p.res_id}+", "name": f"Second {p.label}", "skills": p.skills, "rate": p.rate,
                "shift_start_h": a, "shift_end_h": b, "max_hours_per_day": p.max_hours_per_day, "overtime_h": p.overtime_h}
        tried.append(([{"type": "add_person", "person": twin}], f"Bring one more person like {p.label}", None))
    for t in sorted(late, key=lambda t: -late[t] * tasks[t].priority)[:2]:
        tried.append(([{"type": "duration", "task": t, "duration_h": max(s.slot / 60, round(tasks[t].duration_h / 2 * 60 / s.slot) * s.slot / 60)}],
                      f"Halve the work in “{tasks[t].label}”", None))
    for t in left_out[:2]:
        if tasks[t].hard:
            tried.append(([{"type": "deadline", "task": t, "deadline_h": tasks[t].deadline_h + 24}],
                          f"Move the deadline of “{tasks[t].label}” by a day", None))
    seen, unique = set(), []
    for c in tried:
        if c[1] not in seen:
            seen.add(c[1])
            unique.append(c)

    def test(item):
        changes, text, day = item
        try:
            r = Solver(apply(s, changes), goal, "search", seconds, now["plan"] if goal.moved else None).run().result()
        except Problem:
            return None
        return {"changes": changes, "text": text, "day": day, "cost": r["cost"], "left_out": r["left_out"],
                "saves": round(now["cost"] - r["cost"], 2), "late_h": r["kpis"]["total_lateness_h"],
                "on_time_pct": r["kpis"]["on_time_pct"], "fits": len(left_out) - len(r["left_out"])}

    with ThreadPoolExecutor(2) as pool:
        found = [r for r in pool.map(test, unique[:12]) if r]
    found = [r for r in found if r["fits"] > 0 or (r["fits"] == 0 and r["saves"] > 0.5)]
    found.sort(key=lambda r: (-r["fits"], -r["saves"]))
    return found[:most]

