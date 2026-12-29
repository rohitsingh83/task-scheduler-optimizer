"""Small examples, step by step, for the Lab page. They run the real solver code and record it."""
from __future__ import annotations

import numpy as np

from . import exact, greedy
from .heap import Heap
from .model import Person, Scenario, Task
from .options import UNIT, Compiled, Goal
from .place import cheapest, empty, put, window
from .prices import adjust, ask, scratch, zero


def example() -> Scenario:
    """One morning, two people, six jobs. Small enough to check by hand."""
    T = Task
    return Scenario(name="Six jobs before noon", slot=60, horizon_days=1, tasks=[
        T("A", 2, 10, 2, ["paint"], [], "Paint the gate"),
        T("B", 1, 9, 4, ["paint"], [], "Touch up the wall"),
        T("C", 2, 11, 3, ["paint"], [], "Paint the sign"),
        T("D", 3, 12, 2, ["wire"], [], "Wire the stage"),
        T("E", 1, 10, 5, ["wire"], ["B"], "Fix the lamp"),
        T("F", 1, 13, 3, ["paint", "wire"], ["C", "D"], "Hang the sign"),
    ], people=[Person("anu", ["paint"], 8, 16, 8, "Anu"), Person("vik", ["wire", "paint"], 8, 16, 8, "Vik")])


GOAL = Goal(late=1, wages=False)        # so that the cost is simply late hours times priority


def steps_greedy() -> dict:
    """The heap and the board after every placement, with the rule "priority first"."""
    s = example()
    c = Compiled(s, GOAL, 1)
    d = c.data
    key = lambda i: (-s.tasks[i].priority, s.tasks[i].deadline_h)
    waiting = {i: len(t.depends_on) for i, t in enumerate(s.tasks)}
    ready = Heap((key(i), i) for i in waiting if not waiting[i])
    busy, used = empty(d)
    choice = np.full(d.n, -1, np.int64)
    frames, total = [], 0
    while len(ready):
        free = sorted(ready.a)
        _, i = ready.pop()
        begin, due = window(d, choice, i)
        o = cheapest(d, busy, used, i, begin, due)
        choice[i] = o
        put(d, busy, used, o, 1)
        total += int(d.cost[o])
        opened = []
        for j, t in enumerate(s.tasks):
            if s.tasks[i].task_id in t.depends_on:
                waiting[j] -= 1
                if not waiting[j]:
                    ready.push((key(j), j))
                    opened.append(t.task_id)
        frames.append({"heap": [s.tasks[x].task_id for _, x in free], "task": s.tasks[i].task_id,
                       "not_before": begin, "plan": c.plan([v if v >= 0 else d.first[n + 1] - 1 for n, v in enumerate(choice)]),
                       "cost": total / UNIT, "opened": opened})
    return {"scenario": s.to_dict(), "frames": frames}


def _best(c: Compiled) -> tuple[int, np.ndarray]:
    d = c.data
    plans, rule = greedy.solve(c)
    tree = exact.start(d, zero(d), plans[rule][0], plans[rule][1])
    while tree.state[1]:
        exact.explore(d, tree, c.step, 50, 25)
    return int(tree.state[3]), tree.best


def steps_prices(rounds=40) -> dict:
    """The market of prices.py: what everyone picks, which hours clash and what each hour costs."""
    s = example()
    c = Compiled(s, GOAL, 1)
    d = c.data
    best, _ = _best(c)
    p, work, active = zero(d), scratch(d, len(d.cost)), np.arange(len(d.cost))
    frames, top = [], -np.inf
    for r in range(rounds):
        bound = ask(d, p, d.first, active, *work)
        top = max(top, bound)
        pick = work[1]
        frames.append({"prices": np.round(p.hour / UNIT, 2).tolist(), "picks": c.plan(pick),
                       "bound": round(bound / UNIT, 2), "best_bound": round(top / UNIT, 2)})
        if best - top < c.step - 1e-3 or not adjust(d, p, pick, max(best - bound, 1.0), 0.9 * 0.95 ** r, 0.3):
            break
    return {"scenario": s.to_dict(), "frames": frames, "best": best / UNIT}


def steps_tree() -> dict:
    """The search tree of exact.py, node by node. It starts from the greedy plan, with fewer rounds
    of pricing than usual, so that there is a tree to look at."""
    s = example()
    c = Compiled(s, GOAL, 1)
    d = c.data
    total, choice = greedy.run(d, greedy.rules(c)["priority"])
    tree = exact.start(d, zero(d), total, choice)
    ids, nodes = [0], [{"id": 0, "parent": None, "text": "All plans"}]
    while tree.state[1] and len(nodes) < 200:
        top = int(tree.state[1]) - 1
        node = nodes[ids.pop()]
        b = int(tree.begins[top])
        lists = [tree.room[b + tree.firsts[top, i]:b + tree.firsts[top, i + 1]].copy() for i in range(d.n)]
        before = int(tree.state[3])
        node["options"] = sum(map(len, lists))
        exact.explore(d, tree, c.step, 1, 2)
        after = int(tree.state[3])
        node["best"] = after / UNIT
        node["found"] = after < before
        children = int(tree.state[1]) - top
        node["split"] = children > 0
        for x in range(children):
            at = top + x
            cb = int(tree.begins[at])
            now = [tree.room[cb + tree.firsts[at, i]:cb + tree.firsts[at, i + 1]] for i in range(d.n)]
            other = top + 1 - x
            ob = int(tree.begins[other])
            rest = [tree.room[ob + tree.firsts[other, i]:ob + tree.firsts[other, i + 1]] for i in range(d.n)]
            i = next(i for i in range(d.n) if len(now[i]) != len(rest[i]) or (now[i] != rest[i]).any())
            mine, theirs = d.start[now[i]], d.start[rest[i]]
            if mine.max() < theirs.min():
                text = f"{s.tasks[i].task_id} starts by {int(mine.max())}:00"
            elif mine.min() > theirs.max():
                text = f"{s.tasks[i].task_id} starts at {int(mine.min())}:00 or later"
            else:
                crews = {c.crews[d.crew[o]] for o in now[i]}
                names = " or ".join(sorted(" and ".join(s.people[q].label for q in k) for k in crews))
                text = f"{s.tasks[i].task_id} is done by {names}"
            node["bound"] = round(max(0.0, float(tree.bounds[at])) / UNIT, 1)
            nodes.append({"id": len(nodes), "parent": node["id"], "text": text})
            ids.append(len(nodes) - 1)
    return {"scenario": s.to_dict(), "nodes": nodes, "best": int(tree.state[3]) / UNIT,
            "plan": c.plan(tree.best), "first": total / UNIT}
