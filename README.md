# Robot fleet: the Lunch Rush Challenge

The challenge and how it is scored: **[CHALLENGE.md](CHALLENGE.md)**.

## Set up (first time, about 10 minutes)

You need the same laptop setup as in the workshop: **Docker Desktop**, **Git** and **VS Code** with the
**Dev Containers** extension.

1. Start Docker Desktop and wait until it says **Engine running**.
2. Get the project. Open a terminal on your laptop (Windows: PowerShell, Mac: Terminal), go to a folder of your
   choice (Windows: **not** OneDrive or the Desktop), for example:
   ```
   cd Documents
   git clone https://github.com/thanhlecongg/JC1WorkshopRobotChallenge.git fleet
   ```
3. VS Code → **File → Open Folder…** → choose the **fleet** folder → click **Reopen in Container** when VS Code offers
   it (or press F1 and type *Reopen in Container*). The first time, it downloads the workshop image: this can take a
   few minutes. Wait until the bottom-left corner shows **Dev Container**.
4. **Terminal → New Terminal**. The terminal already starts in the fleet folder: type every command below there.
   Run:
   ```
   python check.py
   ```
   It must end with `All checks passed.`
5. Your instructor gives you an **access key** for the coding agent. In the Explorer (left bar), open the file **`.env`**,
   replace `paste-your-key-here` with your key, and **Save**.
6. Run `python check.py` again. If it says *this terminal is old*, click **+** in the terminal panel for a new terminal
   and run it once more. It must say `note access key found` and `All checks passed.`
7. First run:
   ```
   python run.py tests/level1/02_one_exit.txt --replay
   ```
   Open `out/02_one_exit.gif` in the Explorer to watch it. The robots crash into each other: see the next section.

**Next time:** start Docker Desktop → VS Code → **File → Open Recent → fleet [Dev Container]**.

**The starting fleet fails on purpose.** `controller.py` is the robot from the workshop: it does not know about the
other robots, closed doors or orders that wait. At the start most runs say NOT VALID (collisions, TIMED OUT),
`python -m pytest -q` shows about 23 failed and 2 passed, and `python score.py` shows about 69 of 403 valid runs.
That is normal: making them valid, fast and cheap is the challenge.

## Folder structure

```
fleet/
├── CHALLENGE.md          the challenge and the score
├── AGENTS.md             instructions for the coding agent (codex)
├── controller.py         YOUR FLEET: every robot runs its own copy of decide(view). Change this.
├── fleetlib.py           the campus world on MiniGrid and its rules (do not change). The View class lists
│                         everything a robot can see and do.
├── run.py                run ONE map and save a GIF to watch
├── score.py              run EVERY map and show your score
├── check.py              check that your setup works
├── tests/
│   ├── test_fleet.py     the rule tests (python -m pytest -q)
│   ├── cases.py          the 25 test runs (map + seed)
│   └── level1/ … level5/ the test maps; the first line of each says what makes it hard
├── campuses/
│   ├── cases.py          the door scenarios of every campus
│   └── maps/             100 campuses b01 … b100, with 1-4 robots and 2-12 orders
├── maps/                 two example campuses (also used in the tests: do not change them), and TEMPLATE.txt
│                         (every map symbol and option) to draw your own
└── out/                  GIFs and score.csv (created by check.py or your first run)
```

## The main commands

**1. Watch one map (to understand and debug)**
```
python run.py tests/level1/02_one_exit.txt --replay
```
The GIF is saved in `out/02_one_exit.gif`: click it in the Explorer to watch. The terminal shows what happened:
orders delivered, average delivery time, energy, collisions, and one line per robot:

| column | meaning |
|---|---|
| `last-at` / `back` | step of its last delivery / step it got back to its start (`return` maps) |
| `moves` / `waits` | steps it moved / steps it did not move (it waited, or a collision or bump stopped it) |
| `longest-wait` | most steps in a row without moving |
| `bumps` | tried to drive into a wall, closed door or obstacle |
| `restricted` / `too-close` | steps in `R` / steps too close to a person (must both be 0) |
| `sent` / `energy` | messages sent / energy used |

`VALID` or `NOT VALID` at the end.

For a campus, give its name and a door scenario (`closed doors 3` means door number 3 is closed; doors are numbered
left to right, then top to bottom, and every `+` cell is one door, so `++` is two doors):
```
python run.py b07 --scenario 2 --replay
```
Add `--log` to print every message the robots sent (the starting fleet sends none, so it shows nothing yet).
Campuses use `--scenario`; the test maps and `maps/campus*.txt` use `--seed 3` for another day (other random doors).

**2. See your score and where you stand**
```
python score.py --quick      about 10 s: the 25 test runs + scenario 1 of each campus (125 runs)
python score.py              about 1 min: everything (403 runs). This is your score.
```
It shows its progress, then prints valid runs, delivered orders, average delivery time and total energy, and lists
the runs that are not valid yet, each with the `python run.py ...` command to watch it. Every run is in `out/score.csv`.

**Other**
```
python -m pytest -q      the rule tests (25 runs). The output is long while tests fail: each failure ends with
                         "Watch it: python run.py ..." to see that map.
python check.py          check the setup (first time, or when something looks broken)
codex                    start the coding agent (needs the key in .env). It asks before it changes a file.
                         Quit with Ctrl+C twice.
```

**Save your work:** Source Control (left bar) → type a message → **Commit**. Do this every time the score gets better.

Your private key lives in `.env` (Git never uploads this file): never share it, photograph it, or upload it.
