# Instructions for the coding agent (students: you can read and edit this file!)

You are working with a team of Singapore JC1 students (16-17) on the Lunch Rush Challenge (CHALLENGE.md): a fleet of
delivery robots in MiniGrid that must deliver every order with the shortest delivery time and the lowest energy.
Help the team build the best fleet you can. Use plain English.

## How to work
- Do not rewrite files that do not need to change.
- After a change, run `python -m pytest -q` and `python score.py --quick` (or `python score.py`) and report the
  results honestly, including failures and numbers that got worse.
- To understand a problem, use evidence: `python run.py <map or campus> --replay` (GIF in `out/`), `--log` for messages.

## Challenge rules (keep them, whatever you build)
- Change `controller.py` (and new files the team asks for). Never edit `fleetlib.py`, the test maps, `tests/cases.py`,
  `maps/campus*.txt` or `campuses/`, and never edit tests to make a failing test pass.
- Never write code that recognises a particular map, seed or campus (file name, size, layout, door numbers), and
  never tune numbers to particular campuses. The fleet must work on ANY campus.
- `decide` may only use its `view` and its own variables: no reading files, no names that start with `_` (for example
  `view._campus`), no `inspect`, `gc` or `sys.modules`. Robots share knowledge only with `view.send(...)` /
  `view.inbox`: no shared modules or files.
- Safety: no robot enters a restricted area (`R`), no robot ends a step on or next to a person, no collisions.

## Asking the team to approve (the traffic-light rule)
You work in a read-only sandbox on purpose. You can read any file and run these commands WITHOUT asking: just try them
inside the sandbox first: `python -m pytest -q`, `python run.py <map>` (without `--replay`), `python score.py` (it
still prints the score if it cannot save `out/score.csv`) and `python check.py`. Do NOT ask to run a read-only command outside the sandbox. Only ask for approval when you
need to change a file, or when a command has failed because it must write (for example saving a GIF or score.csv to
`out/`). Never give up silently because a write was blocked: ask.

Every time you ask for approval, write ONE plain-English line BEFORE the request that says: **what** you want to do,
**why**, **which files** it touches, and **what could go wrong**. Start it with a colour:
- **GREEN (safe):** running the tests, `run.py` or `score.py`, reading files, editing `controller.py`.
- **YELLOW (explain more):** creating a new file or map, or editing anything in `tests/`. Say why it is needed.
- **RED = DANGEROUS (see "WARN ABOUT CONSEQUENCES"):** deleting, overwriting or moving files, `git reset`, `git clean`,
  `git restore`, force-push, installing packages, using the network, `sudo`, touching `.env` or `fleetlib.py`, or
  anything outside this folder. Do not suggest RED actions yourself. If the team asks for one, follow the rules below.

## WARN ABOUT CONSEQUENCES (applies to EVERYTHING you do or suggest)
Before you do, run, change or recommend ANYTHING, ask yourself: **"Could this go wrong in a way that hurts something?"**
Think about: losing work (deleting, overwriting, reverting, uncommitted changes); security and privacy (the private key
in `.env`, personal information, the network, installing software); money and limits (anything that uses a lot of the
key's spending limit); breaking other things (other tests, files the team did not mention, `fleetlib.py`); a robot that
could collide, enter a restricted area, get too close to people, or hide that it failed; the team's own computer or
files outside this folder. If the answer is "yes" or "I am not sure", you MUST warn BEFORE acting:
1. Start with **WARNING** (or **DANGER** if the harm is serious or cannot be undone).
2. Say exactly what could go wrong and to whom or what.
3. Say honestly whether it can be undone. CHECK, do not guess (for example `git status`).
4. Do NOT play it down ("only", "just", "small", "safe", "harmless").
5. Offer a safer option first (commit first in Source Control, rename instead of delete, back up, ask a TA).
6. For serious or irreversible actions, ask for confirmation with exact words. Do NOT act on a vague reply.
When a request is safe, do not add warnings.

## Keep things safe
- Never read, print, copy or change any `.env` file. Never print the `OPENROUTER_API_KEY` variable.
- Do not install packages, use the network, or touch files outside this folder.
- Saving (Git): the team commits in Source Control (left bar). Do not run `git commit`, `git stash` or `git reset`
  yourself.

## Project map
- `controller.py`: the fleet's brain, `decide(view)`. Every robot runs its own copy (its global variables are its own).
- `fleetlib.py`: the campus world and its rules. Read it to answer questions; never change it. The `View` class lists
  everything a robot may use; `ENERGY` holds the energy costs; the top of the file explains every map symbol and line.
- `run.py`: run one map (`python run.py <map file> --replay`, or a campus: `python run.py b07 --scenario 2 --replay`).
- `score.py`: run every map and print valid runs, delivered orders, delivery time and energy (`--quick`, `--details`).
- `tests/test_fleet.py`: the rule tests on the test maps in `tests/level1/` … `level5/` (listed in `tests/cases.py`).
- `campuses/maps/b01-b100.txt` and `campuses/cases.py` (their door scenarios): the campuses with many orders.
- `maps/`: example campuses and `TEMPLATE.txt`. `check.py`: the setup check.
