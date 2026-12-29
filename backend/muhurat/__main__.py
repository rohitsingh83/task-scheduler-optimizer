"""The command line: python -m muhurat tasks.csv people.csv"""
import argparse
import sys
from pathlib import Path

from .export import to_csv, to_ics
from .model import Problem, Scenario, read_people, read_tasks
from .options import GOALS
from .scenarios import SAMPLES
from .solve import solve


def clock(h: float) -> str:
    return f"day {int(h // 24)} {int(h % 24):02d}:{round(h % 1 * 60):02d}"


def main() -> int:
    a = argparse.ArgumentParser(prog="muhurat", description="Plans who does what, and when.")
    a.add_argument("tasks", nargs="?", help="tasks.csv")
    a.add_argument("people", nargs="?", help="resources.csv")
    a.add_argument("--sample", choices=SAMPLES, help="use a built-in example instead of files")
    a.add_argument("--goal", choices=GOALS, default="on_time")
    a.add_argument("--engine", choices=("greedy", "search", "best"), default="best")
    a.add_argument("--seconds", type=float, default=5)
    a.add_argument("--start", default="", help="date of day 0, such as 2027-02-12")
    a.add_argument("--out", help="write the plan to a .csv or .ics file")
    o = a.parse_args()
    try:
        if o.sample:
            s = SAMPLES[o.sample]()
        elif o.tasks and o.people:
            s = Scenario(read_tasks(Path(o.tasks).read_text("utf-8-sig")),
                         read_people(Path(o.people).read_text("utf-8-sig")), start_date=o.start)
        else:
            a.error("give tasks.csv and resources.csv, or --sample wedding")
        r = solve(s, o.goal, o.engine, o.seconds)
    except (Problem, OSError, UnicodeDecodeError) as e:
        print(e, file=sys.stderr)
        return 1
    names = {t.task_id: t for t in s.tasks}
    people = {p.res_id: p.label for p in s.people}
    for row in sorted(r["plan"], key=lambda x: x["start_h"]):
        t = names[row["task_id"]]
        late = row["end_h"] - t.deadline_h
        print(f"{clock(row['start_h'])} to {clock(row['end_h'])}  {t.label:<30} "
              f"{' and '.join(people[p] for p in row['people'])}{f'  ({late:g} h late)' if late > 0 else ''}")
    for i in r["left_out"]:
        print(f"Does not fit: {names[i].label}")
    k, g = r["kpis"], r["greedy"]["kpis"]
    print(f"\n{k['on_time']} of {k['tasks']} on time (greedy: {g['on_time']}). "
          f"{k['total_lateness_h']:g} h late in total (greedy: {g['total_lateness_h']:g}). Cost {r['cost']:,.0f} rupees.")
    if o.engine == "best":
        print("Proved: no plan is better." if r["proved"] else
              f"No plan can be more than {r['gap_pct']}% cheaper." if r["bound"] else "No bound yet. Allow more seconds.")
    if o.out:
        text = to_ics(s, r["plan"]) if o.out.endswith(".ics") else to_csv(s, r["plan"])
        Path(o.out).write_bytes(text.encode())
        print(f"Saved to {o.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
