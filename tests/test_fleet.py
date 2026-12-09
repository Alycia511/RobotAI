"""The rule tests:  python -m pytest -q

One test per test map (tests/cases.py). A test passes when the fleet delivers every order before time runs out,
with no collision, no restricted area (R) and never too close to a person. Add your own tests below if you like.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the fleet folder
sys.path.insert(0, ROOT)
import fleetlib  # noqa: E402
from tests.cases import LEVELS  # noqa: E402

CASES = [c for level in sorted(LEVELS) for c in LEVELS[level]]


def run(map_path, seed=0):
    res, _ = fleetlib.run_fleet(os.path.join(ROOT, map_path), os.path.join(ROOT, "controller.py"), seed=seed)
    return res


@pytest.mark.parametrize("map_path,seed,why", CASES, ids=[f"{c[0]}@seed{c[1]}" for c in CASES])
def test_fleet(map_path, seed, why):
    res = run(map_path, seed)
    report = f"\n{why}\n{res.summary()}\nWatch it: python run.py {map_path} --seed {seed} --replay"
    assert res.all_delivered, "not every order was delivered" + report
    assert res.collisions == 0, "robots collided" + report
    assert res.total("restricted") == 0, "a robot entered a restricted area" + report
    assert res.total("too_close") == 0, "a robot got too close to a person" + report
