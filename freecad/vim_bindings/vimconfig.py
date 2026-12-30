# SPDX-License-Identifier: MIT
"""Apply the user's config file: at startup, with :source, and open it with :config."""

import os

from PySide import QtCore, QtGui

from . import config, keys, vimui

PATH = config.path()


def _execute(line):
    from . import vimcmd

    vimcmd.execute(line)


def load():
    """Read the file and apply it. Raises ConfigError and then changes nothing."""
    if not os.path.isfile(PATH):
        keymap, options = keys.default_keymap(), {}
    else:
        keymap, options = config.load(PATH, vimui.check_option, vimui.OPTIONS, _execute)
    keys.active.replace(keymap)
    vimui.from_config.clear()
    vimui.from_config.update(options)


def start():
    try:
        load()
    except config.ConfigError as error:
        text = "Built-in keys only. " + str(error)
        # the main window is not visible yet
        QtCore.QTimer.singleShot(2000, lambda: vimui.error(text))


def source():
    from . import vimnav

    try:
        load()
    except config.ConfigError as error:
        vimui.error(str(error))
        return
    vimnav.refresh_marks()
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
    if os.name != "nt":
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
        return
    try:
        os.startfile(path, "edit")  # plain "open" would run a .py file
    except OSError:
        import subprocess

        subprocess.Popen(["notepad.exe", path])
