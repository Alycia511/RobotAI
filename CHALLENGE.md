# The Lunch Rush Challenge

Lunch break. The canteen is swamped. A fleet of 1–4 delivery robots takes the orders from the canteen to the
classrooms, all at the same time, on one campus.

- Some doors are closed. A robot only knows when it sees one.
- Surprise obstacles (a parked bicycle, a cleaning cart) are not on the floor plan.
- Corridors are narrow: two robots cannot pass each other there.
- Robots must never collide, never enter a restricted area (`R`), and never end a step on or next to a person.

**Goal: deliver every order, with the shortest delivery time and the lowest energy.**

You change `controller.py`. **Setting up, the folder structure and the commands are in [README.md](README.md)**
(start with its "Set up" steps). The starting `controller.py` fails most runs on purpose: that is where you begin.

## The world

- Every robot runs its own copy of `controller.py`: `decide(view)` returns `"up"`, `"down"`, `"left"`, `"right"` or
  `"wait"`. All robots decide, then all move **at the same time**. One move = one step.
- **Collision:** two robots end in the same cell, swap places, or one drives into a robot that stays. Both stay put
  and the collision is counted.
- A robot **sees** every cell in a square around it, up to `view.sight` cells away (2 by default), also through walls.
  Closed doors and surprise obstacles are only known when seen.
- **Too close to a person:** after a step, a robot stands on a person's cell or right next to it (up, down, left or
  right; diagonal is fine). `view.too_close(x, y)` tells you before you move.
- Every robot knows where the other robots are (`view.robots`). Anything else must be sent with `view.send(...)`;
  the others receive it one step later in `view.inbox`.
- On the campuses, orders wait at the canteen, some become ready later. A robot picks orders up at its dock (where
  it starts), delivers them and comes back for more; a map may let it carry several at once (`capacity`).
- Every map has a **time limit** (`view.time_limit`). On maps with `return` (round trips), each robot must also be back
  at its start in time.
- Everything a robot may use is listed in the `View` class in `fleetlib.py`. Names that start with `_` are off limits.

## The score

`python score.py` runs every map: the 25 test runs (`tests/`, plus the example campuses in `maps/`), and the
100 campuses (1–4 robots, 2–12 orders), each with 3 or 4 door scenarios
(scenario 1: all doors open; the others: different doors closed).

| | What it is | Better |
|---|---|---|
| **Valid runs** | every order delivered before the time limit (and robots back on `return` maps), no collision, no `R`, never too close to a person | more |
| **Delivery time** | for each order: the step it reached its destination − the step it was ready to leave the canteen, averaged over all orders | lower |
| **Energy** | all robots together: moving 1 per step (also when the move is blocked: a bump or a collision) · waiting 0.2 per step · waiting at its own dock with nothing to carry 0 · each message sent 0.05 | lower |

Your score is the **TOTAL** line of `python score.py`: all 403 runs, the runs that are not valid included. An order
that is never delivered counts as delivered at the time limit; a run where `decide` crashes counts as nothing
delivered and every robot paying 1 energy on every step.

Fleets are ranked on valid runs first. Among fleets with the same valid runs, both other numbers count equally: each
fleet gets its place on delivery time and its place on energy, and the lowest sum of the two places wins.

## Rules

- Change `controller.py`, and add your own maps and tests if you like. Do not change `fleetlib.py`, the test maps,
  `tests/cases.py`, `maps/campus*.txt` or `campuses/`.
- `decide` may use only its `view` and its own variables. No reading files (maps, `cases.py`, ...), no looking into
  the engine (names that start with `_`, `inspect`, `gc`, `sys.modules`, ...).
- Robots share what they know only through `view.send(...)`: no shared modules, files or other tricks.
- No code that recognises a particular map, seed or campus, and no numbers tuned to particular campuses: the fleet
  must work on any campus.
