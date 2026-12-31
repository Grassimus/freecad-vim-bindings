# SPDX-License-Identifier: MIT
"""Show and hide FreeCAD's panels, also tabbed, floating and overlay ones."""

import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import vimui

_hiding = None  # KeepHidden for the panel that was hidden last

DOCKS = {  # action: name of the dock widget
    "toggle_tree": "Model",
    "toggle_tasks": "Tasks",
    "toggle_python": "Python console",
    "toggle_report": "Report view",
    "toggle_selection": "Selection view",
}


def dock_of(w):
    while w is not None and not isinstance(w, QtGui.QDockWidget):
        w = w.parentWidget()
    return w


def seen(dock):
    """Qt also calls a panel visible that is behind a tab or folded to nothing."""
    return dock.isVisible() and not dock.visibleRegion().isEmpty()


def on_screen(w):
    dock = dock_of(w)
    return dock is None or seen(dock)


def in_overlay(dock):
    parent = dock.parentWidget()
    return parent is not None and parent.metaObject().className() == "Gui::OverlaySplitter"


def find(name):
    dock = Gui.getMainWindow().findChild(QtGui.QDockWidget, DOCKS[name])
    if dock is None:
        vimui.message("FreeCAD has no panel named " + DOCKS[name])
    return dock


def to_front(dock):
    dock.raise_()
    main = Gui.getMainWindow()
    if not main.tabifiedDockWidgets(dock):
        return
    for bar in main.findChildren(QtGui.QTabBar):  # raise_ is not enough on macOS
        titles = [bar.tabText(i) for i in range(bar.count())]
        if bar.parent() is main and dock.windowTitle() in titles:
            bar.setCurrentIndex(titles.index(dock.windowTitle()))


def show(dock):
    global _hiding
    _hiding = None
    if dock.isHidden():
        dock.show()
        if not in_overlay(dock):
            to_front(dock)
    elif in_overlay(dock):
        dock.toggleViewAction().trigger()  # FreeCAD unfolds it
    else:
        to_front(dock)


def toggle(name, leave):
    """Show a panel, and keep the focus; or hide it. leave() goes to the 3D view."""
    dock, focus = find(name), QtGui.QApplication.focusWidget()
    if dock is None:
        return
    if seen(dock):
        hide(dock, leave)
        return
    show(dock)

    def back():  # some panels take the focus when they appear
        try:
            now = QtGui.QApplication.focusWidget()
            if not on_screen(focus):
                leave()  # it was in a panel that is now behind this one
            elif now is not focus and (now is None or dock.isAncestorOf(now)):
                focus.activateWindow()  # on macOS, a floating panel is active now
                focus.setFocus(QtCore.Qt.OtherFocusReason)
        except RuntimeError:
            pass  # closed in the meantime

    if focus is not None and not dock.isAncestorOf(focus):
        back()
        QtCore.QTimer.singleShot(0, back)


def hide(dock, leave):
    global _hiding
    focus = QtGui.QApplication.focusWidget()
    if focus is not None and (focus is dock or dock.isAncestorOf(focus)):
        leave()  # first, or Qt picks another place
    dock.hide()
    if in_overlay(dock):
        _hiding = KeepHidden(dock)


class KeepHidden(QtCore.QObject):
    """FreeCAD shows an overlay panel again a moment after it lost the focus."""

    def __init__(self, dock):
        super().__init__(dock)
        self.dock, self.tool = dock, Gui.Control.activeDialog()
        dock.installEventFilter(self)
        QtCore.QTimer.singleShot(600, self.deleteLater)

    def eventFilter(self, w, ev):
        if ev.type() == QtCore.QEvent.Show and _hiding is self:
            QtCore.QTimer.singleShot(0, self.hide)
        return False

    def hide(self):
        # a tool that opened since then needs the panel
        if _hiding is self and self.tool == Gui.Control.activeDialog():
            self.dock.hide()
