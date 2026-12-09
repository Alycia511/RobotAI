"""Your score:  python score.py

  python score.py              everything: the 25 test runs + the 100 campuses (each with 3-4 door scenarios)
  python score.py --quick      a first look: the test runs + only scenario 1 of each campus
  python score.py --details    also print one line per run

A run is VALID if every order is delivered with no collision, no restricted area (R) and never too close to a person.
For every group of maps it shows: valid runs, delivered orders, average delivery time and total energy.
At the end it lists runs that are not valid yet, with the command to watch them.
Every run is also written to out/score.csv.
"""
import argparse
import csv
import importlib.util
import os
import sys
import time

import fleetlib

HERE = os.path.dirname(os.path.abspath(__file__))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def all_runs(quick=False):
    """(group, label, map, seed, closed doors, replay command) for every run in the score."""
    runs = []
    for level, cases in sorted(load("tests/cases.py", "_cases").LEVELS.items()):
        for m, seed, _ in cases:
            day = f" --seed {seed}" if seed else ""
            runs.append(("test maps", m + day, m, seed, None, f"python run.py {m}{day} --replay"))
    for m, scenarios in load("campuses/cases.py", "_campuses").CAMPUSES:
        name = os.path.splitext(os.path.basename(m))[0]
        for k, closed in enumerate(scenarios[:1] if quick else scenarios, 1):
            runs.append(("campuses", f"{name} scenario {k}", m, 0, closed,
                         f"python run.py {name} --scenario {k} --replay"))
    return runs


class Crashed:
    """A run where decide() crashed. It counts as the worst case: nothing delivered (every order counts until the
    time limit) and every robot paying 1 energy on every step."""

    def __init__(self, map_path, seed, closed, error):
        campus = fleetlib.Campus(map_path, seed, closed=closed)
        self.limit = campus.max_steps
        self.orders = campus.order_lines
        self.error = error
        self.valid, self.delivered, self.collisions, self.steps = False, 0, 0, self.limit
        self.energy = float(self.limit * len(campus.starts))
        self.avg_delivery_time = (round(sum(self.limit - ready for _, _, ready in self.orders) / len(self.orders), 2)
                                  if self.orders else 0.0)


def problem(res):
    if isinstance(res, Crashed):
        return f"CRASHED: {res.error}"
    parts = []
    if res.delivered < len(res.orders):
        parts.append(f"{len(res.orders) - res.delivered} not delivered")
    if res.collisions:
        parts.append(f"{res.collisions} collisions")
    if res.total("restricted"):
        parts.append("entered R")
    if res.total("too_close"):
        parts.append("too close to a person")
    return ", ".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="only scenario 1 of each campus")
    ap.add_argument("--details", action="store_true", help="one line per run")
    ap.add_argument("--controller", default="controller.py", help=argparse.SUPPRESS)
    a = ap.parse_args()

    started, rows, failing = time.time(), [], []
    totals = {}
    runs = all_runs(a.quick)
    print(f"Running {len(runs)} runs (the test runs, then the campuses)...", flush=True)
    for i, (group, label, m, seed, closed, command) in enumerate(runs, 1):
        if not a.details:
            valid = sum(r["valid"] for r in rows)
            if sys.stdout.isatty():
                print(f"\r  {i}/{len(runs)} runs  ({valid} valid so far)  now: {label:40}", end="", flush=True)
            elif i % 50 == 0:
                print(f"  {i}/{len(runs)} runs  ({valid} valid so far)", flush=True)
        try:
            res, _ = fleetlib.run_fleet(os.path.join(HERE, m), os.path.join(HERE, a.controller), seed=seed,
                                        closed=closed)
        except (RuntimeError, ValueError) as e:      # decide() crashed or returned a wrong action
            res = Crashed(os.path.join(HERE, m), seed, closed, e)
        n = len(res.orders)
        t = totals.setdefault(group, dict(runs=0, valid=0, delivered=0, orders=0, time=0.0, energy=0.0))
        t["runs"] += 1
        t["valid"] += res.valid
        t["delivered"] += res.delivered
        t["orders"] += n
        t["time"] += res.avg_delivery_time * n
        t["energy"] += res.energy
        rows.append(dict(group=group, run=label, valid=res.valid, delivered=res.delivered, orders=n,
                         delivery_time=res.avg_delivery_time, energy=res.energy, steps=res.steps,
                         collisions=res.collisions))
        if not res.valid:
            failing.append((label, problem(res), command))
        if a.details:
            print(f"{label:52} {'valid' if res.valid else 'NOT VALID':9} {res.delivered:3}/{n:<3} "
                  f"time {res.avg_delivery_time:7.1f}  energy {res.energy:8.1f}", flush=True)

    if not a.details and sys.stdout.isatty():
        print("\r" + " " * 90 + "\r", end="")
    saved = "out/score.csv"
    try:
        os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
        with open(os.path.join(HERE, "out", "score.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    except OSError as e:
        saved = f"not saved ({e.strerror}: could not write out/score.csv)"

    print(f"\n{'':10} {'valid runs':>12} {'delivered':>16} {'delivery time':>14} {'energy':>11}")
    for group in ("test maps", "campuses", "TOTAL"):
        if group == "TOTAL":
            t = {k: sum(g[k] for g in totals.values()) for k in ("runs", "valid", "delivered", "orders", "time", "energy")}
        else:
            t = totals[group]
        print(f"{group:10} {t['valid']:>6} / {t['runs']:<5} {t['delivered']:>7} / {t['orders']:<6} "
              f"{t['time'] / t['orders']:14.1f} {t['energy']:11.1f}")
    print("\nvalid runs: more is better | delivery time (steps per order): lower is better | energy: lower is better")

    if failing:
        print(f"\nNot valid yet ({len(failing)} runs). The first ones, and how to watch them:")
        for label, why, command in failing[:8]:
            print(f"  {label}: {why}\n      watch: {command}")
    else:
        print("\nEvery run is valid.")
    print(f"\nAll runs: {saved}   ({time.time() - started:.0f} s)")


if __name__ == "__main__":
    main()
