"""Saved plans in SQLite: scenarios, and the result of every finished run."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path

PATH = Path(os.environ.get("MUHURAT_DB") or Path(__file__).resolve().parents[2] / "muhurat.db")
KEEP_RUNS = 200


class Store:
    def __init__(self, path=PATH):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS scenarios(
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, body TEXT NOT NULL,
                saved_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')));
            CREATE TABLE IF NOT EXISTS runs(
                id INTEGER PRIMARY KEY, scenario TEXT NOT NULL, engine TEXT, goal TEXT, cost REAL, proved INTEGER,
                kpis TEXT, plan TEXT, at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')));
        """)

    def _all(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def _do(self, sql, *args) -> int:
        with self.lock, self.db:
            return self.db.execute(sql, args).lastrowid

    def save(self, name: str, body: dict) -> int:
        return self._do("INSERT INTO scenarios(name, body) VALUES(?, ?)", name, json.dumps(body))

    def scenarios(self) -> list[dict]:
        rows = self._all("SELECT id, name, saved_at FROM scenarios ORDER BY id DESC LIMIT 100")
        return [{"id": i, "name": n, "saved_at": t} for i, n, t in rows]

    def scenario(self, i: int) -> dict | None:
        rows = self._all("SELECT body FROM scenarios WHERE id = ?", i)
        return json.loads(rows[0][0]) if rows else None

    def delete(self, i: int):
        self._do("DELETE FROM scenarios WHERE id = ?", i)

    def log(self, scenario: str, goal: str, r: dict) -> int:
        i = self._do("INSERT INTO runs(scenario, engine, goal, cost, proved, kpis, plan) VALUES(?,?,?,?,?,?,?)",
                     scenario, r["engine"], goal, r["cost"], int(r["proved"]), json.dumps(r["kpis"]), json.dumps(r["plan"]))
        self._do("DELETE FROM runs WHERE id <= ?", i - KEEP_RUNS)
        return i

    def runs(self, limit=30) -> list[dict]:
        rows = self._all("SELECT id, scenario, engine, goal, cost, proved, kpis, at FROM runs ORDER BY id DESC LIMIT ?", limit)
        return [{"id": i, "scenario": s, "engine": e, "goal": g, "cost": c, "proved": bool(p), "kpis": json.loads(k), "at": t}
                for i, s, e, g, c, p, k, t in rows]
