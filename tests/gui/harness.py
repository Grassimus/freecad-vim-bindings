# SPDX-License-Identifier: MIT
"""Helpers for scripts that run inside FreeCAD."""

import json
import os
import sys
import time
import traceback

import FreeCADGui as Gui
from PySide import QtCore, QtGui
from PySide6.QtTest import QTest

Qt = QtCore.Qt
MAC = sys.platform == "darwin"
SPECIAL = {"\r": Qt.Key_Return, "\x1b": Qt.Key_Escape, "\t": Qt.Key_Tab}
CONTROL = Qt.MetaModifier if MAC else Qt.ControlModifier  # the real key
app = QtGui.QApplication.instance()
main = Gui.getMainWindow()


def wait(ms):
    """Let FreeCAD work for ms. The time in which it is too busy for events hardly counts."""
    while ms > 0:
        start = time.monotonic()
        QTest.qWait(min(int(ms) + 1, 20))
        ms -= min((time.monotonic() - start) * 1000, 40)


def keys(text, pause=30):
    """Type like a user. ^x is Ctrl+x (^a selects all, so Cmd+a on macOS), \\r Enter, \\n Shift+Enter, \\x1b Escape."""
    ctrl = False
    for c in text:
        if c == "^" and not ctrl:
            ctrl = True
            continue
        w = app.focusWidget() or main
        if ctrl:
            QTest.keyClick(w, c, Qt.ControlModifier if c == "a" else CONTROL)
        elif c == "\n":
            QTest.keyClick(w, Qt.Key_Return, Qt.ShiftModifier)
        elif c in SPECIAL:
            QTest.keyClick(w, SPECIAL[c])
        else:
            QTest.keyClick(w, c, Qt.ShiftModifier if c.isupper() else Qt.NoModifier)
        ctrl = False
        wait(pause)


def focus():
    w = app.focusWidget()
    return w.metaObject().className().split("::")[-1] if w else None


def view_3d():
    return next(v for v in main.findChildren(QtGui.QGraphicsView) if v.isVisible())


def equal(got, expected):
    if got != expected:
        raise AssertionError(f"got {got!r}, expected {expected!r}")


def finish(result):
    with open(os.environ["RESULT"], "w") as f:
        json.dump(result, f)
    os._exit(0)  # skip FreeCAD's questions about unsaved documents


def drop_defaults():
    """Leave only the keys of the config file (run.py --no-defaults)."""
    keys = sys.modules.get("freecad.vim_bindings.keys")
    if keys and os.environ.get("NO_DEFAULTS"):
        keys.DEFAULTS.clear()
        keys.GROUPS.clear()
        sys.modules["freecad.vim_bindings.vimconfig"].load()


def launch(function):
    """Call function once FreeCAD is up, and always write a result."""

    def go():
        try:
            main.resize(1400, 900)
            main.activateWindow()
            drop_defaults()
            result = function()
        except Exception:
            result = {"setup": traceback.format_exc()}
        finish(result)

    QtCore.QTimer.singleShot(4000, go)
