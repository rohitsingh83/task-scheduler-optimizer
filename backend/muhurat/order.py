"""A second way to search: change the order, then rebuild the whole plan from it.

A state is a list of tasks and, for some tasks, a crew that must do it. Rebuilding is the greedy
method of greedy.py, so every state gives a valid plan. A small change of the order can move many
tasks at once, which search.py cannot do. Accepting worse states follows simulated annealing.
"""
import numpy as np

from .jit import fast
from .place import fits, put, window


@fast
def rebuild(d, order, crew, choice, busy, used, limit):
    """Places the tasks in order. Stops early when the cost passes `limit`."""
    busy[:] = 0
    used[:] = 0
    choice[:] = -1
    total = 0
    for i in order:
        ready, _ = window(d, choice, i)
        found = d.first[i + 1] - 1                         # left out, unless something fits
        for o in range(d.first[i], d.first[i + 1]):
            if d.start[o] >= ready and (crew[i] < 0 or crew[i] == d.crew[o]) and fits(d, busy, used, o):
                found = o
                break
        choice[i] = found
        total += d.cost[found]
        if total > limit:
            return total
        put(d, busy, used, found, 1)
    return total


@fast
def anneal(d, order, crew, total, best, best_total, busy, used, warmth, rounds, seed):
    """Changes `order` and `crew` in place. Copies the best plan found to `best`."""
    np.random.seed(seed)
    n = d.n
    choice = np.empty(n, np.int64)
    where = np.empty(n, np.int64)
    for x in range(n):
        where[order[x]] = x
    old_order, old_crew = order.copy(), crew.copy()
    for _ in range(rounds):
        for _ in range(1 + (np.random.random() < 0.3)):
            i = np.random.randint(n)
            if np.random.random() < 0.7:                   # move a task inside the order
                x = where[i]
                low, high = 0, n - 1
                for y in range(d.in_first[i], d.in_first[i + 1]):
                    low = max(low, where[d.edge_a[d.in_edge[y]]] + 1)
                for y in range(d.out_first[i], d.out_first[i + 1]):
                    high = min(high, where[d.edge_b[d.out_edge[y]]] - 1)
                to = low + np.random.randint(high - low + 1)
                step = 1 if to > x else -1
                while x != to:                             # slide the others over
                    order[x] = order[x + step]
                    where[order[x]] = x
                    x += step
                order[to] = i
                where[i] = to
            elif crew[i] >= 0 and np.random.random() < 0.5:
                crew[i] = -1
            else:                                          # insist on some crew
                crew[i] = d.crew[d.first[i] + np.random.randint(max(1, d.first[i + 1] - d.first[i] - 1))]
        limit = total + warmth * -np.log(max(np.random.random(), 1e-12))
        new = rebuild(d, order, crew, choice, busy, used, limit)
        if new <= limit:
            total = new
            old_order[:] = order
            old_crew[:] = crew
            if new < best_total:
                best_total = new
                best[:] = choice
        else:
            order[:] = old_order
            crew[:] = old_crew
            for x in range(n):
                where[order[x]] = x
    return total, best_total
