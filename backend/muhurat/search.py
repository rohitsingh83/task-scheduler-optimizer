"""Improving a plan: take a few related tasks out, put them back better, repeat.

This is large neighbourhood search with simulated annealing. A slightly worse plan is sometimes
accepted, less and less often as the temperature falls, so the search can leave a dead end.
"""
import numpy as np

from .jit import fast
from .place import cheapest, put, window


@fast
def load(d, choice, busy, used):
    busy[:] = 0
    used[:] = 0
    total = 0
    for i in range(d.n):
        put(d, busy, used, choice[i], 1)
        total += d.cost[choice[i]]
    return total


@fast
def _shares_person(d, o1, o2):
    for x in range(d.crew_first[d.crew[o1]], d.crew_first[d.crew[o1] + 1]):
        for y in range(d.crew_first[d.crew[o2]], d.crew_first[d.crew[o2] + 1]):
            if d.crew_people[x] == d.crew_people[y]:
                return True
    return False


@fast
def improve(d, order, choice, best, best_total, busy, used, warmth, rounds, seed, blink=0.1):
    """Runs `rounds` rounds from `choice`, which it changes, and copies improvements to `best`.
    `warmth` is the temperature in cost units. Returns the best total."""
    np.random.seed(seed)
    n = d.n
    total = load(d, choice, busy, used)
    rank = np.empty(n, np.int64)
    for x in range(n):
        rank[order[x]] = x
    out = np.empty(n, np.int64)
    old = np.empty(n, np.int64)
    key = np.empty(n)
    for _ in range(rounds):
        # 1. Choose 2 to 9 tasks to take out, starting from one at random.
        size = min(n, 2 + int(np.random.random() ** 2 * 8))
        seed_task = np.random.randint(n)
        if np.random.random() < 0.5:              # prefer a task that costs more than it has to
            for _ in range(6):
                j = np.random.randint(n)
                if (d.cost[choice[j]] - d.cost[d.first[j]] > d.cost[choice[seed_task]] - d.cost[d.first[seed_task]]):
                    seed_task = j
        kind = np.random.randint(4)
        s0, e0 = d.start[choice[seed_task]], d.end[choice[seed_task]]
        for j in range(n):
            o = choice[j]
            far = abs(d.start[o] - s0) + abs(d.end[o] - e0) + 0.0
            if kind == 0:                         # tasks at about the same time
                key[j] = far * (0.5 + np.random.random())
            elif kind == 1:                       # tasks of the same people
                key[j] = (0.0 if _shares_person(d, o, choice[seed_task]) else 1e6) + far * np.random.random()
            elif kind == 2:                       # anything
                key[j] = np.random.random()
            else:                                 # tasks linked by "waits for"
                key[j] = 1e6 + far * np.random.random()
        if kind == 3:
            for e in range(len(d.edge_a)):
                if d.edge_a[e] == seed_task:
                    key[d.edge_b[e]] = np.random.random()
                if d.edge_b[e] == seed_task:
                    key[d.edge_a[e]] = np.random.random()
        key[seed_task] = -1.0
        count = 0
        for _ in range(size):
            j = np.argmin(key)
            key[j] = np.inf
            out[count] = j
            count += 1
        if d.cost[d.first[n] - 1] and count < n:  # the finish task always follows the others
            last = n - 1
            if d.crew[choice[last]] == 0 and d.start[choice[last]] == d.end[choice[last]]:
                there = False
                for x in range(count):
                    there |= out[x] == last
                if not there:
                    out[count] = last
                    count += 1

        # 2. Take them out.
        before = total
        for x in range(count):
            i = out[x]
            old[i] = choice[i]
            put(d, busy, used, choice[i], -1)
            total -= d.cost[choice[i]]
        # 3. Put them back, each in the cheapest free place. The order is mostly the
        #    "waits for" order, shuffled a little.
        shake = 0.0 if np.random.random() < 0.2 else np.random.random() * n
        for x in range(count):
            key[out[x]] = rank[out[x]] + np.random.random() * shake
        for x in range(1, count):                 # insertion sort: the list is very short
            i, y = out[x], x
            while y and key[out[y - 1]] > key[i]:
                out[y] = out[y - 1]
                y -= 1
            out[y] = i
        for x in range(count):
            choice[out[x]] = -1
        placed, limit = 0, before + warmth * -np.log(max(np.random.random(), 1e-12))
        for x in range(count):
            i = out[x]
            ready, due = window(d, choice, i)
            o = cheapest(d, busy, used, i, ready, due, blink)
            if o < 0:
                break
            choice[i] = o
            put(d, busy, used, o, 1)
            total += d.cost[o]
            placed += 1
            if total > limit:
                break
        if placed == count and total <= limit:
            if total < best_total:
                best_total = total
                best[:] = choice
        else:                                     # undo
            for x in range(placed):
                put(d, busy, used, choice[out[x]], -1)
            for x in range(count):
                choice[out[x]] = old[out[x]]
                put(d, busy, used, old[out[x]], 1)
            total = before
    return best_total
