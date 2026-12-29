"""The data structures, the input files and the referee itself."""
import heapq
import random

import pytest

from conftest import random_scenario
from muhurat.check import check
from muhurat.graph import find_cycle, heads_and_tails, topological_order
from muhurat.heap import Heap
from muhurat.model import Person, Problem, Scenario, Task, read_people, read_tasks, validate, write_people, write_tasks
from muhurat.scenarios import SAMPLES, brief


@pytest.mark.parametrize("seed", range(20))
def test_heap_matches_heapq(seed):
    r = random.Random(seed)
    mine, theirs = Heap(range(9, 0, -1)), list(range(1, 10))
    for _ in range(500):
        if theirs and r.random() < 0.45:
            assert mine.pop() == heapq.heappop(theirs)
        else:
            x = r.randint(0, 50)
            mine.push(x)
            heapq.heappush(theirs, x)
        assert len(mine) == len(theirs)


def random_links(r, n):
    names = list(range(n))
    r.shuffle(names)
    return [(names[a], names[b]) for b in range(n) for a in range(b) if r.random() < 0.2]


@pytest.mark.parametrize("seed", range(20))
def test_topological_order(seed):
    r = random.Random(seed)
    links = random_links(r, 15)
    order = topological_order(15, links)
    assert sorted(order) == list(range(15))
    assert all(order.index(a) < order.index(b) for a, b in links)
    assert find_cycle(15, links) == []


@pytest.mark.parametrize("seed", range(20))
def test_circles_are_found(seed):
    r = random.Random(seed)
    links = random_links(r, 12)
    ring = r.sample(range(12), r.randint(1, 5))
    links += list(zip(ring, ring[1:] + ring[:1]))
    found = find_cycle(12, links)
    assert found and all((a, b) in links for a, b in zip(found, found[1:] + found[:1]))
    assert len(topological_order(12, links)) < 12


def test_longest_paths():
    head, tail = heads_and_tails(4, [(0, 1), (0, 2), (1, 3), (2, 3)], [2, 5, 1, 4])
    assert head == [0, 2, 2, 7]
    assert tail == [9, 4, 4, 0]


def test_the_files_of_the_brief():
    s = brief()
    assert [t.task_id for t in s.tasks] == ["T1", "T2", "T3", "T4"]
    assert s.tasks[1].depends_on == ["T1"] and s.people[0].skills == ["backend", "qa"]


@pytest.mark.parametrize("name", SAMPLES)
def test_csv_round_trip(name):
    s = SAMPLES[name]()
    tasks, people = read_tasks(write_tasks(s.tasks)), read_people(write_people(s.people))
    assert tasks == s.tasks
    assert people == s.people
    assert Scenario.from_dict(s.to_dict()) == s


@pytest.mark.parametrize("text, words", [
    ("task_id,duration_h\nA,1\n", "deadline_h"),
    ("task_id,duration_h,deadline_h\nA,long,3\n", "Line 2"),
    ("task_id,duration_h,deadline_h\nA,nan,3\n", "usable"),
])
def test_bad_files_say_what_is_wrong(text, words):
    with pytest.raises(Problem, match=words):
        read_tasks(text)


ANN = Person("ann", ["x"], 9, 17)


@pytest.mark.parametrize("tasks, words", [
    ([], "at least one task"),
    ([Task("A", 1, 9, 3, ["y"])], "nobody has it"),
    ([Task("A", 1, 9, 3, ["x"], ["B"])], "no task B"),
    ([Task("A", 1, 9, 3, ["x"], ["B"]), Task("B", 1, 9, 3, ["x"], ["A"])], "circle"),
    ([Task("A", 1, 9), Task("A", 1, 9)], "use the id A"),
    ([Task("A", 0, 9)], "more than 0"),
    ([Task("A", 0.3, 9)], "multiple"),
    ([Task("A", 1, 9, 6)], "priority"),
    ([Task("A", 1, 9, pin_people=["bob"])], "no such person"),
    ([Task(f"T{i}", 1, 9) for i in range(121)], "limit"),
])
def test_bad_scenarios_say_what_is_wrong(tasks, words):
    with pytest.raises(Problem, match=words):
        validate(Scenario(tasks, [ANN]))


def row(task, start, end, people=("ann",), segments=None):
    return {"task_id": task, "people": list(people), "start_h": start, "end_h": end, "segments": segments or [[start, end]]}


@pytest.mark.parametrize("plan, words", [
    ([row("A", 9, 11), row("B", 10, 12)], "at the same time"),
    ([row("A", 8, 10)], "not at work"),
    ([row("B", 9, 11)], "is not"),
    ([row("A", 11, 13), row("B", 9, 11)], "before"),
    ([row("A", 9, 10)], "add up"),
    ([row("A", 9, 12, segments=[[9, 10], [11, 12]])], "interrupted"),
    ([row("A", 12, 14)], "break"),
    ([row("A", 9, 11), row("B", 11, 13)], "cannot get from"),
    ([row("A", 9, 11), row("C", 14, 19)], "hours on day"),
    ([row("A", 9, 11, ["bob"])], "skills"),
])
def test_the_referee_catches_each_broken_rule(plan, words):
    s = Scenario([Task("A", 2, 20, 3, ["x"], place="p"), Task("B", 2, 20, 3, ["x"], ["A"], place="q"), Task("C", 5, 20, 3, ["x"])],
                 [Person("ann", ["x"], 9, 19, 6, breaks=[[13, 14]]), Person("bob", ["y"], 9, 19)], travel={"p|q": 1})
    assert any(words in e for e in check(s, plan)), check(s, plan)


def test_random_scenarios_are_reproducible():
    assert random_scenario(3, 10, 3) == random_scenario(3, 10, 3)
