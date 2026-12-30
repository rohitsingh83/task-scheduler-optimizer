"""The web service. /api/solve and /api/whatif are the two endpoints of the brief."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import export, lab, whatif
from .check import check, shift
from .explain import chain, reasons
from .model import LIMITS, Problem, Scenario, read_people, read_tasks, validate, write_people, write_tasks
from .options import GOALS, Goal, goal_from
from .scenarios import SAMPLES
from .simulate import risk
from .solve import Solver
from .store import PATH, Store

ROOT = Path(__file__).resolve().parents[2]
app = FastAPI(title="Muhurat", description="Plans who does what, and when.")
PUBLIC = os.environ.get("MUHURAT_PUBLIC") == "1"     # on the open internet, nothing one visitor sends is shown to another
store = Store(":memory:" if PUBLIC else PATH)
busy = threading.BoundedSemaphore(2)            # two plans at a time keep the machine responsive
MAX_BODY = 2_000_000


@app.middleware("http")
async def limit_body(request: Request, call_next):
    try:
        size = int(request.headers.get("content-length") or 0)
    except ValueError:
        size = MAX_BODY + 1
    if size > MAX_BODY:
        return JSONResponse({"detail": "That is more than 2 MB."}, 413)
    return await call_next(request)


@app.exception_handler(Problem)
async def problem(_, e: Problem):
    return JSONResponse({"detail": str(e)}, 400)


class Weights(BaseModel):
    late: int = Field(200, ge=0, le=100_000)
    finish: int = Field(0, ge=0, le=100_000)
    wages: bool = True
    moved: int = Field(0, ge=0, le=100_000)


class Ask(BaseModel):
    scenario: dict
    changes: list[dict] = Field(default=[], max_length=50)
    engine: Literal["greedy", "search", "best"] = "best"
    goal: str = "on_time"
    weights: Weights | None = None
    keep_close: int = Field(0, ge=0, le=100_000)      # rupees for each task that moves
    previous: list[dict] | None = None
    seconds: float = Field(5, ge=0.2, le=60)
    stream: bool = False


class WithPlan(BaseModel):
    scenario: dict
    plan: list[dict]


class RiskAsk(WithPlan):
    worst: float = Field(1.5, ge=1, le=4)


class AdvanceAsk(WithPlan):
    to_h: float
    took: dict[str, float] = {}


class ExportAsk(WithPlan):
    kind: Literal["csv", "ics", "message"] = "csv"
    person: str | None = None


class ImportAsk(BaseModel):
    tasks: str = Field(max_length=1_000_000)
    people: str = Field(max_length=1_000_000)
    name: str = Field("My plan", max_length=80)
    start_date: str = Field("", max_length=10)


class SaveAsk(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    scenario: dict


def _scenario(body: dict) -> Scenario:
    try:
        s = Scenario.from_dict(body)
        validate(s)
        return s
    except Problem:
        raise
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        raise Problem(f"The scenario is not in the right form: {e}") from None


def _plan(s: Scenario, rows: list[dict]) -> list[dict]:
    """A plan that came from outside is checked like any other before it is used."""
    try:
        errors = check(s, rows)
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        errors = ["it is not in the right form"]
    if errors:
        raise Problem(f"This plan does not belong to this scenario: {errors[0]}")
    return rows


def _goal(a: Ask) -> Goal:
    goal = goal_from(a.goal, a.weights.model_dump() if a.weights else None)
    if a.keep_close and a.previous:
        goal.moved = a.keep_close
    return goal


def _changed(s: Scenario, changes: list[dict]) -> Scenario:
    try:
        return whatif.apply(s, changes)
    except Problem:
        raise
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        raise Problem(f"One of the changes is not in the right form: {e}") from None


def _solver(a: Ask) -> Solver:
    s = _changed(_scenario(a.scenario), a.changes)
    try:
        return Solver(s, _goal(a), a.engine, a.seconds, a.previous)
    except (TypeError, KeyError) as e:
        raise Problem(f"The previous plan is not in the right form: {e}") from None


def _calendar(s: Scenario, days: int) -> dict:
    """The shift, breaks and overtime of every person for each day, for drawing."""
    return {p.res_id: [list(shift(p, d)) for d in range(days)] for p in s.people}


def _finish(solver: Solver, a: Ask) -> dict:
    r, s = solver.result(), solver.c.s
    why = reasons(s, r["plan"])
    per = solver.c.per_hour
    hours = None
    if solver.hours is not None:                         # the dearest slot of each hour
        h = solver.hours
        hours = h.reshape(len(h), -1, per).max(axis=2).round(1).tolist()
    r.update(scenario=s.to_dict(), why=why, chain=chain(s, r["plan"], why), calendar=_calendar(s, solver.c.days),
             prices=hours, goal=solver.goal.__dict__, errors=check(s, r["plan"]))
    if not PUBLIC:
        r["run"] = store.log(s.name, a.goal, r)
    return r


@app.get("/api/info")
def info():
    return {"goals": {k: g.__dict__ for k, g in GOALS.items()}, "limits": LIMITS}


@app.get("/api/samples")
def samples():
    out = []
    for key, make in SAMPLES.items():
        s = make()
        out.append({"key": key, "name": s.name, "tasks": len(s.tasks), "people": len(s.people), "scenario": s.to_dict()})
    return out


@app.post("/api/solve")
def solve(a: Ask):
    """Plans the scenario. With `stream`, every better plan is sent at once, one JSON per line."""
    if not a.stream:
        with busy:
            solver = _solver(a).run()
        return _finish(solver, a)
    solver = _solver(a)                                  # errors in the input still give a 400

    def lines():
        with busy:
            solver.start()
            last = None
            first = solver._describe(solver.greedy_total, solver.greedy_choice, 0, "greedy")
            yield json.dumps({"type": "plan", **first}) + "\n"
            try:
                while not solver.finished.wait(0.08):
                    now = (solver.total, solver.bound)
                    if now != last:
                        last = now
                        yield json.dumps({"type": "plan", **solver.snapshot()}) + "\n"
            finally:                                     # the page was closed: stop working
                solver.stop.set()
                solver.finished.wait(5)
        if solver.error:
            yield json.dumps({"type": "error", "detail": "The solver stopped with an error."}) + "\n"
            return
        yield json.dumps({"type": "done", **_finish(solver, a)}) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})


@app.post("/api/whatif")
def what_if(a: Ask):
    """Plans with and without the changes, and compares the two."""
    seconds = min(a.seconds, 10)
    with busy:
        base = _scenario(a.scenario)
        before = Solver(base, _goal(a), a.engine, seconds).run().result()
        a.previous = before["plan"]
        solver = _solver(a).run()
    after = _finish(solver, a)
    return {"before": {"plan": before["plan"], "kpis": before["kpis"], "left_out": before["left_out"]}, "after": after,
            "difference": {k: round(after["kpis"][k] - before["kpis"][k], 2)
                           for k in ("on_time", "total_lateness_h", "overtime_h", "pay", "finish_h", "cost")}}


@app.post("/api/suggest")
def suggest(a: Ask):
    """The single changes that would help most, each checked by planning again."""
    with busy:
        solver = _solver(a)
        solver.seconds = 1.0
        now = solver.run().result()
        return whatif.suggest(solver.c.s, solver.goal, now, solver.hours)


@app.post("/api/risk")
def how_sure(a: RiskAsk):
    s = _scenario(a.scenario)
    return risk(s, _plan(s, a.plan), worst=a.worst)


@app.post("/api/advance")
def advance(a: AdvanceAsk):
    """Moves the clock on. Returns what happened and what is left to plan."""
    s = _scenario(a.scenario)
    left, diary = whatif.move_on(s, _plan(s, a.plan), a.to_h, a.took)
    return {"scenario": left.to_dict(), "diary": diary}


@app.post("/api/import")
def import_csv(a: ImportAsk):
    s = Scenario(read_tasks(a.tasks), read_people(a.people), name=a.name, start_date=a.start_date)
    validate(s)
    return s.to_dict()


@app.post("/api/csv")
def scenario_csv(body: dict):
    s = _scenario(body)
    return {"tasks": write_tasks(s.tasks), "people": write_people(s.people)}


@app.post("/api/export")
def export_plan(a: ExportAsk):
    s = _scenario(a.scenario)
    plan = _plan(s, a.plan)
    if a.person and a.person not in {p.res_id for p in s.people}:
        raise Problem(f"There is no person {a.person}.")
    if a.kind == "message":
        if not a.person:
            raise Problem("Choose a person for the message.")
        return PlainTextResponse(export.message(s, plan, a.person))
    if a.kind == "ics":
        return PlainTextResponse(export.to_ics(s, plan, a.person), media_type="text/calendar")
    return PlainTextResponse(export.to_csv(s, plan), media_type="text/csv")


def shared():
    if PUBLIC:
        raise HTTPException(403, "Plans are not kept on the public server. The page saves them in your browser.")


@app.get("/api/saved", dependencies=[Depends(shared)])
def saved():
    return store.scenarios()


@app.post("/api/saved", dependencies=[Depends(shared)])
def save(a: SaveAsk):
    s = _scenario(a.scenario)
    s.name = a.name
    return {"id": store.save(a.name, s.to_dict())}


@app.get("/api/saved/{i}", dependencies=[Depends(shared)])
def load(i: int):
    body = store.scenario(i)
    if body is None:
        raise HTTPException(404, "This plan is no longer saved.")
    return body


@app.delete("/api/saved/{i}", dependencies=[Depends(shared)])
def forget(i: int):
    store.delete(i)
    return {"ok": True}


@app.get("/api/runs", dependencies=[Depends(shared)])
def runs():
    return store.runs()


_lab: dict = {}


@app.get("/api/lab")
async def lab_steps():
    if not _lab:
        _lab.update(await run_in_threadpool(
            lambda: {"greedy": lab.steps_greedy(), "prices": lab.steps_prices(), "tree": lab.steps_tree()}))
    return _lab


@app.get("/api/benchmark")
def benchmark():
    path = ROOT / "data" / "benchmark.json"
    if not path.exists():
        raise HTTPException(404, "There are no measurements yet. Run tools/benchmark.py.")
    return json.loads(path.read_text())


if (ROOT / "frontend" / "dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True))
