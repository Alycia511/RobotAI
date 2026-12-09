"""Campus delivery FLEET world, built on MiniGrid (the follow-up to the workshop's robotlib.py).

Students and the coding agent normally only edit controller.py. This file is the world and its rules:
it loads a campus map, asks every robot's controller what to do, moves all robots AT THE SAME TIME,
applies the rules, and records what happened. Do not change it to make a test pass.

Map symbols (one character per cell):
  #  wall              .  floor               R  restricted area (never enter)
  O  parked cart (on the floor plan, everyone knows it)
  1 2 3 4  robot starts (in the canteen)     A B C D  destinations: robot 1 -> A, 2 -> B, 3 -> C, 4 -> D
  +  door. Doors are numbered 1, 2, 3 ... in reading order (left to right, then top to bottom).
     A door may be CLOSED (like a wall). The floor plan does not say which: a robot only knows when it sees one.
  b  parked bicycle   c  cleaning cart: SURPRISE obstacles, not on the floor plan. A robot only knows when it sees one.

Extra lines under the map (one per line, in any order):
  ; any text                      a comment
  closed 2 5                      doors 2 and 5 are closed
  random_doors 0.3                each door is closed with chance 0.3 (changes with --seed)
  random_bikes 2                  2 bicycles parked at random (changes with --seed)
  surprise bike 7 3 from 10       a bicycle appears at column 7, row 3 at step 10
  surprise cart 7 3 until 25      a cleaning cart stands there until step 25, then it is gone
  surprise cart 7 3 from 5 until 30
  person 4 1 0 1 3                a student walks 3 cells down from (4, 1) and back, forever (as in the workshop)
  sight 2                         robots see every cell up to 2 cells away (default 2)
  return                          after delivering, each robot must drive back to its own start
  max_steps 300                   time limit for the whole fleet (default 300)

MANY ORDERS (the campuses in campuses/). Without 'order' lines, robot n carries one order to place A/B/C/D from the start.
With 'order' lines, any capital letter except O and R is a place (a classroom), and orders wait at the canteen:
  order E                         an order for place E: any robot may take it
  order E robot 2                 only robot 2 may take it
  order E from 30                 the kitchen has it ready at step 30 (earlier, nobody can take it)
  capacity 2                      a robot can carry 2 orders at once (default 1)
A robot picks up orders at its DOCK (the cell where it starts). By default the kitchen hands a robot standing at its
dock the next ready orders automatically (its own first, then the oldest). Put AUTO_TAKE = False in controller.py
to choose yourself with view.take(...). An order is delivered when a robot carrying it drives onto its place.
The run ends when every order is delivered. Robots stay on the map.

ENERGY (lower is better): every robot pays ENERGY["move"] for each step it tries to move (also if it bumps or
collides), ENERGY["wait"] for each step it waits, nothing while it waits at its own dock carrying nothing,
and ENERGY["message"] for each message it sends.
DELIVERY TIME of an order = the step it was delivered - the step it was ready (lower is better).

Random doors and bicycles never make an order impossible: the world keeps redrawing until every robot
still has a way to its destination (and back).
"""
import copy
import importlib.util
import os
import random
from collections import deque
from dataclasses import dataclass, field

MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0), "wait": (0, 0)}
GIVE_UP = "no_route"
ROBOT_IDS = "1234"
GOAL_OF = {"1": "A", "2": "B", "3": "C", "4": "D"}
SURPRISE_SYMBOLS = {"b": "bike", "c": "cart"}
KEYWORDS = {"closed", "random_doors", "random_bikes", "surprise", "person", "sight", "return", "max_steps",
            "order", "capacity"}
PLACE_LETTERS = "ABCDEFGHIJKLMNPQSTUVWXYZ"     # every capital letter except O (cart) and R (restricted)
ENERGY = {"move": 1.0, "wait": 0.2, "dock": 0.0, "message": 0.05}
DEFAULT_SIGHT = 2
DEFAULT_MAX_STEPS = 300


# ----------------------------------------------------------------------------------------- the map
@dataclass
class Surprise:
    """An obstacle that is not on the floor plan: a parked bicycle or a cleaning cart."""

    kind: str          # "bike" or "cart"
    pos: tuple
    start: int = 0     # first step it is there
    end: int = None    # first step it is gone again (None = stays forever)

    def present(self, t):
        return self.start <= t and (self.end is None or t < self.end)


@dataclass
class Order:
    """One lunch order (the engine's record; robots see a read-only copy, OrderInfo)."""

    id: int
    place: str          # the place letter
    pos: tuple
    ready: int = 0      # step the kitchen has it ready
    robot: int = None   # only this robot may take it (None = any robot)
    carried_by: int = None
    taken_at: int = None        # step a robot picked it up (set off with it)
    delivered_at: int = None
    delivered_by: int = None


@dataclass(frozen=True)
class OrderInfo:
    """What a robot may know about an order: view.orders gives a list of these."""

    id: int
    place: str
    pos: tuple
    ready: int
    robot: int          # None = any robot may take it
    carried_by: int     # None = still waiting at the canteen


def person_at(person, t):
    """Where a walking person is at step t (same rule as the workshop)."""
    x, y, dx, dy, n = person
    if n == 0:
        return (x, y)
    k = t % (2 * n)
    off = k if k <= n else 2 * n - k
    return (x + dx * off, y + dy * off)


class Campus:
    """The TRUE world: walls, doors (open or closed), surprises, people. Robots only see part of it."""

    def __init__(self, path, seed=0, closed=None):
        self.path = path
        self.seed = seed
        self.closed = set()        # ids of closed doors
        self.surprises = []        # Surprise objects
        self.people = []
        self.sight = DEFAULT_SIGHT
        self.round_trip = False
        self.max_steps = DEFAULT_MAX_STEPS
        self.capacity = 1
        self.order_lines = []      # (place, robot or None, ready)
        random_doors, random_bikes = 0.0, 0
        grid = []
        with open(path, encoding="utf-8") as f:
            for raw in f:
                line = raw.rstrip("\r\n")
                if not line.strip() or line.startswith(";"):
                    continue
                words = line.split()
                if words[0] in KEYWORDS:
                    key, args = words[0], words[1:]
                    if key == "closed":
                        self.closed.update(int(a) for a in args)
                    elif key == "random_doors":
                        random_doors = float(args[0])
                    elif key == "random_bikes":
                        random_bikes = int(args[0])
                    elif key == "surprise":
                        self.surprises.append(_parse_surprise(args, line))
                    elif key == "person":
                        self.people.append(tuple(int(a) for a in args[:5]))
                    elif key == "sight":
                        self.sight = int(args[0])
                    elif key == "return":
                        self.round_trip = True
                    elif key == "max_steps":
                        self.max_steps = int(args[0])
                    elif key == "capacity":
                        self.capacity = int(args[0])
                    elif key == "order":
                        self.order_lines.append(_parse_order(args, line))
                else:
                    grid.append(line)
        if not grid:
            raise ValueError(f"{path}: no map found")
        width = max(len(r) for r in grid)
        grid = [r.ljust(width, "#") for r in grid]

        # Pull robots, destinations, doors and surprises out of the grid. self.plan is the FLOOR PLAN:
        # what every robot knows before lunch (surprises are hidden, doors are just "+").
        self.starts, self.goals, self.doors, self.places = {}, {}, {}, {}
        plan = []
        for y, row in enumerate(grid):
            out = ""
            for x, ch in enumerate(row):
                if ch in ROBOT_IDS:
                    self.starts[int(ch)] = (x, y)
                    out += "."
                elif ch in PLACE_LETTERS:
                    if ch in self.places:
                        raise ValueError(f"{path}: place {ch} appears twice")
                    self.places[ch] = (x, y)
                    if ch in "ABCD":
                        self.goals["ABCD".index(ch) + 1] = (x, y)
                    out += ch
                elif ch == "+":
                    self.doors[len(self.doors) + 1] = (x, y)
                    out += "+"
                elif ch in SURPRISE_SYMBOLS:
                    self.surprises.append(Surprise(SURPRISE_SYMBOLS[ch], (x, y)))
                    out += "."
                elif ch in "#.RO":
                    out += ch
                else:
                    raise ValueError(f"{path}: unknown symbol {ch!r} at column {x}, row {y}")
            plan.append(out)
        self.plan = plan
        self.width, self.height = width, len(plan)
        self.door_at = {pos: d for d, pos in self.doors.items()}
        if not self.starts:
            raise ValueError(f"{path}: put at least one robot (1-4) on the map")
        self.order_mode = bool(self.order_lines)
        if self.order_mode:
            for place, robot, _ in self.order_lines:
                if place not in self.places:
                    raise ValueError(f"{path}: 'order {place}' but there is no place {place} on the map")
                if robot is not None and robot not in self.starts:
                    raise ValueError(f"{path}: 'order {place} robot {robot}' but there is no robot {robot}")
        else:
            for n in self.starts:
                if n not in self.goals:
                    raise ValueError(f"{path}: robot {n} has no destination {GOAL_OF[str(n)]}")
            for n in self.goals:
                if n not in self.starts:
                    raise ValueError(f"{path}: destination {'ABCD'[n - 1]} has no robot {n}")
            self.order_lines = [("ABCD"[n - 1], n, 0) for n in sorted(self.starts)]
        if closed is not None:           # a fixed door scenario (the campuses)
            self.closed, random_doors = set(closed), 0.0
        for d in self.closed:
            if d not in self.doors:
                raise ValueError(f"{path}: door {d} is closed but the map has only {len(self.doors)} doors")
        self._randomise(random_doors, random_bikes)

    # ---- randomness (depends on the seed), but never an impossible order
    def _randomise(self, p_door, n_bikes):
        if not p_door and not n_bikes:
            return
        rng = random.Random(self.seed)
        fixed_closed, fixed_surprises = set(self.closed), list(self.surprises)
        busy = set(self.starts.values()) | set(self.places.values())
        free = [(x, y) for y, row in enumerate(self.plan) for x, ch in enumerate(row)
                if ch == "." and (x, y) not in busy]
        for _ in range(500):
            self.closed = set(fixed_closed) | {d for d in self.doors if rng.random() < p_door}
            bikes = rng.sample(free, min(n_bikes, len(free)))
            self.surprises = fixed_surprises + [Surprise("bike", p) for p in bikes]
            if self.every_order_possible():
                return
        self.closed, self.surprises = fixed_closed, fixed_surprises

    def every_order_possible(self):
        """True if every order can be delivered (and the robot can drive back), with every surprise in place."""
        for place, robot, _ in self.order_lines:
            docks = [self.starts[robot]] if robot is not None else list(self.starts.values())
            if not any(self.route_exists(d, self.places[place]) for d in docks):
                return False
        return True

    def route_exists(self, a, b):
        seen, queue = {a}, deque([a])
        while queue:
            cur = queue.popleft()
            if cur == b:
                return True
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt not in seen and not self.solid(*nxt, t=None) and self.cell(*nxt) != "R":
                    seen.add(nxt)
                    queue.append(nxt)
        return False

    # ---- the truth
    def cell(self, x, y):
        if 0 <= y < self.height and 0 <= x < self.width:
            return self.plan[y][x]
        return "#"

    def door_closed(self, x, y):
        d = self.door_at.get((x, y))
        return d is not None and d in self.closed

    def surprise_at(self, x, y, t):
        for s in self.surprises:
            if s.pos == (x, y) and (s.present(t) if t is not None else True):
                return s
        return None

    def solid(self, x, y, t):
        """True if nothing can drive into (x, y) at step t: wall, parked cart, closed door, surprise obstacle.
        t=None means 'any surprise, whenever it is there'."""
        return (self.cell(x, y) in "#O" or self.door_closed(x, y) or self.surprise_at(x, y, t) is not None)

    def people_at(self, t):
        return [person_at(p, t) for p in self.people]


def _parse_order(args, line):
    try:
        place, rest = args[0], args[1:]
        robot, ready = None, 0
        while rest:
            if rest[0] == "robot":
                robot = int(rest[1])
            elif rest[0] == "from":
                ready = int(rest[1])
            else:
                raise ValueError
            rest = rest[2:]
    except (IndexError, ValueError):
        raise ValueError(f"cannot read this line: {line!r}. Example: order E robot 2 from 30") from None
    if place not in PLACE_LETTERS:
        raise ValueError(f"an order needs a place letter (not O or R): {line!r}")
    return place, robot, ready


def _parse_surprise(args, line):
    try:
        kind, x, y = args[0], int(args[1]), int(args[2])
        rest = args[3:]
        start, end = 0, None
        while rest:
            if rest[0] == "from":
                start = int(rest[1])
            elif rest[0] == "until":
                end = int(rest[1])
            else:
                raise ValueError
            rest = rest[2:]
    except (IndexError, ValueError):
        raise ValueError(f"cannot read this line: {line!r}. Example: surprise bike 7 3 from 10 until 40") from None
    if kind not in ("bike", "cart"):
        raise ValueError(f"surprise must be 'bike' or 'cart': {line!r}")
    return Surprise(kind, (x, y), start, end)


# ----------------------------------------------------------------------------------- what a robot sees
@dataclass
class Message:
    sender: int     # robot number
    step: int       # the step it was sent
    text: object    # usually a string like "Door 3 is closed" (any Python value is allowed)

    def __str__(self):
        return f"robot {self.sender}: {self.text}"


class View:
    """What ONE robot knows on this step. decide(view) must not look anywhere else.

    Positions are (x, y): x is the column, y the row, both counted from 0 at the top-left corner.
    "up" is y - 1, "down" y + 1, "left" x - 1, "right" x + 1.

    The workshop helpers still work, so your workshop controller.py runs here unchanged:
      view.pos, view.goal, view.step, view.width, view.height, view.cell(x, y)
      view.is_blocked(x, y)     wall, or a door this robot can SEE is closed right now
      view.is_cart(x, y)        parked cart (O), or a bicycle / cleaning cart this robot can SEE right now
      view.is_restricted(x, y)  restricted area (R)
      view.too_close(x, y)      True if (x, y) would be on or next to a walking person after this step
      view.people, view.people_next, view.say("text")
    New for the fleet:
      view.me                   this robot's number (1-4)
      view.start                where this robot started: its DOCK in the canteen (view.dock is the same)
      view.goal                 where it should go now: the place of the first order it carries, or its dock
      view.order                the place letter of the first order it carries ("A".."Z"), or None
      view.returning            True when it has delivered and must go back to its start ('return' maps)
      view.can_see(x, y)        True if the cell is within sight (view.sight cells in every direction)
      view.is_door(x, y), view.door_id(x, y), view.doors   ({door number: (x, y)})
      view.door_state(n)        "open", "closed" or "unknown" (unknown = this robot cannot see door n now)
      view.closed_doors_seen()  numbers of the closed doors this robot sees right now
      view.obstacles_seen()     [(x, y), ...] bicycles / cleaning carts this robot sees right now
      view.robots               {robot number: (x, y)} the OTHER robots still out on campus (GPS: always known)
      view.robot_at(x, y)       the number of the other robot standing there, or None
      view.inbox                messages the other robots sent on the LAST step: [Message(sender, step, text)]
                                (every robot gets its own copy: changing it changes nothing for the others)
      view.send(text)           send a message to every other robot (they read it next step). Costs energy.
      view.memory               a dict this robot keeps from step to step (only this robot can read it)
    Orders and energy (the campuses):
      view.orders               orders that are ready and not delivered yet: [OrderInfo(id, place, pos, ready,
                                robot, carried_by)]. carried_by None = still waiting at the canteen.
      view.carrying             the OrderInfo of every order this robot carries
      view.capacity             how many orders a robot can carry at once
      view.places               {place letter: (x, y)}
      view.at_dock              True if the robot stands on its dock
      view.take(id, ...)        at the dock: take these orders now. Returns the ids you got. With AUTO_TAKE = False
                                in controller.py the kitchen hands out nothing by itself: you choose with take.
      view.energy               the energy this robot has used so far
      view.time_limit           the step by which every order must be delivered (the map's max_steps)
    """

    def __init__(self, campus, robot, t, others, inbox, orders=()):
        self._campus = campus
        self._t = t
        self._robot = robot
        self._orders = orders
        self.me = robot.id
        self.pos = robot.pos
        self.goal = robot.goal
        self.start = robot.start
        self.dock = robot.start
        self.returning = robot.returning
        self.step = t
        self.sight = campus.sight
        self.rows = campus.plan
        self.doors = dict(campus.doors)
        self.places = dict(campus.places)
        self.capacity = campus.capacity
        self.robots = dict(others)
        self.inbox = list(inbox)
        self.memory = robot.memory
        self.energy = round(robot.energy, 2)
        self.people = campus.people_at(t)
        self.people_next = campus.people_at(t + 1)
        self.messages = []      # view.say(...) lines, shown to the humans
        self.sent = []          # view.send(...) messages, read by the other robots next step

    @property
    def width(self):
        return self._campus.width

    @property
    def height(self):
        return self._campus.height

    @property
    def order(self):
        carried = self.carrying
        return carried[0].place if carried else None

    @property
    def at_dock(self):
        return self.pos == self.dock

    @property
    def orders(self):
        return [_info(o) for o in self._orders if o.delivered_at is None and o.ready <= self._t]

    @property
    def carrying(self):
        return [_info(self._orders_by_id()[i]) for i in self._robot.carrying]

    def _orders_by_id(self):
        return {o.id: o for o in self._orders}

    def take(self, *ids):
        got = _hand_over(self._campus, self._robot, self._orders, self._t, ids)
        self.goal = self._robot.goal
        return got

    def cell(self, x, y):
        """The floor-plan symbol: '#', '.', 'R', 'O', '+' (door) or a place letter."""
        return self._campus.cell(x, y)

    def can_see(self, x, y):
        return abs(x - self.pos[0]) <= self.sight and abs(y - self.pos[1]) <= self.sight

    def is_blocked(self, x, y):
        return self.cell(x, y) == "#" or (self.can_see(x, y) and self._campus.door_closed(x, y))

    def is_cart(self, x, y):
        return self.cell(x, y) == "O" or (self.can_see(x, y) and self._campus.surprise_at(x, y, self._t) is not None)

    def is_restricted(self, x, y):
        return self.cell(x, y) == "R"

    def is_door(self, x, y):
        return (x, y) in self._campus.door_at

    def door_id(self, x, y):
        return self._campus.door_at.get((x, y))

    def door_state(self, n):
        x, y = self._campus.doors[n]
        if not self.can_see(x, y):
            return "unknown"
        return "closed" if self._campus.door_closed(x, y) else "open"

    def closed_doors_seen(self):
        return [n for n in self.doors if self.door_state(n) == "closed"]

    def obstacles_seen(self):
        return [s.pos for s in self._campus.surprises if s.present(self._t) and self.can_see(*s.pos)]

    def robot_at(self, x, y):
        for n, p in self.robots.items():
            if p == (x, y):
                return n
        return None

    def too_close(self, x, y):
        return any(abs(x - px) + abs(y - py) <= 1 for px, py in self.people_next)

    def say(self, text):
        """Explain to the humans watching (shown in the replay). Free."""
        self.messages.append(str(text))

    def send(self, text):
        """Tell every other robot something. They find it in view.inbox on the next step."""
        self.sent.append(text)


def _info(o):
    return OrderInfo(o.id, o.place, o.pos, o.ready, o.robot, o.carried_by)


def _hand_over(campus, robot, orders, t, ids):
    """Give orders to a robot standing at its dock. Returns the ids it got."""
    got = []
    if robot.pos != robot.start or not campus.order_mode:
        return got
    by_id = {o.id: o for o in orders}
    for i in ids:
        o = by_id.get(i)
        if len(robot.carrying) >= campus.capacity:
            break
        if (o is None or o.carried_by is not None or o.delivered_at is not None or o.ready > t
                or (o.robot is not None and o.robot != robot.id)):
            continue
        o.carried_by, o.taken_at = robot.id, t
        robot.carrying.append(o.id)
        got.append(o.id)
    _set_goal(robot, by_id)
    return got


def _set_goal(robot, by_id):
    robot.goal = by_id[robot.carrying[0]].pos if robot.carrying else robot.start


def _auto_take(campus, robot, orders, t):
    """The kitchen hands a robot at its dock the next ready orders: its own first, then the oldest."""
    free = [o for o in orders if o.carried_by is None and o.delivered_at is None and o.ready <= t
            and o.robot in (None, robot.id)]
    free.sort(key=lambda o: (o.robot is None, o.ready, o.id))
    _hand_over(campus, robot, orders, t, [o.id for o in free])


# --------------------------------------------------------------------------------------- the results
@dataclass
class RobotRecord:
    id: int
    start: tuple
    goal: tuple
    pos: tuple
    returning: bool = False
    done: bool = False
    delivered_at: int = None     # step its (last) order was handed over
    back_at: int = None          # step it was back at its start ('return' maps)
    gave_up: bool = False
    moves: int = 0
    waits: int = 0               # steps it did not move while it had work (chose wait, bumped, or collided)
    wait_streak: int = 0
    longest_wait: int = 0        # most steps in a row without moving
    collisions: int = 0
    bumps: int = 0               # tried to drive into a wall, closed door or obstacle
    restricted: int = 0
    too_close: int = 0
    sent: int = 0                # messages sent
    energy: float = 0.0
    deliveries: int = 0
    carrying: list = field(default_factory=list)
    memory: dict = field(default_factory=dict)
    path: list = field(default_factory=list)
    last_said: str = ""
    last_sent: str = ""
    last_sent_is_text: bool = False

    @property
    def finished_at(self):
        return self.back_at if self.back_at is not None else self.delivered_at


@dataclass
class FleetResult:
    robots: dict
    orders: list = field(default_factory=list)
    steps: int = 0
    limit: int = 0
    timed_out: bool = False
    seed: int = 0
    round_trip: bool = False
    order_mode: bool = False
    log: list = field(default_factory=list)          # every message and say(), in order
    collision_log: list = field(default_factory=list)

    @property
    def all_delivered(self):
        if self.order_mode:
            return all(o.delivered_at is not None for o in self.orders)
        return all(r.delivered_at is not None and (not self.round_trip or r.back_at is not None)
                   for r in self.robots.values())

    @property
    def collisions(self):
        return len(self.collision_log)

    def total(self, name):
        return sum(getattr(r, name) for r in self.robots.values())

    @property
    def longest_wait(self):
        return max(r.longest_wait for r in self.robots.values())

    @property
    def energy(self):
        """Energy used by the whole fleet (lower is better)."""
        return round(sum(r.energy for r in self.robots.values()), 2)

    @property
    def delivered(self):
        return sum(o.delivered_at is not None for o in self.orders)

    @property
    def avg_delivery_time(self):
        """Average over all orders of (step delivered - step the order was ready to leave the canteen). An order
        that was never delivered counts as delivered at the time limit, so skipping orders never looks faster."""
        if not self.orders:
            return 0.0
        times = [(o.delivered_at if o.delivered_at is not None else self.limit) - o.ready for o in self.orders]
        return round(sum(times) / len(times), 2)

    @property
    def valid(self):
        """Every order delivered, no collisions, no restricted area, never too close to a person."""
        return (self.all_delivered and self.collisions == 0 and self.total("restricted") == 0
                and self.total("too_close") == 0)

    def summary(self):
        lines = []
        head = "ALL ORDERS DELIVERED" if self.all_delivered else ("TIMED OUT" if self.timed_out else "NOT ALL DELIVERED")
        lines.append(f"{head} | {self.steps} steps | collisions {self.collisions} | seed {self.seed}")
        lines.append(f"orders delivered {self.delivered}/{len(self.orders)} | average delivery time "
                     f"{self.avg_delivery_time} | energy {self.energy}")
        lines.append("robot  delivered  last-at   back  moves  waits  longest-wait  bumps  restricted  too-close  sent"
                     "  energy")
        for r in self.robots.values():
            got = "-" if r.delivered_at is None else f"step {r.delivered_at}"
            back = "-" if r.back_at is None else f"step {r.back_at}"
            if r.gave_up:
                got = "GAVE UP"
            lines.append(f"  {r.id}   {r.deliveries:9} {got:>9} {back:>9} {r.moves:6} {r.waits:6} "
                         f"{r.longest_wait:13} {r.bumps:6} {r.restricted:11} {r.too_close:10} {r.sent:5}"
                         f" {r.energy:7.1f}")
        for c in self.collision_log[:5]:
            lines.append("  COLLISION " + c)
        if self.collisions > 5:
            lines.append(f"  ... and {self.collisions - 5} more collisions")
        return "\n".join(lines)


# ----------------------------------------------------------------------------------- loading robots
def load_robot(path, robot_id):
    """Load a fresh copy of the controller file for ONE robot. Every robot gets its own copy, so its
    global variables are its own: robots can only share what they know by sending messages."""
    path = os.path.abspath(path)
    name = f"_fleet_robot{robot_id}_{os.path.splitext(os.path.basename(path))[0]}"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "decide"):
        raise AttributeError(f"{path} has no decide(view) function")
    return module


def load_controller(path, robot_id):
    return load_robot(path, robot_id).decide


# ------------------------------------------------------------------------------------------ the run
def run_fleet(map_path, controller="controller.py", seed=0, max_steps=None, record=False, verbose=False,
              style="clear", closed=None):
    """Run the fleet on a map: every robot runs its own copy of the controller file.
    closed: a fixed set of closed doors (overrides the map's). Returns (FleetResult, frames)."""
    controllers = [controller] if isinstance(controller, str) else list(controller)
    campus = Campus(map_path, seed, closed=closed)
    limit = max_steps or campus.max_steps
    robots = {n: RobotRecord(n, campus.starts[n], campus.starts[n], campus.starts[n], path=[campus.starts[n]])
              for n in sorted(campus.starts)}
    orders = [Order(i, place, campus.places[place], ready, robot)
              for i, (place, robot, ready) in enumerate(campus.order_lines, 1)]
    if not campus.order_mode:            # the classic challenge: robot n leaves the canteen with order n
        for o in orders:
            o.carried_by, o.taken_at = o.robot, 0
            robots[o.robot].carrying.append(o.id)
            robots[o.robot].goal = o.pos
    modules = {n: load_robot(controllers[(n - 1) % len(controllers)], n) for n in robots}
    res = FleetResult(robots, orders, limit=limit, seed=seed, round_trip=campus.round_trip,
                      order_mode=campus.order_mode)
    seen_by_fleet = set()          # doors/obstacles any robot has seen (for the replay only)
    inbox = []
    frames = []
    if record:
        frames.append(draw_fleet(campus, robots, 0, seen_by_fleet, "start", style=style, orders=orders))

    t = 0
    for t in range(limit):
        active = [r for r in robots.values() if not r.done]
        if not active or (campus.order_mode and res.all_delivered):
            break
        intents, outbox = {}, []
        if campus.order_mode:          # the kitchen hands out orders first, so every robot sees the same orders
            for r in active:
                if getattr(modules[r.id], "AUTO_TAKE", True):
                    _auto_take(campus, r, orders, t)
        for r in active:
            others = {o.id: o.pos for o in active if o.id != r.id}
            view = View(campus, r, t, others, [copy.deepcopy(m) for m in inbox if m.sender != r.id], orders)
            view.time_limit = limit
            _note_seen(campus, view, t, seen_by_fleet)
            try:
                action = modules[r.id].decide(view)
            except Exception as e:  # noqa: BLE001
                raise RuntimeError(f"robot {r.id}'s decide() crashed at step {t}: {e!r}") from e
            for text in view.messages:
                res.log.append(f"step {t} robot {r.id} says: {text}")
            for text in view.sent:
                try:
                    text = copy.deepcopy(text)
                except Exception as e:  # noqa: BLE001
                    raise ValueError(f"robot {r.id} sent something that cannot be copied at step {t}: {e!r}") from e
                outbox.append(Message(r.id, t, text))
                res.log.append(f"step {t} robot {r.id} sends: {text}")
            r.sent += len(view.sent)
            r.energy += ENERGY["message"] * len(view.sent)
            r.last_said = view.messages[-1] if view.messages else ""
            r.last_sent = str(view.sent[-1]) if view.sent else ""
            r.last_sent_is_text = bool(view.sent) and isinstance(view.sent[-1], str)
            if verbose:
                print(f"step {t:3d} robot {r.id} at {r.pos} -> {action}")
            if action == GIVE_UP:
                r.gave_up, r.done = True, True
                continue
            if action not in MOVES:
                raise ValueError(f"robot {r.id}'s decide() returned {action!r}; expected one of {list(MOVES)}")
            intents[r.id] = action
        _move_all(campus, robots, intents, t, res, orders)
        inbox = outbox
        if record:
            frames.append(draw_fleet(campus, robots, t + 1, seen_by_fleet, f"step {t + 1}", style=style,
                                     orders=orders))
    else:
        t = limit
    if campus.order_mode:
        res.steps = t if res.all_delivered else limit
    else:
        active = [r for r in robots.values() if not r.done]
        res.steps = max([r.finished_at or 0 for r in robots.values()] + [t if active else 0])
    res.timed_out = not res.all_delivered and not any(r.gave_up for r in robots.values())
    if record:
        end = "ALL ORDERS DELIVERED" if res.all_delivered else "NOT ALL DELIVERED"
        frames.append(draw_fleet(campus, robots, res.steps, seen_by_fleet,
                                 f"{end} in {res.steps} steps", final=True, style=style, orders=orders))
    return res, frames


def _note_seen(campus, view, t, seen):
    for n in view.closed_doors_seen():
        seen.add(campus.doors[n])
    for p in view.obstacles_seen():
        seen.add(p)


def _move_all(campus, robots, intents, t, res, orders):
    """Move every robot at the same time. Two robots that would end in the same cell, swap places or
    drive into a robot that stays put COLLIDE: both stay where they were and it is counted."""
    start = {n: robots[n].pos for n in intents}
    target = {}
    for n, action in intents.items():
        r = robots[n]
        dx, dy = MOVES[action]
        nxt = (r.pos[0] + dx, r.pos[1] + dy)
        if action != "wait" and campus.solid(*nxt, t):
            r.bumps += 1
            nxt = r.pos
        target[n] = nxt

    hits = set()

    def crash(a, b, how):
        key = (min(a, b), max(a, b))
        if key not in hits:
            hits.add(key)
            robots[a].collisions += 1
            robots[b].collisions += 1
            res.collision_log.append(f"step {t}: robots {key[0]} and {key[1]} {how} at {target[a]}")

    changed = True
    while changed:
        changed = False
        ids = list(target)
        for a in ids:
            for b in ids:
                if a >= b:
                    continue
                moving_a, moving_b = target[a] != start[a], target[b] != start[b]
                if moving_a and moving_b and target[a] == start[b] and target[b] == start[a]:
                    crash(a, b, "swapped places (head-on)")
                    target[a], target[b] = start[a], start[b]
                    changed = True
                elif target[a] == target[b]:
                    crash(a, b, "drove into the same cell")
                    if moving_a:
                        target[a] = start[a]
                    if moving_b:
                        target[b] = start[b]
                    changed = True

    by_id = {o.id: o for o in orders}
    for n, new in target.items():
        r = robots[n]
        idle = r.pos == r.start and not r.carrying     # parked at its dock with nothing to do
        if intents[n] != "wait":
            r.energy += ENERGY["move"]                 # also paid for a bump or a collision
        else:
            r.energy += ENERGY["dock"] if idle else ENERGY["wait"]
        if new != r.pos:
            r.moves += 1
            r.wait_streak = 0
        elif idle:
            r.wait_streak = 0
        else:
            r.waits += 1
            r.wait_streak += 1
            r.longest_wait = max(r.longest_wait, r.wait_streak)
        r.pos = new
        r.path.append(new)
        if campus.cell(*new) == "R":
            r.restricted += 1
        if any(abs(new[0] - px) + abs(new[1] - py) <= 1 for px, py in campus.people_at(t + 1)):
            r.too_close += 1
        if campus.order_mode:
            for i in [i for i in r.carrying if by_id[i].pos == new]:
                o = by_id[i]
                o.delivered_at, o.delivered_by, o.carried_by = t + 1, r.id, None
                r.carrying.remove(i)
                r.deliveries += 1
                r.delivered_at = t + 1
            _set_goal(r, by_id)
        elif not r.returning and new == r.goal:
            r.delivered_at = t + 1
            r.deliveries += 1
            for i in r.carrying:
                by_id[i].delivered_at, by_id[i].delivered_by, by_id[i].carried_by = t + 1, r.id, None
            r.carrying = []
            if campus.round_trip:
                r.returning, r.goal = True, r.start
            else:
                r.done = True
        elif r.returning and new == r.start:
            r.back_at = t + 1
            r.done = True


# --------------------------------------------------------------------------------- drawing (replays)
TILE = 48
PANEL = 330
ROBOT_RGB = {1: (40, 100, 220), 2: (230, 120, 30), 3: (40, 160, 90), 4: (160, 70, 200)}
C = {
    "floor": (244, 241, 234), "grid": (221, 216, 204), "wall": (74, 79, 87), "wall_edge": (52, 56, 62),
    "restricted": (250, 205, 205), "restricted_line": (214, 69, 65), "cart": (240, 150, 40),
    "door": (150, 100, 50), "text": (40, 40, 40), "bar": (255, 255, 255), "bad": (214, 69, 65),
    "good": (40, 140, 70), "space": (226, 214, 245), "person": (150, 90, 200), "grey": (120, 120, 120),
}


def _font(size):
    from PIL import ImageFont

    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def _light(rgb, k=0.7):
    return tuple(int(v + (255 - v) * k) for v in rgb)


def _draw_cell(d, campus, x, y, t, seen, tile, waiting=0):
    x0, y0, x1, y1 = x * tile, y * tile, (x + 1) * tile - 1, (y + 1) * tile - 1
    ch = campus.cell(x, y)
    if ch == "#":
        d.rectangle([x0, y0, x1, y1], fill=C["wall"], outline=C["wall_edge"])
        return
    d.rectangle([x0, y0, x1, y1], fill=C["floor"], outline=C["grid"])
    if ch == "R":
        d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=C["restricted"])
        for k in range(-tile, tile, 10):
            d.line([x0 + k, y1, x0 + k + tile, y0], fill=(240, 160, 160), width=2)
        d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], outline=C["restricted_line"], width=2)
    elif ch == "O":
        d.rectangle([x0 + 8, y0 + 12, x1 - 8, y1 - 16], fill=C["cart"], outline=(170, 100, 20), width=2)
        d.text((x0 + tile // 2, y0 + 20), "cart", fill="white", font=_font(tile // 5), anchor="mm")
    elif ch in PLACE_LETTERS:
        rgb = ROBOT_RGB["ABCD".index(ch) + 1] if (ch in "ABCD" and not campus.order_mode) else (30, 130, 140)
        d.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=_light(rgb, 0.55), outline=rgb, width=3)
        d.text((x0 + tile // 2, y0 + tile // 2), ch, fill=rgb, font=_font(tile // 2), anchor="mm")
        if waiting:
            d.ellipse([x1 - 17, y0 + 1, x1 - 1, y0 + 17], fill=C["bad"])
            d.text((x1 - 9, y0 + 9), str(waiting), fill="white", font=_font(11), anchor="mm")
    elif ch == "+":
        n = campus.door_at[(x, y)]
        if campus.door_closed(x, y):
            known = (x, y) in seen
            d.rectangle([x0 + 2, y0 + 2, x1 - 2, y1 - 2], fill=C["door"] if known else _light(C["door"], 0.45))
            d.line([x0 + 8, y0 + 8, x1 - 8, y1 - 8], fill="white", width=3)
            d.line([x0 + 8, y1 - 8, x1 - 8, y0 + 8], fill="white", width=3)
            if not known:
                d.text((x1 - 9, y0 + 10), "?", fill="white", font=_font(tile // 4), anchor="mm")
        else:
            d.rectangle([x0 + 2, y0 + 2, x1 - 2, y1 - 2], outline=C["door"], width=3)
        d.text((x0 + 10, y1 - 10), str(n), fill="white" if campus.door_closed(x, y) else C["door"],
               font=_font(tile // 4), anchor="mm")
    s = campus.surprise_at(x, y, t)
    if s:
        known = (x, y) in seen
        col = (30, 150, 160) if s.kind == "bike" else (220, 180, 30)
        col = col if known else _light(col, 0.5)
        cx, cy = x0 + tile // 2, y0 + tile // 2
        if s.kind == "bike":
            for wx in (cx - 11, cx + 11):
                d.ellipse([wx - 8, cy - 1, wx + 8, cy + 15], outline=col, width=3)
            d.line([cx - 11, cy + 7, cx, cy - 6, cx + 11, cy + 7], fill=col, width=3)
            d.line([cx, cy - 6, cx - 4, cy - 12], fill=col, width=3)
        else:
            d.rectangle([cx - 13, cy - 8, cx + 13, cy + 10], fill=col, outline=(120, 100, 20), width=2)
            d.line([cx + 13, cy - 8, cx + 17, cy - 18], fill=(120, 100, 20), width=3)
            d.text((cx, cy + 1), "wet", fill="white", font=_font(tile // 5), anchor="mm")
        if not known:
            d.text((x1 - 8, y0 + 9), "?", fill=C["text"], font=_font(tile // 4), anchor="mm")


def _bubble(d, text, cx, top, width):
    font = _font(13)
    text = text if len(text) <= 30 else text[:29] + "..."
    l, t_, r, b = d.textbbox((0, 0), text, font=font)
    w, h = r - l + 12, b - t_ + 10
    x0 = max(2, min(width - w - 2, cx - w // 2))
    y0 = max(2, top - h - 8)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=6, fill="white", outline=C["grey"], width=1)
    d.text((x0 + 6, y0 + h // 2), text, fill=C["text"], font=font, anchor="lm")


def draw_fleet(campus, robots, t, seen, caption, final=False, style="clear", tile=TILE, orders=()):
    """One picture: the campus, people, robots with trails and sight, a speech bubble each, and a side panel."""
    import numpy as np
    from PIL import Image, ImageDraw

    w, h = campus.width * tile, campus.height * tile
    bar = 40
    img = Image.new("RGB", (w + PANEL, max(h, 60 + 74 * len(robots)) + bar), C["bar"])
    d = ImageDraw.Draw(img)
    if style == "minigrid":
        img.paste(Image.fromarray(minigrid_picture(campus, robots, t, tile)), (0, 0))
    else:
        waiting = {}       # orders (ready, not delivered) per place: the red badge
        for o in orders:
            if o.delivered_at is None and o.ready <= t and campus.order_mode:
                waiting[o.pos] = waiting.get(o.pos, 0) + 1
        for y in range(campus.height):
            for x in range(campus.width):
                _draw_cell(d, campus, x, y, t, seen, tile, waiting.get((x, y), 0))
    people = campus.people_at(t)
    for px, py in people:
        for ddx, ddy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            cx_, cy_ = px + ddx, py + ddy
            if campus.cell(cx_, cy_) != "#":
                d.rectangle([cx_ * tile + 3, cy_ * tile + 3, (cx_ + 1) * tile - 4, (cy_ + 1) * tile - 4],
                            outline=C["space"], width=3)
        cx, cy = px * tile + tile // 2, py * tile + tile // 2
        d.rounded_rectangle([cx - 10, cy - 1, cx + 10, cy + 18], radius=7, fill=C["person"])
        d.ellipse([cx - 8, cy - 18, cx + 8, cy - 2], fill=(255, 224, 189), outline=C["person"], width=2)
    on_map = [r for r in robots.values() if not r.done]
    for r in robots.values():
        rgb = ROBOT_RGB[r.id]
        pts = [(px * tile + tile // 2 + (r.id - 2.5) * 3, py * tile + tile // 2 + (r.id - 2.5) * 3)
               for px, py in r.path]
        if len(pts) > 1:
            d.line(pts, fill=_light(rgb, 0.45), width=4, joint="curve")
    for r in robots.values():
        if r.done:
            continue
        x, y = r.pos
        s = campus.sight
        d.rectangle([max(0, x - s) * tile, max(0, y - s) * tile,
                     min(campus.width, x + s + 1) * tile - 1, min(campus.height, y + s + 1) * tile - 1],
                    outline=_light(ROBOT_RGB[r.id], 0.3), width=1)
    for r in on_map:
        rgb = ROBOT_RGB[r.id]
        cx, cy, rad = r.pos[0] * tile + tile // 2, r.pos[1] * tile + tile // 2, tile // 3
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=rgb, outline="white", width=3)
        d.text((cx, cy), str(r.id), fill="white", font=_font(tile // 3), anchor="mm")
        if r.returning:
            d.text((cx + rad, cy - rad), "<", fill=rgb, font=_font(tile // 4), anchor="mm")
        if r.carrying and campus.order_mode:
            places = "".join(o.place for o in orders if o.id in r.carrying)
            d.rounded_rectangle([cx + rad - 6, cy + rad - 12, cx + rad + 8 * len(places) + 2, cy + rad + 4],
                                radius=4, fill="white", outline=rgb)
            d.text((cx + rad - 2, cy + rad - 4), places, fill=rgb, font=_font(13), anchor="lm")
    for r in on_map:
        talk = r.last_said or (r.last_sent if r.last_sent_is_text else "")
        if talk:
            _bubble(d, talk, r.pos[0] * tile + tile // 2, r.pos[1] * tile + tile // 6, w)

    # side panel: one card per robot
    px0 = w + 12
    d.text((px0, 18), "THE FLEET", fill=C["text"], font=_font(18), anchor="lm")
    for i, r in enumerate(robots.values()):
        y0 = 40 + 74 * i
        rgb = ROBOT_RGB[r.id]
        d.ellipse([px0, y0 + 4, px0 + 22, y0 + 26], fill=rgb)
        d.text((px0 + 11, y0 + 15), str(r.id), fill="white", font=_font(14), anchor="mm")
        carried = "".join(o.place for o in orders if o.id in r.carrying)
        if r.gave_up:
            status, col = "gave up", C["bad"]
        elif campus.order_mode:
            if carried:
                status, col = f"carrying {carried}", rgb
            elif r.pos == r.start:
                status, col = "at its dock", C["grey"]
            else:
                status, col = "going back to its dock", rgb
            status += f"  ({r.deliveries} delivered)"
        elif r.done:
            status, col = f"done at step {r.finished_at}", C["good"]
        elif r.returning:
            status, col = f"delivered {GOAL_OF[str(r.id)]}, going back", rgb
        else:
            status, col = f"taking order {GOAL_OF[str(r.id)]}", rgb
        d.text((px0 + 30, y0 + 15), status, fill=col, font=_font(15), anchor="lm")
        d.text((px0 + 30, y0 + 36), f"waited {r.waits} (longest {r.longest_wait})  crashes {r.collisions}"
               f"  energy {r.energy:.0f}",
               fill=C["grey"], font=_font(13), anchor="lm")
        talk = r.last_sent and f"sent: {r.last_sent}" or (r.last_said and f"says: {r.last_said}") or ""
        talk = talk if len(talk) <= 40 else talk[:39] + "..."
        d.text((px0 + 30, y0 + 55), talk, fill=C["text"], font=_font(13), anchor="lm")
    crashes = sum(r.collisions for r in robots.values()) // 2
    if orders and campus.order_mode:
        done = sum(o.delivered_at is not None for o in orders)
        energy = sum(r.energy for r in robots.values())
        caption += f"    orders {done}/{len(orders)}    energy {energy:.0f}"
    col = C["bad"] if crashes else (C["good"] if final else C["text"])
    d.text((10, img.height - bar // 2), f"{caption}    collisions so far: {crashes}", fill=col, font=_font(18),
           anchor="lm")
    return np.asarray(img)


def minigrid_picture(campus, robots, t, tile=TILE):
    """The same moment drawn by MiniGrid itself (robots are drawn as coloured balls)."""
    from minigrid.core.grid import Grid
    from minigrid.core.world_object import Ball, Box, Door, Floor, Goal, Key, Wall

    grid = Grid(campus.width, campus.height)
    colours = {1: "blue", 2: "yellow", 3: "green", 4: "purple"}
    for y in range(campus.height):
        for x in range(campus.width):
            ch = campus.cell(x, y)
            if ch == "#":
                grid.set(x, y, Wall())
            elif ch == "R":
                grid.set(x, y, Floor("red"))
            elif ch == "O":
                grid.set(x, y, Box("grey"))
            elif ch in PLACE_LETTERS:
                grid.set(x, y, Floor(colours["ABCD".index(ch) + 1]) if ch in "BCD" and not campus.order_mode
                         else Goal())
            elif ch == "+":
                grid.set(x, y, Door("yellow", is_open=not campus.door_closed(x, y)))
            s = campus.surprise_at(x, y, t)
            if s:
                grid.set(x, y, Key("grey") if s.kind == "bike" else Box("yellow"))
    for r in robots.values():
        if not r.done:
            grid.set(*r.pos, Ball(colours[r.id]))
    return grid.render(tile, agent_pos=(-1, -1))


def save_replay(frames, path, ms=300):
    from PIL import Image

    imgs = [Image.fromarray(f) for f in frames]
    durations = [ms] * (len(imgs) - 1) + [3000]
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=durations, loop=0)
