#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the GUI tests in the real FreeCAD, with a throwaway user profile.

On Windows and macOS the tests open a real FreeCAD window. Leave mouse and keyboard alone.

run.py             behaviour tests, then the shortcut comparison
run.py -k tree     only the behaviour tests whose name contains "tree"
run.py --part 1/2  only the first half of the behaviour tests
run.py --shortcuts only the shortcut comparison
run.py --config F  with F as the user's config file
run.py --config F --no-defaults
                   the same without any built-in key, to see if F has them all
run.py --show      use your own display instead of a virtual one

The parts do not depend on each other. To save time, run "--part 1/2" and
"--part 2/2" at the same time, then "--shortcuts". More than two FreeCADs at
once can upset the timing of the tests.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from freecad_env import (  # noqa: E402
    GUI,
    MAC,
    WINDOWS,
    make_link,
    mod_folder,
    program,
    remove_link,
)

# Shortcuts the addon is allowed to take over in the 3D view, on purpose: none,
# but Space where a config file makes it the leader.
TAKEN = {"Space"}

parser = argparse.ArgumentParser()
parser.add_argument("-k", default="")
parser.add_argument("--part", default="")
parser.add_argument("--config", type=Path)
parser.add_argument("--no-defaults", action="store_true")
parser.add_argument("--shortcuts", action="store_true")
parser.add_argument("--show", action="store_true")
args = parser.parse_args()
args.show = args.show or WINDOWS or MAC


def start(script, addon=True):
    """Run a script in a fresh FreeCAD and return the JSON that it writes."""
    with tempfile.TemporaryDirectory(prefix="vim-bindings-", ignore_cleanup_errors=True) as home:
        result = Path(home) / "result.json"
        env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        env |= {
            "HOME": home,
            "FREECAD_USER_HOME": home,
            "LOCALAPPDATA": home,  # the config file of the addon is below it
            "RESULT": str(result),
            "ONLY": args.k,
            "PART": args.part,
            "NO_DEFAULTS": "1" if args.no_defaults else "",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        mod = mod_folder(env)
        if Path(home).resolve() not in mod.resolve().parents:
            raise SystemExit(f"Stopped: FreeCAD would use your real profile ({mod})")
        link = mod / ROOT.name
        if addon:
            mod.mkdir(parents=True, exist_ok=True)
            make_link(link, ROOT)
        if addon and args.config:
            config = Path(home, "" if WINDOWS else ".config", "freecad-vim", "init.py")
            config.parent.mkdir(parents=True)
            shutil.copy(args.config, config)
        command = [program(GUI, "FREECAD"), str(ROOT / "tests/gui" / script)]
        if not args.show:
            if not shutil.which("xvfb-run"):
                raise SystemExit("Install xvfb-run (Arch: xorg-server-xvfb), or use --show")
            env["QT_QPA_PLATFORM"] = "xcb"
            env.pop("WAYLAND_DISPLAY", None)
            if shutil.which("openbox"):  # activates the main window again after a dialog
                command = ["sh", "-c", 'openbox & exec "$@"', "sh", *command]
            # two that start at once must not pick the same display
            number = str(100 + os.getpid() % 1000 * 2 + addon)
            command = ["xvfb-run", "-a", "-n", number, "-s", "-screen 0 1600x1000x24", *command]
        try:
            done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=900)
            output = done.stdout + done.stderr
        except subprocess.TimeoutExpired as error:
            output = f"timed out: {error}"
        finally:
            if addon:
                remove_link(link)  # before the temporary folder is deleted
        if not result.exists():
            raise SystemExit(f"{script} wrote no result.\n{output[-3000:]}")
        return json.loads(result.read_text())


failed = 0
for name, problem in ({} if args.shortcuts else start("behaviour.py")).items():
    print("FAIL" if problem else "ok  ", name)
    if problem:
        failed += 1
        print("     " + problem.strip().replace("\n", "\n     "))
        if os.environ.get("GITHUB_ACTIONS"):  # also on the page of the run, without a login
            print(
                f"::error title={name}::" + problem.strip().replace("%", "%25").replace("\n", "%0A")
            )

if not args.k and not args.part:
    # macOS has one active program, and only that one gets shortcuts
    with ThreadPoolExecutor(1 if MAC else 2) as pool:
        before, after = pool.map(lambda addon: start("shortcuts.py", addon), (False, True))
    for workbench, shortcuts in before.items():
        allowed = TAKEN if args.config else set()
        fired = sum(bool(v) for v in shortcuts.values())
        lost = {
            k: (v, after[workbench].get(k))
            for k, v in shortcuts.items()
            if after[workbench].get(k) != v and k not in allowed
        }
        print(
            "FAIL" if lost or not fired else "ok  ", f"{workbench}: {fired} shortcuts", lost or ""
        )
        failed += bool(lost or not fired)

print(f"\n{failed} failed")
sys.exit(bool(failed))
