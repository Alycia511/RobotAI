"""Checks that the sandbox works. Run in the VS Code terminal:  python check.py"""
import os
import sys

problems = []


def step(name, fn):
    try:
        fn()
        print(f"  ok   {name}")
    except Exception as e:  # noqa: BLE001
        problems.append(name)
        print(f"  FAIL {name}: {e}")


def t_import():
    import gymnasium, minigrid  # noqa: F401, E401

    print(f"       minigrid {minigrid.__version__}, python {sys.version.split()[0]}")


def t_run():
    import fleetlib

    res, frames = fleetlib.run_fleet("tests/level2/01_closed_door.txt", ["controller.py"], max_steps=5, record=True)
    assert res.robots and frames and frames[0].ndim == 3, "could not run the fleet or draw the map"
    os.makedirs("out", exist_ok=True)
    fleetlib.save_replay(frames, "out/check.gif")


def t_write():
    os.makedirs("out", exist_ok=True)
    p = "out/.write_test"
    open(p, "w").write("ok")
    os.remove(p)


def t_agent():
    import shutil

    assert shutil.which("codex"), "codex not found"


HERE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(HERE, ".env")
BASHRC = os.path.expanduser("~/.bashrc")
MARK = "# robot fleet: load the access key from"


def read_key(path):
    """The key written in a .env file (never printed)."""
    try:
        for line in open(path, encoding="utf-8"):
            if line.strip().startswith("OPENROUTER_API_KEY="):
                return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return ""


def real(k):
    return bool(k) and not k.startswith("paste") and len(k) > 20


def key_setup():
    """Students paste the key into fleet/.env. Every NEW terminal then loads it: no Rebuild needed."""
    if not os.path.exists(ENV_FILE):
        try:
            with open(ENV_FILE, "w", encoding="utf-8") as f:
                f.write("OPENROUTER_API_KEY=paste-your-key-here\n")
        except OSError:
            pass
    file_key = read_key(ENV_FILE)
    env_key = os.environ.get("OPENROUTER_API_KEY", "")
    if real(file_key):
        try:
            text = open(BASHRC, encoding="utf-8").read() if os.path.exists(BASHRC) else ""
            if f"{MARK} {ENV_FILE}" not in text:
                with open(BASHRC, "a", encoding="utf-8") as f:
                    f.write(f"\n{MARK} {ENV_FILE}\n"
                            f"[ -f \"{ENV_FILE}\" ] && export OPENROUTER_API_KEY=\"$(sed -n 's/^OPENROUTER_API_KEY=//p' "
                            f"\"{ENV_FILE}\" | head -1 | tr -d '\\r\"[:space:]')\"\n")
        except OSError:
            pass
        if not file_key.startswith("sk-or-"):
            print("  note the key in fleet/.env does not start with sk-or- : check you pasted all of it")
        if env_key == file_key:
            print("  note access key found")
        else:
            # A codex background helper started before the key was saved still has the old (empty) key: stop it.
            # The next `codex` starts a fresh one that has the key.
            try:
                import subprocess
                subprocess.run(["pkill", "-f", "app-server-daemon"], capture_output=True, timeout=5)
            except Exception:  # noqa: BLE001
                pass
            print("  note access key saved, but THIS terminal is old and has no key.")
            print("       Quit codex if it is open (Ctrl+C twice), click + in the terminal panel for a NEW terminal,")
            print("       then run python check.py again (it must say: access key found)")
    elif real(env_key):
        print("  note access key found")
    else:
        print("  note no access key yet: open fleet/.env (Explorer), replace paste-your-key-here with your key,"
              " Save, then run python check.py again")


print("Running checks...")
step("MiniGrid imports", t_import)
step("The fleet runs and a replay is drawn", t_run)
step("Can write to your project folder", t_write)
step("Coding agent is installed", t_agent)
key_setup()

if problems:
    print("\nSomething is not right:", ", ".join(problems), "\nTake a screenshot and send it to the instructors.")
    sys.exit(1)
print("\nAll checks passed. Your fleet is ready.")
