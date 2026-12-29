"""Plays a plan out when tasks take longer or shorter than planned.

People keep to the plan: the same tasks in the same order, and nobody starts before the planned
time. A task that overruns pushes the next ones. Playing it many times with random durations
(Monte Carlo) shows how likely each deadline is to hold.
"""
from __future__ import annotations

import random
from bisect import bisect_right

from .check import shift
from .model import Scenario

EPS = 1e-9


def _open_hours(s: Scenario, team: list[str], days: int, overtime: bool) -> list[tuple[float, float]]:
    """When everyone in the team may work, as a sorted list of intervals."""
    people = {p.res_id: p for p in s.people}
    out = []
    for day in range(days):
        a, b = 0.0, 24.0
        cuts = []
        for q in team:
            p = people[q]
            lo, end, late = shift(p, day)
            hi = late if overtime else end
            a, b = max(a, lo), min(b, hi)
            cuts += p.breaks
        at = a
        for x, y in sorted(cuts):
            if x > at and at < b:
                out.append((day * 24 + at, day * 24 + min(x, b)))
            at = max(at, y)
        if at < b:
            out.append((day * 24 + at, day * 24 + b))
    return out


def prepare(s: Scenario, plan: list[dict]):
    """Everything that does not change from one run to the next."""
    rows = sorted(plan, key=lambda r: (r["start_h"], r["end_h"]))
    days = int(max((r["end_h"] for r in plan), default=0) // 24) + 15
    tasks = {t.task_id: t for t in s.tasks}
    people = {p.res_id: p for p in s.people}
    teams, last, out = {}, {}, []
    for r in rows:
        t = tasks[r["task_id"]]
        # A task that may pause goes home at closing time, unless the plan has overtime for it.
        # Any other task that runs late is finished the same day.
        stays = not t.pause or any(b % 24 > shift(people[q], int(a // 24))[1] + EPS or b % 24 == 0
                                   for q in r["people"] for a, b in r["segments"])
        key = tuple(r["people"]), stays
        if key not in teams:
            teams[key] = _open_hours(s, r["people"], days, stays)
            teams[key] = (teams[key], [a for a, _ in teams[key]])
        waits = [(d, 0.0) for d in t.depends_on if any(x["task_id"] == d for x in plan)]
        for q in r["people"]:
            if q in last:
                before = tasks[last[q]]
                gap = 0.0
                if before.place and t.place and before.place != t.place:
                    gap = s.travel.get(f"{before.place}|{t.place}", s.travel.get(f"{t.place}|{before.place}", 0.0))
                waits.append((last[q], gap))
            last[q] = r["task_id"]
        out.append((r["task_id"], r["start_h"], waits, teams[key], t.pause, r["people"]))
    return out


def run(steps, hours: dict[str, float], segments=False) -> dict:
    """One run. Returns the end of each task, or its working segments."""
    ends, parts = {}, {}
    for task, start, waits, (windows, begins), pause, _ in steps:
        at = start
        for other, gap in waits:
            at = max(at, ends[other] + gap)
        need = hours[task]
        x = max(0, bisect_right(begins, at + EPS) - 1)
        worked = []
        if not windows:
            worked.append([at, at + need])
        elif not pause:                                # starts in working hours, then runs to the end
            while x < len(windows) and windows[x][1] <= at + EPS:
                x += 1
            at = max(at, windows[x][0]) if x < len(windows) else at
            worked.append([at, at + need])
        else:
            while need > EPS:
                if x >= len(windows):
                    worked.append([at, at + need])
                    break
                a, b = max(at, windows[x][0]), windows[x][1]
                if b > a + EPS:
                    stop = min(b, a + need)
                    worked.append([a, stop])
                    need -= stop - a
                x += 1
        ends[task] = worked[-1][1]
        parts[task] = worked
    return parts if segments else ends


def play(s: Scenario, plan: list[dict], hours: dict[str, float]) -> dict[str, dict]:
    """One run with known durations, as rows like those of the plan."""
    steps = prepare(s, plan)
    parts = run(steps, hours, True)
    return {task: {"task_id": task, "people": people, "start_h": parts[task][0][0],
                   "end_h": parts[task][-1][1], "segments": parts[task]} for task, _, _, _, _, people in steps}


def risk(s: Scenario, plan: list[dict], worst=1.5, best=0.9, runs=1000, seed=1) -> dict:
    """Each task takes between `best` and `worst` times its planned hours, most often 1 times."""
    rng = random.Random(seed)
    steps = prepare(s, plan)
    tasks = {t.task_id: t for t in s.tasks}
    planned = {r["task_id"]: r["end_h"] for r in plan}
    ends = {t: [] for t in planned}
    hits = {t: 0 for t in planned}
    firm = [t for t in planned if tasks[t].hard]
    firm_ok = all_ok = 0
    finish = []
    for _ in range(runs):
        hours = {t: tasks[t].duration_h * rng.triangular(best, worst, 1.0) for t in planned}
        out = run(steps, hours)
        good = True
        for t, end in out.items():
            ends[t].append(end)
            if end <= tasks[t].deadline_h + EPS:
                hits[t] += 1
            else:
                good = False
        all_ok += good
        firm_ok += all(out[t] <= tasks[t].deadline_h + EPS for t in firm)
        finish.append(max(out.values(), default=0))
    finish.sort()
    rows = {}
    for t, values in ends.items():
        values.sort()
        rows[t] = {"on_time_pct": round(100 * hits[t] / runs, 1), "likely_h": round(values[runs // 2], 2),
                   "bad_day_h": round(values[int(runs * 0.9)], 2), "planned_h": planned[t]}
    return {"tasks": rows, "runs": runs, "all_on_time_pct": round(100 * all_ok / runs, 1),
            "firm_pct": round(100 * firm_ok / runs, 1) if firm else None,
            "firm": firm, "finish_likely_h": finish[runs // 2], "finish_bad_h": finish[int(runs * 0.9)]}
