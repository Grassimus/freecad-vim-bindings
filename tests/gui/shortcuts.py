# SPDX-License-Identifier: MIT
"""Press every shortcut in the 3D view and record which ones Qt recognises.

run.py runs this with and without the addon and compares the results.
"""

import os
import sys

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui
from PySide6.QtTest import QTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import app, launch, main, view_3d, wait  # noqa: E402

WORKBENCHES = ("Sketcher", "PartDesign", "Part", "Draft", "Assembly", "TechDraw")


class Recorder(QtCore.QObject):
    """Swallows recognised shortcuts, so that no command really runs."""

    seen = []

    def eventFilter(self, _object, event):
        if event.type() != QtCore.QEvent.Shortcut:
            return False
        Recorder.seen.append(event.key().toString())
        return True


def close_popups():
    w = app.activePopupWidget() or app.activeModalWidget()
    if w:
        w.close()


def run():
    recorder, result = Recorder(app), {}
    timer = QtCore.QTimer(app)
    timer.timeout.connect(close_popups)
    timer.start(300)
    App.newDocument("T").addObject("Sketcher::SketchObject", "S")
    wait(300)
    for name in WORKBENCHES:
        Gui.activateWorkbench(name + "Workbench")
        wait(500)
        if name == "Sketcher":
            Gui.ActiveDocument.setEdit("S")
            wait(800)
        view = view_3d()
        actions = [a for a in main.findChildren(QtGui.QAction) if not a.shortcut().isEmpty()]
        app.installEventFilter(recorder)
        found = {}
        for text in sorted({a.shortcut().toString() for a in actions}):
            for a in actions:
                a.setEnabled(True)
            view.setFocus()
            Recorder.seen = []
            sequence = QtGui.QKeySequence(text)
            for i in range(sequence.count()):
                w = app.focusWidget()
                if w is None:
                    break
                QTest.keyClick(w, sequence[i].key(), sequence[i].keyboardModifiers())
            app.processEvents()
            found[text] = sorted(Recorder.seen)
            nav = sys.modules.get("freecad.vim_bindings.vimnav")
            if nav:
                nav._filter.cancel_leader()
            for _ in range(2):  # end an unfinished sequence
                QTest.keyClick(view, QtCore.Qt.Key_F24)
        app.removeEventFilter(recorder)
        result[name] = found
        if name == "Sketcher":
            Gui.ActiveDocument.resetEdit()
            wait(400)
    return result


launch(run)
