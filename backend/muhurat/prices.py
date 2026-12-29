"""Prices for hours: a proof of how good a plan could possibly be.

Suppose every hour of every person has a price. Each task then picks the option that is cheapest
including the prices, without looking at the other tasks. That is easy to compute. Two tasks may
now want the same hour, which a real plan forbids, so the picks cost no more than the best real
plan does. This gives a lower bound, for any prices of 0 or more:

    bound = sum of the cheapest picks  -  sum of all prices

Then the market moves. Hours wanted twice become dearer, unwanted hours become cheaper, and the
bound climbs. This is Lagrangian relaxation with the subgradient method. The final prices also
say something useful: an expensive hour is a bottleneck.

Travel is priced too. If a person works at place X in one slot, they cannot work at another place
before the way from X to the nearest other place is over. That is one more thing which only one
task can have: X now, or somewhere else a little later. The same holds for arriving at X.

"B waits for A" is priced the same way. The link is a baton: A holds it from the beginning until
A ends, and B holds it from B's start until the horizon. Holding it at the same time is a clash.
"""
from collections import namedtuple

import numpy as np

from .jit import fast

Prices = namedtuple("Prices", "hour baton daily way hour_dir baton_dir daily_dir way_dir")


def zero(d) -> Prices:
    hour, baton = np.zeros((d.people, d.horizon)), np.zeros((max(1, len(d.edge_a)), d.horizon))
    daily = np.zeros(d.cap.shape)
    way = np.zeros((d.people, len(d.nearest), 2, d.horizon))        # 0 leaving, 1 arriving
    return Prices(hour, baton, daily, way, hour * 0, baton * 0, daily * 0, way * 0)


@fast
def copy(a, b):
    """Copies the prices of b into a."""
    a.hour[:] = b.hour
    a.baton[:] = b.baton
    a.daily[:] = b.daily
    a.way[:] = b.way


@fast
def calm(p):
    """Forgets the direction in which the prices were moving."""
    p.hour_dir[:] = 0
    p.baton_dir[:] = 0
    p.daily_dir[:] = 0
    p.way_dir[:] = 0


@fast
def _add_way(d, p, k, row):
    """Adds to `row` what crew k pays in each slot for blocking the way between places."""
    here = d.crew_place[k]
    for x in range(d.crew_first[k], d.crew_first[k + 1]):
        q = d.crew_people[x]
        for there in range(len(d.nearest)):
            gap = d.nearest[there]
            if gap == 0 or (there != here and d.distance[here, there] == 0):
                continue
            now = 0 if there == here else 1
            prices_now, prices_ago = p.way[q, there, now], p.way[q, there, 1 - now]
            for at in range(d.horizon):
                row[at] += prices_now[at]
                if at >= gap:
                    row[at] += prices_ago[at - gap]


@fast
def ask(d, p, first, active, reduced, pick, crew_sum, before_sum, after_sum):
    """Lets every task pick. Fills `reduced` (cost including prices) for each active option and
    `pick` for each task, and returns the bound."""
    H = d.horizon
    # Running sums make the price of any stretch of time a single subtraction.
    row = np.empty(H)
    for k in range(d.open.shape[0]):
        crew_sum[k, 0] = 0.0
        row[:] = 0.0
        if len(d.nearest):
            _add_way(d, p, k, row)
        a, b = d.crew_first[k], d.crew_first[k + 1]
        for at in range(H):
            price = 0.0
            if d.open[k, at]:
                price = row[at]
                for x in range(a, b):
                    q = d.crew_people[x]
                    price += p.hour[q, at] + p.daily[q, d.day[at]]
            crew_sum[k, at + 1] = crew_sum[k, at] + price
    before_sum[:] = 0.0
    after_sum[:] = 0.0
    paid = 0.0
    for e in range(len(d.edge_a)):
        a, b = d.edge_a[e], d.edge_b[e]
        run = 0.0
        for at in range(H):
            run += p.baton[e, at]
            before_sum[a, at + 1] += run
        paid += run
        run = 0.0
        for at in range(H - 1, -1, -1):
            run += p.baton[e, at]
            after_sum[b, at] += run
    for q in range(d.people):
        for at in range(H):
            paid += p.hour[q, at]
        for day in range(d.cap.shape[1]):
            paid += p.daily[q, day] * d.cap[q, day]
    bound = -paid - p.way.sum()
    for i in range(d.n):
        low, best = np.inf, -1
        for x in range(first[i], first[i + 1]):
            o = active[x]
            k, s, e = d.crew[o], d.start[o], d.end[o]
            r = d.cost[o] + crew_sum[k, e] - crew_sum[k, s] + before_sum[i, e] + after_sum[i, s]
            reduced[x] = r
            if r < low:
                low, best = r, o
        pick[i] = best
        bound += low
    return bound


@fast
def adjust(d, p, pick, need, step_scale, memory):
    """Moves the prices. `need` is the distance to the best known plan."""
    H = d.horizon
    hour, baton, daily, way = p.hour_dir, p.baton_dir, p.daily_dir, p.way_dir
    hour *= memory
    baton *= memory
    daily *= memory
    way *= memory
    hour -= 1.0                                    # everything is on sale...
    baton -= 1.0
    daily -= 1.0 * d.cap
    way -= 1.0
    for i in range(d.n):                           # ...and the picks buy
        o = pick[i]
        k = d.crew[o]
        for x in range(d.crew_first[k], d.crew_first[k + 1]):
            q = d.crew_people[x]
            for at in range(d.start[o], d.end[o]):
                if d.open[k, at]:
                    hour[q, at] += 1.0
                    daily[q, d.day[at]] += 1.0
                    for there in range(len(d.nearest)):
                        gap, here = d.nearest[there], d.crew_place[k]
                        if gap and (there == here or d.distance[here, there]):
                            now = 0 if there == here else 1
                            way[q, there, now, at] += 1.0
                            if at >= gap:
                                way[q, there, 1 - now, at - gap] += 1.0
    for e in range(len(d.edge_a)):
        for at in range(d.end[pick[d.edge_a[e]]]):
            baton[e, at] += 1.0
        for at in range(d.start[pick[d.edge_b[e]]], H):
            baton[e, at] += 1.0
    norm = 0.0
    for price, move in ((p.hour, hour), (p.baton, baton)):
        for r in range(price.shape[0]):
            for at in range(H):
                if price[r, at] == 0.0 and move[r, at] < 0:
                    move[r, at] = 0.0
                norm += move[r, at] ** 2
    for q in range(d.people):
        for day in range(d.cap.shape[1]):
            if not d.capped[q] or (p.daily[q, day] == 0.0 and daily[q, day] < 0):
                daily[q, day] = 0.0
            norm += daily[q, day] ** 2
    way_flat, way_move = p.way.ravel(), way.ravel()
    for x in range(len(way_flat)):
        if way_flat[x] == 0.0 and way_move[x] < 0:
            way_move[x] = 0.0
        norm += way_move[x] ** 2
    if norm < 1e-9:
        return False
    step = step_scale * need / norm
    for price, move in ((p.hour, hour), (p.baton, baton)):
        for r in range(price.shape[0]):
            for at in range(H):
                price[r, at] = max(0.0, price[r, at] + step * move[r, at])
    for x in range(len(way_flat)):
        way_flat[x] = max(0.0, way_flat[x] + step * way_move[x])
    for q in range(d.people):
        for day in range(d.cap.shape[1]):
            p.daily[q, day] = max(0.0, p.daily[q, day] + step * daily[q, day])
    return True


def scratch(d, count):
    return (np.empty(count), np.empty(d.n, np.int64), np.empty((d.open.shape[0], d.horizon + 1)),
            np.empty((d.n, d.horizon + 1)), np.empty((d.n, d.horizon + 1)))


@fast
def climb(d, p, first, active, upper, rounds, state, keep, mean_start, reduced, pick, crew_sum, before_sum, after_sum):
    """Runs `rounds` rounds of pricing. `keep` holds the prices of the best bound so far.
    state = [best bound, step scale, rounds without progress]."""
    for _ in range(rounds):
        bound = ask(d, p, first, active, reduced, pick, crew_sum, before_sum, after_sum)
        for i in range(d.n):                       # a running average of where tasks want to be
            mean_start[i] += 0.05 * (d.start[pick[i]] - mean_start[i])
        if bound > state[0] + 1e-7 * abs(state[0]):
            state[0], state[2] = bound, 0.0
            copy(keep, p)
        else:
            state[2] += 1.0
            if state[2] >= 20:                     # stuck: go back to the best prices, smaller steps
                state[1] *= 0.7
                state[2] = 0.0
                copy(p, keep)
                calm(p)
                continue
        need = max(upper - bound, 1e-6 * abs(upper) + 1.0)
        if not adjust(d, p, pick, need, state[1], 0.6):
            break
