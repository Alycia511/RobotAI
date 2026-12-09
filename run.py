"""Run your fleet on ONE map and watch it.

  python run.py tests/level2/01_closed_door.txt --replay    a test map; the GIF is saved in out/ (click it to watch)
  python run.py b07 --scenario 2 --replay                   campus b07 with the doors of scenario 2 closed
  python run.py maps/campus.txt --seed 3 --replay           a map with random doors: --seed picks another day
  python run.py b07 --log                                   also print every message the robots sent

It prints what happened: orders delivered, delivery time, energy, collisions, and a line per robot.
"""
import argparse
import importlib.util
import os

import fleetlib

HERE = os.path.dirname(os.path.abspath(__file__))


def campus(name, scenario):
    """The map file and closed doors of campus `name` (b01 ... b100), scenario 1, 2, 3 or 4."""
    spec = importlib.util.spec_from_file_location("_campuses", os.path.join(HERE, "campuses", "cases.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for m, scenarios in module.CAMPUSES:
        if os.path.splitext(os.path.basename(m))[0] == name:
            if not 1 <= scenario <= len(scenarios):
                raise SystemExit(f"{name} has scenarios 1 to {len(scenarios)}")
            return os.path.join(HERE, m), scenarios[scenario - 1]
    raise SystemExit(f"No map file and no campus called {name!r} (campuses are b01 ... b100)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("map", help="a map file, or a campus name like b07")
    ap.add_argument("--scenario", type=int, default=1, help="campuses only: which door scenario (default 1)")
    ap.add_argument("--seed", type=int, default=0, help="maps with random doors or bicycles: which day (default 0)")
    ap.add_argument("--replay", action="store_true", help="save a GIF in out/")
    ap.add_argument("--log", action="store_true", help="print every message and say()")
    ap.add_argument("-v", "--verbose", action="store_true", help="print every robot's move")
    ap.add_argument("--max-steps", type=int, default=None, help="time limit (default: the map's)")
    ap.add_argument("--style", choices=["clear", "minigrid"], default="clear", help="replay look (default: clear)")
    ap.add_argument("--controller", default="controller.py", help=argparse.SUPPRESS)
    a = ap.parse_args()

    if os.path.exists(a.map):
        path, closed, name = a.map, None, os.path.splitext(os.path.basename(a.map))[0]
        if a.seed:
            name += f"_seed{a.seed}"
    else:
        path, closed = campus(a.map, a.scenario)
        name = f"{a.map}_scenario{a.scenario}"
    res, frames = fleetlib.run_fleet(path, a.controller, seed=a.seed, max_steps=a.max_steps, record=a.replay,
                                     verbose=a.verbose, style=a.style, closed=closed)
    world = fleetlib.Campus(path, a.seed, closed=closed)
    shut = ", ".join(str(d) for d in sorted(world.closed)) or "none"
    print(f"{name}: closed doors {shut}; surprise obstacles {len(world.surprises)}")
    if a.log:
        for line in res.log:
            print("  " + line)
    print(res.summary())
    print("VALID" if res.valid else
          "NOT VALID. A valid run needs: every order delivered in time, no collision, no R, never too close to a person.")
    if a.replay and frames:
        os.makedirs("out", exist_ok=True)
        out = os.path.join("out", name + ".gif")
        fleetlib.save_replay(frames, out)
        print("replay saved to", out)


if __name__ == "__main__":
    main()
