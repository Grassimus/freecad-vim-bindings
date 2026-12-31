# SPDX-License-Identifier: MIT
"""Apply the user's config file: at startup, with :source, and open it with :config."""

import os

from PySide import QtCore, QtGui

from . import config, keychanges, keys, vimui
from .keymap import MAC

PATH = config.path()
STORED = "Keys"  # name of the preferences page's changes in the settings
_file = None, 0  # what the config file made of the built-in keys, and its time


def _execute(line):
    from . import vimcmd

    vimcmd.execute(line)


def load():
    """Read the file and apply it. Raises ConfigError and then changes nothing.

    Returns the problems with the keys from the preferences page.
    """
    global _file
    if not os.path.isfile(PATH):
        _file, options = (None, 0), {}
    else:
        time = os.path.getmtime(PATH)
        keymap, options = config.load(PATH, vimui.check_option, vimui.OPTIONS, _execute)
        _file = keymap, time
    vimui.from_config.clear()
    vimui.from_config.update(options)
    return use_changes()


def merged(changes):
    """(keymap, problems) with these changes from the preferences page."""
    return keychanges.merge(*_file, changes, _execute)


def stored_changes():
    return keychanges.loads(vimui.settings().GetString(STORED, ""))


def use_changes():
    """Apply the stored changes on top of the file read last. Returns the problems."""
    changes, problems = stored_changes()
    keymap, more = merged(changes)
    keys.active.replace(keymap)
    return problems + more


def store_changes(changes):
    vimui.settings().SetString(STORED, keychanges.dumps(changes))
    return use_changes()


def start():
    try:
        problems = load()
    except config.ConfigError as error:
        problems = ["Built-in keys only. " + str(error)] + use_changes()
    if problems:
        # the main window is not visible yet
        QtCore.QTimer.singleShot(2000, lambda: vimui.error("\n".join(problems)))


def source():
    from . import vimnav

    try:
        problems = load()
    except config.ConfigError as error:
        vimui.error(str(error))
        return
    vimnav.refresh_marks()
    if problems:
        vimui.error("\n".join(problems))
        return
    found = os.path.isfile(PATH)
    vimui.message('"%s" read' % PATH if found else "No config file: built-in keys", 3000)


def edit():
    from . import vimcmd

    if not os.path.isfile(PATH):
        question = "%s does not exist. Create it with commented examples?" % PATH
        if vimcmd.ask(question, ["Yes", "Cancel"]) != "Yes":
            return
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, "x", encoding="utf-8") as f:
            f.write(config.EXAMPLE)
    open_editor(PATH)


def open_editor(path):
    if MAC:  # openUrl may run a .py file
        QtCore.QProcess.startDetached("open", ["-t", path])
        return
    if os.name != "nt":
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
        return
    try:
        os.startfile(path, "edit")  # plain "open" would run a .py file
    except OSError:
        import subprocess

        subprocess.Popen(["notepad.exe", path])
