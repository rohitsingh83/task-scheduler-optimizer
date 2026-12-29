"""The baseline: take tasks in some order and give each the cheapest place that is still free.

The order decides everything, so several rules are tried. Each is a topological order in which a
heap picks the next task among those that are free to go.
"""
import numpy as np

from .graph import heads_and_tails, topological_order
from .jit import fast
from .place import cheapest, empty, put, window


@fast
def place_in_order(d, order, busy, used, choice):
    """Fills `choice` and returns the total cost. Greedy: a task never moves once it is placed."""
    total = 0
    for i in order:
        ready, due = window(d, choice, i)
        o = cheapest(d, busy, used, i, ready, due)
        choice[i] = o
        total += d.cost[o]
        put(d, busy, used, o, 1)
    return total


def run(d, order):
    busy, used = empty(d)
    choice = np.full(d.n, -1, np.int64)
    total = place_in_order(d, np.array(order, np.int64), busy, used, choice)
    return int(total), choice


def rules(c) -> dict[str, list[int]]:
    """The orders to try. Slack is how long a task can wait before something becomes late."""
    d, n = c.data, c.data.n
    tasks = c.s.tasks
    size = [round(t.duration_h * c.per_hour) for t in tasks] + [0] * c.has_finish
    due = [round(t.deadline_h * c.per_hour) for t in tasks] + [d.horizon] * c.has_finish
    weight = [t.priority for t in tasks] + [0] * c.has_finish
    _, tail = heads_and_tails(n, c.edges, size)
    limit = list(due)                        # the latest end that keeps everything after it on time
    after = [[] for _ in range(n)]
    for a, b in c.edges:
        after[a].append(b)
    for i in reversed(c.order):
        for j in after[i]:
            limit[i] = min(limit[i], limit[j] - size[j])
    keys = {
        "priority": lambda i: (-weight[i], due[i]),
        "deadline": lambda i: (due[i], -weight[i]),
        "least slack": lambda i: (limit[i] - size[i], -weight[i]),
        "longest path": lambda i: (-(size[i] + tail[i]), due[i]),
        "short and important": lambda i: (size[i] / max(weight[i], 0.5), due[i]),
    }
    return {name: topological_order(n, c.edges, key) for name, key in keys.items()}


def solve(c) -> tuple[dict, str]:
    """A plan for every rule as {rule: (cost, options)}, and the name of the best rule."""
    plans = {name: run(c.data, order) for name, order in rules(c).items()}
    return plans, min(plans, key=lambda name: plans[name][0])
