"""Branch and bound: search every plan, but skip whole groups that cannot win.

A node of the search tree is a list of options still allowed for each task. At a node:
  1. Remove options that break "waits for" or clash with a task that has only one option left.
  2. Adjust the prices (prices.py) for a lower bound on every plan under this node.
  3. If the bound is not below the best plan known, drop the node with everything under it.
  4. Drop single options whose extra price alone would lift the bound that high.
  5. Otherwise split one task's options into two halves and look at both, the likelier one first.
When no node is left, the best plan known is proved to be the best possible.
"""
from collections import namedtuple

import numpy as np

from .jit import fast
from .place import fits, put
from .prices import adjust, ask, calm, copy, scratch, zero

# state: [0] nodes looked at, [1] open nodes on the stack, [2] used cells of the stack,
#        [3] best total, [4] 1 if the stack overflowed, so nothing can be proved
Tree = namedtuple("Tree", "prices keep room firsts begins bounds state best busy used visits work")

ROOM = 6_000_000
DEPTH = 4000


def start(d, prices, upper, choice) -> Tree:
    count = len(d.cost)
    t = Tree(prices=prices, keep=zero(d), room=np.empty(ROOM, np.int32), firsts=np.zeros((DEPTH, d.n + 1), np.int64),
             begins=np.zeros(DEPTH, np.int64), bounds=np.zeros(DEPTH), state=np.zeros(5, np.int64),
             best=choice.copy(), busy=np.zeros((d.people, d.horizon), np.int64), used=np.zeros_like(d.cap),
             visits=np.zeros(count), work=scratch(d, count))
    t.room[:count] = np.arange(count)
    t.firsts[0] = d.first
    t.bounds[0] = -np.inf
    t.state[1], t.state[2], t.state[3] = 1, count, upper
    return t


@fast
def _filter(d, first, active, busy, used):
    """Step 1. Shrinks the lists in place until nothing changes. False if a task has no option."""
    n = d.n
    changed = True
    lo, hi = np.empty(n, np.int64), np.empty(n, np.int64)
    while changed:
        changed = False
        for i in range(n):                         # earliest end and latest start of each task
            lo[i], hi[i] = d.horizon + 1, -1
            for x in range(first[i], first[i + 1]):
                lo[i] = min(lo[i], d.end[active[x]])
                hi[i] = max(hi[i], d.start[active[x]])
        busy[:] = 0
        used[:] = 0
        for i in range(n):
            if first[i + 1] - first[i] == 1:
                if not fits(d, busy, used, active[first[i]]):
                    return False
                put(d, busy, used, active[first[i]], 1)
        write, begin = 0, 0
        for i in range(n):
            ready, due = 0, d.horizon
            for x in range(d.in_first[i], d.in_first[i + 1]):
                ready = max(ready, lo[d.edge_a[d.in_edge[x]]])
            for x in range(d.out_first[i], d.out_first[i + 1]):
                due = min(due, hi[d.edge_b[d.out_edge[x]]])
            stop, single = first[i + 1], first[i + 1] - begin == 1
            kept = write
            for x in range(begin, stop):
                o = active[x]
                if d.start[o] >= ready and d.end[o] <= due and (single or fits(d, busy, used, o)):
                    active[write] = o
                    write += 1
            if write == kept:
                return False
            changed |= write - kept < stop - begin
            begin = stop
            first[i] = kept
        first[n] = write
    return True


@fast
def _is_plan(d, pick, busy, used):
    """Do the picks happen to be a real plan?"""
    for e in range(len(d.edge_a)):
        if d.end[pick[d.edge_a[e]]] > d.start[pick[d.edge_b[e]]]:
            return False
    busy[:] = 0
    used[:] = 0
    for i in range(d.n):
        if not fits(d, busy, used, pick[i]):
            return False
        put(d, busy, used, pick[i], 1)
    return True


@fast
def explore(d, t, step, nodes, rounds):
    """Looks at up to `nodes` nodes. Call again until state[1] is 0."""
    state, n = t.state, d.n
    reduced, pick, crew_sum, before_sum, after_sum = t.work
    p, keep = t.prices, t.keep
    crew_visits = np.zeros(d.open.shape[0])
    for _ in range(nodes):
        if state[1] == 0:
            return
        # Take the newest node off the stack.
        top = state[1] - 1
        begin = t.begins[top]
        first = t.firsts[top].copy()
        active = t.room[begin:begin + first[n]].copy()
        node_bound = t.bounds[top]
        state[1], state[2] = top, begin
        state[0] += 1
        if node_bound > state[3] - step + 1e-3 or not _filter(d, first, active, t.busy, t.used):
            continue

        visits = t.visits
        best_bound, scale, stuck, dead = -1e30, 0.6, 0, False
        for o in active[:first[n]]:
            visits[o] = 0.0
        calm(p)
        limit = rounds * 12 if state[0] == 1 else rounds
        for r in range(limit):
            bound = ask(d, p, first, active, reduced, pick, crew_sum, before_sum, after_sum)
            goal = state[3] - step + 1e-3          # a better plan costs at most this
            if bound > goal:
                dead = True
                break
            for i in range(n):
                visits[pick[i]] = visits[pick[i]] + 1.0 + 0.1 * r
            if bound > best_bound + 1e-6 * abs(best_bound):
                better = bound - best_bound
                best_bound, stuck = bound, 0
                copy(keep, p)
                # Drop options that cannot be part of a better plan.
                write, begin_i, cut = 0, 0, 0
                for i in range(n):
                    low = np.inf
                    for x in range(begin_i, first[i + 1]):
                        low = min(low, reduced[x])
                    kept = write
                    for x in range(begin_i, first[i + 1]):
                        if bound + reduced[x] - low <= goal:
                            active[write] = active[x]
                            write += 1
                        else:
                            cut += 1
                    begin_i = first[i + 1]
                    first[i] = kept
                first[n] = write
                if cut and not _filter(d, first, active, t.busy, t.used):
                    dead = True
                    break
                if cut or better > 1.0:
                    if r % 5 == 0 and _is_plan(d, pick, t.busy, t.used):
                        total = 0
                        for i in range(n):
                            total += d.cost[pick[i]]
                        if total < state[3]:
                            state[3] = total
                            t.best[:] = pick
            else:
                stuck += 1
                if stuck >= 8:
                    scale *= 0.6
                    stuck = 0
                    if scale < 0.01:
                        break
            if not adjust(d, p, pick, max(state[3] - bound, 1.0), scale, 0.5):
                break
        node_bound = max(node_bound, best_bound)
        if not dead:
            if _is_plan(d, pick, t.busy, t.used):
                total = 0
                for i in range(n):
                    total += d.cost[pick[i]]
                if total < state[3]:
                    state[3] = total
                    t.best[:] = pick
            dead = node_bound > state[3] - step + 1e-3
        copy(p, keep)
        if dead:
            continue

        # Split the task whose picks moved about the most: by crew if several crews were picked,
        # otherwise by start time.
        task, most, by_crew = -1, -1.0, False
        for i in range(n):
            a, b = first[i], first[i + 1]
            if b - a < 2:
                continue
            whole = mean = 0.0
            for x in range(a, b):
                crew_visits[d.crew[active[x]]] = 0.0
            for x in range(a, b):
                v = visits[active[x]]
                whole += v
                mean += v * d.start[active[x]]
                crew_visits[d.crew[active[x]]] += v
            value, crews = 0.0, 0.0
            if whole > 0:
                mean /= whole
                for x in range(a, b):
                    value += visits[active[x]] * abs(d.start[active[x]] - mean)
                    crews = max(crews, crew_visits[d.crew[active[x]]])
                value = min(1.0, value / whole / 4)
                crews = 1 - crews / whole
            if max(value, crews) > most:
                task, most, by_crew = i, max(value, crews), crews >= value and crews > 0
        if task < 0:
            continue                               # every task has one option: judged above
        a, b = first[task], first[task + 1]
        whole = mean = 0.0
        fav = active[a]
        for x in range(a, b):
            v = visits[active[x]]
            whole += v
            mean += v * d.start[active[x]]
            if v > visits[fav]:
                fav = active[x]
        mean = mean / whole if whole > 0 else float(d.start[fav])
        early = same = 0
        for x in range(a, b):
            early += d.start[active[x]] <= mean
            same += d.crew[active[x]] == d.crew[fav]
        if by_crew and same < b - a:
            rule = 1
        elif 0 < early < b - a:
            rule = 0
        else:
            rule = 1 if same < b - a else 2
        likely_left = d.start[fav] <= mean if rule == 0 else True
        for turn in range(2):                      # the likelier half is pushed last, so it is next
            want = likely_left if turn == 1 else not likely_left
            top, begin = state[1], state[2]
            if top >= DEPTH or begin + first[n] > ROOM:
                state[4] = 1
                continue
            write = begin
            for i in range(n):
                t.firsts[top, i] = write - begin
                for x in range(first[i], first[i + 1]):
                    o = active[x]
                    if i == task:
                        if rule == 0:
                            left = d.start[o] <= mean
                        elif rule == 1:
                            left = d.crew[o] == d.crew[fav]
                        else:
                            left = o == fav
                        if left != want:
                            continue
                    t.room[write] = o
                    write += 1
            t.firsts[top, n] = write - begin
            t.begins[top], t.bounds[top] = begin, node_bound
            state[1], state[2] = top + 1, write
