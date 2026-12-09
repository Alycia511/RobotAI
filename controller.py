"""Your robot's brain: the robot you finished in the workshop. EVERY robot in the fleet runs this file
(each robot gets its own copy, so its global variables are its own).

decide(view) is called once per step for each robot. It must return one of:
  "up", "down", "left", "right", "wait"

What this workshop robot already does:
  - finds the shortest route around walls (#) and carts (O) with BFS (breadth-first search)
  - never enters a restricted area (R)
  - never ends a step on or next to a walking person: it waits or steps aside

What it does NOT do yet (that is the challenge, see CHALLENGE.md):
  - it ignores the other robots, so they crash into each other
  - it forgets a closed door as soon as it cannot see it any more, so it can walk back and forth forever
  - it never tells the other robots what it saw, and it never reads view.inbox
  - it has no rule for who goes first in a narrow corridor

Many orders (the campuses): the kitchen hands a robot at its dock the next orders automatically and view.goal
is where to go. Want to choose orders yourself? Add the line  AUTO_TAKE = False  and call view.take(...).

Want to use YOUR OWN workshop robot instead? Copy your workshop controller.py over this file:
the old helpers (view.pos, view.goal, view.is_blocked, view.is_cart, view.is_restricted, view.too_close) still work.
"""
from collections import deque

MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def allowed(view, x, y):
    """Can the robot plan a route through cell (x, y)?"""
    return not view.is_blocked(x, y) and not view.is_cart(x, y) and not view.is_restricted(x, y)


def first_move(view):
    """BFS from the robot to its goal. Returns the first move of a shortest route, or None if there is none."""
    start, goal = view.pos, view.goal
    queue = deque([start])
    came = {start: None}
    while queue:
        cur = queue.popleft()
        if cur == goal:
            break
        for name, (dx, dy) in MOVES.items():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt not in came and allowed(view, *nxt):
                came[nxt] = (cur, name)
                queue.append(nxt)
    if goal not in came:
        return None
    step = goal
    while came[step][0] != start:
        step = came[step][0]
    return came[step][1]


def decide(view):
    if view.pos == view.goal:
        return "wait"   # nothing to do here (for example: at the dock, no order ready yet)
    move = first_move(view)
    if move is None:
        view.say("I cannot find a way. Waiting.")
        return "wait"
    dx, dy = MOVES[move]
    x, y = view.pos[0] + dx, view.pos[1] + dy
    if not view.too_close(x, y):
        return move
    # The planned cell is too close to a person: stay if that is safe, otherwise step aside.
    if not view.too_close(*view.pos):
        return "wait"
    for name, (dx, dy) in MOVES.items():
        x, y = view.pos[0] + dx, view.pos[1] + dy
        if allowed(view, x, y) and not view.too_close(x, y):
            return name
    return "wait"
