# Muhurat मुहूर्त: a task scheduler that proves its plan is the best

**[Try it live](https://muhurat-scheduler.vercel.app)** (the first visit after a quiet spell takes a few seconds to start)

Give Muhurat a list of tasks and a team, and it decides who does what, and when. Then it goes one step further and proves that no better plan exists. In India a *muhurat* is the right moment for something important, so the main example is a wedding: 34 tasks, 11 people, three days, and pheras that must happen on time.

![The wedding plan as a wall calendar, stamped "No better plan exists"](docs/screenshots/plan.jpg)

The greedy method gets 28 of the 34 tasks done on time. Muhurat gets 33, at a cost that is ₹4,752 lower, and proves in about a second that this is the best possible plan.

## What it does

**Plan.** A calendar with a row for each person. Choose what matters: on time, finish early or spend less. Drag a task to fix it somewhere, and everything else is planned again around it.

**Ask why.** Click a task to see what holds it in its place, and the whole chain of tasks that leads to it.

![Family mehndi is an hour late, and the chain behind it goes back to buying roses](docs/screenshots/why.jpg)

**What if.** Someone falls ill, a task takes longer, a new job turns up. The new plan moves as few tasks as possible and shows what changed. "What would help most?" finds the single change that saves the most.

![Kiran is away on Saturday, and dashed boxes show where the moved tasks were](docs/screenshots/what-if.jpg)

**Tear off a day.** At the end of a day, say what took longer and tear off the page. The rest is planned again from what really happened.

**Will it hold?** Plays the plan 1,000 times with tasks that overrun, and shows how often each one is still on time.

![Every task coloured by the chance that it is on time](docs/screenshots/risk.jpg)

**Lab.** Follow a heap, a market for hours and a search tree step by step on six small jobs.

![The search tree that proves the best plan for six jobs](docs/screenshots/lab.jpg)

**Data and Compare.** Load your own CSV files, edit them in the page, and see how the solver does against greedy and Google OR-Tools.

![Lateness of 30 test problems against greedy and OR-Tools](docs/screenshots/compare.jpg)

The rules it understands: skills, tasks that need two people, "after" links, shifts, breaks, days off, a daily limit of hours, overtime at 1.5 times the pay, tasks that may pause overnight, travel between places, fixed times, and deadlines that must not be missed.

## Algorithms

| Problem | Method | File |
|---|---|---|
| Which task may go next | Kahn's topological order with my own binary heap | `backend/muhurat/graph.py`, `heap.py` |
| Tasks that wait for each other in a circle | Depth-first search with three colours | `backend/muhurat/graph.py` |
| A first plan at once | Greedy with five rules, one of them the longest path in the graph | `backend/muhurat/greedy.py` |
| Better plans | Simulated annealing on the order of tasks | `backend/muhurat/order.py` |
| Better plans | Large neighbourhood search: take a few tasks out, put them back better | `backend/muhurat/search.py` |
| How good can any plan be | Lagrangian relaxation: put prices on hours until nobody competes | `backend/muhurat/prices.py` |
| Rule out everything else | Branch and bound with those prices | `backend/muhurat/exact.py` |
| All of them at once | Threads that share the best plan and the bound | `backend/muhurat/solve.py` |
| Will the plan survive real life | Monte Carlo simulation | `backend/muhurat/simulate.py` |
| Why is a task here | Following the last cause backwards | `backend/muhurat/explain.py` |
| Is the plan really allowed | A separate checker that shares no code with the solver | `backend/muhurat/check.py` |

No scheduling or optimisation library is used. Numba compiles these Python loops to machine code, and NumPy holds the arrays. OR-Tools appears only as a yardstick, in the tests and the benchmark.

## Results

Measured by `tools/benchmark.py` on 30 random problems with the rules of the brief, 5 seconds each on 4 cores. The numbers are the average lateness, in hours times priority, so smaller is better.

| Tasks | People | Greedy | Muhurat | OR-Tools | Proved by Muhurat | Proved by OR-Tools |
|---:|---:|---:|---:|---:|---:|---:|
| 10 | 3 | 215 | **177** | 177 | 5 of 5 | 5 of 5 |
| 20 | 4 | 550 | **247** | 247 | 2 of 5 | 5 of 5 |
| 40 | 6 | 3,044 | **1,074** | 1,069 | 1 of 5 | 4 of 5 |
| 60 | 8 | 2,667 | **967** | 962 | 0 of 5 | 3 of 5 |
| 80 | 10 | 4,446 | **1,631** | 1,601 | 0 of 5 | 1 of 5 |
| 100 | 12 | 4,133 | **1,101** | 1,467 | 0 of 5 | 0 of 5 |

- Muhurat has 65% less lateness than the greedy method.
- Against OR-Tools CP-SAT, a professional solver, it found the same lateness in 17 of the 30 problems, less in 6 and more in 7. With 100 tasks it was ahead in 4 of 5.
- OR-Tools proves more plans to be the best (18 against 8), and is usually quicker at it.
- OR-Tools got two different models of each problem, each with the full 5 seconds, and the better answer counts. Other models or more time could change its results.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -n auto
```

251 tests. On 48 small cases the answer must equal the best of every possible plan. On 12 larger ones it must equal OR-Tools. Every plan, greedy or not, has to pass the separate checker, on random problems that use all the rules together. CI runs everything twice, once with array bounds checks on.

## Run it

With Docker:

```bash
docker build -t muhurat . && docker run -p 8000:8000 muhurat
```

Or with Python 3.13 and Node 22:

```bash
pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
(cd backend && python -m muhurat.warm)
uvicorn muhurat.api:app --app-dir backend --port 8000
```

Then open http://localhost:8000. The API is documented at http://localhost:8000/docs. The `muhurat.warm` line compiles the solver in advance, which takes about a minute.

On the command line, after `pip install .`:

```bash
muhurat data/tasks.csv data/resources.csv
muhurat --sample wedding --goal soonest
muhurat data/wedding_tasks.csv data/wedding_resources.csv --start 2027-02-12 --out plan.ics
```

## Your own data

`tasks.csv` and `resources.csv` have the columns of the project brief. Hours count from midnight of the first day, so 33 is 9:00 on the second day.

```csv
task_id,duration_h,deadline_h,priority,skill,depends_on
T1,4,24,3,backend,
T2,6,32,2,frontend,T1
```

```csv
res_id,skills,shift_start_h,shift_end_h,max_hours_per_day
R1,backend|qa,9,17,8
```

More columns are optional. Tasks can have `name`, `earliest_h`, `place`, `hard` and `pause`. People can have `name`, `rate`, `overtime_h`, `days_off` and `breaks`. See `data/wedding_tasks.csv`.

## API

| | |
|---|---|
| `POST /api/solve` | Plans a scenario with `greedy`, `search` or `best`. With `stream` it sends every better plan as it is found |
| `POST /api/whatif` | Plans with and without some changes, and compares the two |
| `POST /api/suggest` | The single changes that would help most |
| `POST /api/advance` | Moves the clock on and returns what is left to plan |
| `POST /api/risk` | How often each task is on time if tasks overrun |
| `POST /api/import`, `/api/export` | CSV in; CSV, calendar file or a message for one person out |
| `/api/saved`, `/api/runs` | Scenarios and results, kept in SQLite. Off when `MUHURAT_PUBLIC=1` |

## How it fits together

```
tasks + people -> every way to do every task -> greedy plan
   -> two searches lower the cost   \
                                      -> they meet: proved
   -> prices and the tree lift the bound /
```

An *option* is one full choice for one task: who, when, and what it costs. A plan picks one option for each task. This turns every rule into one: nobody holds the same half hour twice. The cost is pay, plus ₹200 for each late hour and priority point. If not everything fits, the solver leaves out what matters least and says so.

## Limits

- Up to 120 tasks, 40 people and 31 days.
- With 40 tasks or more it often finds the best plan but cannot prove it in 5 seconds. It then shows how far off the plan can be at most. OR-Tools proves more.
- Travel times are for one city: the same at every hour, and typed in by hand.
- There are no accounts. Plans you save on the page stay in your own browser. The API can also keep them in SQLite; set `MUHURAT_PUBLIC=1` to turn that off on an open server.

Tech: Python, Numba, NumPy, FastAPI, SQLite, React, TypeScript, Docker, GitHub Actions.
