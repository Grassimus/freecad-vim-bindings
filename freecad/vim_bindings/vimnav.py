# SPDX-License-Identifier: MIT
"""Vim/yazi-style keys for FreeCAD's panels. keys.py lists them.

3D view:       FreeCAD's shortcuts come first, except for Space as leader.
While editing: (sketch, pad, ...) plain letters and Space stay with FreeCAD,
               unless you moved into the panel with a window key.
"""

import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import (
    config,
    keymap,
    keys,
    vimcmd,
    vimconfig,
    vimline,
    vimmacro,
    vimpick,
    vimsheet,
    vimtasks,
    vimtree,
    vimui,
)
from .keymap import OTHER, Mapping, Sequence, show

Qt = QtCore.Qt
KeyPress = QtCore.QEvent.KeyPress
ShortcutOverride = QtCore.QEvent.ShortcutOverride
RUN = {  # what the actions without a code do
    "command_line": vimcmd.open_line,
    "save_close": vimcmd.close_saved,
    "discard_close": vimcmd.close_discard,
    "toggle_tree": lambda: _filter.toggle_tree(QtGui.QApplication.focusWidget()),
    "toggle_visibility": lambda: _filter.toggle_visibility(),
    "help": vimui.show_help,
    "documents": vimpick.pick_document,
    "objects": vimpick.pick_object,
    "errors": vimpick.pick_error,
    "find_files": vimpick.pick_file,
    "recent_files": vimpick.pick_recent,
    "objects_everywhere": vimpick.pick_object_everywhere,
    "same_name": vimpick.pick_same_name,
    "commands": vimpick.pick_command,
    "keys": vimpick.pick_keys,
    "resume": vimpick.resume,
    "searches": vimpick.pick_picker,
}
for _slot in vimmacro.SLOTS:
    RUN["macro_run_" + _slot] = lambda n=_slot: vimmacro.run(n)
    RUN["macro_assign_" + _slot] = lambda n=_slot: vimmacro.assign(n)
for _name, _function in RUN.items():
    keys.ACTIONS[_name].run = _function
AT_ONCE = ("toggle_tree", "toggle_visibility")  # open no dialog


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
        self.left = None  # where the focus was when another window took it
        self.keys = Sequence(keys.active)  # keys typed so far, e.g. of <leader>sf
        self.tree = vimtree.TreeKeys(self)
        self.sheet = vimsheet.SheetKeys(self)
        self.tasks = vimtasks.TaskKeys(self)

    # -- focus ------------------------------------------------------------
    def remember_focus(self, old):
        """Note the focused widget when a dialog or another program takes over."""
        try:
            window = old.window()
            if window is not Gui.getMainWindow() or window.isActiveWindow():
                return
            chain, w = [], old
            while w is not None and w is not window:
                chain.append(w)
                w = w.parentWidget()
            self.left = chain, self.view_state()
        except RuntimeError:
            pass  # closed in the meantime

    @staticmethod
    def view_state():
        """What a dialog may change on purpose; then the new focus is right."""
        mdi = Gui.getMainWindow().centralWidget()
        sub = mdi.activeSubWindow() if isinstance(mdi, QtGui.QMdiArea) else None
        return sub, App.ActiveDocument and App.ActiveDocument.Name, is_editing()

    def restore_focus(self, new):
        """Qt's document area takes the focus whenever the window is activated."""
        if self.left is None or new.window() is not Gui.getMainWindow():
            return
        (chain, state), self.left = self.left, None
        mdi = Gui.getMainWindow().centralWidget()
        if new is chain[0] or not mdi.isAncestorOf(new) or state != self.view_state():
            return

        def restore():
            focus = QtGui.QApplication.focusWidget()
            if focus is not None and not mdi.isAncestorOf(focus):
                return  # something else asked for the focus
            for w in chain:  # a closed rename field: its list instead
                try:
                    if w.isVisible() and w.isEnabled() and w.focusPolicy() != Qt.NoFocus:
                        explicit = self.explicit
                        w.setFocus(Qt.OtherFocusReason)
                        self.explicit = explicit
                        return
                except RuntimeError:
                    pass

        QtCore.QTimer.singleShot(0, restore)

    def attach(self, old, new):
        if old is not None:
            self.remember_focus(old)
        if new is None:
            return
        self.restore_focus(new)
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
        if self.focused is None or not vimui.option("ring"):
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
        if self.keys.typed:
            vimui.hide_box()
        self.keys.clear()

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

    def show_next_keys(self, mode, panel):
        rows = []
        for key, found in keys.active.following(mode, panel, self.keys.typed):
            if isinstance(found, Mapping):
                about = found.desc or found.name
                if found.name.startswith("macro_"):
                    about = vimmacro.title(found.name[-1])
                found = about
            rows.append((show((key,)), found))
        vimui.which_key(rows)

    def toggle_tree(self, w):
        """Like Neotree reveal: to the selected object, and back again."""
        if vimtree.is_tree(w):
            if App.ActiveDocument is not None:
                vimpick.focus_view(App.ActiveDocument.Name)
        else:
            vimpick.reveal_in_tree()

    def toggle_visibility(self):
        w = QtGui.QApplication.focusWidget()
        if vimtree.is_tree(w) and self.plain_keys_allowed(w):
            self.tree.key(w, ".")  # also ends visual mode
        else:
            Gui.runCommand("Std_ToggleVisibility")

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
        press, key = kind == KeyPress, vimui.key_name(ev)
        table = vimsheet.table_of(w)
        editor = vimsheet.editor_of(w) if table is not None else None
        if editor is not None:  # typing in a spreadsheet cell
            if press:
                vimline.watch(editor)
                QtCore.QTimer.singleShot(50, self.show_mode)  # it may close
            elif editor.property("vim_mode") in ("normal", "visual") and not (
                ev.modifiers() == Qt.ControlModifier
            ):
                ev.accept()
                return True
            return False
        if not key:
            return False
        if takes_text(w):
            return self.text_key(w, key, press, ev)
        used = self.panel_key(w, key, press, ev, table)
        if used and not press:
            ev.accept()
        return used

    def text_key(self, w, key, press, ev):
        """Only what vimline.py cannot do: leaving a field, and number fields."""
        mode = {"normal": "n", "visual": "v"}.get(w.property("vim_mode"), "i")
        if len(key) > 1 and not self.inline_editor(w):
            mapping = keys.active.resolve(mode, "text", (key,))[0]
            if mapping is not None and mapping.name.startswith("window_"):
                if press:
                    self.move_focus(w, mapping.code)
                else:
                    ev.accept()
                return True
        return self.tasks.field_key(w, key, press, ev)

    def place(self, w, table):
        """(mode, panel) that decide what a key means."""
        if table is not None:
            return "v" if self.sheet.anchor is not None else "n", "sheet"
        if vimtree.is_list(w) and self.plain_keys_allowed(w):
            if vimtree.is_tree(w):
                return "v" if w is self.tree.view else "n", "tree"
            return "n", "properties"
        if isinstance(w, QtGui.QComboBox):
            return "n", None
        if self.in_tasks(w) and self.explicit is not None:
            return "n", "list" if isinstance(w, QtGui.QAbstractItemView) else "tasks"
        if isinstance(w, QtGui.QGraphicsView) or w is Gui.getMainWindow():
            return "n", "view"
        return "n", OTHER

    def panel_key(self, w, key, press, ev, table):
        """Handle a key outside text; True if it was used."""
        mode, panel = self.place(w, table)
        ours = panel in ("tree", "properties", "sheet")
        begun = bool(self.keys.typed)
        window = keys.active.resolve(mode, panel, (key,))[0]
        if window is not None and window.name.startswith("window_"):
            if panel is None and len(key) == 1:
                return False  # letters choose an entry of a dropdown list
            if len(key) > 1 or not begun:
                if window.explicit and panel == "view":
                    ours = True
                if press:
                    return self.move_focus(w, window.code) or ours
                return ours  # 3D view: FreeCAD's shortcuts come first
        if table is not None and not begun and key.isdigit() and (key != "0" or self.sheet.count):
            if press:
                self.sheet.count += key
            return True
        if (
            key == " " == keys.active.leader[0]
            and not begun
            and table is None
            and is_editing()
            and self.explicit is None
        ):
            return False  # Space belongs to FreeCAD while a sketch or tool is open
        everywhere = begun or len(key) > 1 or self.leader_starts(w, panel == "tree")
        result = self.keys.peek(key, mode, panel, everywhere)
        if not press:
            if result is None:
                return table is not None and self.sheet_swallows(key)
            return begun or self.takes(w, key, mode, panel, result[0])
        if result is None:
            self.cancel_leader()
            if table is not None and self.sheet_swallows(key):
                self.sheet.count = ""
                return True
            return False
        mappings, typed, exact = result
        shared = any(m.panels is None for m in mappings) or (
            typed and keys.active.is_shared(mode, panel, typed)
        )
        if ev.isAutoRepeat() and not begun and shared:
            return True  # a held leader key does not start over and over
        self.cancel_leader()
        self.keys.typed, self.keys.exact = typed, exact
        for mapping in mappings:
            self.run(mapping)
        if typed:
            if keys.active.is_shared(mode, panel, typed):
                self.show_next_keys(mode, panel)
            vimui.after_timeout(self.keys, self.run)
        return True

    def sheet_swallows(self, key):
        """Letters without a meaning must not start typing into a cell."""
        if key == "<Esc>":
            return bool(self.keys.typed or self.sheet.count)
        return len(key) == 1 and key != "="  # = starts a formula straight away

    def takes(self, w, key, mode, panel, mappings):
        """May the first key of a mapping keep FreeCAD's shortcut from firing?"""
        if panel in ("tree", "properties", "sheet", "tasks", "list"):
            return True
        found = mappings or keys.active.starting(mode, panel, (key,))
        if panel == "view" and any(m.explicit for m in found):
            return True  # the user mapped it for panel="view"
        if key == " " and keys.active.leader[0] == " ":
            return True
        if isinstance(w, QtGui.QGraphicsView):
            return False  # 3D view: FreeCAD's shortcuts come first
        return any(m.panels is None and not (m.user and is_editing()) for m in found)

    def run(self, mapping):
        """Do what a mapping says, in the panel that has the focus."""
        action, code = mapping.action, mapping.code
        if mapping.name.startswith("window_"):
            w = QtGui.QApplication.focusWidget()
            if w is not None:
                self.move_focus(w, code)
        elif code is None:
            if mapping.name in AT_ONCE:
                action.run()
            else:  # later, because it may open a dialog
                function = action.run if mapping.name else lambda: guarded(action)
                QtCore.QTimer.singleShot(0, function)
        else:
            self.panel_code(code, mapping.panels or ())
        self.show_mode()

    def panel_code(self, code, panels):
        """Give an action's code to the module of the focused panel."""
        w = QtGui.QApplication.focusWidget()
        if w is None:
            return False
        table = vimsheet.table_of(w)
        panel = self.place(w, table)[1]
        if panel not in panels:
            return False
        if table is not None:
            self.sheet.key(table, code)
        elif panel in ("tree", "properties"):
            self.tree.key(w, code)
        else:
            self.tasks.key(w, code)
        return True

    @staticmethod
    def inline_editor(w):
        """An editor opened inside a list, e.g. while renaming."""
        view = w.parent() and w.parent().parent()
        return takes_text(w) and isinstance(view, QtGui.QAbstractItemView)


def guarded(function):
    """Run a user's function; an error names the file and line."""
    try:
        function()
    except Exception as error:
        App.Console.PrintError(traceback.format_exc())
        vimui.error(config.describe(error, vimconfig.PATH))


def run(mapping):
    if _filter is not None:
        _filter.run(mapping)


def perform(action):
    """An action called like a function, e.g. in the user's own function."""
    if action.code is None or action.name.startswith("window_"):
        run(Mapping("n", (), action, action.desc, action.panels))
    elif not _filter.panel_code(action.code, action.panels):
        raise RuntimeError("fc.%s only works in: %s" % (action.name, ", ".join(action.panels)))


keymap.perform = perform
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
