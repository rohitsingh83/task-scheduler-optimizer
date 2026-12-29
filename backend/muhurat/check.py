"""An independent referee. It reads a finished plan in names and hours, checks every rule straight
from the scenario and adds up the cost. It shares no code with the solver, so an error in one is
caught by the other."""
from __future__ import annotations

from .model import Scenario

EPS = 1e-6


def shift(person, day: int) -> tuple[float, float, float]:
    """Start and end of the shift on a day, and the end of overtime, in hours of that day."""
    if day in person.days:
        a, b = person.days[day]
        if b <= a:
            return 0, 0, 0
    elif day in person.days_off:
        return 0, 0, 0
    else:
        a, b = person.shift_start_h, person.shift_end_h
    return a, b, min(24, b + person.overtime_h)


def check(s: Scenario, plan: list[dict]) -> list[str]:
    """Every broken rule in words. An empty list means that the plan is valid."""
    errors = []
    tasks = {t.task_id: t for t in s.tasks}
    people = {p.res_id: p for p in s.people}
    done = {row["task_id"]: row for row in plan}
    if len(done) != len(plan):
        errors.append("A task appears twice.")
    diary: dict[str, list] = {p: [] for p in people}
    for row in plan:
        t = tasks[row["task_id"]]
        a, b, parts = row["start_h"], row["end_h"], row["segments"]
        if abs(sum(y - x for x, y in parts) - t.duration_h) > EPS:
            errors.append(f"{t.label}: worked hours do not add up to {t.duration_h}.")
        if abs(parts[0][0] - a) > EPS or abs(parts[-1][1] - b) > EPS:
            errors.append(f"{t.label}: the parts do not match the start and end.")
        if len(parts) > 1 and not t.pause:
            errors.append(f"{t.label} is interrupted but may not pause.")
        if a < t.earliest_h - EPS or a < s.now_h - EPS:
            errors.append(f"{t.label} starts too early.")
        if t.hard and b > t.deadline_h + EPS:
            errors.append(f"{t.label} misses a deadline that must be met.")
        if t.pin_start_h is not None and abs(a - t.pin_start_h) > EPS:
            errors.append(f"{t.label} was moved although it is fixed.")
        if t.pin_people and sorted(t.pin_people) != sorted(row["people"]):
            errors.append(f"{t.label} was given to other people although it is fixed.")
        for d in t.depends_on:
            if d not in done:
                errors.append(f"{t.label} is planned but {d}, which it waits for, is not.")
            elif done[d]["end_h"] > a + EPS:
                errors.append(f"{t.label} starts before {tasks[d].label} ends.")
        team = row["people"]
        if len(set(team)) != len(t.skills) or not _covers(t.skills, [people[p].skills for p in team]):
            errors.append(f"{t.label}: the people do not cover the skills.")
        for p in team:
            for x, y in parts:
                diary[p].append((x, y, t))
    for p, items in diary.items():
        person = people[p]
        items.sort(key=lambda i: i[0])
        per_day: dict[int, float] = {}
        for x, y, t in items:
            day = int(x // 24)
            lo, _, late = shift(person, day)
            if x - day * 24 < lo - EPS or y - day * 24 > late + EPS:
                errors.append(f"{person.label} is not at work during {t.label}.")
            for u, v in person.breaks:
                if x < day * 24 + v - EPS and y > day * 24 + u + EPS:
                    errors.append(f"{person.label} works through a break during {t.label}.")
            per_day[day] = per_day.get(day, 0) + y - x
        for day, hours in per_day.items():
            if hours > person.max_hours_per_day + EPS:
                errors.append(f"{person.label} works {hours:g} hours on day {day}.")
        for i, (x, y, t) in enumerate(items):
            for u, v, w in items[i + 1:]:
                if u < y - EPS:
                    errors.append(f"{person.label} does {t.label} and {w.label} at the same time.")
                elif t.place and w.place and t.place != w.place:
                    need = s.travel.get(f"{t.place}|{w.place}", s.travel.get(f"{w.place}|{t.place}", 0))
                    if u - y < need - EPS:
                        errors.append(f"{person.label} cannot get from {t.place} to {w.place} in time.")
    return errors


def _covers(skills: list[str], team: list[list[str]]) -> bool:
    """Can the skills be dealt out so that each person gets one they have? Tries all ways."""
    if not skills:
        return not team
    return any(skills[0] in have and _covers(skills[1:], team[:i] + team[i + 1:]) for i, have in enumerate(team))


def kpis(s: Scenario, plan: list[dict], goal, previous: dict | None = None) -> dict:
    """The numbers of the brief (on time, lateness, overtime, utilisation) and the cost."""
    tasks = {t.task_id: t for t in s.tasks}
    people = {p.res_id: p for p in s.people}
    late_total = fee = pay = overtime_pay = overtime = 0.0
    on_time, late_by, worked = 0, {}, {p: 0.0 for p in people}
    moved = 0
    for row in plan:
        t = tasks[row["task_id"]]
        late = max(0.0, row["end_h"] - t.deadline_h)
        on_time += late < EPS
        late_total += late
        if late > EPS:
            late_by[t.task_id] = late
        fee += late * t.priority * goal.late
        for p in row["people"]:
            for x, y in row["segments"]:
                day = int(x // 24)
                _, end, _ = shift(people[p], day)
                over = max(0.0, y - max(x, day * 24 + end))
                worked[p] += y - x
                overtime += over
                pay += (y - x) * people[p].rate
                overtime_pay += over * people[p].rate * 0.5
        if previous and t.task_id in previous:
            old = previous[t.task_id]
            moved += old["start_h"] != row["start_h"] or sorted(old["people"]) != sorted(row["people"])
    finish = max((r["end_h"] for r in plan), default=0.0)
    first = min((r["start_h"] for r in plan), default=0.0)
    use = {}
    for p, person in people.items():
        open_h = 0.0
        for day in range(int(first // 24), int((finish - EPS) // 24) + 1):
            a, b, _ = shift(person, day)
            hours = b - a - sum(max(0, min(b, v) - max(a, u)) for u, v in person.breaks if b > a)
            open_h += min(hours, person.max_hours_per_day)
        use[p] = {"worked_h": round(worked[p], 2), "shift_h": round(open_h, 2),
                  "used_pct": round(100 * worked[p] / open_h, 1) if open_h else 0.0}
    cost = fee + (pay + overtime_pay if goal.wages else 0) + goal.finish * finish + goal.moved * moved
    return {
        "tasks": len(s.tasks), "planned": len(plan), "left_out": [t for t in tasks if t not in {r["task_id"] for r in plan}],
        "on_time_pct": round(100 * on_time / len(s.tasks), 1), "on_time": on_time,
        "total_lateness_h": round(late_total, 2), "late_by": late_by,
        "overtime_h": round(overtime, 2), "pay": round(pay + overtime_pay, 2), "late_fee": round(fee, 2),
        "finish_h": finish, "moved": moved, "utilization": use, "cost": round(cost, 2),
    }
