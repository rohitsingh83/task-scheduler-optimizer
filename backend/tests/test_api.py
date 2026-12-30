"""The web service, as a browser would use it."""
import json

import pytest
from fastapi.testclient import TestClient

from muhurat.api import app
from muhurat.scenarios import brief, wedding

web = TestClient(app)
WEDDING = wedding().to_dict()


@pytest.fixture(scope="module")
def solved():
    r = web.post("/api/solve", json={"scenario": WEDDING})
    assert r.status_code == 200
    return r.json()


def test_solve(solved):
    assert solved["errors"] == [] and solved["kpis"]["on_time"] == 33 and solved["cost"] == 19450
    assert solved["greedy"]["kpis"]["on_time"] == 28
    assert set(solved["why"]) == {t["task_id"] for t in WEDDING["tasks"]}


def test_stream_ends_with_the_best_plan():
    with web.stream("POST", "/api/solve", json={"scenario": WEDDING, "stream": True}) as r:
        rows = [json.loads(line) for line in r.iter_lines()]
    assert rows[0]["type"] == "plan" and rows[-1]["type"] == "done"
    costs = [x["cost"] for x in rows]
    assert costs == sorted(costs, reverse=True)


def test_what_if():
    r = web.post("/api/whatif", json={"scenario": brief().to_dict(), "keep_close": 10, "seconds": 2, "changes": [
        {"type": "add_person", "person": {"res_id": "R3", "skills": ["backend"], "shift_start_h": 6, "shift_end_h": 18}}]}).json()
    assert r["difference"]["on_time"] > 0 and r["after"]["errors"] == []


def test_the_whole_day(solved):
    r = web.post("/api/advance", json={"scenario": WEDDING, "plan": solved["plan"], "to_h": 24, "took": {"mithai": 9}}).json()
    assert r["scenario"]["now_h"] == 24 and all(d["start_h"] < 24 for d in r["diary"])
    again = web.post("/api/solve", json={"scenario": r["scenario"], "previous": solved["plan"], "keep_close": 100, "seconds": 2})
    assert again.status_code == 200 and again.json()["errors"] == []


def test_risk_and_export(solved):
    body = {"scenario": WEDDING, "plan": solved["plan"]}
    assert web.post("/api/risk", json=body).json()["runs"] == 1000
    assert web.post("/api/export", json={**body, "kind": "ics"}).text.startswith("BEGIN:VCALENDAR")
    assert "Ravi" in web.post("/api/export", json={**body, "kind": "message", "person": "ravi"}).text
    assert web.post("/api/export", json={**body, "kind": "message"}).status_code == 400
    assert web.post("/api/export", json={**body, "person": "x"}).status_code == 400


def test_a_forged_plan_is_refused(solved):
    plan = [dict(r) for r in solved["plan"]]
    plan[3]["people"] = ["neha"]
    assert web.post("/api/risk", json={"scenario": WEDDING, "plan": plan}).status_code == 400


def test_import_and_back():
    files = web.post("/api/csv", json=WEDDING).json()
    s = web.post("/api/import", json={**files, "name": "Again"}).json()
    assert s["tasks"] == WEDDING["tasks"] and s["people"] == json.loads(json.dumps(WEDDING["people"]))


def test_saving():
    i = web.post("/api/saved", json={"name": "Mine", "scenario": WEDDING}).json()["id"]
    assert web.get("/api/saved").json()[0]["name"] == "Mine"
    assert web.get(f"/api/saved/{i}").json()["name"] == "Mine"
    web.delete(f"/api/saved/{i}")
    assert web.get(f"/api/saved/{i}").status_code == 404


def test_public_server_shares_nothing(monkeypatch):
    monkeypatch.setattr("muhurat.api.PUBLIC", True)
    r = web.post("/api/solve", json={"scenario": brief().to_dict(), "engine": "greedy", "seconds": 1})
    assert r.status_code == 200 and "run" not in r.json()
    assert web.get("/api/saved").status_code == web.get("/api/runs").status_code == 403
    assert web.post("/api/saved", json={"name": "Mine", "scenario": WEDDING}).status_code == 403


def test_every_run_is_logged(solved):
    web.post("/api/solve", json={"scenario": brief().to_dict(), "engine": "greedy", "seconds": 1})
    last = web.get("/api/runs").json()[0]
    assert last["engine"] == "greedy" and not last["proved"] and last["kpis"]["tasks"] == 4


@pytest.mark.parametrize("path, body, code", [
    ("solve", {"scenario": {}}, 400),
    ("solve", {"scenario": {"tasks": [{"a": 1}], "people": []}}, 400),
    ("solve", {"scenario": {"tasks": 5}}, 400),
    ("solve", {"scenario": WEDDING, "seconds": 1000}, 422),
    ("solve", {"scenario": WEDDING, "goal": "x"}, 400),
    ("solve", {"scenario": WEDDING, "changes": [{"type": "away"}]}, 400),
    ("solve", {"scenario": WEDDING, "changes": [{"type": "add_task", "task": {"name": "x"}}]}, 400),
    ("solve", {"scenario": WEDDING, "previous": [{"task_id": "list"}], "keep_close": 5}, 400),
    ("risk", {"scenario": WEDDING, "plan": [{"x": 1}]}, 400),
    ("import", {"tasks": "hello", "people": ""}, 400),
])
def test_bad_input_gets_a_clear_answer(path, body, code):
    r = web.post(f"/api/{path}", json=body)
    assert r.status_code == code and r.json()["detail"]


def test_too_large():
    assert web.post("/api/solve", content=b"x" * 2_100_000).status_code == 413


def test_the_other_pages():
    assert len(web.get("/api/samples").json()) == 4
    assert set(web.get("/api/lab").json()) == {"greedy", "prices", "tree"}
    assert web.get("/api/info").json()["limits"]["tasks"] == 120
    assert len(web.get("/api/benchmark").json()["rows"]) == 30
