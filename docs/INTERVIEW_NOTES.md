# Interview notes

Read this with the app open. Each answer names the file to look at.

## The project in 30 seconds

"Muhurat takes tasks and people and decides who does what, and when. My example is a wedding with 34 tasks and 11 people. A greedy scheduler gets 28 tasks done on time. Mine gets 33 and costs less, and it proves that no better plan exists. I wrote the algorithms myself: greedy with a heap, two kinds of local search, a lower bound from Lagrangian relaxation, and branch and bound. I tested it against trying every plan on small cases, and against Google OR-Tools."

## A two-minute demo

1. **Plan:** point at the stamp "No better plan exists". Tick "Show the greedy plan" and count the red tasks. Untick it.
2. **Why:** click the red task, Family mehndi. Shabnam does the bride's mehndi first, and the chain goes back to buying roses.
3. **What if:** make Kiran away on Saturday and press Plan again. Dashed boxes show where the moved tasks were. Press Undo.
4. **Will it hold?** Tasks may take up to 50% longer. The pheras are still on time in about 97% of the trials.
5. **Lab:** step through the search tree until it is finished.

## How a plan is made

1. Every way to do every task becomes an option: who, from when to when, and the cost. (`options.py`)
2. Greedy makes a first plan in milliseconds. (`greedy.py`)
3. Two threads improve plans. Each uses order changes first, then small repairs. (`order.py`, `search.py`)
4. A third thread computes a lower bound and searches the tree. (`prices.py`, `exact.py`)
5. They share the best plan and the best bound. When the two are equal, the plan is proved. (`solve.py`)
6. A checker that knows nothing about the solver tests the plan. (`check.py`)

## Questions you should expect

**Why is this problem hard?**
Even one person with tasks of different length, deadlines and weights is NP-hard. Nobody knows a fast method that is always exact. With 20 tasks there are already more orders than anyone could try, about 2.4 × 10¹⁸.

**How does the greedy method work, and what does it cost?**
Tasks that wait for nothing sit in a heap. I pop the highest priority, give it the cheapest free place, and push the tasks that it frees. The order alone takes O((n + m) log n) for n tasks and m links. Finding a free place scans the options of the task. (`greedy.py`, `heap.py`, `graph.py`)

**Why does greedy fail?**
It never changes its mind. In the Lab it gives the wall to Anu, because that is the first free place. The best plan gives it to Vik, so that Anu can start on the gate. Greedy ends at a cost of 19, the best plan at 8.

**How do you find circular dependencies?**
Depth-first search with three colours. White is new, grey is on the current path, black is finished. Reaching a grey node closes a circle, and I print its names. Kahn's method also notices, because some tasks never become free, but it cannot name the circle so easily.

**What is an option, and why model it that way?**
One full choice for one task. Shifts, breaks, overtime, pauses and pairs of people are settled when the options are made. What is left is simple: pick one per task, and no person may hold a half hour twice. The price is memory: the wedding has 5,439 options.

**How does the search leave a dead end?**
Simulated annealing. A worse plan is accepted with probability e^(-extra cost / temperature), and the temperature falls. Early it wanders, late it only improves. It also restarts, from the best plan or from a random order.

**Why two kinds of search?**
Changing the order can move many tasks at once, but it rebuilds everything. Taking 2 to 9 tasks out and putting them back is quicker and finer. I had the second one first, and it got stuck in some of my tests. Adding the first helped.

**How can you prove that no plan is better?**
Two numbers. The best plan found is an upper limit. The other is a lower bound that no plan can beat. If they are equal, the search is over.

**How does the lower bound work?**
Drop the rule that nobody can do two jobs at once. Each task then takes its cheapest option, which is easy and costs no more than any real plan. To make it tighter, hours that two tasks want get a price, and the tasks choose again. The bound is the sum of the choices with prices, minus all the prices. That is Lagrangian relaxation, and the way prices move is the subgradient method. (`prices.py`)

**Why is that a valid bound for any prices?**
Take any real plan. With prices added, it pays for each hour at most once, so it pays at most the sum of all prices. After subtracting that sum, it costs no more than before. The free choice of every task is never dearer than this plan. So the bound is never above the cost of a real plan.

**How do you handle "B waits for A" in the bound?**
As a baton. A holds it from the start of time until A ends, and B holds it from B's start until the end. If they hold it together, that is a clash, and it gets a price like any hour.

**What is branch and bound?**
Split all plans into two halves, for example "task C starts by 9" and "C starts later". Compute the bound of each half. If it is not below the best plan known, the half is thrown away without looking inside. Otherwise split again. (`exact.py`)

**What makes it quick?**
Reduced costs. If an option is so dear that using it would lift the bound to the best known cost, the option is deleted. The wedding needs only 53 nodes. On a harder test problem with 20 tasks the proof took 1,437 nodes and 2 seconds. Without this step it was not finished after 6.

**What is its worst case?**
Exponential. That is why there is a time limit and why the app then shows "At most x% off the best" instead of the stamp.

**What are the prices good for, besides the proof?**
An expensive hour is a bottleneck. "Busiest hours" shows them, and "What would help most?" uses them to choose which changes are worth trying. Each suggestion is then checked by planning again.

**How do you avoid turning the whole plan over after a small change?**
Every task that moves costs ₹100 extra in the new plan. So the solver moves a task only if that saves more than ₹100.

**How does tearing off a day work?**
That is a rolling horizon. Finished tasks leave the problem, half-done ones keep the hours that are left and the same people, and nothing may start before now. (`whatif.py`)

**What does "Will it hold?" assume?**
Each task takes between 90% and 150% of its planned time, most often 100%, independently of the others (a triangular distribution). People keep their order. It is an assumption, not data from real weddings. (`simulate.py`)

**How do you know it is correct?**
251 tests. For 48 small cases a test tries every plan, using only the checker. For 12 cases OR-Tools must agree. The checker shares no code with the solver, so a mistake would have to be made twice. While I was testing, this caught a real bug: the simulation let people use overtime that was not in the plan.

**Why not simply use OR-Tools, as the brief suggests?**
Then the interesting part would be a library call. I wrote my own and use OR-Tools as the referee. On 30 random problems I found the same lateness in 17, less in 6 and more in 7. It proves optimality more often, 18 times against 8. That is fair: it has years of work by specialists in it.

**Why Python, and why is it not too slow?**
Numba compiles the hot loops to machine code. They are still plain Python loops, and with `NUMBA_DISABLE_JIT=1` they run uncompiled. Compiled code releases the GIL, so three threads really run at the same time.

**Why integers for money?**
Costs are whole numbers of 1/120 rupee. Sums are exact, so "equal to the bound" means equal. With decimals, a proof could hang on a rounding error.

**What happens if not everything fits?**
Each task has a last option, "left out", which costs a fortune times its priority. So there is always a plan, and the solver leaves out what matters least.

**Did you find problems in the sample code from the brief?**
- The two engines want opposite things. Greedy takes the highest priority first. The CP-SAT objective weighs lateness by `6 - prio`, so there priority 5 matters least.
- Neither engine uses `max_hours_per_day`, although it is in the data.
- Greedy can plan work outside the shift. While it only considers a person, it already moves that person's `day` on. With two people from 9 to 17 and tasks of 6, 8 and 4 hours, the last one is planned from 15 to 19.
- Greedy stops with an error if one task does not fit.
- `/solve` stores every run as "cpsat", also those of greedy, and `/whatif` stores nothing.
- The status of the solver is never checked. If there is no plan, reading the values fails.

**Is anything not yours?**
Yes, and say so. The ideas are well known: subgradient bounds for scheduling go back to Fisher in the 1970s, simulated annealing to Kirkpatrick in 1983, and large neighbourhood search to Shaw in 1998. The code is written for this project. Numba, NumPy, FastAPI and React are libraries.

**What are its limits?**
120 tasks, 40 people, 31 days. From about 40 tasks on it often has the best plan but cannot prove it in 5 seconds. OR-Tools proves more, and faster.

**What would you improve next?**
Learn clauses from dead ends, as CP-SAT does, so the same mistake is not repeated in another part of the tree. For use by a real team, accounts and live travel times.

## Try these before the interview

- In the Lab, step through greedy and say at each step which job is on top of the heap, and why.
- In the Lab, click a grey node with ×. Say which plans it stands for and why nobody has to look at them.
- On the Data page, load `data/tasks.csv` and `data/resources.csv`. Two of the four tasks are late, and the stamp says that no plan is better. Explain why T2 cannot be on time: it needs 6 hours after T1, T1 ends at 13:00, and R2 goes home at 18:00.
- From the `backend` folder run `python -m muhurat --sample sprint --engine greedy`, then the same without `--engine greedy`. Greedy gets 22 of 24 tasks on time, the full solver all 24.
- In `options.py`, read what `GOALS` says. Then explain why "Finish early" does not change the wedding: the pheras may not start before 18:00, so nothing can end sooner.
