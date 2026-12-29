import os
import random
import sys
import tempfile
from pathlib import Path

os.environ["MUHURAT_DB"] = str(Path(tempfile.mkdtemp()) / "test.db")
ROOT = Path(__file__).resolve().parents[2]
for folder in ("backend", "tools"):
    sys.path.insert(0, str(ROOT / folder))

from muhurat.model import Person, Scenario, Task  # noqa: E402


def random_scenario(seed: int, tasks: int, people: int) -> Scenario:
    """Uses every rule at once: pay, overtime, days off, breaks, pauses, pairs, travel, fixed dates."""
    r = random.Random(seed)
    skills = ["a", "b", "c"][:max(2, people // 2)]
    team = [Person(f"R{i}", sorted({skills[i % len(skills)], r.choice(skills)}), r.choice([8, 9]), r.choice([16, 17, 18]),
                   r.choice([7, 8, 10]), rate=r.choice([0, 100, 250]), overtime_h=r.choice([0, 1, 2]),
                   days_off=[r.randrange(1, 4)] if r.random() < 0.3 else [],
                   breaks=[[12, 13]] if r.random() < 0.4 else []) for i in range(people)]
    todo = []
    for i in range(tasks):
        size = r.choice([0.5, 1, 1.5, 2, 3, 6])
        need = [r.choice(skills)] if r.random() < 0.85 else r.sample(skills, 2)
        todo.append(Task(f"T{i}", size, r.randint(10, 24 + 24 * tasks // people // 2), r.randint(1, 5), need,
                         [f"T{j}" for j in r.sample(range(i), min(i, r.choice([0, 0, 1, 2])))], pause=size >= 3,
                         place=r.choice(["", "x", "y", "z"]), earliest_h=r.choice([0, 0, 0, 9, 33])))
    return Scenario(todo, team, travel={"x|y": 0.5, "y|z": 1, "x|z": 1.5} if seed % 2 else {})
