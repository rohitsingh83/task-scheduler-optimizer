"""Why is this task here? Finds what holds each task in its place, in words."""
from __future__ import annotations

from .check import shift
from .model import Scenario

EPS = 1e-6


def reasons(s: Scenario, plan: list[dict]) -> dict[str, dict]:
    """For each task: the kind of reason, a sentence, and the task that blocks it, if any.

    Going back from the start of the task, the reason is whatever ends last: a task it waits for,
    another job of its people (with the way between), or the beginning of the working day."""
    tasks = {t.task_id: t for t in s.tasks}
    people = {p.res_id: p for p in s.people}
    done = {r["task_id"]: r for r in plan}
    diary: dict[str, list] = {p: [] for p in people}
    for r in plan:
        for p in r["people"]:
            diary[p].append(r)
    out = {}
    for r in plan:
        t, start = tasks[r["task_id"]], r["start_h"]
        day = int(start // 24)
        found = []                                       # (time it stops holding, rank, kind, text, blocker)
        for d in t.depends_on:
            if d in done:
                found.append((done[d]["end_h"], 3, "waits", f"It waits for “{tasks[d].label}”.", d))
        for p in r["people"]:
            before = [x for x in diary[p] if x["end_h"] <= start + EPS and x is not r]
            if before:
                x = max(before, key=lambda x: x["end_h"])
                w = tasks[x["task_id"]]
                way = 0.0
                if t.place and w.place and t.place != w.place:
                    way = s.travel.get(f"{t.place}|{w.place}", s.travel.get(f"{w.place}|{t.place}", 0.0))
                text = f"{people[p].label} is busy with “{w.label}” until then"
                text += f" and needs {way:g} h to get from {w.place} to {t.place}." if way else "."
                found.append((x["end_h"] + way, 2, "busy", text, x["task_id"]))
        if t.earliest_h > s.now_h:
            found.append((t.earliest_h, 4, "earliest", "It may not start earlier.", None))
        if s.now_h:
            found.append((s.now_h, 1, "now", "This is the first free moment from now.", None))
        latest = max((f[0] for f in found), default=0.0)
        opens = max([(day * 24 + shift(people[p], day)[0], p) for p in r["people"]], default=None)
        if t.pin_start_h is not None:
            kind, text, blocker = "fixed", "You fixed this time by hand.", None
        elif latest > start - EPS:
            _, _, kind, text, blocker = max(f for f in found if f[0] > start - EPS)
        elif opens and abs(opens[0] - start) < EPS and latest <= opens[0]:
            kind, text = "opens", f"{people[opens[1]].label} starts work at this time."
            blocker = max(found)[4] if found and latest > start - 24 else None
        elif opens and any(abs(day * 24 + b - start) < EPS for p in r["people"] for _, b in people[p].breaks):
            kind, text, blocker = "opens", "The break ends at this time.", max(found)[4] if found else None
        else:
            kind, blocker = "choice", None
            text = "It could start earlier on its own, but that would cost more or push another task."
        out[t.task_id] = {"kind": kind, "text": text, "blocker": blocker}
    return out


def chain(s: Scenario, plan: list[dict], why: dict[str, dict], task: str | None = None) -> list[str]:
    """Follows the reasons backwards from one task (or the last to end) to the first cause.
    To end sooner, something on this chain has to change."""
    if not plan:
        return []
    at = task or max(plan, key=lambda r: r["end_h"])["task_id"]
    path = []
    while at and at not in path and at in why:
        path.append(at)
        at = why[at]["blocker"]
    return path[::-1]
