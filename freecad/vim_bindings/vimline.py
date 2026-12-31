# SPDX-License-Identifier: MIT
"""Small vim emulation for FreeCAD's single-line text fields (e.g. tree rename).

Fields start in INSERT; Esc -> NORMAL, and Esc again cancels. Enter always
confirms. With another key for NORMAL, such as jj, Esc cancels at once.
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


class VimFilter(QtCore.QObject):
    def attach(self, _old, new):
        if not isinstance(new, QtGui.QLineEdit) or new.isReadOnly() or new.property("vim_off"):
            return
        if new.property("vim_mode") is None:
            new.setProperty("vim_style", new.styleSheet())
            new.installEventFilter(self)
        sequence.clear()
        self.set_mode(new, vimui.option("startmode"))

    def set_mode(self, w, mode):
        w.setProperty("vim_mode", mode)
        w.setProperty("vim_pending", "")
        base = w.property("vim_style") or ""
        w.setStyleSheet(base if mode == "insert" else normal_style())
        if on_mode is not None:
            on_mode()

    def eventFilter(self, w, ev):
        kind = ev.type()
        if kind not in (QtCore.QEvent.KeyPress, QtCore.QEvent.ShortcutOverride):
            return False
        key, mode = vimui.key_name(ev), w.property("vim_mode")
        if not key:
            return False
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
            mapping = insert_keys.feed(w, key, "text", ev.isAutoRepeat())
            if mapping is None:
                return False
            self.run(w, mapping)
            return True
        if not typing and not mapping and not longer and not sequence.typed:
            return False  # Enter, Esc, arrows, Home, Delete, ...
        self.normal_key(w, key)
        return True

    def to_normal(self, w):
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


class InsertKeys:
    """Finds mappings such as jj among the letters typed into a field."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.typed, self.field, self.at = (), None, 0.0

    def letters(self):
        return "".join(k for k in self.typed if len(k) == 1)

    def feed(self, w, key, panel, repeated=False):
        """The mapping that key completes, or None: then the key is typed."""
        now, resolve = time.monotonic(), keys.active.resolve
        if (
            repeated
            or self.field is not w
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
        self.typed, self.field, self.at = self.typed + (key,), w, now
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


insert_keys = InsertKeys()
sequence = Sequence(keys.active)
on_mode = None  # called after every mode change
_filter = None


def watch(editor):
    """Add vim keys to a field that never gets the application's focus."""
    if _filter is not None and editor.property("vim_mode") is None:
        _filter.attach(None, editor)


def stay_first(editor):
    """Qt puts its own filter before ours whenever it saves the value of a list's field."""
    if editor.property("vim_mode") is not None:
        editor.installEventFilter(_filter)


def install():
    global _filter
    if _filter is None:
        app = QtGui.QApplication.instance()
        _filter = VimFilter(app)
        app.focusChanged.connect(_filter.attach)
