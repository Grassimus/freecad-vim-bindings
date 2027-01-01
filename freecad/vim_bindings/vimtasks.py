# SPDX-License-Identifier: MIT
"""Keyboard cursor for the Tasks panel and FreeCAD's windows: hjkl to move, Enter to act."""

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
        and (vimui.dialog_of(w) is not None or isinstance(w.window(), QtGui.QFileDialog))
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
    rect = QtCore.QRect(w.mapTo(panel, QtCore.QPoint(0, 0)), w.size())
    if isinstance(w, QtGui.QGroupBox):
        rect.setHeight(w.fontMetrics().height() + 6)  # its title, with a check box
    return rect


class TaskKeys(QtCore.QObject):
    home = staticmethod(panel_of)  # what the cursor moves in
    controls = staticmethod(controls)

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
        panel = self.home(focus)
        if panel is None or self.nav.explicit is not panel:
            return None
        if self.cursor not in self.controls(panel):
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

    def ordered(self, panel):
        return sorted(
            self.controls(panel), key=lambda w: (_rect(w, panel).center().y(), _rect(w, panel).x())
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
        panel = self.home(w)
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
        panel = self.home(w)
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
                self.go_on(k, press, ev)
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

    def go_on(self, k, press, ev):
        """Use a key that left a field."""
        self.nav.panel_key(QtGui.QApplication.focusWidget(), k, press, ev, None)

    @staticmethod
    def knows(k):
        """Does a mapping of the panel start with this key?"""
        return any(keys.active.resolve("n", "tasks", (k,)))

    def is_ours(self, w, k):
        """A key without a meaning in the field, in normal mode, is one of the panel."""
        if vimline.mode_of(w) != "normal" or vimline.busy(w) or k.isdigit():
            return False
        if k in ("<CR>", "<Esc>") or any(keys.active.resolve("n", "text", (k,))):
            return False
        return self.knows(k)

    def leave(self, w, panel, restore):
        if restore and self.entered and self.entered[1] is not None:
            field = w if isinstance(w, QtGui.QLineEdit) else w.findChild(QtGui.QLineEdit)
            if field is not None and field.text() != self.entered[1]:
                field.setText(self.entered[1])
                exact = self.entered[2]  # the text is rounded
                if w.metaObject().className() == "Gui::InputField":
                    if w.property("rawValue") == exact:
                        exact = None  # setting it would drop the unit
                if exact is not None:
                    w.setProperty("rawValue", exact)
        self.entered = None
        self.enter(panel)
        self.nav.show_mode()


RECORDERS = ("Gui::AccelLineEdit", "Gui::ModifierLineEdit", "QKeySequenceEdit")
WINDOW_CONTROLS = (
    *CONTROLS,
    QtGui.QTabBar,
    QtGui.QTextEdit,
    QtGui.QPlainTextEdit,
    QtGui.QKeySequenceEdit,
)


def is_view(w):
    return isinstance(w, QtGui.QAbstractItemView)


def outer_area(w):
    """The outermost scroll area around w, such as that of a page in the preferences."""
    area, p = None, w.parentWidget()
    while p is not None and not p.isWindow():
        if isinstance(p, QtGui.QScrollArea):
            area = p
        p = p.parentWidget()
    return area


class WindowKeys(TaskKeys):
    """The same in a window of FreeCAD, such as the preferences.

    The keys work only after Ctrl+hjkl, or j and the like in a field in normal mode.
    Then the window itself has the focus, and nav.explicit is the window.
    """

    home = staticmethod(vimui.dialog_of)

    def __init__(self, nav):
        super().__init__(nav)
        self.box = None  # the window where the user last had the cursor

    @staticmethod
    def controls(box):
        """Visible controls. Hidden pages are not searched: there are thousands of widgets."""
        found = []
        for w in vimui.shown(box, WINDOW_CONTROLS):
            if isinstance(w, (QtGui.QTextEdit, QtGui.QPlainTextEdit)):
                usable = not w.isReadOnly()
            elif isinstance(w, QtGui.QGroupBox):
                usable = w.isCheckable()
            else:
                usable = isinstance(w, WINDOW_CONTROLS)
            if usable and w.isEnabled():
                found.append(w)
        return found

    def ordered(self, box):
        def place(w):
            r, area = _rect(w, box), outer_area(w)
            y = r.center().y()
            if area is not None:  # what is scrolled away is not below the buttons
                shown = _rect(area, box)
                y = min(max(y, shown.top()), shown.bottom())
            return y, r.center().y(), r.x()

        return sorted(self.controls(box), key=place)

    def marked(self, w):
        """Is the cursor in the window w, and no field open?"""
        return w is not None and w is self.box and self.nav.explicit is w

    def opened(self, w):
        """Was the field or list w opened with Enter?"""
        field = self.entered and self.entered[0]
        return bool(field) and (w is field or is_view(field) and field.isAncestorOf(w))

    @staticmethod
    def reveal(w):
        if isinstance(w, QtGui.QGroupBox) and outer_area(w) is not None:
            title = w.mapTo(outer_area(w).widget(), QtCore.QPoint(0, 0))
            outer_area(w).ensureVisible(title.x(), title.y())
        else:
            TaskKeys.reveal(w)

    def activate(self, w):
        from .vimtree import send_key

        try:
            if isinstance(w, QtGui.QGroupBox):
                if w.isEnabled():
                    send_key(w, Qt.Key_Space)
                return
            super().activate(w)
            if isinstance(w, QtGui.QPlainTextEdit) and vimline.field_of(w) is not None:
                self.entered = (w, w.toPlainText(), None)  # a formula
        except RuntimeError:
            pass  # closed in the meantime

    def leave(self, w, box, restore):
        if restore and self.entered and isinstance(w, QtGui.QPlainTextEdit):
            if self.entered[1] is not None:
                w.setPlainText(self.entered[1])
            restore = False
        super().leave(w, box, restore)

    def enter(self, box):
        if box is not self.box:
            box.finished.connect(self.forget_closed)  # on macOS, focused() comes too early
        self.box = self.nav.explicit = box
        box.setFocus(Qt.ShortcutFocusReason)
        self.frame.update()

    def forget_closed(self, *_):
        """Drop the window if it was closed."""
        try:
            closed = self.box is not None and not self.box.isVisible()
        except RuntimeError:
            closed = True
        if closed:
            if self.nav.explicit is self.box:
                self.nav.explicit = None
            self.box = self.cursor = self.entered = None
            self.frame.update()

    def focused(self, w):
        """The focus moved to w: the cursor goes if the user clicked another field."""
        self.forget_closed()
        if self.box is not None and self.home(w) is self.box:
            if w is self.box or self.opened(w):  # also back from a dialog on top
                self.nav.explicit = self.box
            else:
                self.nav.explicit = self.entered = None
        self.frame.update()

    def neighbour(self, box, everything, k):
        here, area = self.cursor, outer_area(self.cursor)
        a = _rect(here, box)
        if is_view(here):
            return next(iter(self.around(box, everything, here, k)), here)
        if k in "jk":  # a list beside the fields is not above or below them
            everything = [
                w
                for w in everything
                if not is_view(w)
                or _rect(w, box).left() <= a.right()
                and a.left() <= _rect(w, box).right()
            ]
        if area is not None:
            same = [w for w in everything if area.isAncestorOf(w)]
            found = super().neighbour(box, same, k)
            if found is not here:
                return found
            everything = [w for w in everything if w not in same]
        return super().neighbour(box, everything, k)

    @staticmethod
    def around(box, everything, view, k):
        """The controls on one side of a list, which is taller than a row."""
        a, found = _rect(view, box), []
        for w in everything:
            r = _rect(w, box)
            beside = a.top() <= r.center().y() <= a.bottom()
            if {
                "h": beside and r.right() < a.left(),
                "l": beside and r.left() > a.right(),
                "j": r.top() > a.bottom(),
                "k": r.bottom() < a.top(),
            }[k]:
                found.append(w)
        return found[::-1] if k == "k" else found

    def move(self, box, source, k):
        """Ctrl+hjkl: into a list, or to a field, which gets the cursor."""
        everything = self.ordered(box)
        if not everything:
            return False
        last = self.cursor if self.cursor in everything else None
        if source is box:
            here = last
        else:
            here = next((w for w in everything if w is source or w.isAncestorOf(source)), None)
        if here is None:
            target = last or everything[0]
        else:
            a, target = _rect(here, box), None
            if is_view(here):
                found = self.around(box, everything, here, k)
                # first the page, then e.g. a search field above it
                found.sort(key=lambda w: outer_area(w) is None)
                target = last if last in found else next(iter(found), None)
                if target is None:
                    return True
            elif k in "hl":  # the nearest list on that side, such as the list of pages
                sides = {
                    w: a.left() - r.right() if k == "h" else r.left() - a.right()
                    for w, r in ((w, _rect(w, box)) for w in everything if is_view(w))
                }
                sides = {w: gap for w, gap in sides.items() if gap > 0}
                target = min(sides, key=sides.get, default=None)
            if target is None:
                self.cursor = here
                target = self.neighbour(box, everything, k)
        if is_view(target):
            self.cursor = last if here is None or is_view(here) else here
            self.nav.explicit = self.entered = None
            target.setFocus(Qt.ShortcutFocusReason)
            self.frame.update()
        else:
            self.cursor, self.entered = target, None
            self.reveal(target)
            self.enter(box)
        self.nav.show_mode()
        return True

    @staticmethod
    def knows(k):
        found = keys.active.starting("n", "tasks", (k,))
        return any(m.name.startswith("task_") for m in found)

    def go_on(self, k, press, ev):
        self.window_key(self.box, k, press)

    def field_key(self, w, k, press, ev):
        if k == "<Esc>" and not self.opened(w):
            return False  # closes the window
        if k == "<CR>" and vimline.field_of(w) is None and not isinstance(w, QtGui.QDateTimeEdit):
            return False  # a new line
        return super().field_key(w, k, press, ev)

    def window_key(self, w, k, press):
        """A key outside text; True if it was used. All others keep their meaning."""
        nav, marked = self.nav, self.marked(w)
        if k == "<Esc>" and self.opened(w):
            if press:
                self.leave(w, self.box, False)
            return True
        begun = bool(nav.keys.typed)
        if begun and not marked:  # not by the keys of a list, such as the first g of gg
            started = keys.active.starting("n", None, nav.keys.typed)
            begun = any(m.name.startswith("window_") for m in started)
        if len(k) == 1 and not marked and not begun:
            return False  # searches in a list, or chooses in a closed dropdown list
        names = ("window_", "task_") if marked else ("window_",)
        panel = "tasks" if marked else None

        def ours(mappings):
            return [m for m in mappings if m.name.startswith(names)]

        run, typed, exact = nav.keys.peek(k, "n", panel) or ([], (), None)
        run = ours(run)
        if not ours(keys.active.starting("n", panel, typed)):
            typed, exact = (), None
        if not press:
            return bool(begun or run or typed)
        nav.cancel_leader()
        if typed:
            nav.keys.typed = typed
            nav.keys.exact = next(iter(ours([exact] if exact else [])), None)
            vimui.after_timeout(nav.keys, nav.run)
        for mapping in run:
            nav.run(mapping)
        return bool(begun or run or typed)
