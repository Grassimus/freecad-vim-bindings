# SPDX-License-Identifier: MIT
"""Normal and visual mode for spreadsheets."""

import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import vimline, vimui
from .vimtree import send_key

Qt = QtCore.Qt
QItemSelectionModel = QtCore.QItemSelectionModel
ARROWS = {"h": Qt.Key_Left, "j": Qt.Key_Down, "k": Qt.Key_Up, "l": Qt.Key_Right}
STEP = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1), "ctrl-d": (10, 0), "ctrl-u": (-10, 0)}


def _embedded(view):
    """Widgets embedded in a spreadsheet's canvas: the table and cell editor.

    Do not use scene.items() here: PySide does not manage those objects safely.
    """
    scene, found = view.scene(), []
    for w in QtGui.QApplication.topLevelWidgets():
        proxy = w.graphicsProxyWidget()
        if proxy is not None and proxy.scene() == scene:
            found.append(w)
    return found


def _is_canvas(w):
    return isinstance(w, QtGui.QGraphicsView) and w.metaObject().className() == "ZoomableView"


def table_of(w):
    """The cell table shown by w. FreeCAD embeds it in a zoomable canvas."""
    if isinstance(w, QtGui.QTableView):
        table = w
    elif _is_canvas(w):
        table = next((e for e in _embedded(w) if isinstance(e, QtGui.QTableView)), None)
    else:
        return None
    if table is not None and "Sheet" in table.metaObject().className():
        return table
    return None


def editor_of(w):
    """The open cell editor of the spreadsheet shown by w, if any."""
    if _is_canvas(w):
        inside = _embedded(w)
    elif isinstance(w, QtGui.QTableView):
        inside = w.viewport().findChildren(QtGui.QLineEdit)
    else:
        return None
    return next((e for e in inside if isinstance(e, QtGui.QLineEdit) and e.isVisible()), None)


def focus_cells(container):
    try:
        canvas = next(
            (v for v in container.findChildren(QtGui.QGraphicsView) if _is_canvas(v)), None
        )
        if canvas is not None:
            canvas.setFocus(Qt.OtherFocusReason)
    except RuntimeError:
        pass  # closed in the meantime


class SheetKeys(QtCore.QObject):
    def __init__(self, nav):
        super().__init__(nav)
        self.pending = ""
        self.anchor = None  # (row, column) where visual mode started
        self.lines = False
        self.count = ""

    def mode(self, view):
        editor = editor_of(view)
        if editor is not None:
            return (editor.property("vim_mode") or "insert").upper()
        return "VISUAL" if self.anchor else "NORMAL"

    def wants(self, _table, k):
        if k == "esc":
            return self.anchor is not None or bool(self.pending or self.count)
        return k != "="  # typing = starts a formula straight away

    def used(self):
        """Rows and columns of all filled cells."""
        try:
            sheet = Gui.activeDocument().ActiveView.getSheet()
            cells = sheet.getNonEmptyCells()
        except Exception:
            return []
        result = []
        for name in cells:
            letters = name.rstrip("0123456789")
            column = 0
            for c in letters:
                column = column * 26 + ord(c) - 64
            result.append((int(name[len(letters) :]) - 1, column - 1))
        return result

    def goto(self, table, row, column):
        model = table.model()
        row = max(0, min(row, model.rowCount() - 1))
        column = max(0, min(column, model.columnCount() - 1))
        index = model.index(row, column)
        if self.anchor is None:
            table.setCurrentIndex(index)
            return
        a_row, a_col = self.anchor
        left, right = sorted((a_col, column))
        if self.lines:
            left, right = 0, max([c for _, c in self.used()] + [column])
        area = QtCore.QItemSelection(
            model.index(min(a_row, row), left), model.index(max(a_row, row), right)
        )
        table.selectionModel().setCurrentIndex(index, QItemSelectionModel.NoUpdate)
        table.selectionModel().select(area, QItemSelectionModel.ClearAndSelect)
        table.scrollTo(index)

    def key(self, table, k):
        if k.isdigit() and (k != "0" or self.count):
            self.count += k
            return
        count, self.count = self.count, self.count if k == "g" and not self.pending else ""
        times = min(int(count or 1), 10000)
        pending, self.pending = self.pending, ""
        index = table.currentIndex()
        if not index.isValid():
            index = table.model().index(0, 0)
            table.setCurrentIndex(index)
        row, column = index.row(), index.column()
        visual = self.anchor is not None
        if k == "esc":
            if visual:
                self.end_visual(table)
        elif k in ARROWS and not visual:
            if times == 1:
                send_key(table, ARROWS[k])  # knows about merged cells
            else:
                self.goto(table, row + STEP[k][0] * times, column + STEP[k][1] * times)
        elif k in STEP:
            self.goto(table, row + STEP[k][0] * times, column + STEP[k][1] * times)
        elif k == "0":
            self.goto(table, row, 0)
        elif k == "$":
            self.goto(table, row, max([c for r, c in self.used() if r == row] + [0]))
        elif k == "G":
            self.goto(table, times - 1 if count else max([r for r, _ in self.used()] + [0]), column)
        elif k == "g":
            if pending == "g":
                self.goto(table, times - 1 if count else 0, column)
            else:
                self.pending = "g"
        elif k in "vV":
            if visual and self.lines == (k == "V"):
                self.end_visual(table)
            else:
                self.anchor = self.anchor or (row, column)
                self.lines = k == "V"
                self.goto(table, row, column)
        elif k in ("i", "a", "r", "enter"):
            self.end_visual(table)
            self.edit(table)
        elif k in "dyc" and not visual and pending != k:
            self.pending = k
        elif k == "y":
            self.command(table, "Std_Copy")
        elif k in "dx":
            self.command(table, "Std_Cut")
        elif k in "cs":
            if not visual:
                self.select_current(table)
            send_key(table, Qt.Key_Delete)
            self.end_visual(table)
            self.edit(table)
        elif k in "pP":
            self.command(table, "Std_Paste")
        elif k == "u":
            self.command(table, "Std_Undo")
        elif k == "ctrl-r":
            self.command(table, "Std_Redo")
        elif k == "?":
            QtCore.QTimer.singleShot(0, vimui.show_help)

    def end_visual(self, table):
        if self.anchor is not None:
            self.anchor, self.lines = None, False
            table.setCurrentIndex(table.currentIndex())
            self.select_current(table)

    @staticmethod
    def select_current(table):
        table.selectionModel().select(table.currentIndex(), QItemSelectionModel.ClearAndSelect)

    def command(self, table, name):
        corner = None
        if self.anchor is not None:
            corner = min((i.row(), i.column()) for i in table.selectedIndexes())
        else:
            self.select_current(table)
        if name == "Std_Cut":  # not supported by FreeCAD's spreadsheets
            Gui.runCommand("Std_Copy")
            send_key(table, Qt.Key_Delete)
        else:
            Gui.runCommand(name)
        if corner is not None:  # like vim: back to the start of the range
            self.end_visual(table)
            self.goto(table, *corner)

    @staticmethod
    def edit(table):
        table.edit(table.currentIndex())
        editor = editor_of(QtGui.QApplication.focusWidget())
        if editor is not None:
            vimline.watch(editor)
            editor.deselect()
            editor.end(False)
