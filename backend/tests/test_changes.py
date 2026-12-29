"""What-if changes, moving the clock on, risk, reasons, exports, the lab and the command line."""
import csv
import io
import sys

import pytest

from conftest import random_scenario
from muhurat import explain, export, lab, whatif
from muhurat.__main__ import main
from muhurat.check import check
from muhurat.model import Person, Problem, Scenario, Task
from muhurat.options import GOALS, Goal
from muhurat.scenarios import SAMPLES, sprint, wedding
from muhurat.simulate import play, risk
from muhurat.solve import Solver, solve


@pytest.fixture(scope="module")
def plan():
    return solve(wedding(), seconds=20)


def test_a_change_moves_as_little_as_possible(plan):
    s = whatif.apply(wedding(), [{"type": "away", "person": "kiran", "day": 1}])
    free = solve(s, seconds=3)
    goal = Goal(late=200, moved=100)
    calm = Solver(s, goal, seconds=3, previous=plan["plan"]).run().result()
    assert not check(s, calm["plan"]) and not calm["left_out"]
    assert not any("kiran" in r["people"] and 24 <= r["start_h"] < 48 for r in calm["plan"])
    old = {r["task_id"]: r for r in plan["plan"]}
    differs = lambda p: sum((old[r["task_id"]]["start_h"], sorted(old[r["task_id"]]["people"])) != (r["start_h"], sorted(r["people"])) for r in p["plan"])
    assert differs(calm) == calm["kpis"]["moved"] <= differs(free)


def test_no_change_moves_nothing(plan):
    again = Solver(wedding(), Goal(late=200, moved=100), seconds=5, previous=plan["plan"]).run().result()
    assert again["kpis"]["moved"] == 0 and again["cost"] == plan["cost"]


@pytest.mark.parametrize("change, look", [
    ({"type": "hours", "person": "ravi", "start_h": 6, "end_h": 22}, lambda s: s.people[1].shift_end_h == 22 and s.people[1].max_hours_per_day >= 16),
    ({"type": "hours", "person": "ravi", "day": 1, "start_h": 6, "end_h": 9}, lambda s: s.people[1].days == {1: [6, 9]}),
    ({"type": "add_person", "person": {"res_id": "new", "skills": ["drive"], "shift_start_h": 9, "shift_end_h": 17}}, lambda s: len(s.people) == 12),
    ({"type": "add_task", "task": {"task_id": "new", "duration_h": 1, "deadline_h": 20, "skills": ["drive"]}}, lambda s: len(s.tasks) == 35),
    ({"type": "deadline", "task": "phera", "deadline_h": 70}, lambda s: s.tasks[-1].deadline_h == 70),
    ({"type": "duration", "task": "phera", "duration_h": 1}, lambda s: s.tasks[-1].duration_h == 1),
    ({"type": "pin", "task": "list", "start_h": 9, "people": None}, lambda s: s.tasks[0].pin_start_h == 9),
])
def test_changes(change, look):
    before = wedding()
    assert look(whatif.apply(before, [change]))
    assert before == wedding()                          # the original is untouched


def test_removing_a_task_keeps_the_order_of_the_others():
    s = Scenario([Task("A", 1, 9), Task("B", 1, 9, 3, [], ["A"]), Task("C", 1, 9, 3, [], ["B"])], [Person("p", ["x"], 9, 17)])
    assert whatif.apply(s, [{"type": "remove_task", "task": "B"}]).tasks[1].depends_on == ["A"]


@pytest.mark.parametrize("change", [{"type": "dance"}, {"type": "away", "person": "nobody", "day": 0},
                                    {"type": "remove_person", "person": "shabnam"}])
def test_impossible_changes(change):
    with pytest.raises(Problem):
        whatif.apply(wedding(), [change])


def test_playing_the_plan_as_planned_changes_nothing(plan):
    s = wedding()
    actual = play(s, plan["plan"], {t.task_id: t.duration_h for t in s.tasks})
    for r in plan["plan"]:
        assert actual[r["task_id"]]["segments"] == r["segments"]


def test_day_by_day_until_everything_is_done():
    s, past, days = wedding(), [], 0
    now = solve(s, seconds=2)
    total = {t.task_id: t.duration_h for t in s.tasks}
    while True:
        days += 1
        s, diary = whatif.move_on(s, now["plan"], 24.0 * days, {})
        past = whatif.join(past, diary) if past else [{k: v for k, v in r.items() if k != "done"} for r in diary]
        if not s.tasks:
            break
        now = Solver(s, Goal(late=200, moved=100), seconds=1, previous=now["plan"]).run().result()
        assert not check(s, now["plan"]) and not now["left_out"]
        assert all(r["start_h"] >= 24 * days for r in now["plan"])
    assert days == 3 and check(wedding(), past) == []
    assert {r["task_id"]: sum(b - a for a, b in r["segments"]) for r in past} == total


def test_an_overrun_pushes_what_waits(plan):
    s = wedding()
    left, diary = whatif.move_on(s, plan["plan"], 24, {"pandal": 12})
    half = next(t for t in left.tasks if t.task_id == "pandal")
    done = next(r for r in diary if r["task_id"] == "pandal")
    assert not done["done"] and half.duration_h + sum(b - a for a, b in done["segments"]) == 12
    assert sorted(half.pin_people) == sorted(done["people"])
    with pytest.raises(Problem):
        whatif.move_on(left, [], 24, {})


def test_risk(plan):
    s = wedding()
    calm, wild = risk(s, plan["plan"], worst=1.0, best=1.0), risk(s, plan["plan"], worst=2.0)
    late = plan["kpis"]["late_by"]
    assert all(v["on_time_pct"] == (0 if t in late else 100) for t, v in calm["tasks"].items())
    assert wild["firm_pct"] <= calm["firm_pct"] == 100
    assert wild == risk(s, plan["plan"], worst=2.0)     # the same seed gives the same answer
    assert all(v["likely_h"] <= v["bad_day_h"] and v["likely_h"] >= v["planned_h"] - 3 for v in wild["tasks"].values())


def test_every_reason_is_true(plan):
    s = wedding()
    why = explain.reasons(s, plan["plan"])
    rows = {r["task_id"]: r for r in plan["plan"]}
    for task, w in why.items():
        if w["kind"] in ("waits", "busy"):
            assert rows[w["blocker"]]["end_h"] <= rows[task]["start_h"]
        if w["kind"] == "waits":
            assert rows[w["blocker"]]["end_h"] == rows[task]["start_h"]
    path = explain.chain(s, plan["plan"], why)
    assert path[-1] == max(plan["plan"], key=lambda r: r["end_h"])["task_id"]


def test_suggestions_save_what_they_say(plan):
    s = wedding()
    solver = Solver(s, "on_time", seconds=5).run()
    ideas = whatif.suggest(s, GOALS["on_time"], solver.result(), solver.hours, seconds=0.5)
    assert ideas
    best = solve(whatif.apply(s, ideas[0]["changes"]), seconds=5)
    assert plan["cost"] - best["cost"] >= ideas[0]["saves"] - 1e-6 > 0


def test_exports(plan):
    s = wedding()
    rows = list(csv.DictReader(io.StringIO(export.to_csv(s, plan["plan"]))))
    assert len(rows) == 34 and rows[0]["start"].startswith("2027-02-12")
    text = export.to_ics(s, plan["plan"], "neha")
    assert text.count("BEGIN:VEVENT") == text.count("END:VEVENT") == sum(len(r["segments"]) for r in plan["plan"] if "neha" in r["people"])
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    note = export.message(s, plan["plan"], "neha")
    assert "Sunday 14 February" in note and "Pheras" in note


def test_a_cell_cannot_become_a_formula():
    s = Scenario([Task("A", 1, 20, 3, ["x"], name="=1+1")], [Person("p", ["x"], 9, 17)])
    assert "'=1+1" in export.to_csv(s, solve(s, seconds=1)["plan"])


def test_the_lab_tells_the_truth():
    greedy, prices, tree = lab.steps_greedy(), lab.steps_prices(), lab.steps_tree()
    best = solve(lab.example(), seconds=5)["plan"]
    s = lab.example()
    fee = lambda p: sum(max(0, r["end_h"] - t.deadline_h) * t.priority for r in p for t in s.tasks if t.task_id == r["task_id"])
    assert fee(best) == prices["best"] == tree["best"] == fee(tree["plan"]) == 8
    assert greedy["frames"][-1]["cost"] == tree["first"] == fee(greedy["frames"][-1]["plan"]) == 19
    assert not check(s, greedy["frames"][-1]["plan"]) and not check(s, tree["plan"])
    assert all(f["bound"] <= 8 + 1e-6 for f in prices["frames"]) and prices["frames"][-1]["best_bound"] > 7


@pytest.mark.parametrize("goal", GOALS)
def test_goals_differ_in_what_they_buy(goal):
    r = solve(sprint(), goal, seconds=2)
    assert not r["left_out"] and not check(sprint(), r["plan"])


def test_command_line(tmp_path, monkeypatch, capsys):
    (tmp_path / "t.csv").write_text("task_id,duration_h,deadline_h,priority,skill,depends_on\nA,2,12,3,x,\nB,1,13,3,x,A\n")
    (tmp_path / "p.csv").write_text("res_id,skills,shift_start_h,shift_end_h,max_hours_per_day\nP,x,9,17,8\n")
    out = tmp_path / "plan.ics"
    monkeypatch.setattr(sys, "argv", ["muhurat", str(tmp_path / "t.csv"), str(tmp_path / "p.csv"), "--out", str(out)])
    assert main() == 0
    text = capsys.readouterr().out
    assert "2 of 2 on time" in text and "Proved" in text and out.read_text().count("BEGIN:VEVENT") == 2
    monkeypatch.setattr(sys, "argv", ["muhurat", "missing.csv", "missing.csv"])
    assert main() == 1


@pytest.mark.parametrize("name", SAMPLES)
def test_samples_fit(name):
    s = SAMPLES[name]()
    r = solve(s, seconds=2)
    assert not r["left_out"] and not check(s, r["plan"])


def test_random_scenarios_play_out():
    s = random_scenario(5, 12, 4)
    r = solve(s, seconds=1)
    actual = play(s, r["plan"], {t.task_id: t.duration_h * 1.5 for t in s.tasks})
    for row in r["plan"]:
        assert actual[row["task_id"]]["end_h"] >= row["end_h"]
