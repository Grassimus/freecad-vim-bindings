# SPDX-License-Identifier: MIT
"""Keyboard cursor for the Tasks panel: hjkl to move, Enter to act."""

import time

import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import keys, vimui

Qt = QtCore.Qt
CONTROLS = (
    QtGui.QAbstractButton,
    QtGui.QLineEdit,
    QtGui.QAbstractSpinBox,
    QtGui.QComboBox,
    QtGui.QAbstractItemView,
    QtGui.QSlider,
)

LIST_KEYS = {
    "j": Qt.Key_Down,
    "k": Qt.Key_Up,
    "gg": Qt.Key_Home,
    "G": Qt.Key_End,
    "enter": Qt.Key_Return,
}


def panel_of(w):
    """The Tasks panel that contains w, if any."""
    while w is not None:
        if w.metaObject().className() == "Gui::TaskView::TaskView":
            return w
        w = w.parentWidget()
    return None


def dropdown_of(w):
    """The combo box whose open list is w, if any."""
    try:
        popup = w.parentWidget() if isinstance(w, QtGui.QAbstractItemView) else None
        if popup is not None and popup.metaObject().className() == "QComboBoxPrivateContainer":
            return popup.parentWidget()
    except RuntimeError:
        pass  # closed in the meantime
    return None


def show_chosen(w):
    """Start an open dropdown list at its value. After Esc, Qt starts where you left."""
    combo = dropdown_of(w)
    if combo is not None and combo.currentIndex() >= 0:
        row, column = combo.currentIndex(), combo.modelColumn()
        w.setCurrentIndex(w.model().index(row, column, w.rootIndex()))


def closing_button(role=QtGui.QDialogButtonBox.RejectRole):
    """Cancel or Close of the open tool, which every tool has, or its OK."""
    for box in Gui.getMainWindow().findChildren(QtGui.QDialogButtonBox):
        if panel_of(box) is not None:
            for button in box.buttons():
                if box.buttonRole(button) == role:
                    return button if button.isEnabled() else None
    return None


def controls(panel):
    """Visible controls, without the inner parts of other controls."""
    result = []
    for w in panel.findChildren(QtGui.QWidget):
        if not isinstance(w, CONTROLS) or not w.isVisible() or not w.isEnabled():
            continue
        p, inner = w.parentWidget(), False
        while p is not None and p is not panel:
            if isinstance(p, CONTROLS) or p.metaObject().className() == "QSint::TaskHeader":
                inner = True
                break
            p = p.parentWidget()
        if not inner:
            result.append(w)
    return result


def _rect(w, panel):
    return QtCore.QRect(w.mapTo(panel, QtCore.QPoint(0, 0)), w.size())


class TaskKeys(QtCore.QObject):
    def __init__(self, nav):
        super().__init__(nav)
        self.nav = nav
        self.cursor = None  # highlighted control
        self.entered = None  # (field, old text) opened with Enter
        self.searching = None  # dropdown list that gets all letters, after /
        self.dropdown = None  # the open dropdown list
        self.passing = False  # a key for Qt, not for the addon
        self.held, self.held_at = (), 0.0  # start of e.g. jj in a number field
        self.frame = vimui.CursorFrame(self.cursor_spot, self)
        self.row_frame = vimui.CursorFrame(self.row_spot, self)

    def cursor_spot(self):
        focus = QtGui.QApplication.focusWidget()
        panel = panel_of(focus)
        if panel is None or self.nav.explicit is not panel:
            return None
        if self.cursor not in controls(panel):
            self.cursor = self.first(panel)
        if self.cursor is None:
            return panel, QtCore.QRect()
        rect = _rect(self.cursor, panel).adjusted(-2, -2, 2, 2)
        p = self.cursor.parentWidget()
        while p is not None and p is not panel:  # only the part scrolled into view
            if isinstance(p, QtGui.QAbstractScrollArea):
                rect = rect.intersected(_rect(p, panel))
            p = p.parentWidget()
        return panel, rect.intersected(panel.rect())

    def row_spot(self):
        """The current row of the open dropdown list: themes hardly mark it."""
        w = self.dropdown
        if w is None:
            return None
        rect = w.visualRect(w.currentIndex()).intersected(w.viewport().rect())
        return w.viewport(), rect

    @staticmethod
    def ordered(panel):
        return sorted(
            controls(panel), key=lambda w: (_rect(w, panel).center().y(), _rect(w, panel).x())
        )

    def first(self, panel):
        return next(iter(self.ordered(panel)), None)

    def enter(self, panel):
        panel = panel_of(panel)
        area = next(
            (
                a
                for a in panel.findChildren(QtGui.QScrollArea)
                if a.isVisible() and a.focusPolicy() != Qt.NoFocus
            ),
            None,
        )
        self.nav.explicit = panel
        if area is not None:
            area.setFocus(Qt.ShortcutFocusReason)
        self.frame.update()

    def key(self, w, k):
        """Do what an action's code in keys.py stands for."""
        panel = panel_of(w)
        if isinstance(w, QtGui.QAbstractItemView):  # a list opened with Enter
            self.list_key(w, k, panel)
            return
        everything = self.ordered(panel)
        if not everything:
            return
        if self.cursor not in everything:
            self.cursor = everything[0]
        if k == "gg":
            self.cursor = everything[0]
        elif k == "G":
            self.cursor = everything[-1]
        elif k == "enter":
            QtCore.QTimer.singleShot(0, lambda c=self.cursor: self.activate(c))
            return
        else:
            self.cursor = self.neighbour(panel, everything, k)
        self.reveal(self.cursor)
        self.frame.update()

    def dropdown_shown(self, w):
        """Once for each opening: a closing list can get the focus again."""
        if dropdown_of(w) is None:
            self.dropdown = None
            self.row_frame.update()
        elif w is not self.dropdown:
            self.dropdown = w
            show_chosen(w)
            self.row_frame.update()  # drops the frame of a list that was deleted
            self.row_frame.update()

    def list_key(self, w, k, panel):
        combo = dropdown_of(w)
        if k == "esc":
            if combo is not None:
                combo.hidePopup()
                if QtGui.QApplication.focusWidget() is w:  # macOS leaves it there
                    combo.setFocus(Qt.PopupFocusReason)
            else:
                self.enter(panel)
        elif k == "/":
            if combo is not None:
                self.searching = w
                vimui.message("Type to search, Enter chooses")
        elif k.startswith("ctrl"):
            height = max(1, w.visualRect(w.currentIndex()).height())
            for _ in range(max(1, w.viewport().height() // height // 2)):
                self.pass_key(w, Qt.Key_Down if k == "ctrl-d" else Qt.Key_Up)
        else:
            self.pass_key(w, LIST_KEYS[k])
        self.row_frame.update()

    def neighbour(self, panel, everything, k):
        here = _rect(self.cursor, panel)
        best = None
        for w in everything:
            r = _rect(w, panel)
            same_row = r.top() <= here.center().y() <= r.bottom()
            dx = r.center().x() - here.center().x()
            dy = r.center().y() - here.center().y()
            if w is self.cursor:
                continue
            if k in "jk":
                if same_row or (dy if k == "j" else -dy) <= 0:
                    continue
                gap = abs(r.left() - here.left())
                score = abs(dy) + gap / 10
            else:
                if not same_row or (dx if k == "l" else -dx) <= 0:
                    continue
                score = abs(dx)
            if best is None or score < best[0]:
                best = (score, w)
        return best[1] if best else self.cursor

    @staticmethod
    def reveal(w):
        p = w.parentWidget()
        while p is not None:
            if isinstance(p, QtGui.QScrollArea):
                p.ensureWidgetVisible(w)
                return
            p = p.parentWidget()

    def pass_key(self, w, key):
        from .vimtree import send_key

        self.passing = True
        try:
            send_key(w, key)
        finally:
            self.passing = False

    def activate(self, w):
        try:
            if not w.isEnabled():
                return
            if (
                isinstance(w, QtGui.QToolButton)
                and w.menu() is not None
                and w.popupMode() == QtGui.QToolButton.InstantPopup
            ):
                w.showMenu()
            elif isinstance(w, QtGui.QAbstractButton):
                w.click()
            elif isinstance(w, QtGui.QComboBox):
                w.showPopup()
            else:
                self.entered = (w, w.text() if hasattr(w, "text") else None)
                w.setFocus(Qt.ShortcutFocusReason)
                if hasattr(w, "selectAll") and not isinstance(w, QtGui.QAbstractItemView):
                    w.selectAll()
        except RuntimeError:
            pass  # closed in the meantime
        self.frame.update()

    # -- while a field has the focus --------------------------------------
    def field_key(self, w, k, press, ev):
        panel = panel_of(w)
        if panel is None:
            return False
        opened = self.entered is not None and self.entered[0] is w and self.nav.explicit is panel
        if k == "<Esc>" and isinstance(w, QtGui.QLineEdit):
            mode = w.property("vim_mode")
            to_normal = (k,) in keys.active.keys_for("i", "text", "text_normal")
            if mode == "visual" or mode == "insert" and to_normal:
                return False  # vimline.py goes back to normal mode first
        if opened and k in ("<CR>", "<Esc>"):
            if press:
                self.leave(w, panel, k == "<Esc>")
            else:
                ev.accept()
            return True
        if isinstance(w, QtGui.QAbstractSpinBox) and self.number_key(w, panel, k, press, ev):
            return True
        if k == "<Esc>" and press:
            # FreeCAD cancels the tool now. A field hands over its value when it loses
            # the focus: do that first, or the value would stay.
            button = closing_button()
            if button is not None:
                button.setFocus(Qt.OtherFocusReason)
        return False

    def number_key(self, w, panel, k, press, ev):
        """Esc or e.g. jj leaves a number field. Letters are held back until then."""
        wanted = keys.active.keys_for("i", "text", "text_normal")
        now = time.monotonic()
        held = self.held if now - self.held_at <= vimui.option("timeoutlen") / 1000 else ()
        typed = held + (k,)
        if not any(s[: len(typed)] == typed for s in wanted):
            typed = (k,)
        used = any(s[: len(typed)] == typed for s in wanted)
        if not press:
            if used:
                ev.accept()
            return used
        if typed in wanted:
            self.held = ()
            self.cursor = w
            self.leave(w, panel, False)
            return True
        if len(typed) == 1:
            self.release(w)  # the letters before led nowhere
        if used:
            self.held, self.held_at = typed, now
            if any(key != "j" for key in typed):
                QtCore.QTimer.singleShot(
                    vimui.option("timeoutlen"),
                    lambda: self.release(w) if self.held == typed else None,
                )
        return used

    def release(self, w):
        """Type letters that were held back. No number or unit contains a j."""
        text, self.held = "".join(k for k in self.held if len(k) == 1 and k != "j"), ()
        try:
            field = w.findChild(QtGui.QLineEdit)
            if text and field is not None:
                field.insert(text)
        except RuntimeError:
            pass  # closed in the meantime

    def leave(self, w, panel, restore):
        if restore and self.entered and self.entered[1] is not None:
            field = w if isinstance(w, QtGui.QLineEdit) else w.findChild(QtGui.QLineEdit)
            if field is not None:
                field.setText(self.entered[1])
        self.entered = None
        self.enter(panel)
        self.nav.show_mode()
