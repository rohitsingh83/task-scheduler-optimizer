"""The solver against brute force, against Google OR-Tools and against the referee."""
import itertools

import numpy as np
import pytest

import benchmark
from conftest import random_scenario
from muhurat import greedy
from muhurat.check import check, kpis
from muhurat.model import Person, Problem, Scenario, Task
from muhurat.options import GOALS, UNIT, Compiled
from muhurat.place import empty
from muhurat.scenarios import SAMPLES, brief, repairs, wedding
from muhurat.search import load
from muhurat.solve import Solver, compile_scenario, solve


def brute_force(s: Scenario, goal, days: int) -> float:
    """The cheapest plan by trying every start hour and every team. Uses only the referee."""
    best = [float("inf")]
    teams = {t.task_id: [c for c in itertools.combinations([p.res_id for p in s.people], len(t.skills))] for t in s.tasks}

    def place(i, plan):
        if plan and kpis(s, plan, goal)["cost"] >= best[0]:
            return                                       # costs only grow as tasks are added
        if i == len(s.tasks):
            best[0] = kpis(s, plan, goal)["cost"]
            return
        t = s.tasks[i]                                   # the tasks are listed in a valid order
        for start in range(days * 24):
            for team in teams[t.task_id]:
                end = start + t.duration_h
                now = plan + [{"task_id": t.task_id, "people": list(team), "start_h": start, "end_h": end, "segments": [[start, end]]}]
                if not check(s, now):
                    place(i + 1, now)

    place(0, [])
    return best[0]


def tiny(seed: int) -> Scenario:
    import random
    r = random.Random(seed)
    people = [Person("p", ["a", "b"], 9, 13, 3, rate=100, overtime_h=r.choice([0, 2]), breaks=[[11, 12]] if seed % 3 == 0 else []),
              Person("q", ["b"], 10, 14, 4, rate=r.choice([50, 200]), days_off=[1] if seed % 4 == 0 else [])]
    tasks = [Task(f"T{i}", r.choice([1, 2, 3]) if i else 1, r.randint(10, 38), r.randint(1, 5),
                  ["a", "b"] if r.random() < 0.2 else [r.choice("ab")], [f"T{i - 1}"] if i and r.random() < 0.4 else [],
                  place=r.choice(["x", "y"])) for i in range(4)]
    return Scenario(tasks, people, slot=60, horizon_days=2, travel={"x|y": 1} if seed % 2 else {})


@pytest.mark.parametrize("seed", range(24))
@pytest.mark.parametrize("goal", ["on_time", "soonest"])
def test_same_answer_as_trying_every_plan(seed, goal):
    s = tiny(seed)
    truth = brute_force(s, GOALS[goal], 2)
    r = solve(s, goal, seconds=10)
    if truth == float("inf"):
        assert r["left_out"]
    else:
        assert r["proved"] and not r["left_out"] and not check(s, r["plan"])
        assert r["cost"] == pytest.approx(truth)


@pytest.mark.parametrize("seed", range(6, 18))
def test_same_answer_as_ortools(seed, monkeypatch):
    monkeypatch.setattr(benchmark, "SECONDS", 20)
    s = benchmark.problem(seed, 12, 3)
    r = solve(s, seconds=20)
    cost, _, proved, _ = benchmark.cpsat(s, compile_scenario(s, GOALS["on_time"]).days, False)
    assert proved and r["proved"]
    assert benchmark.lateness(s, r["plan"]) == cost == r["cost"] / 200


@pytest.mark.parametrize("seed", range(30))
def test_every_plan_obeys_every_rule(seed):
    s = random_scenario(seed, 6 + seed * 2, 2 + seed // 5)
    goal = list(GOALS)[seed % 3]
    r = Solver(s, goal, "best", 0.4).run().result()
    assert check(s, r["plan"]) == [] and check(s, r["greedy"]["plan"]) == []
    assert len(r["plan"]) + len(r["left_out"]) == len(s.tasks)
    if not r["left_out"]:
        paid = kpis(s, r["plan"], GOALS[goal])["cost"]
        spare = r["kpis"]["overtime_h"] * 60 / s.slot               # 1 rupee for each unpaid slot of overtime
        assert paid - 1e-6 <= r["cost"] <= paid + spare + 1e-6
        assert r["bound"] is None or r["bound"] <= r["cost"] + 1e-6
        if not r["greedy"]["left_out"]:
            assert r["cost"] <= r["greedy"]["cost"] + spare + 1e-6


@pytest.mark.parametrize("seed", range(8))
def test_the_bound_never_passes_a_real_plan(seed):
    s = benchmark.problem(seed + 40, 25, 4)
    long = Solver(s, "on_time", "search", 1.0).run().result()
    short = Solver(s, "on_time", "best", 0.5, seed=seed).run()
    assert short.bound / UNIT <= long["cost"] + 1e-6


@pytest.mark.parametrize("name, cost", [("wedding", 19450), ("brief", 3400), ("repairs", 5872.5)])
def test_known_answers(name, cost):
    r = solve(SAMPLES[name](), seconds=40)
    assert r["proved"] and r["cost"] == cost


def test_trace_is_a_race_that_closes():
    r = solve(wedding(), seconds=30)
    costs = [p["cost"] for p in r["trace"]]
    bounds = [p["bound"] for p in r["trace"] if p["bound"]]
    assert costs == sorted(costs, reverse=True) and bounds == sorted(bounds)
    assert costs[-1] == bounds[-1] == r["cost"]


def test_greedy_total_matches_its_board():
    c = compile_scenario(repairs(), GOALS["on_time"])
    for total, choice in greedy.solve(c)[0].values():
        assert load(c.data, choice, *empty(c.data)) == total


def test_options_are_complete_and_sorted():
    c = Compiled(brief(), GOALS["on_time"], 3)
    d = c.data
    for i in range(d.n):
        costs = d.cost[d.first[i]:d.first[i + 1]]
        assert (np.diff(costs) >= 0).all()
    starts = {int(d.start[o]) for o in range(d.first[3], d.first[4] - 1)}
    assert starts == {9, 33, 57}                         # T4 takes 8 hours and R1 works from 9 to 17


def test_what_cannot_fit_is_left_out_with_all_that_waits():
    s = Scenario([Task("A", 9, 40, 3, ["x"]), Task("B", 1, 40, 3, ["x"], ["A"]), Task("C", 1, 40, 3, ["x"])],
                 [Person("p", ["x"], 9, 17)], horizon_days=2)
    r = solve(s, seconds=5)
    assert sorted(r["left_out"]) == ["A", "B"] and [t["task_id"] for t in r["plan"]] == ["C"] and r["proved"]


def test_a_task_without_people_needs_no_one():
    s = Scenario([Task("dry", 5, 10, 3), Task("paint", 1, 30, 3, ["x"], ["dry"])], [Person("p", ["x"], 9, 17)])
    r = solve(s, seconds=5)
    assert r["plan"][0]["start_h"] == 0 and r["plan"][1]["start_h"] == 9


def test_fixed_tasks_stay():
    s = wedding()
    s.tasks[7].pin_start_h = 33.0
    r = solve(s, seconds=2)
    assert next(x for x in r["plan"] if x["task_id"] == s.tasks[7].task_id)["start_h"] == 33 and not check(s, r["plan"])


def test_crash_in_an_engine_is_reported(monkeypatch):
    solver = Solver(brief(), seconds=2)
    monkeypatch.setattr(solver, "_exact", lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        solver.run()


def test_wrong_names():
    with pytest.raises(Problem):
        Solver(brief(), engine="magic")
    with pytest.raises(Problem):
        Solver(brief(), "fastest")
