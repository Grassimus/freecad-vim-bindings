# SPDX-License-Identifier: MIT
"""Vim/yazi-style keys for FreeCAD's panels. Press ? in the tree for a list.

3D view:       only Ctrl/Shift+hjkl, Space (leader) and . (show/hide).
While editing: (sketch, pad, ...) plain letters stay with FreeCAD, unless you
               moved into the panel with Ctrl/Shift+hjkl.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import vimcmd, vimline, vimmacro, vimpick, vimsheet, vimtasks, vimtree, vimui

Qt = QtCore.Qt
KeyPress = QtCore.QEvent.KeyPress
ShortcutOverride = QtCore.QEvent.ShortcutOverride
DIRECTIONS = {Qt.Key_H: "h", Qt.Key_J: "j", Qt.Key_K: "k", Qt.Key_L: "l"}
LEADER = {  # <leader> is Space
    "  ": ("documents", vimpick.pick_document),
    " /": ("objects in this document", vimpick.pick_object),
    " q": ("errors", vimpick.pick_error),
    " sf": ("files", vimpick.pick_file),
    " s.": ("recent files", vimpick.pick_recent),
    " sb": ("documents", vimpick.pick_document),
    " sg": ("objects in all documents", vimpick.pick_object_everywhere),
    " s/": ("objects in all documents", vimpick.pick_object_everywhere),
    " sw": ("objects named like the selection", vimpick.pick_same_name),
    " sc": ("commands", vimpick.pick_command),
    " sd": ("errors", vimpick.pick_error),
    " sk": ("keys", vimpick.pick_keys),
    " sh": ("help", vimui.show_help),
    " sr": ("resume last search", vimpick.resume),
    " ss": ("all searches", vimpick.pick_picker),
    "ZZ": ("save and close", vimcmd.close_saved),
    "ZQ": ("close without saving", vimcmd.close_discard),
}
for _slot in vimmacro.SLOTS:
    LEADER[" m" + _slot] = (lambda n=_slot: vimmacro.title(n), lambda n=_slot: vimmacro.run(n))
    LEADER[" M" + _slot] = (lambda n=_slot: vimmacro.title(n), lambda n=_slot: vimmacro.assign(n))
GROUPS = {" s": "search ...", " m": "run macro ...", " M": "assign macro ..."}
NAMED = {Qt.Key_Return: "enter", Qt.Key_Enter: "enter", Qt.Key_Escape: "esc"}


def is_editing():
    doc = Gui.activeDocument()
    return bool(doc and doc.getInEdit())


def takes_text(w):
    if isinstance(w, (QtGui.QTextEdit, QtGui.QPlainTextEdit)):
        return not w.isReadOnly()
    return isinstance(w, (QtGui.QLineEdit, QtGui.QAbstractSpinBox))


def _panels():
    """Visible panels as (name, container, widget to focus or None)."""
    mw = Gui.getMainWindow()
    found = []
    for view in mw.findChildren(QtGui.QTreeView):
        if view.isVisible() and vimtree.is_list(view):
            name = "Tree" if vimtree.is_tree(view) else "Properties"
            found.append((name, view, view))
    for dock in mw.findChildren(QtGui.QDockWidget):
        body = dock.widget()
        if body is None or not body.isVisible():
            continue
        if any(body is p or body.isAncestorOf(p) for _, p, _ in found):
            continue  # the Model dock: its two lists are already included
        target = body
        if takes_text(body):
            target = None  # Python console: can be left, but not entered
        elif body.focusPolicy() == Qt.NoFocus:
            target = next(
                (
                    c
                    for c in body.findChildren(QtGui.QWidget)
                    if c.isVisibleTo(body) and c.isEnabled() and c.focusPolicy() & Qt.TabFocus
                ),
                None,
            )
        found.append((dock.windowTitle(), body, target))
    mdi = mw.centralWidget()
    sub = mdi.activeSubWindow() if isinstance(mdi, QtGui.QMdiArea) else None
    if sub is not None and sub.isVisible():
        view = next(
            (v for v in sub.findChildren(QtGui.QGraphicsView) if v.isVisible()), sub.widget()
        )
        found.append(("View", mdi, view))
    return found


class NavFilter(QtCore.QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.previous = None  # panel we came from, preferred when going back
        self.explicit = None  # panel entered with Ctrl/Shift+hjkl
        self.focused = None  # panel that gets the focus ring
        self.ring = vimui.CursorFrame(self.ring_spot, self, ring=True)
        self.leader = ""  # leader keys typed so far, starting with a space
        self.tree = vimtree.TreeKeys(self)
        self.sheet = vimsheet.SheetKeys(self)
        self.tasks = vimtasks.TaskKeys(self)

    # -- focus ------------------------------------------------------------
    def attach(self, _old, new):
        if new is None:
            return
        if not new.property("vim_nav"):
            new.setProperty("vim_nav", True)
            new.installEventFilter(self)
        if self.explicit is not None:
            try:
                if not (new is self.explicit or self.explicit.isAncestorOf(new)):
                    self.explicit = None
            except RuntimeError:
                self.explicit = None
        self.cancel_leader()
        self.tree.pending = self.sheet.pending = self.tasks.pending = ""
        self.sheet.count = ""
        self.show_mode()
        self.update_ring(new)
        if new.metaObject().className() == "SpreadsheetGui::SheetView":
            # the frame around the cells got the focus: pass it on
            QtCore.QTimer.singleShot(0, lambda: vimsheet.focus_cells(new))

    def update_ring(self, w):
        window = w.window()
        if window is not Gui.getMainWindow() and not isinstance(window, QtGui.QDockWidget):
            return  # a dialog or menu: the ring stays where it was
        if w.property("vim_mode") == "command":
            return
        self.focused = next(
            (
                target if name == "View" else container
                for name, container, target in _panels()
                if container is w or container.isAncestorOf(w)
            ),
            None,
        )
        self.ring.update()
        self.ring.on_top()
        self.tasks.frame.update()
        self.tasks.frame.on_top()
        self.tree.frame.on_top()

    def ring_spot(self):
        if self.focused is None or not vimui.settings().GetBool("FocusRing", True):
            return None
        return self.focused, self.focused.rect()

    def show_mode(self):
        w = QtGui.QApplication.focusWidget()
        mode = ""
        if w is None:
            pass
        elif isinstance(w, QtGui.QLineEdit):
            mode = (w.property("vim_mode") or "insert").upper()
        elif isinstance(w, QtGui.QAbstractSpinBox):
            mode = "INSERT"
        elif vimsheet.table_of(w) is not None:
            mode = self.sheet.mode(w)
        elif vimtree.is_list(w) and self.plain_keys_allowed(w):
            mode = self.tree.mode(w)
        elif self.in_tasks(w) and self.explicit is not None:
            mode = "NORMAL"
        vimui.show_mode(mode)

    def move_focus(self, source, direction):
        panels = _panels()
        here = next((p for p in panels if p[1] is source or p[1].isAncestorOf(source)), None)
        if here is None:
            return False

        def rect(w):
            return QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())

        a, best = rect(here[1]), None
        for panel in panels:
            if panel is here or panel[2] is None:
                continue
            b = rect(panel[1])
            dx = b.center().x() - a.center().x()
            dy = b.center().y() - a.center().y()
            if direction in "hl":
                ahead, aside = (dx if direction == "l" else -dx), abs(dy)
                overlap = a.top() <= b.bottom() and b.top() <= a.bottom()
                if panel[0] == "Properties":
                    aside += 1000  # sideways, prefer the tree above it
            else:
                ahead, aside = (dy if direction == "j" else -dy), abs(dx)
                overlap = a.left() <= b.right() and b.left() <= a.right()
            if ahead <= 5 or not overlap:
                continue
            score = (panel[1] is not self.previous, ahead + 2 * aside)
            if best is None or score < best[0]:
                best = (score, panel)
        if best is None:
            return False
        name, container, target = best[1]
        self.previous = here[1]
        self.explicit = container if name != "View" else None
        target.setFocus(Qt.ShortcutFocusReason)
        if vimtree.is_list(target) and not target.currentIndex().isValid():
            target.setCurrentIndex(target.model().index(0, 0))
        if self.in_tasks(target):
            self.tasks.enter(container)
        vimui.message("Focus: " + name)
        self.show_mode()
        return True

    def in_tasks(self, w):
        return vimtasks.panel_of(w) is not None

    def plain_keys_allowed(self, w):
        return not is_editing() or self.explicit is w

    # -- leader key --------------------------------------------------------
    def cancel_leader(self):
        if self.leader:
            vimui.hide_box()
        self.leader = ""

    def leader_starts(self, w, tree):
        if tree:
            return True
        window = w.window()
        if window is not Gui.getMainWindow() and not isinstance(window, QtGui.QDockWidget):
            return False
        if isinstance(w, (QtGui.QAbstractButton, QtGui.QComboBox, QtGui.QSlider)):
            p = w.parentWidget()  # in panels Space presses these
            while p is not None and not isinstance(p, QtGui.QDockWidget):
                p = p.parentWidget()
            return p is None
        return True

    def leader_key(self, w, key, press, ev, tree):
        """Handle Space sequences; True if the key was used."""
        if not self.leader:
            if key == " " and ev.modifiers() & Qt.ShiftModifier:
                return False  # e.g. Draft's Shift+Space
            if key not in (" ", "Z", ":", "\\") or not self.leader_starts(w, tree):
                return False
            if not press:
                if (
                    key != " "
                    and isinstance(w, QtGui.QGraphicsView)
                    and vimsheet.table_of(w) is None
                ):
                    return False  # 3D view: FreeCAD's shortcuts come first
                ev.accept()
            elif ev.isAutoRepeat():
                pass
            elif key == ":":
                QtCore.QTimer.singleShot(0, vimcmd.open_line)
            elif key == "\\":
                self.toggle_tree(w)
            else:
                self.set_leader(key)
            return True
        if not press:
            ev.accept()
            return True
        typed = self.leader + key
        self.cancel_leader()
        if typed in LEADER:
            QtCore.QTimer.singleShot(0, LEADER[typed][1])
        elif any(full.startswith(typed) for full in LEADER):
            self.set_leader(typed)
        return True

    def set_leader(self, typed):
        self.leader = typed
        rows, groups = [], set()
        for keys, (about, _run) in LEADER.items():
            if keys.startswith(typed):
                following = keys[len(typed)]
                if len(keys) > len(typed) + 1:
                    if following not in groups:
                        groups.add(following)
                        rows.append((following, GROUPS[keys[: len(typed) + 1]]))
                else:
                    rows.append(
                        (
                            "Space" if following == " " else following,
                            about() if callable(about) else about,
                        )
                    )
        vimui.which_key(rows)

    def toggle_tree(self, w):
        """Like Neotree reveal: to the selected object, and back again."""
        if vimtree.is_tree(w):
            if App.ActiveDocument is not None:
                vimpick.focus_view(App.ActiveDocument.Name)
        else:
            vimpick.reveal_in_tree()

    # -- keys -------------------------------------------------------------
    def eventFilter(self, w, ev):
        kind = ev.type()
        if kind != KeyPress and kind != ShortcutOverride:
            return False
        if QtGui.QApplication.activeModalWidget() is not None:
            return False
        focus = QtGui.QApplication.focusWidget()
        if w is not focus and not (focus is None and w is Gui.getMainWindow()):
            return False  # passed on by a child, e.g. Enter in a rename field
        press = kind == KeyPress
        mods = ev.modifiers() & ~Qt.KeypadModifier
        ctrl, shift = mods == Qt.ControlModifier, mods == Qt.ShiftModifier
        direction = DIRECTIONS.get(ev.key())
        table = vimsheet.table_of(w)
        editor = vimsheet.editor_of(w) if table is not None else None
        lists = vimtree.is_list(w) and self.plain_keys_allowed(w)
        text = takes_text(w)

        if ctrl and direction and editor is None and not self.inline_editor(w):
            if press:
                return self.move_focus(w, direction) or text or lists
            if text or lists or table is not None:
                ev.accept()
                return True
            return False  # 3D view: FreeCAD's shortcuts come first

        if editor is not None:  # typing in a spreadsheet cell
            if press:
                vimline.watch(editor)
                QtCore.QTimer.singleShot(50, self.show_mode)  # it may close
            elif editor.property("vim_mode") in ("normal", "visual") and not ctrl:
                ev.accept()
                return True
            return False

        if ctrl:
            key = {Qt.Key_D: "ctrl-d", Qt.Key_U: "ctrl-u", Qt.Key_R: "ctrl-r"}.get(ev.key())
        elif mods in (Qt.NoModifier, Qt.ShiftModifier) or (
            ev.text() and ev.text().isprintable()
        ):  # AltGr characters
            key = NAMED.get(ev.key()) or (ev.text() if ev.text().isprintable() else "")
        else:
            key = None
        if not key:
            return False

        if not text:
            tree = lists and vimtree.is_tree(w)
            if self.leader_key(w, key, press, ev, tree):
                return True
        if text or isinstance(w, QtGui.QComboBox):
            return self.tasks.field_key(w, key, press, ev)
        if shift and direction:
            if table is None and not lists and not press:
                return False
            if not press:
                ev.accept()
                return True
            return self.move_focus(w, direction) or lists or table is not None

        if table is not None:
            handler, target = self.sheet, table
        elif lists:
            handler, target = self.tree, w
        elif self.in_tasks(w) and self.explicit is not None:
            handler, target = self.tasks, w
        else:
            handler = target = None
        if handler is None or not handler.wants(target, key):
            if handler is not None:
                handler.pending = ""
            if key == "." and press and table is None:
                Gui.runCommand("Std_ToggleVisibility")
                return True
            return False
        if press:
            handler.key(target, key)
            self.show_mode()
        else:
            ev.accept()
        return True

    @staticmethod
    def inline_editor(w):
        """An editor opened inside a list, e.g. while renaming."""
        view = w.parent() and w.parent().parent()
        return takes_text(w) and isinstance(view, QtGui.QAbstractItemView)


_filter = None


def install():
    global _filter
    if _filter is None:
        app = QtGui.QApplication.instance()
        _filter = NavFilter(app)
        app.focusChanged.connect(_filter.attach)
        vimline.on_mode = _filter.show_mode
        vimpick.watch_documents()
        # without any focused widget, keys go to the main window itself
        Gui.getMainWindow().installEventFilter(_filter)
        _filter.attach(None, app.focusWidget())


def move_focus(source, direction):
    return _filter is not None and _filter.move_focus(source, direction)


def leave_visual():
    """End visual mode in the tree but keep the selection, for : commands."""
    if _filter is not None:
        _filter.tree.stop()


def refresh_marks():
    """After :set, redraw the ring and the cursor in the new style."""
    if _filter is not None:
        _filter.ring.update()
        for frame in (_filter.ring, _filter.tasks.frame, _filter.tree.frame):
            frame.repaint()
