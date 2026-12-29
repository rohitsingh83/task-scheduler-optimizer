"""The board: who is busy in which slot. Placing, removing and testing one option."""
import numpy as np

from .jit import fast


def empty(d):
    """`busy[person, slot]` is the task number plus 1, or 0 when free. `used` counts slots a day."""
    return np.zeros((d.people, d.horizon), np.int64), np.zeros_like(d.cap)


@fast
def fits(d, busy, used, o):
    """Can option o be added to the board? Checks double booking, hours a day and travel."""
    k, start, end = d.crew[o], d.start[o], d.end[o]
    here = d.place[d.task[o]]
    for x in range(d.crew_first[k], d.crew_first[k + 1]):
        q = d.crew_people[x]
        today, count = -1, 0
        for at in range(start, end):
            if not d.open[k, at]:
                continue
            if busy[q, at]:
                return False
            if d.capped[q]:
                if d.day[at] != today:
                    today, count = d.day[at], used[q, d.day[at]]
                count += 1
                if count > d.cap[q, today]:
                    return False
            if d.reach:                                 # is there time to travel at both ends?
                for gap in range(1, d.reach + 1):
                    if at >= gap and busy[q, at - gap]:
                        if d.distance[here, d.place[busy[q, at - gap] - 1]] >= gap:
                            return False
                    if at + gap < d.horizon and busy[q, at + gap]:
                        if d.distance[here, d.place[busy[q, at + gap] - 1]] >= gap:
                            return False
    return True


@fast
def put(d, busy, used, o, sign):
    """Adds option o to the board (sign 1) or takes it off (sign -1)."""
    k = d.crew[o]
    mark = d.task[o] + 1 if sign > 0 else 0
    for x in range(d.crew_first[k], d.crew_first[k + 1]):
        q = d.crew_people[x]
        for at in range(d.start[o], d.end[o]):
            if d.open[k, at]:
                busy[q, at] = mark
                used[q, d.day[at]] += sign


@fast
def cheapest(d, busy, used, i, ready, due, blink=0.0):
    """The cheapest option of task i that starts at `ready` or later and ends by `due`.
    Options are sorted by cost, so the first one that fits is the answer. -1 if none does.
    With `blink`, a good option is sometimes overlooked on purpose, so that searches differ."""
    spare = -1
    for o in range(d.first[i], d.first[i + 1]):
        if d.start[o] >= ready and d.end[o] <= due and fits(d, busy, used, o):
            if blink > 0.0 and np.random.random() < blink:
                if spare < 0:
                    spare = o
                continue
            return o
    return spare


@fast
def window(d, choice, i):
    """Between the last end of the tasks i waits for and the first start of those waiting for i."""
    ready, due = 0, d.horizon
    for x in range(d.in_first[i], d.in_first[i + 1]):
        o = choice[d.edge_a[d.in_edge[x]]]
        if o >= 0 and d.end[o] > ready:
            ready = d.end[o]
    for x in range(d.out_first[i], d.out_first[i + 1]):
        o = choice[d.edge_b[d.out_edge[x]]]
        if o >= 0 and d.start[o] < due:
            due = d.start[o]
    return ready, due
