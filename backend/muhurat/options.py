"""Turns a scenario into arrays: every way to do every task.

An option is one complete choice for one task: which people, from which slot to which slot, with
or without overtime, and what it costs. A plan picks exactly one option for each task. This makes
the whole problem uniform, because all rules become one rule: nobody holds the same slot twice.

If a task cannot be fitted, it takes a last option called "left out", which starts and ends at the
horizon H and costs a fortune. Whatever waits for it must then start at H too, so it is also
left out. The solver therefore always has a plan to improve, even when the rules clash.
"""
from __future__ import annotations

from collections import namedtuple
from dataclasses import asdict, dataclass
from itertools import product

import numpy as np

from .graph import topological_order
from .model import Problem, Scenario

UNIT = 120                 # costs are whole numbers of 1/120 rupee, so sums are exact
LEFT_OUT = 10_000_000      # rupees, multiplied by the priority
OVERTIME = 1.5


@dataclass
class Goal:
    late: int = 200        # rupees for each late hour and priority point
    wages: bool = True     # count pay and overtime
    finish: int = 0        # rupees for each hour until the last task ends
    moved: int = 0         # rupees for each task that differs from the previous plan


GOALS = {
    "on_time": Goal(late=200),
    "soonest": Goal(late=50, finish=5000),
    "cheapest": Goal(late=10),
}

Data = namedtuple("Data", """n people horizon
    first task crew start end cost
    open crew_first crew_people
    day cap capped used0
    edge_a edge_b in_first in_edge out_first out_edge
    place distance reach crew_place nearest""")


class Compiled:
    """The arrays, plus what is needed to turn an answer back into names and hours."""

    def __init__(self, s: Scenario, goal: Goal, days: int, previous: dict | None = None):
        self.s, self.goal, self.days = s, goal, days
        per_hour = 60 // s.slot
        self.per_hour = per_hour
        H = days * 24 * per_hour
        tasks, people = s.tasks, s.people
        self.has_finish = goal.finish > 0
        n = len(tasks) + self.has_finish
        index = {t.task_id: i for i, t in enumerate(tasks)}
        who = {p.res_id: i for i, p in enumerate(people)}

        # The calendar: 0 closed, 1 in the shift, 2 overtime.
        clock = np.zeros((len(people), H), np.uint8)
        for i, p in enumerate(people):
            for d in range(days):
                a, b = p.days.get(d, [p.shift_start_h, p.shift_end_h])
                if (d in p.days and b <= a) or (d in p.days_off and d not in p.days):
                    continue
                at = d * 24 * per_hour
                a, b = round(a * per_hour), round(b * per_hour)
                late = min(b + round(p.overtime_h * per_hour), 24 * per_hour)
                clock[i, at + a:at + b] = 1
                clock[i, at + b:at + late] = 2
                for x, y in p.breaks:
                    clock[i, at + round(x * per_hour):at + round(y * per_hour)] = 0
        now = round(s.now_h * per_hour)
        clock[:, :now] = 0
        self.clock = clock

        edges = [(index[d], i) for i, t in enumerate(tasks) for d in dict.fromkeys(t.depends_on)]
        if self.has_finish:        # an extra task of length 0 that waits for everything
            waited_for = {a for a, _ in edges}
            edges += [(i, n - 1) for i in range(n - 1) if i not in waited_for]
        self.edges = edges
        self.order = topological_order(n, edges)

        crews, opens, crew_id, crew_place = [()], [np.ones(H, np.uint8)], {}, [""]
        rows = [[] for _ in range(n)]       # (cost, end, start, crew) for each task

        def crew(team, overtime, place):
            key = team, overtime, place
            if key not in crew_id:
                crew_id[key] = len(crews)
                crews.append(team)
                crew_place.append(place)
                grid = clock[list(team)]
                opens.append(((grid > 0) if overtime else (grid == 1)).all(axis=0).astype(np.uint8))
            return crew_id[key]

        minutes = s.slot
        earliest_end = [0] * n
        for i in self.order:
            ready = max([earliest_end[a] for a, b in edges if b == i], default=0)
            if self.has_finish and i == n - 1:
                rows[i] = [(goal.finish * (e * minutes * UNIT // 60), e, e, 0) for e in range(min(ready, H), H)]
                continue
            t = tasks[i]
            size = round(t.duration_h * per_hour)
            due = round(t.deadline_h * per_hour)
            ready = max(ready, now, round(t.earliest_h * per_hour))
            pin = None if t.pin_start_h is None else round(t.pin_start_h * per_hour)
            before = (previous or {}).get(t.task_id)
            late_fee = goal.late * t.priority * minutes * UNIT // 60
            for team in self._teams(t, who):
                pay = [people[q].rate for q in team] if goal.wages else []
                normal = round(sum(pay) * minutes * UNIT / 60)
                for overtime in (False, True) if team else (False,):
                    k = crew(team, overtime, t.place) if team else 0
                    slots = np.flatnonzero(opens[k][ready:]) + ready
                    if len(slots) < size:
                        continue
                    begin = slots[:len(slots) - size + 1]
                    end = slots[size - 1:] + 1
                    keep = np.ones(len(begin), bool)
                    if not t.pause:
                        keep &= end - begin == size
                    if pin is not None:
                        keep &= begin == pin
                    if t.hard:
                        keep &= end <= due
                    price = np.full(len(begin), size * normal, np.int64)
                    if overtime:
                        over = np.concatenate([[0], np.cumsum((clock[list(team)] == 2).any(axis=0) & (opens[k] == 1))])
                        # a slot is overtime for a person only if it is after that person's shift
                        both = np.zeros(H + 1, np.int64)
                        for q in team:
                            own = np.cumsum((clock[q] == 2) & (opens[k] == 1))
                            both[1:] += own * round(people[q].rate * minutes * UNIT / 60) if goal.wages else 0
                        used = over[end] - over[begin]
                        keep &= used > 0               # otherwise it equals the option without
                        price += ((both[end] - both[begin]) * (OVERTIME - 1)).astype(np.int64)
                        if not sum(pay):
                            price += used * UNIT       # never use overtime for nothing
                    price += np.maximum(0, end - due) * late_fee
                    if before and goal.moved:
                        same = (begin == round(before["start_h"] * per_hour)) if sorted(before["people"]) == sorted(
                            people[q].res_id for q in team) else np.zeros(len(begin), bool)
                        price += np.where(same, 0, goal.moved * UNIT)
                    for b, e, c in zip(begin[keep].tolist(), end[keep].tolist(), price[keep].tolist()):
                        rows[i].append((c, e, b, k))
            if rows[i]:
                earliest_end[i] = min(r[1] for r in rows[i])
            else:
                earliest_end[i] = H

        # Nobody can use an option whose end is after the last possible start of a waiting task.
        latest = [H] * n
        for i in reversed(self.order):
            for a, b in edges:
                if a == i:
                    latest[i] = min(latest[i], max([r[2] for r in rows[b]], default=H))
            rows[i] = [r for r in rows[i] if r[1] <= latest[i]]

        for i in range(n):
            rows[i].sort()                             # cheapest first, then the earliest to end
            weight = tasks[i].priority if i < len(tasks) else 1
            cost = LEFT_OUT * weight * UNIT if i < len(tasks) else goal.finish * 24 * days * UNIT
            rows[i].append((cost, H, H, 0))

        flat = [r for row in rows for r in row]
        first = np.cumsum([0] + [len(r) for r in rows])
        arr = np.array(flat, np.int64)
        in_edges = [[e for e, (_, b) in enumerate(edges) if b == i] for i in range(n)]
        out_edges = [[e for e, (a, _) in enumerate(edges) if a == i] for i in range(n)]
        places = sorted({t.place for t in tasks} | {""})
        distance = np.zeros((len(places), len(places)), np.int64)
        for x, a in enumerate(places):
            for y, b in enumerate(places):
                if a and b and a != b:
                    hours = s.travel.get(f"{a}|{b}", s.travel.get(f"{b}|{a}", 0))
                    distance[x, y] = np.ceil(hours * per_hour - 1e-9)
        # The way from a place to the nearest other one. Without travel there are no places at all.
        nearest = np.array([min([x for x in row if x], default=0) for row in distance], np.int64)
        if not distance.any():
            nearest = nearest[:0]
        cap = np.zeros((len(people), days), np.int64)
        capped = np.zeros(len(people), np.uint8)
        for q, p in enumerate(people):
            cap[q] = int(p.max_hours_per_day * per_hour + 1e-9)
            per_day = (clock[q].reshape(days, -1) > 0).sum(axis=1)
            capped[q] = (per_day > cap[q]).any()
        ints = lambda x: np.array(x, np.int64)
        self.crews = crews
        self.data = Data(
            n=n, people=len(people), horizon=H,
            first=first.astype(np.int64), task=np.repeat(np.arange(n), np.diff(first)).astype(np.int64),
            crew=arr[:, 3].copy(), start=arr[:, 2].copy(), end=arr[:, 1].copy(), cost=arr[:, 0].copy(),
            open=np.array(opens, np.uint8), crew_first=ints(np.cumsum([0] + [len(c) for c in crews])),
            crew_people=ints([q for c in crews for q in c] or [0]),
            day=ints(np.arange(H) // (24 * per_hour)), cap=cap, capped=capped,
            used0=np.zeros_like(cap),
            edge_a=ints([a for a, _ in edges]), edge_b=ints([b for _, b in edges]),
            in_first=ints(np.cumsum([0] + [len(e) for e in in_edges])), in_edge=ints(sum(in_edges, []) or [0]),
            out_first=ints(np.cumsum([0] + [len(e) for e in out_edges])), out_edge=ints(sum(out_edges, []) or [0]),
            place=ints([places.index(t.place) for t in tasks] + [places.index("")] * self.has_finish),
            distance=distance, reach=int(distance.max()),
            crew_place=ints([places.index(p) for p in crew_place]), nearest=nearest)
        self.step = max(1, int(np.gcd.reduce(self.data.cost)))      # every plan costs a multiple of this

    def _teams(self, t, who) -> list[tuple[int, ...]]:
        """All sets of different people that cover the skills of a task."""
        people = self.s.people
        if not t.skills:
            return [()]
        able = [[i for i, p in enumerate(people) if skill in p.skills] for skill in t.skills]
        teams = sorted({tuple(sorted(c)) for c in product(*able) if len(set(c)) == len(c)})
        if t.pin_people:
            fixed = tuple(sorted(who[p] for p in t.pin_people))
            if fixed not in teams:
                raise Problem(f"{t.label} is fixed to people who do not cover its skills.")
            return [fixed]
        if not teams:
            raise Problem(f"{t.label} needs {len(t.skills)} different people, and there are not enough.")
        return teams

    def plan(self, choice) -> list[dict]:
        """The answer in names and hours. Segments leave out closed hours inside a task."""
        d, out = self.data, []
        for i, t in enumerate(self.s.tasks):
            o = int(choice[i])
            start, end, k = int(d.start[o]), int(d.end[o]), int(d.crew[o])
            if start >= d.horizon:
                continue
            segments, at = [], start
            while at < end:
                if d.open[k, at]:
                    stop = at
                    while stop < end and d.open[k, stop]:
                        stop += 1
                    segments.append([at / self.per_hour, stop / self.per_hour])
                    at = stop
                else:
                    at += 1
            out.append({"task_id": t.task_id, "people": [self.s.people[q].res_id for q in self.crews[k]],
                        "start_h": start / self.per_hour, "end_h": end / self.per_hour, "segments": segments})
        return out

    def left_out(self, choice) -> list[str]:
        d = self.data
        return [t.task_id for i, t in enumerate(self.s.tasks) if d.start[int(choice[i])] >= d.horizon]


def goal_from(name: str, custom: dict | None = None) -> Goal:
    if name not in GOALS and name != "custom":
        raise Problem(f"Unknown goal {name}. Use {', '.join(GOALS)} or custom.")
    return Goal(**{**asdict(GOALS.get(name, Goal())), **(custom or {})})
