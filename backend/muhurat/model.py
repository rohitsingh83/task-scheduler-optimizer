"""Tasks, people and the calendar, plus reading and writing them as CSV.

Time is measured in hours from midnight at the start of day 0, as in the project brief:
hour 33 is 9 in the morning of day 1. Inside the solver, hours become slots of `slot` minutes.
"""
from __future__ import annotations

import csv
import io
from dataclasses import asdict, dataclass, field, fields

from .graph import find_cycle


class Problem(ValueError):
    """The input cannot be planned as written. The message says what to change."""


@dataclass
class Task:
    task_id: str
    duration_h: float
    deadline_h: float
    priority: int = 3                  # 1 to 5, 5 matters most
    skills: list[str] = field(default_factory=list)      # one person for each skill, together
    depends_on: list[str] = field(default_factory=list)
    name: str = ""
    earliest_h: float = 0.0
    place: str = ""
    hard: bool = False                 # the deadline must not be missed
    pause: bool = False                # may stop at closing time and go on the next day
    pin_start_h: float | None = None   # fixed by hand
    pin_people: list[str] | None = None

    @property
    def label(self) -> str:
        return self.name or self.task_id


@dataclass
class Person:
    res_id: str
    skills: list[str]
    shift_start_h: float
    shift_end_h: float
    max_hours_per_day: float = 24.0
    name: str = ""
    rate: float = 0.0                  # rupees per hour
    overtime_h: float = 0.0            # hours they may stay after the shift, at 1.5 times the rate
    days_off: list[int] = field(default_factory=list)
    breaks: list[list[float]] = field(default_factory=list)      # [[13, 14]]
    days: dict[int, list[float]] = field(default_factory=dict)   # other hours on one day

    @property
    def label(self) -> str:
        return self.name or self.res_id


@dataclass
class Scenario:
    tasks: list[Task]
    people: list[Person]
    name: str = "My plan"
    start_date: str = ""               # ISO date of day 0, for show only
    horizon_days: int = 0              # 0 means work it out
    slot: int = 30                     # minutes
    travel: dict[str, float] = field(default_factory=dict)      # "A|B" to hours, both ways
    now_h: float = 0.0                 # nothing may start before this
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Scenario":
        d = dict(d)
        known = {f.name for f in fields(Scenario)}
        d = {k: v for k, v in d.items() if k in known}
        d["tasks"] = [_make(Task, t) for t in d.get("tasks", [])]
        people = [_make(Person, p) for p in d.get("people", [])]
        for p in people:
            p.days = {int(k): list(v) for k, v in p.days.items()}
        d["people"] = people
        return Scenario(**d)


def _make(kind, d: dict):
    known = {f.name for f in fields(kind)}
    return kind(**{k: v for k, v in d.items() if k in known})


# ---------------------------------------------------------------- checking

LIMITS = {"tasks": 120, "people": 40, "days": 31}


def validate(s: Scenario) -> None:
    """Raises Problem with a message a person can act on."""
    if not s.tasks:
        raise Problem("Add at least one task.")
    if not s.people:
        raise Problem("Add at least one person.")
    if len(s.tasks) > LIMITS["tasks"] or len(s.people) > LIMITS["people"]:
        raise Problem(f"The limit is {LIMITS['tasks']} tasks and {LIMITS['people']} people.")
    if s.slot not in (15, 30, 60):
        raise Problem("The time step must be 15, 30 or 60 minutes.")
    if not 0 <= s.horizon_days <= LIMITS["days"]:
        raise Problem(f"The plan can cover at most {LIMITS['days']} days.")
    ids = [t.task_id for t in s.tasks]
    people = [p.res_id for p in s.people]
    for kind, names in (("task", ids), ("person", people)):
        seen = set()
        for i in names:
            if not i:
                raise Problem(f"Every {kind} needs an id.")
            if i in seen:
                raise Problem(f"Two {kind} rows use the id {i}. Give one of them another id.")
            seen.add(i)
    step = s.slot / 60
    known = set(ids)
    for p in s.people:
        if not 0 <= p.shift_start_h < p.shift_end_h <= 24:
            raise Problem(f"{p.label}: the shift must start before it ends, between 0 and 24.")
        if p.overtime_h < 0 or p.rate < 0 or p.max_hours_per_day <= 0:
            raise Problem(f"{p.label}: overtime, rate and hours per day cannot be negative.")
        for window in p.days.values():
            if len(window) != 2 or not 0 <= window[0] <= window[1] <= 24:
                raise Problem(f"{p.label}: the hours for a single day must lie between 0 and 24.")
        for window in p.breaks:
            if len(window) != 2 or not 0 <= window[0] < window[1] <= 24:
                raise Problem(f"{p.label}: write a break as 13-14.")
    for t in s.tasks:
        if not 0 < t.duration_h <= 400:
            raise Problem(f"{t.label}: the duration must be more than 0 hours.")
        if abs(t.duration_h / step - round(t.duration_h / step)) > 1e-6:
            raise Problem(f"{t.label}: the duration must be a multiple of {s.slot} minutes.")
        if not 0 <= t.deadline_h <= 24 * 366 or not 0 <= t.earliest_h <= 24 * 366:
            raise Problem(f"{t.label}: the deadline and earliest start must be hours from day 0.")
        if not 1 <= t.priority <= 5:
            raise Problem(f"{t.label}: the priority must be from 1 to 5.")
        if len(t.skills) > 4:
            raise Problem(f"{t.label}: at most 4 people can work on one task.")
        for d in t.depends_on:
            if d not in known:
                raise Problem(f"{t.label} waits for {d}, but there is no task {d}.")
        for q in t.pin_people or []:
            if q not in people:
                raise Problem(f"{t.label} is fixed to {q}, but there is no such person.")
        for skill in t.skills:
            if not any(skill in p.skills for p in s.people):
                raise Problem(f"{t.label} needs the skill \"{skill}\", and nobody has it.")
        if t.pin_start_h is not None and t.pin_start_h < s.now_h - 1e-9:
            raise Problem(f"{t.label} is fixed to a time that has passed.")
    index = {i: n for n, i in enumerate(ids)}
    cycle = find_cycle(len(ids), [(index[d], index[t.task_id]) for t in s.tasks for d in t.depends_on])
    if cycle:
        names = " → ".join(s.tasks[i].label for i in cycle + cycle[:1])
        raise Problem(f"These tasks wait for each other in a circle: {names}. Remove one link.")


# ---------------------------------------------------------------- CSV

def _list(text: str | None) -> list[str]:
    return [x.strip() for x in (text or "").split("|") if x.strip()]


def _yes(text: str | None) -> bool:
    return (text or "").strip().lower() in ("1", "yes", "y", "true")


def _number(row: dict, key: str, line: int, default: float | None = None) -> float:
    text = (row.get(key) or "").strip()
    if not text and default is not None:
        return default
    try:
        value = float(text)
    except ValueError:
        raise Problem(f"Line {line}: {key} should be a number, not \"{text}\".") from None
    if value != value or abs(value) > 1e9:
        raise Problem(f"Line {line}: {key} is not a usable number.")
    return value


def _rows(text: str, need: tuple[str, ...], what: str):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), skipinitialspace=True)
    names = [(n or "").strip() for n in reader.fieldnames or []]
    reader.fieldnames = names
    missing = [n for n in need if n not in names]
    if missing:
        raise Problem(f"The {what} file has no column called {', '.join(missing)}.")
    for row in reader:
        if any((v or "").strip() for v in row.values() if isinstance(v, str)):
            yield reader.line_num, row


def read_tasks(text: str) -> list[Task]:
    """The brief's columns, plus optional: name, earliest_h, place, hard, pause.
    `skill` may name several, such as backend|qa, for a task that needs two people together."""
    out = []
    for line, r in _rows(text, ("task_id", "duration_h", "deadline_h"), "tasks"):
        out.append(Task(
            task_id=(r["task_id"] or "").strip(), duration_h=_number(r, "duration_h", line),
            deadline_h=_number(r, "deadline_h", line),
            priority=int(_number(r, "priority", line, 3)),
            skills=_list(r.get("skill")), depends_on=_list(r.get("depends_on")),
            name=(r.get("name") or "").strip(), earliest_h=_number(r, "earliest_h", line, 0),
            place=(r.get("place") or "").strip(), hard=_yes(r.get("hard")), pause=_yes(r.get("pause"))))
    return out


def read_people(text: str) -> list[Person]:
    """The brief's columns, plus optional: name, rate, overtime_h, days_off (2|5), breaks (13-14)."""
    out = []
    for line, r in _rows(text, ("res_id", "skills", "shift_start_h", "shift_end_h"), "people"):
        try:
            breaks = [[float(x) for x in b.split("-")] for b in _list(r.get("breaks"))]
            days_off = [int(d) for d in _list(r.get("days_off"))]
        except ValueError:
            raise Problem(f"Line {line}: write breaks as 13-14 and days off as 2|5.") from None
        out.append(Person(
            res_id=(r["res_id"] or "").strip(), skills=_list(r["skills"]),
            shift_start_h=_number(r, "shift_start_h", line), shift_end_h=_number(r, "shift_end_h", line),
            max_hours_per_day=_number(r, "max_hours_per_day", line, 24),
            name=(r.get("name") or "").strip(), rate=_number(r, "rate", line, 0),
            overtime_h=_number(r, "overtime_h", line, 0), days_off=days_off, breaks=breaks))
    return out


def _n(x: float) -> str:
    return f"{x:g}"


def write_tasks(tasks: list[Task]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow("task_id,duration_h,deadline_h,priority,skill,depends_on,name,earliest_h,place,hard,pause".split(","))
    for t in tasks:
        w.writerow([t.task_id, _n(t.duration_h), _n(t.deadline_h), t.priority, "|".join(t.skills),
                    "|".join(t.depends_on), t.name, _n(t.earliest_h), t.place,
                    "yes" if t.hard else "", "yes" if t.pause else ""])
    return out.getvalue()


def write_people(people: list[Person]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow("res_id,skills,shift_start_h,shift_end_h,max_hours_per_day,name,rate,overtime_h,days_off,breaks".split(","))
    for p in people:
        w.writerow([p.res_id, "|".join(p.skills), _n(p.shift_start_h), _n(p.shift_end_h),
                    _n(p.max_hours_per_day), p.name, _n(p.rate), _n(p.overtime_h),
                    "|".join(map(str, p.days_off)), "|".join(f"{_n(a)}-{_n(b)}" for a, b in p.breaks)])
    return out.getvalue()
