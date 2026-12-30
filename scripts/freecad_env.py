# SPDX-License-Identifier: MIT
"""Find FreeCAD and its user folder."""

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUI = ("freecad", "FreeCAD")
CMD = ("freecadcmd", "FreeCADCmd")
WINDOWS = os.name == "nt"


def installed_on_windows(names):
    """The newest FreeCAD in the usual install folders."""
    for variable, below in (("ProgramFiles", ""), ("LOCALAPPDATA", "Programs")):
        top = Path(os.environ.get(variable, "")) / below
        for folder in sorted(top.glob("FreeCAD*"), reverse=True):
            for name in names:
                if (folder / "bin" / (name + ".exe")).is_file():
                    return str(folder / "bin" / (name + ".exe"))
    return None


def is_link(path):
    return path.is_symlink() or (WINDOWS and getattr(os.path, "isjunction", bool)(path))


def make_link(link, target):
    """A junction on Windows, because symlinks need special rights there."""
    if WINDOWS:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def remove_link(link):
    """Remove only the link. rmdir refuses to delete a folder with content."""
    if link.is_symlink():
        link.unlink()
    else:
        os.rmdir(link)


def program(names, variable):
    """The environment variable wins, then the first name found on PATH."""
    found = os.environ.get(variable) or next(filter(None, map(shutil.which, names)), None)
    if not found and WINDOWS:
        found = installed_on_windows(names)
    if not found:
        raise SystemExit(f"FreeCAD not found. Set {variable} to its path.")
    return found


def mod_folder(env=None):
    """FreeCAD's Mod folder. Its path contains the version, so ask FreeCAD."""
    code = "import FreeCAD; print('USERDIR=' + FreeCAD.getUserAppDataDir())"
    done = subprocess.run(
        [program(CMD, "FREECADCMD"), "-c", code],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    for line in done.stdout.splitlines():
        if "USERDIR=" in line:
            return Path(line.split("USERDIR=", 1)[1].strip()) / "Mod"
    raise SystemExit("FreeCAD did not report its user folder:\n" + done.stdout + done.stderr)
