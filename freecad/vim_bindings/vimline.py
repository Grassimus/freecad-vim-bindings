# SPDX-License-Identifier: MIT
"""Small vim emulation for FreeCAD's input fields: text, numbers and formulas.

Fields start in INSERT; Esc -> NORMAL, and Esc again cancels. Enter always
confirms. With another key for NORMAL, such as jj, Esc cancels at once.

A number field has the focus itself, but its text is in a QLineEdit inside it.
field_of() finds that; it also has the mode and the colours.
"""

import time

from PySide import QtCore, QtGui  # FreeCAD's shim: works for Qt5 and Qt6

from . import keys, vimui
from .engine import COMMAND, motion, text_object
from .keymap import Sequence


def normal_style():
    """Stylesheet of a field in normal or visual mode, in the current accent colour."""
    back = vimui.accent()
    pair = (back.name(), vimui.text_on(back).name())
    # visual mode swaps the two: the theme's selection often is the accent colour itself
    return (
        "background-color: %s; color: %s;"
        " selection-color: %s; selection-background-color: %s;" % (pair * 2)
    )


class NumberField:
    """The QLineEdit inside a number field, together with the field that has the focus.

    PySide drops the inner one when nothing refers to the outer one. Do not store one
    in the other: such a circle outlives the widgets, and PySide may crash on it.
    """

    def __init__(self, owner, edit):
        self.owner, self.edit = owner, edit

    def __getattr__(self, name):
        return getattr(self.edit, name)


class FormulaLine:
    """The current line of FreeCAD's multi-line formula editor, used like a QLineEdit."""

    def __init__(self, editor):
        self.owner = editor
        for name in ("property", "setProperty", "styleSheet", "setStyleSheet", "undo", "redo"):
            setattr(self, name, getattr(editor, name))

    def text(self):
        return self.owner.textCursor().block().text()

    def cursorPosition(self):
        return self.owner.textCursor().positionInBlock()

    def setCursorPosition(self, pos):
        self.setSelection(pos, 0)

    def setSelection(self, start, length):
        cursor = self.owner.textCursor()
        begin = cursor.block().position()
        cursor.setPosition(begin + start)
        cursor.setPosition(begin + start + length, QtGui.QTextCursor.KeepAnchor)
        self.owner.setTextCursor(cursor)

    def deselect(self):
        self.setCursorPosition(self.cursorPosition())

    def hasSelectedText(self):
        return self.owner.textCursor().hasSelection()

    def selectedText(self):
        return self.owner.textCursor().selectedText()

    def selectionStart(self):
        cursor = self.owner.textCursor()
        return cursor.selectionStart() - cursor.block().position()

    def insert(self, text):
        self.owner.textCursor().insertText(text)

    def del_(self):
        self.owner.textCursor().deleteChar()

    def backspace(self):
        self.owner.textCursor().deletePreviousChar()


def field_of(w):
    """What to edit in the focused widget w: a QLineEdit or alike. None: no field."""
    if isinstance(w, QtGui.QLineEdit):
        return w
    if isinstance(w, QtGui.QAbstractSpinBox) and not isinstance(w, QtGui.QDateTimeEdit):
        edit = w.findChild(QtGui.QLineEdit)
        return NumberField(w, edit) if edit is not None else None
    if isinstance(w, QtGui.QPlainTextEdit):
        if w.metaObject().className() == "Gui::ExpressionTextEdit":
            return FormulaLine(w)
    return None


def mode_of(w):
    """The mode of the focused widget w, or None if it has no modes."""
    field = field_of(w)
    return field.property("vim_mode") if field is not None else None


def busy(w):
    """Is the field w in the middle of a command, such as 2 or d?"""
    return bool(sequence.typed or field_of(w).property("vim_pending"))


def in_view(w):
    """Is w a field next to the cursor in the 3D view, while drawing in a sketch?"""
    while w is not None and w.metaObject().className() != "Gui::View3DInventor":
        w = w.parentWidget()
    return w is not None


class VimFilter(QtCore.QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.held, self.held_for = (), None  # start of e.g. jj in a number field

    def attach(self, old, new):
        if old is not None:
            QtCore.QTimer.singleShot(0, lambda: self.left(old))
        field = field_of(new)
        if field is None or new.isReadOnly() or new.property("vim_off"):
            return
        if field.property("vim_mode") is None:
            new.installEventFilter(self)
        sequence.clear()
        insert_keys.clear()
        self.held, self.held_for = (), None
        self.set_mode(field, "insert" if in_view(new) else vimui.option("startmode"))

    def left(self, w):
        """A field without the focus must not keep the colours of normal mode."""
        try:
            if not w.hasFocus() and mode_of(w) in ("normal", "visual"):
                self.set_mode(field_of(w), "insert")
        except RuntimeError:
            pass  # closed in the meantime

    def set_mode(self, w, mode):
        typing = w.property("vim_mode") in (None, "insert")
        w.setProperty("vim_mode", mode)
        w.setProperty("vim_pending", "")
        if mode != "insert":
            if typing:
                w.setProperty("vim_style", w.styleSheet())
            w.setStyleSheet(normal_style())
        elif not typing:
            w.setStyleSheet(w.property("vim_style") or "")
        if on_mode is not None:
            on_mode()

    def eventFilter(self, w, ev):
        kind = ev.type()
        if kind not in (QtCore.QEvent.KeyPress, QtCore.QEvent.ShortcutOverride):
            return False
        key, popup = vimui.key_name(ev), None
        if w.property("vim_popup"):  # an open list of suggestions gets the keys first
            popup, w = w, w.focusProxy()
        field = field_of(w)
        if not key or field is None or key == "<Esc>" and in_view(w):
            return False
        number, w = isinstance(w, QtGui.QAbstractSpinBox), field
        mode = w.property("vim_mode")
        letter = {"normal": "n", "visual": "v"}.get(mode, "i")
        mapping, longer = keys.active.resolve(letter, "text", (key,))
        if mapping is not None and mapping.name.startswith("window_") and len(key) > 1:
            return False  # vimnav's job, but not in a rename field
        typing = len(key) == 1
        if kind == QtCore.QEvent.ShortcutOverride:
            # stop FreeCAD shortcuts from stealing the key
            if typing and mode != "insert" or not typing and (mapping or longer):
                ev.accept()
                return True
            return False
        if mode == "insert":
            if number:
                mapping = self.hold(w, key, ev.isAutoRepeat())
            else:
                mapping = insert_keys.feed(w, key, "text", ev.isAutoRepeat())
                QtCore.QTimer.singleShot(0, self.watch_popup)
            if mapping is None:
                return False
            if popup is not None:
                popup.hide()
            if mapping is not HELD:
                self.run(w, mapping)
            return True
        if not typing and not mapping and not longer and not sequence.typed:
            return False  # Enter, Esc, arrows, Home, Delete, ...
        self.normal_key(w, key)
        return True

    def watch_popup(self):
        """Qt hands the keys of a list of suggestions to the field, past our filter."""
        popup = QtGui.QApplication.activePopupWidget()
        if isinstance(popup, QtGui.QAbstractItemView) and not popup.property("vim_popup"):
            if popup.focusProxy() is not None and mode_of(popup.focusProxy()) == "insert":
                popup.setProperty("vim_popup", True)
                popup.installEventFilter(self)

    def hold(self, w, key, repeated):
        """The mapping that key completes in a number field, or None to type the key.

        A number field may refuse letters, or write its value after each of them. So
        the start of e.g. jj is HELD back until it is clear what follows.
        """
        resolve = keys.active.resolve
        mapping, longer = resolve("i", "text", self.held + (key,))
        if mapping is None and not longer and self.held:
            self.release()  # they led nowhere
            mapping, longer = resolve("i", "text", (key,))
        if mapping is not None:
            self.held, self.held_for = (), None
            return mapping
        if not longer or repeated:
            self.release()
            return None
        self.held = held = self.held + (key,)
        self.held_for = w
        QtCore.QTimer.singleShot(
            vimui.option("timeoutlen"), lambda: self.release() if self.held is held else None
        )
        return HELD

    def release(self):
        """Type the letters that were held back. No number or unit contains a j."""
        text = "".join(k for k in self.held if len(k) == 1 and k != "j")
        field, self.held, self.held_for = self.held_for, (), None
        try:
            if text:
                field.insert(text)
        except RuntimeError:
            pass  # closed in the meantime

    def to_normal(self, w):
        for results in _search.results(w):
            results.hide()
        w.deselect()
        w.setCursorPosition(max(0, w.cursorPosition() - 1))
        self.set_mode(w, "normal")

    def run(self, w, mapping):
        """Run a mapping that is no normal-mode command in progress."""
        if mapping.code == "normal":
            self.to_normal(w)
        elif mapping.name.startswith("text_"):
            self.normal_code(w, mapping.code)
        elif mapping.name.startswith("window_"):
            # leave a task panel field; a rename has to be finished first
            w = getattr(w, "owner", w)
            view = w.parent() and w.parent().parent()
            if not isinstance(view, QtGui.QAbstractItemView):
                from . import vimnav

                vimnav.move_focus(w, mapping.code)
        else:
            from . import vimnav

            vimnav.run(mapping)

    def edit(self, w, start, end, op):
        """Apply d/c/y to [start, end) using insert/del so undo keeps working."""
        start, end = sorted((start, end))
        if start != end:
            QtGui.QApplication.clipboard().setText(w.text()[start:end])
            if op != "y":
                w.setSelection(start, end - start)
                w.del_()
        w.setCursorPosition(start)
        w.deselect()
        if op == "c":
            self.set_mode(w, "insert")

    @staticmethod
    def replace(w, start, end, new):
        w.setSelection(start, end - start)
        w.insert(new)

    # -- visual mode ------------------------------------------------------
    def show_visual(self, w, cursor):
        w.setProperty("vim_cursor", cursor)
        a, b = sorted((w.property("vim_anchor"), cursor))
        w.setSelection(a, min(len(w.text()), b + 1) - a)

    def end_visual(self, w, cursor=None):
        cursor = w.property("vim_cursor") if cursor is None else cursor
        self.set_mode(w, "normal")
        w.deselect()
        w.setCursorPosition(cursor)

    def visual_key(self, w, k, pos, count):
        text = w.text()
        start, end = sorted((w.property("vim_anchor"), pos))
        end = min(len(text), end + 1)
        if k == "v":
            self.end_visual(w)
        elif k == "o":
            w.setProperty("vim_anchor", pos)
            self.show_visual(w, end - 1 if pos == start else start)
        elif k in ("d", "x", "c", "s", "y"):
            self.end_visual(w, start)
            self.edit(w, start, end, {"x": "d", "s": "c"}.get(k, k))
        elif k in ("p", "P"):
            new = QtGui.QApplication.clipboard().text()
            self.replace(w, start, end, new)
            self.end_visual(w, start)
        elif k in ("~", "u", "U") or k[0] == "r" and len(k) == 2:
            part = text[start:end]
            new = {"~": part.swapcase(), "u": part.lower(), "U": part.upper()}.get(
                k, k[-1] * len(part)
            )
            self.replace(w, start, end, new)
            self.end_visual(w, start)
        elif len(k) == 2 and k[0] in "ia":
            found = text_object(k, text, pos)
            if found and found[1] > found[0]:
                w.setProperty("vim_anchor", found[0])
                self.show_visual(w, found[1] - 1)
        else:
            found = self.find_motion(w, k, text, pos, count)
            if found:
                self.show_visual(w, min(found[0], max(0, len(text) - 1)))

    # -- normal mode ------------------------------------------------------
    def find_motion(self, w, k, text, pos, count, change=False):
        if k in (";", ","):
            last = w.property("vim_find")
            if not last:
                return None
            k = last if k == ";" else last[0].swapcase() + last[1]
        elif k[0] in "fFtT" and len(k) == 2:
            w.setProperty("vim_find", k)
        return motion(k, text, pos, count, change)

    def normal_key(self, w, key):
        """Look the key up, unless it is a count or belongs to f, t or r."""
        pending = w.property("vim_pending") or ""
        _, op, _, begun = COMMAND.match(pending).groups()
        if begun or key in "123456789" or key == "0" and pending[-1:].isdigit():
            if len(key) == 1:
                self.normal_code(w, key)
            else:
                w.setProperty("vim_pending", "")
            return
        mode = "v" if w.property("vim_mode") == "visual" else "n"
        if op:  # iw, aw, ... are keys of visual mode
            mapping = keys.active.resolve("v", "text", (key,))[0]
            if mapping is not None and mapping.name in ("text_inner", "text_around"):
                mode = "v"
        mappings = sequence.feed(key, mode, "text")
        if mappings is None:
            w.setProperty("vim_pending", "")
            return
        for mapping in mappings:
            if not mapping.name.startswith("text_"):
                w.setProperty("vim_pending", "")
            self.run(w, mapping)
        vimui.after_timeout(sequence, lambda m: self.run(w, m))

    def normal_code(self, w, code):
        """Continue the current command with one of vim's own keys."""
        if code == "ctrl-r":
            w.setProperty("vim_pending", "")
            w.redo()
            w.deselect()
            return
        text, typed = w.text(), (w.property("vim_pending") or "") + code
        visual = w.property("vim_mode") == "visual"
        pos = w.property("vim_cursor") if visual else w.cursorPosition()
        first, op, second, k = COMMAND.match(typed).groups()
        if visual and op:
            op, k = None, op + (second or "") + k
        count = min(int(first or 1) * int(second or 1), 10000)
        waits = "fFtTr" + ("ia" if op or visual else "")
        if not k or len(k) == 1 and k in waits and not (k == "r" and op):
            w.setProperty("vim_pending", typed)
            return
        w.setProperty("vim_pending", "")
        if visual:
            self.visual_key(w, k, pos, count)
        elif op:
            self.operator(w, op, k, text, pos, count)
        else:
            self.command(w, k, text, pos, count)

    def operator(self, w, op, k, text, pos, count):
        if k == op:  # dd, cc, yy
            self.edit(w, 0, len(text), op)
            return
        if len(k) == 2 and k[0] in "ia":
            found = text_object(k, text, pos)
            if found:
                self.edit(w, found[0], found[1], op)
            return
        found = self.find_motion(w, k, text, pos, count, op == "c")
        if found:
            self.edit(w, pos, min(len(text), found[0] + found[1]), op)

    def command(self, w, k, text, pos, count):
        n = len(text)
        found = self.find_motion(w, k, text, pos, count)
        if found:
            w.setCursorPosition(found[0])
        elif k in ("i", "a", "I", "A"):
            w.setCursorPosition(
                {"i": pos, "a": min(n, pos + 1), "I": n - len(text.lstrip()), "A": n}[k]
            )
            self.set_mode(w, "insert")
        elif k == "v":
            w.setProperty("vim_anchor", min(pos, max(0, n - 1)))
            self.set_mode(w, "visual")
            self.show_visual(w, min(pos, max(0, n - 1)))
        elif k in ("x", "s"):
            self.edit(w, pos, min(n, pos + count), "d" if k == "x" else "c")
        elif k == "X":
            self.edit(w, max(0, pos - count), pos, "d")
        elif k in ("D", "C"):
            self.edit(w, pos, n, k.lower())
        elif k == "Y":
            self.edit(w, pos, n, "y")
        elif k == "S":
            self.edit(w, 0, n, "c")
        elif k == "~" and pos < n:
            end = min(n, pos + count)
            self.replace(w, pos, end, text[pos:end].swapcase())
        elif k[0] == "r" and len(k) == 2 and pos + count <= n:
            self.replace(w, pos, pos + count, k[1] * count)
            w.setCursorPosition(pos + count - 1)
        elif k == "u":
            for _ in range(count):
                w.undo()
                if w.text() == w.property("vim_stray"):
                    w.undo()
            w.deselect()
        elif k in ("p", "P"):
            if k == "p":
                w.setCursorPosition(min(n, pos + 1))
            w.insert(QtGui.QApplication.clipboard().text() * count)


class SearchField(QtCore.QObject):
    """Esc in the search field of FreeCAD's preferences.

    FreeCAD filters the keys of this field for the whole application, so it gets them
    before VimFilter does, and keeps every Esc. This filter is in front of FreeCAD's.
    PySide may make a new object for the same field, so do not store it to compare it.
    """

    def attach(self, _old, new):
        """The focus moved to new."""
        app = QtGui.QApplication.instance()
        app.removeEventFilter(self)
        if self.is_search(new):
            app.installEventFilter(self)  # the last one installed is the first one asked

    @staticmethod
    def is_search(w):
        if not isinstance(w, QtGui.QLineEdit) or w.objectName() != "searchBox":
            return False
        return w.window().metaObject().className() == "Gui::Dialog::DlgPreferencesImp"

    def results(self, w):
        """The open list of results, if w is this field."""
        if not self.is_search(w):
            return []
        lists = w.window().findChildren(QtGui.QListWidget)
        return [v for v in lists if v.isWindow() and v.isVisible()]

    def eventFilter(self, w, ev):
        if ev.type() != QtCore.QEvent.KeyPress or not self.is_search(w):
            return False
        if vimui.key_name(ev) != "<Esc>" or mode_of(w) is None:
            return False
        if _filter.eventFilter(w, ev):
            return True
        if mode_of(w) == "insert" and self.results(w):
            return False  # FreeCAD closes the list
        w.window().reject()
        return True


class InsertKeys:
    """Finds mappings such as jj among the letters typed into a field."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.typed, self.at = (), 0.0

    def letters(self):
        return "".join(k for k in self.typed if len(k) == 1)

    def feed(self, w, key, panel, repeated=False):
        """The mapping that key completes, or None: then the key is typed."""
        now, resolve = time.monotonic(), keys.active.resolve
        if (
            repeated
            or now - self.at > vimui.option("timeoutlen") / 1000
            or w.hasSelectedText()
            or not w.text()[: w.cursorPosition()].endswith(self.letters())
        ):
            self.clear()
        mapping, longer = resolve("i", panel, self.typed + (key,))
        if mapping is None and not longer and self.typed:
            self.clear()
            mapping, longer = resolve("i", panel, (key,))
        if mapping is not None:
            self.take_back(w)
            self.clear()
            return mapping
        if not longer or repeated:
            self.clear()
            return None
        if not self.typed:
            self.before = w.text()
            end = w.selectionStart() + len(w.selectedText())
            self.replaced = end if w.hasSelectedText() else 0
        self.typed, self.at = self.typed + (key,), now
        return None

    def take_back(self, w):
        """Remove the letters of the mapping that are already in the field."""
        letters = self.letters()
        if not letters:
            return
        if self.replaced:  # the first one overwrote a selection: restore it
            for _ in letters:
                if w.text() != self.before:
                    w.undo()
            w.setCursorPosition(self.replaced)
        else:
            w.setProperty("vim_stray", w.text())  # lets u skip this state
            for _ in letters:
                w.backspace()


HELD = object()
insert_keys = InsertKeys()
sequence = Sequence(keys.active)
on_mode = None  # called after every mode change
_filter = None
_search = None


def watch(editor):
    """Add vim keys to a field that never gets the application's focus."""
    if _filter is not None and mode_of(editor) is None:
        _filter.attach(None, editor)


def stay_first(editor):
    """Qt puts its own filter before ours whenever it saves the value of a list's field."""
    if mode_of(editor) is not None:
        editor.installEventFilter(_filter)


def install():
    global _filter, _search
    if _filter is None:
        app = QtGui.QApplication.instance()
        _filter, _search = VimFilter(app), SearchField(app)
        app.focusChanged.connect(_filter.attach)
        app.focusChanged.connect(_search.attach)
