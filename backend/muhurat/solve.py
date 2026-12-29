"""Runs the engines together. Each round they share the best plan found so far.

  greedy          a plan at once
  search (x 2)    better plans, from above
  exact           a rising lower bound, from below, and sometimes a proof

The two sides close in on the best possible plan. If they meet, the plan is proved optimal.
"""
from __future__ import annotations

import threading
import time

import numpy as np

from . import exact, greedy
from .check import kpis
from .jit import fast
from .model import Problem, Scenario, validate
from .order import anneal, rebuild
from .options import UNIT, Compiled, Goal, goal_from
from .place import cheapest, empty, put, window
from .prices import ask, climb, scratch, zero
from .search import improve, load


@fast
def tidy(d, order, choice, busy, used):
    """Moves tasks earlier where that costs nothing, so that the plan has no needless waits."""
    load(d, choice, busy, used)
    moved = True
    while moved:
        moved = False
        for i in order:
            old = choice[i]
            put(d, busy, used, old, -1)
            choice[i] = -1
            ready, due = window(d, choice, i)
            o = cheapest(d, busy, used, i, ready, due)
            if o < 0 or d.cost[o] > d.cost[old] or (d.cost[o] == d.cost[old] and d.end[o] >= d.end[old]):
                o = old
            choice[i] = o
            put(d, busy, used, o, 1)
            moved |= o != old


def compile_scenario(s: Scenario, goal: Goal, previous=None) -> Compiled:
    """Picks the number of days if the scenario does not say, long enough for the greedy plan."""
    validate(s)
    if s.horizon_days:
        return Compiled(s, goal, s.horizon_days, previous)
    days = min(31, int(max(max(t.deadline_h for t in s.tasks), s.now_h) // 24) + 2)
    while True:
        c = Compiled(s, goal, days, previous)
        plans, rule = greedy.solve(c)
        best = plans[rule][1]
        if days == 31 or not c.left_out(best):
            break
        days = min(31, days + max(2, days // 2))
    # Leave some room after the greedy plan, because a better plan may end later.
    end = max((int(c.data.end[o]) for o in best if c.data.start[o] < c.data.horizon), default=0)
    fit = min(31, end // (24 * c.per_hour) + 3)
    return c if fit == days else Compiled(s, goal, fit, previous)


class Solver:
    """One run. Call `run()`, or `start()` and read `snapshot()` while it works."""

    def __init__(self, s: Scenario, goal: Goal | str = "on_time", engine="best", seconds=5.0,
                 previous: list[dict] | None = None, seed=1):
        if engine not in ("greedy", "search", "best"):
            raise Problem("The engine must be greedy, search or best.")
        self.goal = goal_from(goal) if isinstance(goal, str) else goal
        self.previous = {r["task_id"]: r for r in previous or []}
        self.c = compile_scenario(s, self.goal, self.previous)
        self.engine, self.seconds, self.seed = engine, seconds, seed
        self.lock = threading.Lock()
        self.stop = threading.Event()
        # The baseline is the method of the brief, priority first. The search starts from the best rule.
        plans, self.rule = greedy.solve(self.c)
        self.greedy_total, self.greedy_choice = plans["priority"]
        self.rules = {name: total / UNIT for name, (total, _) in plans.items()}
        if engine == "greedy":
            self.rule = "priority"
        self.total, self.choice = plans[self.rule][0], plans[self.rule][1].copy()
        self.bound = 0
        self.proved = False
        self.by = "greedy"
        self.nodes = self.rounds = 0
        self.hours = None
        self.error: Exception | None = None
        self.began = time.perf_counter()
        self.took = 0.0
        self.trace = [{"t": 0.0, "cost": self.greedy_total / UNIT, "bound": None, "by": "greedy"}]
        self.finished = threading.Event()

    # ------------------------------------------------ shared best plan
    def offer(self, total, choice, by):
        with self.lock:
            if total < self.total:
                self.total, self.choice, self.by = int(total), choice.copy(), by
                self._note()
                self._met()

    def raise_bound(self, bound):
        step = self.c.step
        with self.lock:
            whole = min(int(np.ceil(bound / step - 1e-4)) * step, self.total)
            if whole > self.bound:
                self.bound = whole
                self._note()
                self._met()

    def _met(self):
        if self.bound >= self.total:
            self.proved = True
            self.stop.set()

    def _note(self):
        self.trace.append({"t": round(time.perf_counter() - self.began, 4), "cost": self.total / UNIT,
                           "bound": self.bound / UNIT if self.bound else None, "by": self.by})

    # ------------------------------------------------ the engines
    def _search(self, worker):
        """Many short searches instead of a long one, because a search can get stuck. Each one
        first changes the order (order.py), then moves single tasks (search.py). Every second
        one starts from the best plan, the others from a random order. They grow longer."""
        d, c = self.c.data, self.c
        busy, used = empty(d)
        topo = np.array(c.order, np.int64)
        rng = np.random.default_rng(self.seed * 1000 + worker)
        turn, length = 0, 10.0
        real = float(sum(d.cost[d.first[:-1]]))
        while True:
            if turn % 2 == worker:
                with self.lock:
                    keys = d.start[self.choice] + rng.random(d.n) * 0.5
            else:
                keys = rng.random(d.n)
            order = np.array(_ordered(c, keys), np.int64)
            crew = np.full(d.n, -1, np.int64)
            choice = np.empty(d.n, np.int64)
            total = rebuild(d, order, crew, choice, busy, used, 1 << 62)
            best, best_total = choice.copy(), total
            hot = 0.03 * min(self.total, 20 * real) + c.step
            steps = int(length)
            for x in range(2 * steps):
                if self.stop.is_set():
                    return
                warm = hot * 0.003 ** ((x % steps) / steps)
                seed = int(rng.integers(1 << 31))
                if x < steps:
                    total, best_total = anneal(d, order, crew, total, best, best_total, busy, used, warm, 300, seed)
                else:
                    if x == steps:
                        choice[:] = best
                    best_total = improve(d, topo, choice, best, best_total, busy, used, warm, 600, seed)
                self.rounds += 300 if x < steps else 600
                if best_total < self.total:
                    self.offer(best_total, best, "order" if x < steps else "search")
            turn += 1
            length = min(80.0, length * 1.2)

    def _exact(self):
        d = self.c.data
        p, keep = zero(d), zero(d)
        state, mean = np.array([-1e30, 1.0, 0.0]), np.zeros(d.n)
        active, work = np.arange(len(d.cost)), scratch(d, len(d.cost))
        for turn in range(20):                               # price every hour first
            if self.stop.is_set():
                break
            climb(d, p, d.first, active, float(self.total), 50, state, keep, mean, *work)
            self.raise_bound(state[0])
            key = mean + np.arange(d.n) * 1e-6               # the prices also suggest an order
            total, choice = greedy.run(d, _ordered(self.c, key))
            self.offer(total, choice, "prices")
            if state[1] < 0.02:
                break
        # Keep these prices for the "Where it is tight" page, in rupees an hour.
        extra = keep.daily[:, d.day] if d.capped.any() else 0
        self.hours = ((keep.hour + extra) * (self.c.clock > 0) * self.c.per_hour / UNIT)
        tree = exact.start(d, keep, self.total, self.choice)
        while not self.stop.is_set() and tree.state[1]:
            exact.explore(d, tree, self.c.step, 10, 25)
            self.nodes = int(tree.state[0])
            if tree.state[3] < self.total:
                self.offer(int(tree.state[3]), tree.best, "exact")
            tree.state[3] = min(tree.state[3], self.total)
            if tree.state[1]:
                self.raise_bound(float(min(tree.bounds[:tree.state[1]])))
        if tree.state[1] == 0 and tree.state[4] == 0:
            self.raise_bound(float(self.total))
            self.proved = True
            self.stop.set()

    def _guard(self, job, *args):
        try:
            job(*args)
        except Exception as e:                               # tell the caller instead of dying quietly
            self.error = e
            self.stop.set()

    # ------------------------------------------------ running
    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def run(self) -> "Solver":
        self.began = time.perf_counter()
        jobs = []
        if self.engine != "greedy":
            jobs = [threading.Thread(target=self._guard, args=(self._search, w), daemon=True) for w in range(2)]
        if self.engine == "best":
            jobs.append(threading.Thread(target=self._guard, args=(self._exact,), daemon=True))
        for j in jobs:
            j.start()
        if jobs:
            self.stop.wait(self.seconds)
        self.stop.set()
        for j in jobs:
            j.join()
        if self.error:
            self.finished.set()
            raise self.error
        if self.engine != "greedy":
            busy, used = empty(self.c.data)
            tidy(self.c.data, np.array(self.c.order, np.int64), self.choice, busy, used)
            total = int(load(self.c.data, self.choice, busy, used))
            if total < self.total:                           # moving left can also save a little
                self.total, self.by = total, "search"
                self._note()
        self.took = time.perf_counter() - self.began
        self.finished.set()
        return self

    def snapshot(self) -> dict:
        with self.lock:
            total, choice, bound, by = self.total, self.choice.copy(), self.bound, self.by
        return self._describe(total, choice, bound, by)

    def _describe(self, total, choice, bound, by):
        plan = self.c.plan(choice)
        left = self.c.left_out(choice)
        shown = kpis(self.c.s, plan, self.goal, self.previous)
        if not left:                                     # includes 1 rupee a slot for unpaid overtime
            shown["cost"] = total / UNIT
        return {"plan": plan, "kpis": shown, "left_out": left, "cost": shown["cost"],
                "bound": bound / UNIT if bound and not left else None, "by": by, "proved": self.proved,
                "gap_pct": round(100 * (total - bound) / total, 2) if bound and total else (0.0 if self.proved else None),
                "t": round(time.perf_counter() - self.began, 3)}

    def result(self) -> dict:
        out = self.snapshot()
        first = self._describe(self.greedy_total, self.greedy_choice, 0, "greedy")
        out.update(engine=self.engine, took=round(self.took, 3), nodes=self.nodes, rounds=self.rounds,
                   options=len(self.c.data.cost), days=self.c.days, trace=self.trace, rule=self.rule, rules=self.rules,
                   greedy={k: first[k] for k in ("plan", "kpis", "left_out", "cost")})
        return out


def _ordered(c: Compiled, key) -> list[int]:
    from .graph import topological_order
    return topological_order(c.data.n, c.edges, lambda i: float(key[i]))


def solve(s: Scenario, goal="on_time", engine="best", seconds=5.0, previous=None, seed=1) -> dict:
    return Solver(s, goal, engine, seconds, previous, seed).run().result()
