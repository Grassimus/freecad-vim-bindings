# SPDX-License-Identifier: MIT
"""Keys for the model tree and the property editor (yazi-like)."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import vimline, vimpaste, vimui
from .fuzzy import occurrences

Qt = QtCore.Qt
QItemSelectionModel = QtCore.QItemSelectionModel
TREE, PROPS = "Gui::TreeWidget", "Gui::PropertyEditor::PropertyEditor"
OBJECT_ITEM = 1001  # Gui::TreeWidget item type; documents are 1000

COMMANDS = {
    "d": "Std_Delete",
    "y": "Std_Copy",
    "p": "Std_Paste",
    ".": "Std_ToggleVisibility",
    "u": "Std_Undo",
    "ctrl-r": "Std_Redo",
}


def _class(w):
    return w.metaObject().className()


def is_tree(w):
    return isinstance(w, QtGui.QTreeView) and _class(w) == TREE


def is_list(w):
    return isinstance(w, QtGui.QTreeView) and _class(w) in (TREE, PROPS)


def send_key(w, key, mods=Qt.NoModifier):
    try:
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtGui.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, key, mods))
    except RuntimeError:
        pass  # the key closed w, e.g. the list of planes for a new sketch


def selected_object():
    return next(iter(Gui.Selection.getSelection()), None)


class PropertyField(QtCore.QObject):
    """The open field of a property. FreeCAD writes every change at once, so this
    notes the old value and brings it back when the field is cancelled."""

    def __init__(self, nav):
        super().__init__(nav)
        self.nav, self.field = nav, None

    def attach(self, w):
        """The focus moved to w."""
        if w is self.field or isinstance(w.window(), QtGui.QDialog):
            return  # e.g. in the dialog for an expression
        self.stop()
        if not isinstance(w, (QtGui.QLineEdit, QtGui.QAbstractSpinBox)):
            return
        view = w.parentWidget()
        while view is not None and not is_list(view):
            view = view.parentWidget()
        if view is None or is_tree(view) or w.property("vim_off"):
            return
        self.field, self.name, self.old = w, None, []
        self.expressions = self.all_expressions()
        App.addDocumentObserver(self)
        QtGui.QApplication.instance().installEventFilter(self)

    def stop(self):
        if self.field is not None:
            self.field = None
            App.removeDocumentObserver(self)
            QtGui.QApplication.instance().removeEventFilter(self)

    def eventFilter(self, w, ev):
        """Qt would close the field before the addon sees Esc."""
        if ev.type() in (QtCore.QEvent.KeyPress, QtCore.QEvent.ShortcutOverride):
            if w is self.field:
                vimline.stay_first(w)
                w.installEventFilter(self.nav)
        return False

    @staticmethod
    def all_expressions():
        return [o.ExpressionEngine for o in Gui.Selection.getSelection()]

    def slotBeforeChangeObject(self, obj, name):
        """Called by FreeCAD. The first change is the edited property."""
        if self.name in (None, name) and all(o is not obj for o, *_ in self.old):
            self.name = name
            self.old.append((obj, getattr(obj, name), "Touched" in obj.State))

    def cancel(self, w):
        """Esc is about to close the field w."""
        if w is not self.field:
            return
        self.stop()
        if not self.old or self.all_expressions() != self.expressions:
            return  # nothing changed, or already confirmed in its own dialog
        if self.has_transaction():
            App.closeActiveTransaction(True)  # leaves no undo step
            for obj, _, touched in self.old:
                if not touched:  # nothing was recomputed yet
                    obj.purgeTouched()
        self.restore()
        QtCore.QTimer.singleShot(0, self.restore)  # the closing field may write again

    def restore(self):
        """A tool's transaction must stay open, so there the value is set again."""
        for obj, value, _ in self.old:
            try:
                if getattr(obj, self.name) != value:
                    setattr(obj, self.name, value)
            except (ReferenceError, RuntimeError):
                pass  # the object is gone

    def has_transaction(self):
        """Did FreeCAD open a transaction for this field? It may belong to a tool.

        It is called "Edit Pad.Length", or "Edit property Length..." for several objects.
        """
        title = (App.getActiveTransaction() or ("",))[0].rstrip(".")
        if any(title.endswith(" %s.%s" % (obj.Name, self.name)) for obj, *_ in self.old):
            return True
        several = len(Gui.Selection.getSelection()) > 1 and not Gui.Control.activeDialog()
        return several and title.endswith(" " + self.name)


class TreeKeys(QtCore.QObject):
    def __init__(self, nav):
        super().__init__(nav)
        self.nav = nav
        self.view = None  # tree with a range or marks; its cursor does not select
        self.anchor = None  # start of the visual range
        self.marking = False  # the selected items are marks
        self.before = []  # the marks a range is added to
        self.selecting = False  # we change the selection, not the user or FreeCAD
        self.query, self.backwards = "", False
        self.combo = None  # (dropdown field, its list), opened to edit a property
        self.field = PropertyField(nav)
        self.frame = vimui.CursorFrame(self.cursor_spot, self)
        self.changes = Changes(self)
        Gui.Selection.addObserver(self.changes)
        App.addDocumentObserver(self.changes)

    def in_range(self, view):
        return view is self.view and self.anchor is not None

    def mode(self, view):
        if self.in_range(view):
            return "VISUAL"
        return "MARK" if view is self.view else "NORMAL"

    def cursor_spot(self):
        view = self.view
        if view is None or not view.isVisible():
            return None
        rect = view.visualRect(self.current(view))
        rect.setLeft(0)
        rect.setRight(view.viewport().width() - 1)
        return view.viewport(), rect.intersected(view.viewport().rect())

    @staticmethod
    def current(view):
        index = view.currentIndex()
        return index.sibling(index.row(), 0)

    # -- visual mode --------------------------------------------------
    def start(self, view):
        if self.view is not view:
            self.stop()
            self.view = view
            view.viewport().installEventFilter(self)

    def stop(self):
        if self.view is not None:
            try:
                self.view.viewport().removeEventFilter(self)
            except RuntimeError:
                pass
        if self.marking:  # the cursor may be on an item without a mark
            view = self.view
            QtCore.QTimer.singleShot(0, lambda: self.to_selection(view))
            QtCore.QTimer.singleShot(0, self.nav.show_mode)
        self.view, self.anchor, self.marking, self.before = None, None, False, []
        self.frame.update()

    def eventFilter(self, _w, ev):
        if ev.type() == QtCore.QEvent.MouseButtonPress:
            self.stop()  # the mouse makes its own selection
        return False

    def goto(self, view, index):
        if not index.isValid():
            return
        if view is not self.view:
            if is_tree(view):  # setCurrentIndex would extend the selection for G and N
                view.selectionModel().setCurrentIndex(
                    index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
                )
                view.scrollTo(index)
            else:
                view.setCurrentIndex(index)
            return
        model = view.selectionModel()
        model.setCurrentIndex(index, QItemSelectionModel.NoUpdate)
        view.scrollTo(index)
        if self.anchor is not None:
            self.select_range(view, index)
        self.frame.update()

    def select_range(self, view, index):
        a, b = QtCore.QModelIndex(self.anchor), index
        if view.visualRect(a).top() > view.visualRect(b).top():
            a, b = b, a
        wanted, step = [], a
        while step.isValid():
            wanted.append(step)
            if step == b:
                break
            step = view.indexBelow(step)
        chosen = QtCore.QItemSelection()
        wanted += [QtCore.QModelIndex(i) for i in self.before]
        for i in wanted:
            if i.isValid() and view.itemFromIndex(i).type() == OBJECT_ITEM:
                chosen.merge(QtCore.QItemSelection(i, i), QItemSelectionModel.Select)
        view.selectionModel().select(
            chosen, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
        )

    # -- marks ------------------------------------------------------------
    def mark(self, view, index):
        """Mark the item, or take the mark away. The marks are FreeCAD's selection."""
        model = view.selectionModel()
        if self.in_range(view):  # the whole range becomes marks
            self.anchor = None
        elif view.itemFromIndex(index).type() != OBJECT_ITEM:
            vimui.message("Only objects can be marked")
            return
        elif self.elsewhere(view, index):
            model.select(index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        elif self.marking or model.selectedRows() != [index]:
            model.select(index, QItemSelectionModel.Toggle | QItemSelectionModel.Rows)
        if not model.hasSelection():
            self.unmark(view, index)
            return
        self.start(view)
        self.marking = True
        self.frame.update()

    @staticmethod
    def elsewhere(view, index):
        """Is something selected in another document than this item's?"""

        def document(i):
            while i.parent().isValid():
                i = i.parent()
            return i

        rows = view.selectionModel().selectedRows()
        return any(document(i) != document(index) for i in rows)

    def unmark(self, view, index):
        self.stop()
        view.selectionModel().setCurrentIndex(
            index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
        )

    # -- keys -------------------------------------------------------------
    def key(self, view, k):
        """Do what an action's code in keys.py stands for."""
        self.selecting = True
        try:
            self.do(view, k)
        finally:
            self.selecting = False

    def do(self, view, k):
        index = self.current(view)
        if k == "gg":
            self.goto(view, view.model().index(0, 0))
        elif k == "G":
            last = view.model().index(view.model().rowCount() - 1, 0)
            while view.isExpanded(last) and view.model().rowCount(last):
                last = view.model().index(view.model().rowCount(last) - 1, 0, last)
            self.goto(view, last)
        elif k in "jk" or k in ("ctrl-d", "ctrl-u"):
            if not index.isValid():  # FreeCAD has just rebuilt the list
                self.goto(view, view.model().index(0, 0))
                return
            steps = 1
            if k.startswith("ctrl"):
                height = max(1, view.visualRect(index).height())
                steps = max(1, view.viewport().height() // height // 2)
            down = k in ("j", "ctrl-d")
            for _ in range(steps):
                following = view.indexBelow(index) if down else view.indexAbove(index)
                if not following.isValid():
                    break
                index = following.sibling(following.row(), 0)
            self.goto(view, index)
        elif k in ("/", "?"):
            self.backwards = k == "?"
            SearchField(self, view)
        elif k in "nN" and len(k) == 1:
            self.find(view, index, (k == "n") != self.backwards, True)
        elif not index.isValid():
            return
        elif k == "h":
            if view.isExpanded(index) and view.model().hasChildren(index):
                view.collapse(index)
            else:
                self.goto(view, index.parent())
        elif k == "l":
            if view.model().hasChildren(index):
                if view.isExpanded(index):
                    self.goto(view, view.model().index(0, 0, index))
                else:
                    view.expand(index)
        elif is_tree(view):
            self.tree_key(view, k, index)
        else:  # property editor
            self.edit(view, index.sibling(index.row(), 1))

    def tree_key(self, view, k, index):
        if k == "v" and not self.in_range(view):
            if self.elsewhere(view, index):
                self.stop()
            self.start(view)
            if self.marking:
                rows = view.selectionModel().selectedRows()
                self.before = [QtCore.QPersistentModelIndex(i) for i in rows]
            self.anchor = QtCore.QPersistentModelIndex(index)
            self.goto(view, index)
        elif k == "m" or k in ("v", "esc") and self.marking:  # the range stays marked
            self.mark(view, index)
        elif k in ("v", "esc", "unmark"):  # back to a single item
            self.unmark(view, index)
        elif k == "r":
            self.stop()
            self.edit(view, index)
        elif k == "enter":
            self.toggle(view, index)
        elif k == "o":
            self.stop()
            view.setCurrentIndex(index)
            QtCore.QTimer.singleShot(0, lambda: self.open(view))
        elif k == "x":
            self.stop()
            QtCore.QTimer.singleShot(0, self.cut)
        elif k in COMMANDS:
            self.stop()  # leaves visual mode but keeps the selection
            # later, because a command may open a dialog
            QtCore.QTimer.singleShot(0, lambda: self.run(view, k))

    def toggle(self, view, index):
        """Expand or collapse the item; the cursor stays on it."""
        if not view.model().hasChildren(index):
            return
        view.setExpanded(index, not view.isExpanded(index))
        if self.in_range(view):
            start = QtCore.QModelIndex(self.anchor)
            while start.isValid() and start != index:
                start = start.parent()
            if start.isValid():  # the range began inside the item
                self.anchor = QtCore.QPersistentModelIndex(index)
            self.goto(view, index)

    def run(self, view, k):
        if k != "p":
            Gui.runCommand(COMMANDS[k])
            return
        if not Gui.Selection.getSelection():  # FreeCAD 26.3 after a cut
            self.goto(view, self.current(view))
        if vimpaste.paste():
            # the tree shows a new selection a moment later
            QtCore.QTimer.singleShot(200, lambda: self.to_selection(view))

    @staticmethod
    def to_selection(view):
        """Put the cursor on the last selected item."""
        try:
            model = view.selectionModel()
            rows = model.selectedRows()
            if rows and not model.isSelected(view.currentIndex()):
                last = max(rows, key=lambda i: view.visualRect(i).top())
                model.setCurrentIndex(last, QItemSelectionModel.NoUpdate)
        except RuntimeError:
            pass  # the tree is gone

    @staticmethod
    def cut():
        """Copy and delete: FreeCAD's own Cut is not available in the tree."""
        copied, clipboard = [], QtGui.QApplication.clipboard()

        def note():
            copied.append(True)

        clipboard.dataChanged.connect(note)
        try:
            Gui.runCommand("Std_Copy")
            QtGui.QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents)
        finally:
            clipboard.dataChanged.disconnect(note)
        if copied:  # not if the user cancelled FreeCAD's question
            Gui.runCommand("Std_Delete")
        else:
            vimui.message("Nothing was copied, so nothing was cut", 4000)

    def edit(self, view, cell):
        if not cell.isValid() or not cell.flags() & Qt.ItemIsEditable:
            return
        view.setCurrentIndex(cell)
        if is_tree(view):
            view.edit(cell)
            return
        # FreeCAD's own way. After view.edit(), the change could not be undone, and
        # the list stayed in its editing state: nothing could be edited again.
        view.activated.emit(cell)
        editor = view.indexWidget(cell)
        if editor is None:
            return
        editor.setFocus(Qt.OtherFocusReason)
        if isinstance(editor, QtGui.QComboBox):
            self.combo = editor, view
            QtCore.QTimer.singleShot(0, self.open_dropdown)
        elif hasattr(editor, "selectAll"):
            editor.selectAll()

    def open_dropdown(self):
        try:
            self.combo[0].showPopup()
        except RuntimeError:
            pass  # closed in the meantime

    def dropdown_closed(self):
        """Back to the properties once the list of a field is closed."""
        if self.combo is None:
            return
        view, explicit, self.combo = self.combo[1], self.nav.explicit, None
        acted = self.nav.acted

        def finish():
            if self.nav.acted is not acted:
                return  # the user went on
            try:
                view.setFocus(Qt.OtherFocusReason)  # also closes the field
                self.nav.allow_keys(explicit)
            except RuntimeError:
                pass  # closed in the meantime

        QtCore.QTimer.singleShot(0, finish)

    @staticmethod
    def open(view):
        """Same as a double-click on the current item."""
        index = view.currentIndex()
        view.scrollTo(index)
        pos = QtCore.QPointF(view.visualRect(index).center())
        port = view.viewport()
        event = QtGui.QMouseEvent(
            QtCore.QEvent.MouseButtonDblClick,
            pos,
            QtCore.QPointF(port.mapToGlobal(pos.toPoint())),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        QtGui.QApplication.sendEvent(port, event)
        if not view.hasFocus():
            return
        # a spreadsheet opens without taking the focus: hand it over
        mdi = Gui.getMainWindow().centralWidget()
        sub = mdi.activeSubWindow() if isinstance(mdi, QtGui.QMdiArea) else None
        if sub is not None:
            sheet = next(
                (
                    v
                    for v in sub.findChildren(QtGui.QGraphicsView)
                    if v.metaObject().className() == "ZoomableView"
                ),
                None,
            )
            if sheet is not None and "Sheet" in str(getattr(selected_object(), "TypeId", "")):
                sheet.setFocus(Qt.OtherFocusReason)

    # -- search -----------------------------------------------------------
    def find(self, view, start, forward=True, skip_start=False):
        """Next match, smartcase, including collapsed items; wraps around."""
        if not self.query:
            return
        every, model = [], view.model()

        def walk(parent):
            for row in range(model.rowCount(parent)):
                i = model.index(row, 0, parent)
                every.append(i)
                walk(i)

        walk(QtCore.QModelIndex())
        at = every.index(start) if start in every else 0
        order = every[at:] + every[:at]
        if skip_start:
            order = order[1:] + order[:1]
        if not forward:
            order = order[-2::-1] + order[-1:] if skip_start else order[:1] + order[:0:-1]
        for i in order:
            if occurrences(self.query, str(i.data() or "")):
                view.scrollTo(i)  # also expands its parents
                self.goto(view, i)
                return
        vimui.message("Not found: " + self.query)


class Changes:
    """Ends marking when something else changes the selection or the document."""

    def __init__(self, keys):
        self.keys = keys

    def end(self, *_args):
        if self.keys.marking and not self.keys.selecting:
            self.keys.stop()

    addSelection = removeSelection = setSelection = clearSelection = end
    slotActivateDocument = end


class Matches(QtGui.QWidget):
    """Lies over the tree and paints the matching letters again, in colour.

    Qt repaints it whenever the tree below changes, scrolls or is rebuilt.
    """

    def __init__(self, view):
        window, port = view.window(), view.viewport()
        corner = port.mapTo(window, port.rect().bottomRight() - QtCore.QPoint(8, 8))
        image = window.grab(QtCore.QRect(corner, QtCore.QSize(2, 2))).toImage()
        super().__init__(view)
        self.query, self.view, self.back = "", view, image.pixelColor(0, 0)
        self.delegate, self.colours = QtGui.QStyledItemDelegate(self), {}
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setGeometry(port.geometry())
        port.installEventFilter(self)
        self.show()

    def eventFilter(self, port, ev):
        if ev.type() == QtCore.QEvent.Resize:
            self.setGeometry(port.geometry())
        return False

    def paintEvent(self, _ev):
        view, painter = self.view, QtGui.QPainter(self)
        index = view.indexAt(QtCore.QPoint(0, 0))
        while index.isValid() and view.visualRect(index).top() < self.height():
            first = index.sibling(index.row(), 0)
            places = occurrences(self.query, str(first.data() or ""))
            if places:
                self.paint_item(painter, first, places)
            index = view.indexBelow(index)
        painter.end()

    def paint_item(self, painter, index, places):
        view, style = self.view, self.view.style()
        option = QtGui.QStyleOptionViewItem()
        option.initFrom(view)
        option.font = view.font()  # a theme may give the tree its own
        option.widget, option.rect = view, view.visualRect(index)
        high = view.iconSize().height()
        if high <= 0:
            high = style.pixelMetric(QtGui.QStyle.PM_SmallIconSize, None, view)
        option.displayAlignment = Qt.AlignLeft | Qt.AlignVCenter
        option.state &= ~(QtGui.QStyle.State_HasFocus | QtGui.QStyle.State_MouseOver)
        selected = view.selectionModel().isSelected(index)
        if selected:
            option.state |= QtGui.QStyle.State_Selected
        self.delegate.initStyleOption(option, index)
        wide = option.icon.actualSize(QtCore.QSize(9999, 9999))  # FreeCAD's has the eye, too
        if wide.height():
            option.decorationSize = QtCore.QSize(wide.width() * high // wide.height(), high)
        if selected not in self.colours:
            back = vimui.item_back(view, option, self.back)
            self.colours[selected] = vimui.match_colour(back)
        area = style.subElementRect(QtGui.QStyle.SE_ItemViewItemText, option, view)
        margin = style.pixelMetric(QtGui.QStyle.PM_FocusFrameHMargin, None, view) + 1
        area.adjust(margin, 0, -margin, 0)
        nothing, match = QtGui.QColor(0, 0, 0, 0), self.colours[selected]
        elide = Qt.ElideMiddle  # so does FreeCAD, whatever view.textElideMode() says
        vimui.write(painter, area, option.text, places, nothing, match, option.font, elide)


class SearchField(QtGui.QLineEdit):
    def __init__(self, keys, view):
        super().__init__(view)
        self.keys, self.view, self.jumping = keys, view, False
        self.start = QtCore.QPersistentModelIndex(keys.current(view))
        self.matches = Matches(view) if is_tree(view) else None
        self.setProperty("vim_off", True)
        self.setPlaceholderText("?" if keys.backwards else "/")
        height = self.sizeHint().height()
        self.setGeometry(0, view.height() - height, view.width(), height)
        self.textChanged.connect(self.jump)
        self.show()
        self.raise_()
        self.setFocus()

    def jump(self, text):
        from . import vimnav

        explicit = vimnav.explicit()
        self.keys.query, self.jumping = text, True
        self.keys.find(self.view, QtCore.QModelIndex(self.start), not self.keys.backwards)
        self.setFocus()  # FreeCAD focuses the view of the selected object
        vimnav.allow_keys(explicit)
        self.jumping = False
        if self.matches is not None:
            self.matches.query = text
            self.matches.update()

    def event(self, ev):
        if ev.type() == QtCore.QEvent.ShortcutOverride:
            ev.accept()
            return True
        return super().event(ev)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.view.setFocus()
        elif ev.key() == Qt.Key_Escape:
            self.keys.goto(self.view, QtCore.QModelIndex(self.start))
            self.view.setFocus()
        else:
            super().keyPressEvent(ev)

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        if self.jumping:
            return
        if self.matches is not None:
            self.matches.hide()
            self.matches.deleteLater()
        self.hide()
        self.deleteLater()
