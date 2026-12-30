# SPDX-License-Identifier: MIT
"""Small vim emulation for FreeCAD's single-line text fields (e.g. tree rename).

Fields start in INSERT; jj -> NORMAL. Enter and Esc are never intercepted, so
from either mode Enter confirms and Esc cancels, back to the tree.
"""

import time

from PySide import QtCore, QtGui  # FreeCAD's shim: works for Qt5 and Qt6

from .engine import COMMAND, motion, text_object

Qt = QtCore.Qt
START_MODE = "insert"  # or "normal"
ESCAPE_KEY = "j"  # typed twice quickly: INSERT -> NORMAL
ESCAPE_TIMEOUT = 0.3  # seconds between the two presses (like nvim's timeoutlen)
NORMAL_STYLE = "background-color: #3b4a6b; color: white;"
MODIFIER_KEYS = (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr)
PASS_KEYS = (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab)


class VimFilter(QtCore.QObject):
    def attach(self, _old, new):
        if not isinstance(new, QtGui.QLineEdit) or new.isReadOnly() or new.property("vim_off"):
            return
        if new.property("vim_mode") is None:
            new.setProperty("vim_style", new.styleSheet())
            new.installEventFilter(self)
        self.set_mode(new, START_MODE)

    def set_mode(self, w, mode):
        w.setProperty("vim_mode", mode)
        w.setProperty("vim_pending", "")
        w.setProperty("vim_first", 0.0)
        base = w.property("vim_style") or ""
        w.setStyleSheet(base if mode == "insert" else NORMAL_STYLE)
        if on_mode is not None:
            on_mode()

    def eventFilter(self, w, ev):
        kind = ev.type()
        if kind not in (QtCore.QEvent.KeyPress, QtCore.QEvent.ShortcutOverride):
            return False
        key, mode = ev.key(), w.property("vim_mode")
        if mode == "visual" and key == Qt.Key_Escape:
            if kind == QtCore.QEvent.ShortcutOverride:
                ev.accept()
            else:
                self.end_visual(w)
            return True
        if key in PASS_KEYS or key in MODIFIER_KEYS:
            return False
        if mode != "insert" and key == Qt.Key_R and ev.modifiers() == Qt.ControlModifier:
            if kind == QtCore.QEvent.ShortcutOverride:
                ev.accept()
            else:
                w.redo()
                w.deselect()
            return True
        if ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
            # AltGr characters arrive as Ctrl+Alt on Windows; keep those
            if not (ev.text() and ev.text().isprintable()):
                return False
        pending = w.property("vim_pending") or ""
        if mode == "insert":
            return kind == QtCore.QEvent.KeyPress and self.double_escape(w, ev)
        if not (ev.text() and ev.text().isprintable()):
            return False  # arrows, Home, Delete, ...
        if kind == QtCore.QEvent.ShortcutOverride:
            ev.accept()  # stop FreeCAD shortcuts from stealing the key
            return True
        self.normal_key(w, ev.text(), pending)
        return True

    def to_normal(self, w):
        w.deselect()
        w.setCursorPosition(max(0, w.cursorPosition() - 1))
        self.set_mode(w, "normal")

    def double_escape(self, w, ev):
        """Second quick ESCAPE_KEY: remove the first one and leave INSERT."""
        now, first = time.monotonic(), w.property("vim_first") or 0.0
        w.setProperty("vim_first", 0.0)
        if not ESCAPE_KEY or ev.text() != ESCAPE_KEY or ev.isAutoRepeat():
            return False
        pos = w.cursorPosition()
        if (
            now - first <= ESCAPE_TIMEOUT
            and not w.hasSelectedText()
            and w.text()[max(0, pos - 1) : pos] == ESCAPE_KEY
        ):
            replaced = w.property("vim_replaced")
            if replaced:  # the first press overwrote a selection: restore it
                w.undo()
                w.setCursorPosition(replaced)
            else:
                w.setProperty("vim_stray", w.text())  # lets u skip this state
                w.backspace()
            self.to_normal(w)
            return True
        w.setProperty("vim_first", now)
        end = w.selectionStart() + len(w.selectedText())
        w.setProperty("vim_replaced", end if w.hasSelectedText() else 0)
        return False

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

    def normal_key(self, w, key, pending):
        text, typed = w.text(), pending + key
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
        elif k in ("H", "J", "K", "L"):
            # leave a task panel field; a rename has to be finished first
            view = w.parent() and w.parent().parent()
            if not isinstance(view, QtGui.QAbstractItemView):
                from . import vimnav

                vimnav.move_focus(w, k.lower())


on_mode = None  # called after every mode change
_filter = None


def watch(editor):
    """Add vim keys to a field that never gets the application's focus."""
    if _filter is not None and editor.property("vim_mode") is None:
        _filter.attach(None, editor)


def install():
    global _filter
    if _filter is None:
        app = QtGui.QApplication.instance()
        _filter = VimFilter(app)
        app.focusChanged.connect(_filter.attach)
