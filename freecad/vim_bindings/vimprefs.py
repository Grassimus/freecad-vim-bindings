# SPDX-License-Identifier: MIT
"""The page "Keys" in FreeCAD's preferences. keychanges.py has its logic."""

import os
import time

import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import keychanges, keys, vimconfig, vimui
from .keymap import MAC, PANELS, KeymapError, show

Qt = QtCore.Qt
GROUP = "Vim Bindings"
COLUMNS = ("Panel", "Action", "Mode", "Key", "Comes from")


def install():
    icon = os.path.join(os.path.dirname(__file__), "resources", "icons", "vim_bindings.svg")
    Gui.addIcon("preferences-vim_bindings", icon)
    Gui.addPreferencePage(KeysPage, GROUP)


def freecad_shortcuts():
    """[(keys, title)] of every command and menu entry with a shortcut."""
    found = {}
    for name in Gui.listCommands():
        try:
            info = Gui.Command.get(name).getInfo()
        except Exception:
            continue
        typed = keychanges.shortcut_keys(info.get("shortcut") or "")
        found[typed, (info.get("menuText") or name).replace("&", "")] = None
    for action in Gui.getMainWindow().findChildren(QtGui.QAction):
        for shortcut in action.shortcuts():
            typed = keychanges.shortcut_keys(shortcut.toString())
            found[typed, action.text().replace("&", "")] = None
    return [(typed, title) for typed, title in found if typed]


class KeyField(QtGui.QLabel):
    """Collects every key that is pressed, also Esc, Enter and Tab."""

    def __init__(self, changed):
        super().__init__()
        self.typed, self.changed = (), changed
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(48)
        self.setObjectName("VimKeyField")
        color = vimui.accent().name()
        self.setStyleSheet("#VimKeyField {border:2px solid %s; border-radius:4px;}" % color)
        font = self.font()
        font.setPointSizeF(font.pointSizeF() * 1.5)
        self.setFont(font)
        self.put(())

    def put(self, typed):
        self.typed = typed
        self.setText(show(typed) if typed else "...")
        self.changed()

    def event(self, ev):
        if ev.type() not in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
            return super().event(ev)
        if not MAC and ev.modifiers() & ~Qt.ShiftModifier == Qt.AltModifier:
            return super().event(ev)  # Alt presses the buttons, but types [ or @ on macOS
        if ev.type() == QtCore.QEvent.KeyPress and not ev.isAutoRepeat():
            key = vimui.key_name(ev)
            if key:
                self.put(self.typed + (key,))
        ev.accept()
        return True


class Recorder(QtGui.QDialog):
    """Asks for a key. check(typed, modes, panel) -> (error, warnings)"""

    def __init__(self, parent, title, check, modes=(), panels=()):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setProperty("vim_off", True)
        self.check = check
        layout = QtGui.QVBoxLayout(self)
        about = QtGui.QLabel("Press the key, or several one after the other:")
        self.field = KeyField(self.changed)
        self.notes = QtGui.QLabel()
        self.notes.setWordWrap(True)
        self.notes.setMinimumSize(460, 110)
        self.notes.setAlignment(Qt.AlignTop)
        layout.addWidget(about)
        layout.addWidget(self.field)
        self.modes, self.panels = QtGui.QComboBox(), QtGui.QComboBox()
        for mode in modes:
            self.modes.addItem(", ".join(keychanges.MODE_NAMES[m] for m in mode), mode)
        for name, panel in panels:
            self.panels.addItem(name, panel)
        if modes:
            form = QtGui.QFormLayout()
            form.addRow("Mode:", self.modes)
            form.addRow("Works in:", self.panels)
            layout.addLayout(form)
        layout.addWidget(self.notes, 1)
        buttons = QtGui.QHBoxLayout()
        buttons.addStretch()
        self.use = self.button(buttons, "&Use this key", self.accept)
        self.button(buttons, "&Start over", lambda: self.field.put(()))
        self.button(buttons, "&Cancel", self.reject)
        layout.addLayout(buttons)
        for box in (self.modes, self.panels):
            box.setFocusPolicy(Qt.NoFocus)  # every key goes to the field
            box.currentIndexChanged.connect(self.changed)
        self.field.setFocus()
        self.changed()

    @staticmethod
    def button(layout, text, function):
        button = QtGui.QPushButton(text)
        button.setFocusPolicy(Qt.NoFocus)
        button.setAutoDefault(False)
        button.setToolTip("Alt+" + text[text.index("&") + 1].upper())
        button.clicked.connect(lambda *_: function())
        layout.addWidget(button)
        return button

    def choice(self):
        panel = self.panels.currentData()
        return self.modes.currentData(), [panel] if panel else None

    def changed(self, *_):
        if not hasattr(self, "use"):
            return  # still being built
        typed, error, warnings = self.field.typed, "", []
        if typed:
            error, warnings = self.check(typed, *self.choice())
        self.use.setEnabled(bool(typed) and not error)
        hint = "Click a button to finish, or press Alt+U to use the key, Alt+C to cancel."
        self.notes.setText("\n\n".join([error] if error else warnings or [hint]))


class Page(QtGui.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Keys")
        self.changes, self.stored, self.keymap, self.rows = [], [], keys.active, []
        self.shortcuts = None  # collected when they are needed
        self.search = QtGui.QLineEdit()
        self.search.setPlaceholderText("Search for an action, a panel or a key")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.table = QtGui.QTreeWidget()
        self.table.setHeaderLabels(COLUMNS)
        self.table.setRootIsDecorated(False)
        self.table.setAlternatingRowColors(True)
        self.table.setUniformRowHeights(True)
        self.table.itemSelectionChanged.connect(self.enable)
        self.table.itemDoubleClicked.connect(lambda *_: self.edit())
        self.notes = QtGui.QLabel()
        self.notes.setWordWrap(True)
        layout, buttons = QtGui.QVBoxLayout(self), QtGui.QHBoxLayout()
        for widget in (self.search, self.table, self.notes):
            layout.addWidget(widget)
        layout.addLayout(buttons)
        self.change = self.button(buttons, "Change...", "Give the action another key", self.edit)
        self.add = self.button(buttons, "Add...", "Give the action one more key", self.add_key)
        self.remove = self.button(buttons, "Remove", "Take the key away", self.remove_key)
        self.reset = self.button(
            buttons, "Reset", "Undo what was changed here for this key", self.reset_key
        )
        buttons.addStretch()
        self.reset_all = self.button(
            buttons,
            "Reset all",
            "Undo everything that was changed here. Keys from init.py stay.",
            self.reset_keys,
        )
        self.load()

    @staticmethod
    def button(layout, text, tip, function):
        button = QtGui.QPushButton(text)
        button.setToolTip(tip)
        button.setAutoDefault(False)
        button.clicked.connect(lambda *_: function())
        layout.addWidget(button)
        return button

    # -- the stored changes ------------------------------------------------
    def load(self):
        self.changes, problems = vimconfig.stored_changes()
        self.stored = list(self.changes)
        self.refresh(problems=problems)

    def save(self):
        if self.changes == self.stored:
            return
        problems = vimconfig.store_changes(self.changes)
        self.stored = list(self.changes)
        self.refresh(self.row(), problems)

    # -- the table ---------------------------------------------------------
    def refresh(self, select=None, problems=()):
        """Fill the table; select the row like this one."""
        self.keymap, more = vimconfig.merged(self.changes)
        problems = [*problems, *more]
        self.notes.setText("\n".join(problems))
        self.notes.setVisible(bool(problems))
        self.rows = keychanges.rows(self.keymap, self.changes)
        self.table.clear()
        current = None
        for row in self.rows:
            shown = row.shown or "(none)"
            item = QtGui.QTreeWidgetItem([row.group, row.label, row.mode_names, shown, row.source])
            item.setToolTip(1, row.action)
            item.setToolTip(4, row.source)
            if row.change is not None:
                font = item.font(3)
                font.setBold(True)
                for column in (3, 4):
                    item.setFont(column, font)
            self.table.addTopLevelItem(item)
            if select is not None and row.action == select.action and row.panels == select.panels:
                same = row.typed == select.typed or row.change in self.changes[-1:]
                if current is None or same:
                    current = item
        for column, most in enumerate((180, 330, 130, 130)):
            self.table.resizeColumnToContents(column)
            self.table.setColumnWidth(column, min(self.table.columnWidth(column) + 12, most))
        self.filter()
        if current is not None:
            self.table.setCurrentItem(current)
            self.table.scrollToItem(current)
        self.enable()

    def filter(self, *_):
        words = self.search.text()
        for i, row in enumerate(self.rows):
            self.table.topLevelItem(i).setHidden(not keychanges.matches(row, words))
        self.enable()

    def row(self):
        """The selected row, if the search shows it."""
        item = self.table.currentItem()
        if item is None or item.isHidden() or not item.isSelected():
            return None
        return self.rows[self.table.indexOfTopLevelItem(item)]

    def enable(self):
        row = self.row()
        function = row is not None and row.action == keychanges.FUNCTION
        self.change.setEnabled(row is not None and not function and bool(row.typed))
        self.add.setEnabled(row is not None and not function)
        self.remove.setEnabled(row is not None and bool(row.typed))
        self.reset.setEnabled(row is not None and row.change is not None)
        self.reset_all.setEnabled(bool(self.changes))

    # -- changing ----------------------------------------------------------
    def put(self, changes, row):
        self.changes = changes
        self.refresh(row)

    def edited(self, row, typed, modes=None, panel=None, adding=False):
        if typed:
            typed = keychanges.with_leader(typed, self.keymap.leader)
        return keychanges.edited(self.changes, row, typed, time.time(), modes, panel, adding)

    def check(self, row, typed, modes, panel, adding):
        """(error, warnings) for the recorder."""
        changes = self.edited(row, typed, modes, panel, adding)
        change = next((c for c in changes if c not in self.changes), None)
        if change is None:
            return "", []  # the key that it has already
        others = [c for c in changes if c is not change]
        before = vimconfig.merged([*others, dict(change, new=None)] if change["old"] else others)[0]
        try:
            keychanges.make(before.copy(), change)
        except KeymapError as error:
            return str(error), []
        if self.shortcuts is None:
            self.shortcuts = freecad_shortcuts()
        return "", keychanges.conflicts(before, change, self.shortcuts)

    def record(self, row, adding):
        modes = keychanges.mode_choices(row) if adding else ()
        panels = [("As usual: " + row.group, None)]
        panels += [("Only: " + PANELS[p], p) for p in keychanges.panel_choices(row)]
        box = Recorder(
            self,
            "%s: %s" % ("New key" if adding else "Change the key %s" % row.shown, row.label),
            lambda *new: self.check(row, *new, adding),
            modes,
            panels,
        )
        if (box.exec if hasattr(box, "exec") else box.exec_)():
            self.put(self.edited(row, box.field.typed, *box.choice(), adding), row)
        box.deleteLater()

    def edit(self):
        if self.change.isEnabled():
            self.record(self.row(), False)
        elif self.add.isEnabled():
            self.add_key()

    def add_key(self):
        self.record(self.row(), True)

    def remove_key(self):
        row = self.row()
        self.put(self.edited(row, None), row)

    def reset_key(self):
        row = self.row()
        self.put(keychanges.without(self.changes, row), row)

    def reset_keys(self):
        question = "Undo all %d changes made on this page?" % len(self.changes)
        yes, no = QtGui.QMessageBox.Yes, QtGui.QMessageBox.No
        if QtGui.QMessageBox.question(self, "Reset all keys", question, yes | no) == yes:
            self.put([], self.row())


class KeysPage:
    """What FreeCAD makes for its preferences: OK and Apply call saveSettings."""

    def __init__(self, _parent=None):
        self.form = Page()

    def loadSettings(self):
        self.form.load()

    def saveSettings(self):
        self.form.save()
