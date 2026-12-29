"""The "waits for" links as a directed graph: order, circles and the longest path."""
from __future__ import annotations

from .heap import Heap


def neighbours(n: int, edges) -> tuple[list[list[int]], list[list[int]]]:
    after, before = [[] for _ in range(n)], [[] for _ in range(n)]
    for a, b in edges:
        after[a].append(b)
        before[b].append(a)
    return after, before


def topological_order(n: int, edges, key=lambda i: i) -> list[int]:
    """Kahn's algorithm with a heap: among the tasks that are free to go, the smallest key
    goes first. O((n + m) log n). Shorter than n if there is a circle."""
    after, before = neighbours(n, edges)
    waiting = [len(b) for b in before]
    ready = Heap((key(i), i) for i in range(n) if waiting[i] == 0)
    order = []
    while len(ready):
        _, i = ready.pop()
        order.append(i)
        for j in after[i]:
            waiting[j] -= 1
            if waiting[j] == 0:
                ready.push((key(j), j))
    return order


def find_cycle(n: int, edges) -> list[int]:
    """The tasks of one circle, in order, or an empty list. Depth-first search with colours:
    0 new, 1 on the current path, 2 finished. Meeting a 1 again closes a circle."""
    after, _ = neighbours(n, edges)
    colour = [0] * n
    for root in range(n):
        if colour[root]:
            continue
        path, todo = [root], [iter(after[root])]
        colour[root] = 1
        while path:
            for j in todo[-1]:
                if colour[j] == 1:
                    return path[path.index(j):]
                if colour[j] == 0:
                    colour[j] = 1
                    path.append(j)
                    todo.append(iter(after[j]))
                    break
            else:
                colour[path.pop()] = 2
                todo.pop()
    return []


def heads_and_tails(n: int, edges, length, release=None) -> tuple[list[int], list[int]]:
    """Longest paths in one pass over the topological order. `head[i]` is the earliest that i
    could start with unlimited people, `tail[i]` the least work left after i ends."""
    after, before = neighbours(n, edges)
    order = topological_order(n, edges)
    head = list(release or [0] * n)
    tail = [0] * n
    for i in order:
        for j in before[i]:
            head[i] = max(head[i], head[j] + length[j])
    for i in reversed(order):
        for j in after[i]:
            tail[i] = max(tail[i], tail[j] + length[j])
    return head, tail
