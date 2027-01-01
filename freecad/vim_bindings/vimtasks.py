# SPDX-License-Identifier: MIT
"""Keyboard cursor for the Tasks panel: hjkl to move, Enter to act."""

import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import keys, vimline, vimui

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
    "h": Qt.Key_Left,
    "l": Qt.Key_Right,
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


def in_dialog(w):
    """Is w a list, tree or table in a dialog of FreeCAD?"""
    return (
        isinstance(w, QtGui.QAbstractItemView)
        and not w.property("vim_off")
        and vimui.dialog_of(w) is not None
    )


def show_page(view):
    """FreeCAD's preferences open the chosen page only on a click: click by code. A
    click on a group moves into it, and nobody could go up past it: show its first page.
    A click also opens that group and closes the others: undo it, or k would not undo j."""
    at, model = view.currentIndex(), view.model()
    groups = [model.index(row, 0) for row in range(model.rowCount())]
    opened = [view.isExpanded(group) for group in groups]
    first = model.index(0, 0, at)
    view.clicked.emit(first if first.isValid() else at)
    for group, is_open in zip(groups, opened):
        view.setExpanded(group, is_open)


def go_to_edge(table, last):
    """To the first or last row: Home and End move inside a row of a table."""
    header = table.verticalHeader()
    rows = [header.logicalIndex(n) for n in range(header.count())]
    rows = [row for row in rows if not table.isRowHidden(row)]
    if rows:
        column = max(0, table.currentIndex().column())
        table.setCurrentIndex(table.model().index(rows[-last], column, table.rootIndex()))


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
    for w in vimui.inside(panel, QtGui.QWidget):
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
        self.entered = None  # (field, old text, exact old value) opened with Enter
        self.searching = None  # dropdown list, or list in a dialog, that gets all letters, after /
        self.dropdown = None  # the open dropdown list
        self.passing = False  # a key for Qt, not for the addon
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
                for a in vimui.inside(panel, QtGui.QScrollArea)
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
        combo, dialog = dropdown_of(w), in_dialog(w)
        if k == "esc":
            if dialog:
                self.pass_key(w, Qt.Key_Escape)
            elif combo is not None:
                combo.hidePopup()
                if QtGui.QApplication.focusWidget() is w:  # macOS leaves it there
                    combo.setFocus(Qt.PopupFocusReason)
            else:
                self.enter(panel)
        elif k == "/":
            if combo is not None:
                self.searching = w
                vimui.message("Type to search, Enter chooses")
            elif dialog:
                self.searching = w
                vimui.message("Type to search, Enter or Esc ends it")
        elif dialog and k in ("gg", "G") and isinstance(w, QtGui.QTableView):
            go_to_edge(w, k == "G")
        elif k.startswith("ctrl"):
            height = w.visualRect(w.currentIndex()).height() or w.sizeHintForRow(0)
            height = max(1, height)  # without a current row, the first one counts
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
                text = w.text() if hasattr(w, "text") else None
                self.entered = (w, text, w.property("rawValue"))
                w.setFocus(Qt.ShortcutFocusReason)
                if hasattr(w, "selectAll") and not isinstance(w, QtGui.QAbstractItemView):
                    w.selectAll()
        except RuntimeError:
            pass  # closed in the meantime
        self.frame.update()

    # -- while a field has the focus --------------------------------------
    def field_key(self, w, k, press, ev):
        panel = panel_of(w)
        if panel is None or panel.window() is not w.window() or self.nav.inline_editor(w):
            return False  # e.g. in the dialog for a formula, or a name in a list
        opened = self.entered is not None and self.entered[0] is w and self.nav.explicit is panel
        if k == "<Esc>":
            mode = vimline.mode_of(w)
            to_normal = (k,) in keys.active.keys_for("i", "text", "text_normal")
            if mode == "visual" or mode == "insert" and to_normal:
                return False  # vimline.py goes back to normal mode first
        if opened and k in ("<CR>", "<Esc>"):
            if press:
                self.leave(w, panel, k == "<Esc>")
            else:
                ev.accept()
            return True
        if self.is_ours(w, k):
            if press:
                self.cursor = w
                self.leave(w, panel, False)
                self.nav.panel_key(QtGui.QApplication.focusWidget(), k, press, ev, None)
            else:
                ev.accept()
            return True
        if k == "<Esc>" and press:
            # FreeCAD cancels the tool now. A field hands over its value when it loses
            # the focus: do that first, or the value would stay.
            button = closing_button()
            if button is not None:
                button.setFocus(Qt.OtherFocusReason)
        return False

    @staticmethod
    def is_ours(w, k):
        """A key without a meaning in the field, in normal mode, is one of the panel."""
        if vimline.mode_of(w) != "normal" or vimline.busy(w) or k.isdigit():
            return False
        if k in ("<CR>", "<Esc>") or any(keys.active.resolve("n", "text", (k,))):
            return False
        return any(keys.active.resolve("n", "tasks", (k,)))

    def leave(self, w, panel, restore):
        if restore and self.entered and self.entered[1] is not None:
            field = w if isinstance(w, QtGui.QLineEdit) else w.findChild(QtGui.QLineEdit)
            if field is not None and field.text() != self.entered[1]:
                field.setText(self.entered[1])
                if self.entered[2] is not None:  # the text is rounded
                    w.setProperty("rawValue", self.entered[2])
        self.entered = None
        self.enter(panel)
        self.nav.show_mode()
