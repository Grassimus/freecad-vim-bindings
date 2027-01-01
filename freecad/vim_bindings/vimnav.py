# SPDX-License-Identifier: MIT
"""Vim/yazi-style keys for FreeCAD's panels. keys.py lists them.

3D view:       FreeCAD's shortcuts come first, except for Space as leader.
While editing: (sketch, pad, ...) plain letters stay with FreeCAD, unless you
               moved into the panel with a window key.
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
    vimformula,
    vimline,
    vimmacro,
    vimpanels,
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


def leave_editing():
    """Close a sketch, which keeps its changes, or cancel the open tool."""
    if not tool_open():
        vimui.message("No sketch or tool is open")
    elif not Gui.Control.activeDialog():  # e.g. an assembly
        Gui.activeDocument().resetEdit()
    else:
        button = None
        editing = getattr(Gui.activeDocument().getInEdit(), "Object", None)
        if editing is not None and editing.TypeId.startswith("Sketcher"):
            # newer versions of FreeCAD have OK and Cancel, which drops the changes
            button = vimtasks.closing_button(QtGui.QDialogButtonBox.AcceptRole)
        if button is None:
            button = vimtasks.closing_button()
        if button is None:
            vimui.message("This tool cannot be cancelled: finish it first")
        else:
            # A field hands over its value when it loses the focus. That must
            # happen before the tool is cancelled, or the value would stay.
            button.setFocus(Qt.OtherFocusReason)
            button.click()


def make_room(obj):
    """Before a search opens obj, or a tool starts (None): close the open sketch
    or tool. False if it stays."""
    if not tool_open():
        return True
    editing = getattr(Gui.activeDocument().getInEdit(), "Object", None)
    if obj is not None and editing is obj:
        vimui.message("%s is open already" % obj.Label)
        return False
    name = editing.Label if editing is not None else "The tool"
    keeps = not Gui.Control.activeDialog() or (
        editing is not None and editing.TypeId.startswith("Sketcher")
    )
    if not keeps and not vimui.option("autocancel"):
        vimui.message("%s is still open: finish it first" % name, 5000)
        return False
    leave_editing()
    if tool_open():
        return False
    if not keeps:
        # later, because opening the next object clears the status bar
        QtCore.QTimer.singleShot(500, lambda: vimui.message("%s was cancelled" % name, 5000))
    return True


def start_tool(tool):
    """Start a tool of FreeCAD from any workbench. An open sketch is closed first,
    and the tool uses it."""
    title = tool.title[0].upper() + tool.title[1:]
    if tool.workbench and tool.workbench not in Gui.listWorkbenches():
        vimui.message("%s: this FreeCAD has no %s" % (title, tool.workbench), 5000)
        return
    doc = Gui.activeDocument()
    # an active assembly has no dialog and stays, because its tools need it
    if tool.workbench and doc and Gui.Control.activeDialog():
        editing = getattr(doc.getInEdit(), "Object", None)
        # asked before, because Cancel deletes a new object
        sketch = editing is not None and editing.TypeId.startswith("Sketcher")
        if not make_room(None) and Gui.Control.activeDialog():
            return
        if sketch:
            Gui.Selection.clearSelection()
            if not tool.command.endswith("NewSketch"):  # it would be attached to it
                Gui.Selection.addSelection(editing)

    def start(tries=10):
        if tool.workbench and Gui.activeWorkbench().name() != tool.workbench:
            Gui.activateWorkbench(tool.workbench)
        command = Gui.Command.get(tool.command)
        if command is None:
            vimui.message("%s: this FreeCAD has no %s" % (title, tool.command), 5000)
        elif command.isActive():
            Gui.runCommand(tool.command, tool.item)
        elif App.ActiveDocument is None:
            vimui.message("%s: open a document first" % title, 5000)
        elif tries:  # FreeCAD may still be closing the sketch or tool
            QtCore.QTimer.singleShot(50, lambda: start(tries - 1))
        elif tool.needs:
            vimui.message("%s needs %s" % (title, tool.needs), 5000)
        else:
            vimui.message("%s is not available here" % title, 5000)

    QtCore.QTimer.singleShot(0, start)


RUN = {  # what the actions without a code do
    "command_line": vimcmd.open_line,
    "save_close": vimcmd.close_saved,
    "discard_close": vimcmd.close_discard,
    "leave_editing": leave_editing,
    "toggle_tree": lambda: _filter.toggle_tree(QtGui.QApplication.focusWidget()),
    "toggle_visibility": lambda: _filter.toggle_visibility(),
    "help": vimui.show_help,
    "documents": vimpick.pick_document,
    "next_document": lambda: _filter.step_document(1),
    "previous_document": lambda: _filter.step_document(-1),
    "objects": vimpick.pick_object,
    "errors": vimpick.pick_error,
    "find_files": vimpick.pick_file,
    "recent_files": vimpick.pick_recent,
    "objects_everywhere": vimpick.pick_object_everywhere,
    "same_name": vimpick.pick_same_name,
    "formulas_sketch": vimformula.pick_in_sketch,
    "formulas": vimformula.pick_in_document,
    "commands": vimpick.pick_command,
    "keys": vimpick.pick_keys,
    "resume": vimpick.resume,
    "searches": vimpick.pick_picker,
}
for _slot in vimmacro.SLOTS:
    RUN["macro_run_" + _slot] = lambda n=_slot: vimmacro.run(n)
    RUN["macro_assign_" + _slot] = lambda n=_slot: vimmacro.assign(n)
for _name, _tool in keys.TOOLS.items():
    RUN[_name] = lambda tool=_tool: start_tool(tool)
for _name in vimpanels.DOCKS:
    if _name not in RUN:
        RUN[_name] = lambda n=_name: vimpanels.toggle(n, _filter.focus_view)
for _name, _function in RUN.items():
    keys.ACTIONS[_name].run = _function
AT_ONCE = ("toggle_visibility", *vimpanels.DOCKS)  # open no dialog


def is_editing():
    doc = Gui.activeDocument()
    return bool(doc and doc.getInEdit())


def tool_open():
    """Is a sketch, a tool or another task open? A spreadsheet is none."""
    if Gui.Control.activeDialog():
        return True
    doc = Gui.activeDocument()
    editing = doc.getInEdit() if doc else None
    kind = getattr(getattr(editing, "Object", None), "TypeId", "")
    return bool(editing) and not kind.startswith("Spreadsheet")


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
                    for c in vimui.inside(body, QtGui.QWidget)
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
        self.acted_explicit = None  # self.explicit at that time
        self.acted = None  # where the user last pressed a key or clicked
        self.left = None  # where to return after a dialog
        self.tool_from = None  # where to return after a sketch or tool
        self.tool_timer = QtCore.QTimer(self)
        self.tool_timer.setInterval(100)
        self.tool_timer.timeout.connect(self.check_tool)
        self.keys = Sequence(keys.active)  # keys typed so far, e.g. of <leader>sf
        self.tree = vimtree.TreeKeys(self)
        self.sheet = vimsheet.SheetKeys(self)
        self.tasks = vimtasks.TaskKeys(self)
        self.windows = vimtasks.WindowKeys(self)

    # -- focus ------------------------------------------------------------
    def chosen(self, w):
        """The user is in this widget: they pressed a key or clicked there."""
        if w.window() is Gui.getMainWindow() and not w.property("vim_off"):
            self.acted, self.acted_explicit = w, self.explicit

    def place_of(self, w):
        """(widget and its parents, document, explicit) to return to later."""
        chain, main = [], Gui.getMainWindow()
        explicit = self.acted_explicit if w is self.acted else self.explicit
        while w is not None and w is not main:
            chain.append(w)
            w = w.parentWidget()
        return chain, App.ActiveDocument and App.ActiveDocument.Name, explicit

    def allow_keys(self, panel):
        """While editing, let the panel with the focus have the plain keys again."""
        focus = QtGui.QApplication.focusWidget()
        try:
            if panel is not None and focus is not None:
                if panel is focus or panel.isAncestorOf(focus):
                    self.explicit = panel
                    self.show_mode()
                    self.tasks.frame.update()
        except RuntimeError:
            pass  # closed in the meantime

    def watch_tool(self):
        """Note where the user was when a sketch or tool opened."""
        if self.tool_from is None and tool_open():  # check_tool() clears it
            try:
                self.tool_from = self.place_of(self.acted)
            except RuntimeError:
                self.tool_from = self.place_of(None)
            self.tool_timer.start()

    def check_tool(self):
        """Return there once it is closed. FreeCAD does not announce that."""
        if tool_open():
            return
        self.tool_timer.stop()
        place, self.tool_from = self.tool_from, None
        if place is not None:
            self.go_back(place)
            focus = QtGui.QApplication.focusWidget()
            if focus is not None and focus in place[0]:
                self.chosen(focus)  # the tool's own widgets are gone
            acted = self.acted

            def again():
                if self.acted is acted and not tool_open():
                    self.go_back(place)

            # FreeCAD moves the focus again while it closes the panel and recomputes
            for delay in (100, 250, 500):
                QtCore.QTimer.singleShot(delay, again)

    def go_back(self, place):
        """Focus the place again, unless the user is in another panel by now."""
        chain, doc, explicit = place
        if doc != (App.ActiveDocument and App.ActiveDocument.Name):
            return
        mdi, focus = Gui.getMainWindow().centralWidget(), QtGui.QApplication.focusWidget()
        if QtGui.QApplication.activeModalWidget() is not None or not (
            focus is None or mdi.isAncestorOf(focus) or self.in_tasks(focus)
        ):
            return
        for w in chain:  # a closed rename field: its list instead
            try:
                if not vimpanels.on_screen(w):
                    self.focus_view()
                    return
                if w.isVisible() and w.isEnabled() and w.focusPolicy() != Qt.NoFocus:
                    if w is not focus:
                        w.setFocus(Qt.OtherFocusReason)
                    self.allow_keys(explicit)
                    return
            except RuntimeError:
                pass

    def remember_focus(self, old, new):
        """Note the focus when a dialog or another program takes over."""
        main = Gui.getMainWindow()
        try:
            if old.window() is not main:
                return
            # while a dialog opens, the main window may still count as active
            if main.isActiveWindow() if new is None else new.window() is main:
                return
            # FreeCAD may have gone to the 3D view before it asks something
            stolen = self.acted is not None and main.centralWidget().isAncestorOf(old)
            place = self.place_of(self.acted if stolen else old)
            self.left = place, self.view_state(), self.acted
        except RuntimeError:
            self.left = None  # closed in the meantime

    @staticmethod
    def view_state():
        """What a dialog may change on purpose; then the new focus is right."""
        mdi = Gui.getMainWindow().centralWidget()
        sub = mdi.activeSubWindow() if isinstance(mdi, QtGui.QMdiArea) else None
        return sub, is_editing()

    def restore_focus(self, new):
        """Qt's document area takes the focus whenever the window is activated.

        That may be after the focus is back already, so this watches for a while.
        """
        main, left = Gui.getMainWindow(), self.left
        if left is None or new.window() is not main:
            return
        place, state, acted = left
        if acted is not self.acted:  # the user has moved on
            self.left = None
            return

        def settle():
            if self.left is not left or acted is not self.acted or state != self.view_state():
                return
            if stolen:
                self.go_back(place)
            else:
                self.allow_keys(place[2])

        def stop():
            if self.left is left:
                self.left = None

        stolen = main.centralWidget().isAncestorOf(new)
        QtCore.QTimer.singleShot(0, settle)
        QtCore.QTimer.singleShot(500, stop)

    def attach(self, old, new):
        if old is not None:
            self.remember_focus(old, new)
        if self.tasks.dropdown is not None and (new is None or vimtasks.dropdown_of(new) is None):
            self.tree.dropdown_closed()
        if new is None:
            return
        self.watch_tool()
        if QtGui.QApplication.mouseButtons() != Qt.NoButton and new.underMouse():
            self.chosen(new)
        self.restore_focus(new)
        if not new.property("vim_nav"):
            new.setProperty("vim_nav", True)
            new.installEventFilter(self)
        self.tree.field.attach(new)
        self.tasks.searching = None
        self.tasks.dropdown_shown(new)
        if self.explicit is not None and vimtasks.dropdown_of(new) is None:
            try:
                if not (new is self.explicit or self.explicit.isAncestorOf(new)):
                    self.explicit = None
            except RuntimeError:
                self.explicit = None
        self.windows.focused(new)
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
        elif isinstance(w, (QtGui.QLineEdit, QtGui.QAbstractSpinBox)) or vimline.mode_of(w):
            mode = (vimline.mode_of(w) or "insert").upper()
        elif vimsheet.table_of(w) is not None:
            mode = self.sheet.mode(w)
        elif vimtree.is_list(w) and self.plain_keys_allowed(w):
            mode = self.tree.mode(w)
        elif self.in_tasks(w) and self.explicit is not None or self.windows.marked(w):
            mode = "NORMAL"
        vimui.show_mode(mode)

    def move_focus(self, source, direction):
        box = vimui.dialog_of(source)
        if box is not None:
            return self.windows.move(box, source, direction)
        panels = _panels()
        here = next((p for p in panels if p[1] is source or p[1].isAncestorOf(source)), None)
        if here is None:
            return False

        def rect(w):
            return QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())

        a, best = rect(here[1]), None
        for panel in panels:
            if panel is here or panel[2] is None or not vimpanels.on_screen(panel[1]):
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
            chosen = target.selectionModel().selectedRows()
            if chosen:  # in the 3D view: keep it
                target.selectionModel().setCurrentIndex(
                    chosen[0], QtCore.QItemSelectionModel.NoUpdate
                )
            else:
                target.setCurrentIndex(target.model().index(0, 0))
            self.allow_keys(container if name != "View" else None)
        if self.in_tasks(target):
            self.tasks.enter(container)
        self.chosen(QtGui.QApplication.focusWidget() or target)
        vimui.message("Focus: " + name)
        self.show_mode()
        return True

    def focus_view(self):
        """To the 3D view, or whatever is open in its place."""
        mdi = Gui.getMainWindow().centralWidget()
        view = next((target for name, _, target in _panels() if name == "View"), mdi)
        view.setFocus(Qt.OtherFocusReason)
        self.chosen(view)

    def step_document(self, direction):
        """To the next or previous document. A panel keeps the focus."""
        name, w = vimcmd.neighbour(direction), QtGui.QApplication.focusWidget()
        if name is None:
            vimui.message("No open documents")
            return
        main = Gui.getMainWindow()
        if w is None or w is main or main.centralWidget().isAncestorOf(w):
            vimpick.go_to_document(name)
            return
        if App.ActiveDocument is not None and App.ActiveDocument.Name == name:
            return  # the only one
        chain, _, explicit = self.place_of(w)
        tree, acted = vimtree.is_tree(w), self.acted
        if tree:
            self.tree.stop()
        App.setActiveDocument(name)
        if tree:  # or the next key would go back to the old document
            vimpick.select_document(w, name)

        def settle():
            if self.acted is acted:
                self.go_back((chain, name, explicit))

        settle()
        for delay in (50, 150):  # the new view may take the focus later
            QtCore.QTimer.singleShot(delay, settle)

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
                elif found.name in keys.TOOLS and about == found.action.desc:
                    about = keys.TOOLS[found.name].title  # the group is known here
                found = about
            rows.append((show((key,)), found))
        vimui.which_key(rows)

    def toggle_tree(self, w):
        """Like a file explorer: to the selected object, or hide the panel."""
        if vimtree.is_tree(w):
            self.tree.stop()
            vimpanels.hide(vimpanels.dock_of(w), self.focus_view)
            return
        view = vimpick.tree_view()
        if view is None or not vimpanels.on_screen(view):
            dock = vimpanels.find("toggle_tree")
            if dock is None:
                return
            vimpanels.show(dock)
            before = self.acted

            def again():
                view = vimpick.tree_view()
                if view is None or not vimpanels.on_screen(view):
                    return
                if QtGui.QApplication.focusWidget() is not view and self.acted in (before, view):
                    vimpick.reveal_in_tree()

            # an overlay panel appears late, and loses the focus as it unfolds
            for delay in (100, 300, 500):
                QtCore.QTimer.singleShot(delay, again)
            if vimpick.tree_view() is None:
                return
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
        if kind == QtCore.QEvent.FocusIn and ev.reason() == Qt.MouseFocusReason:
            self.chosen(w)
        if kind != KeyPress and kind != ShortcutOverride:
            return False
        if self.tasks.passing:
            return False
        dropdown = vimtasks.dropdown_of(w) is not None
        box = None if dropdown else vimui.dialog_of(w)
        in_dialog = vimtasks.in_dialog(w)
        modal = QtGui.QApplication.activeModalWidget() is not None and not dropdown
        if modal and box is None and not in_dialog:
            return False
        focus = QtGui.QApplication.focusWidget()
        if w is not focus and not (focus is None and w is Gui.getMainWindow()):
            return False  # passed on by a child, e.g. Enter in a rename field
        press, key = kind == KeyPress, vimui.key_name(ev)
        if dropdown:
            return self.dropdown_key(w, key, press, ev)
        ends_search = key == "<Esc>" and self.tasks.searching is w
        if box is not None and not ends_search and self.window_key(w, key, press, ev):
            return True
        if in_dialog:
            if press and w.objectName() == "groupsTreeView":  # pages of the preferences
                before = QtCore.QPersistentModelIndex(w.currentIndex())
                QtCore.QTimer.singleShot(0, lambda: self.page_moved(w, before))
            return self.dialog_key(w, key, press, ev)
        recording = w.metaObject().className() in vimtasks.RECORDERS
        if modal or recording or self.windows.marked(w):
            return False
        self.watch_tool()  # before chosen(): the tool may have moved the focus
        self.chosen(w)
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

    def window_key(self, w, key, press, ev):
        """Keys in a window of FreeCAD, such as the preferences."""
        if not key or (
            w.metaObject().className() in vimtasks.RECORDERS
            and not (key == "<Esc>" and self.windows.opened(w))
        ):
            return False
        if takes_text(w):
            return self.text_key(w, key, press, ev)
        used = self.windows.window_key(w, key, press)
        if used and not press:
            ev.accept()
        return used

    def dropdown_key(self, w, key, press, ev):
        """Keys of an open dropdown list. The others search in it, as in Qt."""
        ours = self.tasks.searching is not w or key == "<Esc>"
        used = ours and self.panel_key(w, key, press, ev, None)
        if not press and (used or len(key) == 1):
            ev.accept()  # not a shortcut of FreeCAD
        return used

    @staticmethod
    def page_moved(w, before):
        try:
            if w.isVisible() and w.currentIndex() != before:
                vimtasks.show_page(w)
        except RuntimeError:
            pass  # the key closed the dialog

    def dialog_key(self, w, key, press, ev):
        """Keys of a list, tree or table in a dialog. Enter, Esc and Space stay with it."""
        searching = self.tasks.searching is w
        if searching and key in ("<Esc>", "<CR>"):
            if press:
                self.tasks.searching = None
            else:
                ev.accept()
            return True
        if searching and press and len(key) > 1:
            self.tasks.searching = None  # moved on, e.g. with an arrow key
        mapping = keys.active.resolve("n", "list", (key,), False)[0]
        usual = mapping is None or mapping.name in ("list_choose", "list_leave")
        if key in (" ", keys.active.leader[0]) or key in ("<Esc>", "<CR>") and usual:
            if press:
                self.cancel_leader()
            used = False
        elif not key or searching and len(key) == 1:
            used = False
        else:
            used = self.panel_key(w, key, press, ev, None)
        if not press and (used or len(key) == 1):
            ev.accept()  # not a shortcut of FreeCAD
        return used

    def text_key(self, w, key, press, ev):
        """Only what vimline.py cannot do: leaving a field."""
        mode = {"normal": "n", "visual": "v"}.get(vimline.mode_of(w), "i")
        if len(key) > 1 and not self.inline_editor(w):
            mapping = keys.active.resolve(mode, "text", (key,))[0]
            name = mapping.name if mapping is not None else ""
            modal = QtGui.QApplication.activeModalWidget() is not None
            if name.startswith("window_") or name == "leave_editing" and not modal:
                if press:
                    self.run(mapping)
                else:
                    ev.accept()
                return True
        if key == "<Esc>" and press:
            if not keys.active.resolve(mode, "text", (key,))[0]:
                self.tree.field.cancel(w)
        return self.cursor_of(w).field_key(w, key, press, ev)

    def cursor_of(self, w):
        """The module for the fields around w: a window's or the task panel's."""
        return self.tasks if vimui.dialog_of(w) is None else self.windows

    def place(self, w, table):
        """(mode, panel) that decide what a key means."""
        if table is not None:
            return "v" if self.sheet.anchor is not None else "n", "sheet"
        if vimtasks.in_dialog(w):
            return "n", "list"
        if vimtree.is_list(w) and self.plain_keys_allowed(w):
            if vimtree.is_tree(w):
                return "v" if self.tree.in_range(w) else "n", "tree"
            return "n", "properties"
        if isinstance(w, QtGui.QComboBox):
            return "n", None
        if vimtasks.dropdown_of(w) is not None:
            return "n", "list"
        if self.in_tasks(w) and self.explicit is not None:
            return "n", "list" if isinstance(w, QtGui.QAbstractItemView) else "tasks"
        if self.windows.marked(w):
            return "n", "tasks"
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
        everywhere = begun or len(key) > 1 or self.leader_starts(w, panel == "tree")
        modal = QtGui.QApplication.activeModalWidget() is not None
        if modal or vimtasks.dropdown_of(w) is not None:
            everywhere = False  # nothing else may start before the list is closed
        result = self.keys.peek(key, mode, panel, everywhere)
        if result is not None and not vimtasks.in_dialog(w):
            if any(m.name in ("list_left", "list_right") for m in result[0]):
                result = None  # in the other lists, the letter searches
        if result is not None and any(m.name == "tree_unmark" for m in result[0]):
            marking = self.tree.marking
            if begun or not marking:  # without marks, Esc is FreeCAD's
                rest = [m for m in result[0] if m.name != "tree_unmark"]
                result = (rest, (), None) if rest or marking else None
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
        letter = len(key) == 1 and is_editing()  # belongs to the sketch or tool
        return any(m.panels is None and not (m.user and letter) for m in found)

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
            explicit = self.explicit
            self.tree.key(w, code)
            self.allow_keys(explicit)  # selecting visits the 3D view and comes back
        else:
            (self.tasks if vimtasks.in_dialog(w) else self.cursor_of(w)).key(w, code)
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


def chosen(w):
    """A key of the addon moved the focus here on purpose."""
    if _filter is not None:
        if vimtree.is_list(w):
            _filter.allow_keys(w)
        _filter.chosen(w)


def explicit():
    return _filter and _filter.explicit


def allow_keys(panel):
    if _filter is not None:
        _filter.allow_keys(panel)


def leave_visual():
    """End visual mode in the tree but keep the selection, for : commands."""
    if _filter is not None:
        _filter.tree.stop()


def refresh_marks():
    """After :set, redraw the ring and the cursor in the new style."""
    if _filter is not None:
        _filter.ring.update()
        for frame in (
            _filter.ring,
            _filter.tasks.frame,
            _filter.windows.frame,
            _filter.tree.frame,
        ):
            frame.repaint()
