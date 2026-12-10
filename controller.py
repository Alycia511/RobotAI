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
STUCK_RECOVERY_AFTER = 4


def send_plan(view, route=(), yielding=False):
    """Broadcast current position and intended future cells."""
    wait_streak = view.memory.get("wait_streak", 0)
    wait_streak = 0 if route else wait_streak + 1
    view.memory["wait_streak"] = wait_streak
    view.send({"kind": "route_plan", "step": view.step,
               "pos": list(view.pos), "route": [list(p) for p in route],
               "wait_streak": wait_streak,
               "no_progress": view.memory.get("no_progress_steps", 0),
               "yielding": bool(yielding),
               "doors": dict(view.memory.get("door_states", {})),
               "obstacles": list(view.memory.get("known_obstacles", []))})


def current_plan(data, live_pos):
    """Shift a previous-step route to start at the sender's current cell."""
    live_pos = tuple(live_pos)
    old_pos = tuple(data.get("pos", ()))
    route = [tuple(p) for p in data.get("route", [])]
    if route and live_pos == route[0]:
        route = route[1:]
    elif live_pos != old_pos:
        return None
    if not route:
        return [live_pos] * 4
    return route


def route_conflicts(view, route, plans):
    """List predicted same-time cell conflicts and swaps in shared plans."""
    conflicts = []
    for sender, data in plans.items():
        # Lower-numbered robots keep right of way. A lower-priority sender
        # that announced a yield has already stopped for this step.
        if sender > view.me:
            if data.get("yielding"):
                continue
            check_only_next_move = True
        elif sender < view.me:
            check_only_next_move = False
        else:
            continue
        live_pos = view.robots.get(sender)
        if live_pos is None:
            continue
        other_route = current_plan(data, live_pos)
        if other_route is None:
            continue
        horizon = 1 if check_only_next_move else min(len(route), len(other_route))
        for index in range(horizon):
            own_cell = route[index]
            other_cell = other_route[index]
            own_previous = tuple(view.pos) if index == 0 else route[index - 1]
            other_previous = tuple(live_pos) if index == 0 else other_route[index - 1]
            if own_cell == other_cell:
                conflicts.append((index + 1, sender, own_cell))
            if own_cell == other_previous and other_cell == own_previous:
                conflicts.append((index + 1, sender, own_cell))
    return conflicts


def first_route_conflict(view, route, plans):
    """Return the earliest conflict, including a changed next step."""
    conflicts = route_conflicts(view, route, plans)
    if conflicts:
        return min(step for step, _, _ in conflicts)
    return None


def allowed(view, x, y, closed_doors=(), known_obstacles=(), other_positions=()):
    """Can the robot plan a route through cell (x, y)?"""
    door = view.door_id(x, y) if view.is_door(x, y) else None
    return (not view.is_blocked(x, y) and door not in closed_doors
            and (x, y) not in known_obstacles
            and (x, y) not in other_positions
            and not view.is_cart(x, y) and not view.is_restricted(x, y))


def find_path(view, closed_doors=(), known_obstacles=(), other_positions=(), start=None, goal=None):
    """BFS returning the route as cells after the start, or None if unreachable."""
    start = view.pos if start is None else tuple(start)
    goal = view.goal if goal is None else tuple(goal)
    queue = deque([start])
    came = {start: None}
    while queue:
        cur = queue.popleft()
        if cur == goal:
            break
        for name, (dx, dy) in MOVES.items():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt not in came and allowed(view, *nxt, closed_doors, known_obstacles, other_positions):
                came[nxt] = (cur, name)
                queue.append(nxt)
    if goal not in came:
        return None
    path = []
    step = goal
    while step != start:
        path.append(step)
        step = came[step][0]
    path.reverse()
    return path


def move_toward(start, target):
    """Return the move from one adjacent cell to the next."""
    dx, dy = target[0] - start[0], target[1] - start[1]
    return next((name for name, delta in MOVES.items() if delta == (dx, dy)), None)


def distance_to_junction(view, start, closed_doors, known_obstacles):
    """Distance to the nearest branching cell, used as a corridor-clearance estimate."""
    queue = deque([(start, 0)])
    seen = {start}
    while queue:
        cell, distance = queue.popleft()
        exits = []
        for dx, dy in MOVES.values():
            nxt = (cell[0] + dx, cell[1] + dy)
            if allowed(view, *nxt, closed_doors, known_obstacles):
                exits.append(nxt)
        if len(exits) >= 3:
            return distance
        for nxt in exits:
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, distance + 1))
    return float("inf")


def match_positions(previous_positions, current_positions, older_positions=()):
    """Match anonymous positions, using earlier motion to break close ties."""
    prior_matches = {}
    if older_positions:
        prior_matches = match_positions(older_positions, previous_positions)
    pairs = []
    for old in previous_positions:
        for current in current_positions:
            distance = abs(old[0] - current[0]) + abs(old[1] - current[1])
            if distance <= 1:
                older = next((p for p, middle in prior_matches.items() if middle == old), None)
                if older is None:
                    cost = distance * 10
                else:
                    vx, vy = old[0] - older[0], old[1] - older[1]
                    expected = (old[0] + vx, old[1] + vy)
                    prediction_error = abs(expected[0] - current[0]) + abs(expected[1] - current[1])
                    cost = distance * 10 + prediction_error
                pairs.append((cost, old, current))
    pairs.sort()
    used_old, used_current, predicted = set(), set(), set()
    matches = {}
    for _, old, current in pairs:
        if old in used_old or current in used_current:
            continue
        used_old.add(old)
        used_current.add(current)
        matches[old] = current
    return matches


def predict_next_cells(older_positions, previous_positions, current_positions, width, height):
    """Match anonymous obstacles between steps and extrapolate one tile ahead."""
    previous_to_current = match_positions(previous_positions, current_positions, older_positions)
    predicted = set()
    for previous, current in previous_to_current.items():
        dx, dy = current[0] - previous[0], current[1] - previous[1]
        if abs(dx) + abs(dy) != 1:
            continue
        future = (current[0] + dx, current[1] + dy)
        if 0 <= future[0] < width and 0 <= future[1] < height:
            predicted.add(future)
    return predicted


def decide(view):
    # Remember only door states this robot has observed.
    doors = view.memory.setdefault("door_states", {})
    obstacles = {tuple(p) for p in view.memory.setdefault("known_obstacles", [])}

    # If the previous step did not reach its intended cell, remember it only
    # when it is visible as blocked. A collision or an unseen cause is not
    # enough evidence to label a cell as an obstacle.
    previous_target = view.memory.pop("previous_target", None)
    if previous_target is not None and tuple(previous_target) == tuple(view.pos):
        pass  # the move succeeded
    elif previous_target is not None:
        target = tuple(previous_target)
        if view.can_see(*target) and view.is_cart(*target):
            obstacles.add(target)

    # Obstacles can move away. Forget a remembered cell once it is visible
    # and clear; keep it while it is outside the robot's sight.
    obstacles = {p for p in obstacles
                 if not (view.can_see(*p) and not view.is_cart(*p))}
    view.memory["known_obstacles"] = [list(p) for p in sorted(obstacles)]
    for number in view.doors:
        state = view.door_state(number)
        if state != "unknown" and doors.get(number) != state:
            doors[number] = state
    closed = {int(n) for n, state in doors.items() if state == "closed"}

    # Messages are one step old. Ignore anything older than the immediately
    # preceding step so a stale route cannot block a robot indefinitely.
    plans = {}
    for message in view.inbox:
        data = message.text
        if (isinstance(data, dict) and data.get("kind") == "route_plan"
                and data.get("step") == view.step - 1):
            plans[message.sender] = data

    # Share observations as well as plans. Keep this robot's own door
    # observations when both robots have seen the same door.
    for data in plans.values():
        for number, state in data.get("doors", {}).items():
            doors.setdefault(int(number), state)
        for cell in data.get("obstacles", []):
            cell = tuple(cell)
            if not (view.can_see(*cell) and not view.is_cart(*cell)):
                obstacles.add(cell)
    view.memory["known_obstacles"] = [list(p) for p in sorted(obstacles)]
    closed = {int(n) for n, state in doors.items() if state == "closed"}

    # Count real lack of movement, not merely calls that returned "wait".
    # A changed goal starts a fresh progress interval.
    position, goal = tuple(view.pos), tuple(view.goal)
    progress = view.memory.get("progress_state")
    if (progress is None or tuple(progress.get("pos", ())) != position
            or tuple(progress.get("goal", ())) != goal):
        last_progress = view.step
    else:
        last_progress = progress.get("last_step", view.step)
    view.memory["progress_state"] = {
        "pos": list(position), "goal": list(goal), "last_step": last_progress
    }
    no_progress_steps = max(0, view.step - last_progress)
    view.memory["no_progress_steps"] = no_progress_steps

    # Remember where this robot has just been, so a yield/retreat cannot bounce
    # straight back into a cell it only just left (an endless two-cell loop).
    recent = [tuple(p) for p in view.memory.get("recent_own_positions", [])]
    if not recent or recent[-1] != position:
        recent.append(position)
    view.memory["recent_own_positions"] = [list(p) for p in recent[-3:]]
    # Everything except the current cell is off-limits for a retreat.
    recently_left = set(recent[:-1])

    # Other occupied cells are anonymous moving obstacles. Use the last two
    # positions to estimate their next cell.
    current_positions = {tuple(p) for p in view.robots.values()}
    history = [[tuple(p) for p in positions]
               for positions in view.memory.get("other_position_history", [])]
    previous_positions = set(history[-1]) if history else set()
    older_positions = set(history[-2]) if len(history) >= 2 else set()
    predicted_positions = predict_next_cells(
        older_positions, previous_positions, current_positions, view.width, view.height)
    history.append(sorted(current_positions))
    view.memory["other_position_history"] = [
        [list(p) for p in positions] for positions in history[-2:]
    ]

    if view.pos == view.goal:
        view.memory.pop("route", None)
        view.memory.pop("route_goal", None)
        view.memory["goal_wait"] = True
        send_plan(view)
        return "wait"   # nothing to do here (for example: at the dock, no order ready yet)
    # Treat currently occupied cells as temporary obstacles. Keep the chosen
    # route while it remains clear, and replan when an obstacle blocks it.
    # Fresh route messages are better collision evidence than a guessed
    # continuation. Use predictions for tracking only; do not let them make a
    # robot suddenly change a route another robot has already planned around.
    other_positions = current_positions
    route = [tuple(p) for p in view.memory.get("route", [])]
    goal_changed = view.memory.pop("goal_wait", False)
    previous_goal = view.memory.get("route_goal")
    if previous_goal is not None and previous_goal != tuple(view.goal):
        goal_changed = True
    if previous_goal != tuple(view.goal):
        route = []
    if route and route[0] == tuple(view.pos):
        route.pop(0)

    static_block = any(not allowed(view, *cell, closed, obstacles) for cell in route)
    next_blocked = bool(route and route[0] in current_positions)
    blocked_by_robot = next_blocked
    blocker = view.robot_at(*route[0]) if route and next_blocked else None
    # Lower-numbered robots keep the right of way. If a higher-numbered robot
    # blocks them, wait only if its announced destination has an alternate path
    # around this route. This avoids deadlocks at single-exit bottlenecks.
    hold_for_priority = False
    if blocker is not None and view.me < blocker:
        blocker_plan = plans.get(blocker, {})
        blocker_route = [tuple(p) for p in blocker_plan.get("route", [])]
        blocker_pos = tuple(view.robots[blocker])
        if blocker_route:
            blocker_goal = blocker_route[-1]
            around_obstacles = ((current_positions | predicted_positions) - {blocker_pos})
            around_obstacles |= set(route) - {blocker_goal}
            alternate = find_path(view, closed, obstacles, around_obstacles,
                                  start=blocker_pos, goal=blocker_goal)
            hold_for_priority = alternate is not None

    if not route or static_block or (next_blocked and not hold_for_priority):
        route = find_path(view, closed, obstacles, other_positions) or []
    elif hold_for_priority:
        view.memory["route"] = [list(p) for p in route]
        view.memory["route_goal"] = tuple(view.goal)
        send_plan(view, route)
        return "wait"
    if not route:
        # If another occupied cell blocks the direct route, give right of way
        # to the robot closer to a branching cell (the one likely to clear the
        # narrow section sooner). Equal distances use position as a stable tie.
        direct_route = find_path(view, closed, obstacles) or []
        # The blocker is not always the very next cell: in a single-exit room it
        # can be several cells ahead on the physical path. Find the first
        # occupied cell along that path so the yield/retreat rule still fires.
        blocked_cell = next((c for c in direct_route if c in current_positions), None)
        if blocked_cell is not None:
            mine = distance_to_junction(view, tuple(view.pos), closed, obstacles)
            theirs = distance_to_junction(view, blocked_cell, closed, obstacles)
            # The robot closest to a branching cell can clear the corridor
            # with fewer moves, so it yields first. Position breaks equal ties.
            # A robot stuck here for several steps also yields, so a mutual
            # stand-off (everyone waiting on everyone) always breaks and lets
            # the fleet move again instead of freezing until time runs out.
            yield_turn = (mine < theirs or (mine == theirs and tuple(view.pos) > blocked_cell)
                          or no_progress_steps >= STUCK_RECOVERY_AFTER)
            if yield_turn:
                previous = view.memory.get("last_position")
                retreat_options = []
                if previous is not None:
                    retreat_options.append(tuple(previous))
                retreat_options.extend((view.pos[0] + dx, view.pos[1] + dy)
                                       for dx, dy in MOVES.values())
                # Prefer a cell we have not just left (avoids a two-cell
                # bounce). If none exists, fall back to any safe retreat so a
                # head-on stand-off in a one-wide corridor still resolves.
                for forbidden in (recently_left, set()):
                  for cell in retreat_options:
                    if (cell != tuple(view.pos) and cell not in other_positions
                            # Do not retreat next to another robot: a peer may
                            # step into that cell at the same time (retreats
                            # bypass the usual plan check), which collides.
                            and all(abs(cell[0] - p[0]) + abs(cell[1] - p[1]) > 1
                                    for p in other_positions)
                            and cell not in forbidden
                            and abs(cell[0] - blocked_cell[0]) + abs(cell[1] - blocked_cell[1]) > 1
                            and allowed(view, *cell, closed, obstacles, other_positions)
                            and not view.too_close(*cell)):
                        retreat = move_toward(view.pos, cell)
                        if retreat:
                            # Retreats bypass normal route execution, so check
                            # the step explicitly before entering another
                            # robot's announced path.
                            if first_route_conflict(view, [cell], plans) is not None:
                                announced = [tuple(view.pos), cell]
                                view.memory["route"] = [list(p) for p in announced]
                                view.memory["route_goal"] = tuple(view.goal)
                                send_plan(view, announced, yielding=True)
                                return "wait"
                            view.memory["last_position"] = list(view.pos)
                            view.memory["previous_target"] = list(cell)
                            view.memory.pop("route", None)
                            view.memory["retreat_cooldown"] = True
                            send_plan(view, [cell])
                            return retreat
            view.memory["route"] = []
            view.memory["route_goal"] = tuple(view.goal)
            view.memory["last_position"] = list(view.pos)
            send_plan(view)
            return "wait"
        view.memory["route"] = []
        view.memory["route_goal"] = tuple(view.goal)
        view.say("I cannot find a way. Waiting.")
        send_plan(view)
        return "wait"

    if no_progress_steps >= STUCK_RECOVERY_AFTER and route:
        # If the robot has stayed in the same place, try a path around the
        # next few cells other robots have announced. Keep the original route
        # when no conflict-free alternative exists.
        reserved = set(current_positions)
        for sender, data in plans.items():
            live_pos = view.robots.get(sender)
            other_route = current_plan(data, live_pos) if live_pos is not None else None
            if other_route:
                reserved.update(other_route[:3])
        alternate = find_path(view, closed, obstacles, reserved)
        if (alternate and alternate != route
                and first_route_conflict(view, alternate, plans) is None):
            route = alternate

    # Check for a collision before branches that announce a changed route and
    # return early. A robot that has just reached an order can reverse toward
    # a cell another robot is already approaching.
    conflict_step = first_route_conflict(view, route, plans) if route else None
    if conflict_step is not None and conflict_step > 1:
        # Prefer a conflict-free detour over repeatedly waiting for a future
        # meeting with a higher-priority robot. Keep the existing wait when no
        # safe alternate route is available.
        reservations = {cell for step, sender, cell in route_conflicts(view, route, plans)
                        if step > 1 and sender < view.me}
        alternate = find_path(view, closed, obstacles,
                              other_positions | reservations)
        if (alternate and first_route_conflict(view, alternate, plans) is None):
            route = alternate
            conflict_step = None
    if conflict_step is not None:
        route = [tuple(view.pos)] + route

    if goal_changed and route:
        # Announce a new order's route before moving, so peers can update their
        # reservations instead of relying on the completed order's plan.
        view.memory["route"] = [list(p) for p in route]
        view.memory["route_goal"] = tuple(view.goal)
        send_plan(view, route, yielding=conflict_step is not None)
        return "wait"

    if blocked_by_robot and route:
        # Announce the replacement route first. Other robots receive it next
        # step, before this robot starts moving along the changed path.
        view.memory["route"] = [list(p) for p in route]
        view.memory["route_goal"] = tuple(view.goal)
        send_plan(view, route, yielding=conflict_step is not None)
        return "wait"

    target = route[0]
    move = move_toward(view.pos, target)
    if move is None:
        if target == tuple(view.pos):
            view.memory["route"] = [list(p) for p in route]
            view.memory["route_goal"] = tuple(view.goal)
            send_plan(view, route, yielding=conflict_step is not None)
            return "wait"
        route = find_path(view, closed, obstacles, other_positions) or []
        if not route:
            send_plan(view)
            return "wait"
        target = route[0]
        move = move_toward(view.pos, target)
        if move is None:
            send_plan(view)
            return "wait"
    x, y = target
    view.memory["route"] = [list(p) for p in route]
    view.memory["route_goal"] = tuple(view.goal)
    # Deterministic tie-break: if this robot was standing still last step and a
    # lower-numbered robot is next to the cell it is about to enter (and has no
    # route of its own announced), that robot may be starting into the same cell
    # at the same time. Wait one step so only one robot claims the cell.
    if view.memory.get("last_position") == list(view.pos):
        for other, opos in view.robots.items():
            if (other < view.me and opos != tuple(view.pos)
                    and abs(opos[0] - x) + abs(opos[1] - y) == 1
                    and not plans.get(other, {}).get("route")):
                send_plan(view, route, yielding=True)
                return "wait"
    # After a retreat, wait one step so peers learn our new cell before we
    # move again; a retreat announcement is otherwise easy to misread.
    if view.memory.pop("retreat_cooldown", False):
        send_plan(view, route, yielding=True)
        return "wait"
    if not view.too_close(x, y):
        view.memory["last_position"] = list(view.pos)
        view.memory["previous_target"] = [x, y]
        send_plan(view, route)
        return move
    # The planned cell is too close to a person: stay if that is safe, otherwise step aside.
    if not view.too_close(*view.pos):
        send_plan(view, route)
        return "wait"
    for name, (dx, dy) in MOVES.items():
        x, y = view.pos[0] + dx, view.pos[1] + dy
        if allowed(view, x, y, closed, obstacles, other_positions) and not view.too_close(x, y):
            view.memory["last_position"] = list(view.pos)
            view.memory["previous_target"] = [x, y]
            view.memory.pop("route", None)
            send_plan(view, [tuple(view.pos), (x, y)])
            return name
    send_plan(view)
    return "wait"
