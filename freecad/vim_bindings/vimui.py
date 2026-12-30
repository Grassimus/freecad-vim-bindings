# SPDX-License-Identifier: MIT
"""Mode indicator, cursor frame and command lists (colours follow yazi)."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

Qt = QtCore.Qt
STYLES = {
    "NORMAL": "background:#5b8def; color:black;",
    "VISUAL": "background:#2f5fc4; color:white;",
    "COMMAND": "background:#e0a458; color:black;",
    "INSERT": "background:#6fbf73; color:black;",
}

KEYS = [
    (
        "Everywhere",
        [
            ("Ctrl+h j k l", "move between panels (also Shift, outside text)"),
            (":", "command line; Tab completes, :h shows this list"),
            (".", "show or hide the selection"),
            ("ZZ  ZQ", "save and close, close without saving"),
            ("\\", "jump to the selection in the tree, and back"),
            ("jj", "insert to normal mode"),
        ],
    ),
    (
        "Space (leader)",
        [
            ("Space Space", "switch document"),
            ("Space /", "search objects in this document"),
            ("Space q", "list objects with errors"),
            ("Space m 1 ... 0", "run macro 1 to 10"),
            ("Space M 1 ... 0", "assign macro 1 to 10"),
            ("Space s f", "find and open a file"),
            ("Space s .", "recent files"),
            ("Space s g", "search objects in all open documents"),
            ("Space s w", "same, starting with the selected object's name"),
            ("Space s c", "search and run FreeCAD commands"),
            ("Space s d", "list objects with errors"),
            ("Space s k", "search these keys"),
            ("Space s r", "resume the last search"),
            ("Space s s", "list all searches"),
        ],
    ),
    (
        "Tree",
        [
            ("j k h l", "move, collapse, expand"),
            ("gg G Ctrl+d Ctrl+u", "first, last, half a page down or up"),
            ("v", "visual mode: select a range with j k"),
            ("Esc or v", "leave visual mode"),
            ("Enter or o", "open (same as double-click)"),
            ("r", "rename"),
            ("y x p d", "copy, cut, paste, delete"),
            ("u Ctrl+r", "undo, redo"),
            ("/ n N", "search, next, previous"),
        ],
    ),
    (
        "Tasks",
        [
            ("j k h l gg G", "move between controls"),
            ("Enter", "press, toggle or edit; Enter/Esc leaves a field"),
        ],
    ),
    (
        "Spreadsheet",
        [
            ("h j k l 0 $ gg G", "move; counts work: 5j, 12G"),
            ("i a r Enter", "edit cell (s or cc: replace)"),
            ("v V", "select cells, rows"),
            ("yy dd x p", "copy, cut, cut, paste (y d after v)"),
        ],
    ),
    (
        "Text fields, normal mode",
        [
            ("h l w b e W B E 0 ^ $", "move"),
            ("f F t T ; ,", "jump to a character"),
            ("d c y", 'with any motion or iw aw i( a( i" ...'),
            ("v x s r ~ D C S p P u Ctrl+r", "as in vim"),
        ],
    ),
]


def help_html():
    rows = []
    for title, keys in KEYS:
        rows.append("<tr><td colspan=2><b>%s</b></td></tr>" % title)
        rows += [
            "<tr><td><code>%s</code></td><td>%s</td></tr>" % (k.replace("<", "&lt;"), about)
            for k, about in keys
        ]
    return "<table cellspacing=4>%s</table>" % "".join(rows)


_label = None


def show_mode(text):
    """Show the mode, e.g. NORMAL, in the status bar; '' hides it."""
    global _label
    if _label is None:
        _label = QtGui.QLabel()
        _label.setObjectName("VimMode")
        Gui.getMainWindow().statusBar().insertPermanentWidget(0, _label)
    _label.setVisible(bool(text))
    if text and text != _label.text():
        _label.setText(text)
        _label.setStyleSheet("font-weight:bold; padding:0 8px;" + STYLES[text])


def message(text, ms=1500):
    Gui.getMainWindow().statusBar().showMessage(text, ms)


_toast = None


def _show_box(text, style, ms):
    """Small box above the status bar, on the right."""
    global _toast
    hide_box()
    main = Gui.getMainWindow()
    _toast = QtGui.QLabel(text, main)
    _toast.setObjectName("VimBox")
    _toast.setAttribute(Qt.WA_TransparentForMouseEvents)
    _toast.setStyleSheet("#VimBox {%s padding:8px; border-radius:4px;}" % style)
    _toast.adjustSize()
    _toast.move(main.width() - _toast.width() - 12, main.height() - _toast.height() - 34)
    _toast.show()
    _toast.raise_()
    if ms:
        QtCore.QTimer.singleShot(ms, lambda box=_toast: hide_box(box))


def hide_box(box=None):
    global _toast
    if _toast is not None and (box is None or box is _toast):
        _toast.hide()
        _toast.deleteLater()
        _toast = None


def error(text):
    App.Console.PrintWarning(text + "\n")
    _show_box(text, "background:#b3413b; color:white;", 4000)


def which_key(rows):
    """Possible next keys, like which-key.nvim without delay."""
    table = "".join("<tr><td><b>%s</b>&nbsp;&nbsp;</td><td>%s</td></tr>" % r for r in rows)
    _show_box(
        "<table>%s</table>" % table,
        "background:#1d2433; color:white; border:1px solid %s;" % accent().name(),
        0,
    )


def show_help():
    box = QtGui.QDialog(Gui.getMainWindow())
    box.setWindowTitle("Vim keys")
    text = QtGui.QTextBrowser()
    text.setHtml(help_html())
    layout = QtGui.QVBoxLayout(box)
    layout.addWidget(text)
    box.resize(620, 640)
    (box.exec if hasattr(box, "exec") else box.exec_)()


def settings():
    """Stored in FreeCAD's user settings, so addon updates keep them."""
    return App.ParamGet("User parameter:Plugins/VimBindings")


def accent():
    """:set accent=..., else the theme's accent, else the highlight colour."""
    own = QtGui.QColor(settings().GetString("Accent", ""))
    if own.isValid():
        return own
    value = App.ParamGet("User parameter:BaseApp/Preferences/Themes").GetUnsigned(
        "ThemeAccentColor1", 0
    )
    if value:
        return QtGui.QColor(value >> 24 & 255, value >> 16 & 255, value >> 8 & 255)
    return QtGui.QApplication.palette().highlight().color()


class _Paint(QtGui.QWidget):
    """Paints itself, so that no theme's stylesheet can hide it."""

    def __init__(self, parent, fill):
        super().__init__(parent)
        self.fill = fill
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, _ev):
        painter = QtGui.QPainter(self)
        color = accent()
        if self.fill:
            soft = QtGui.QColor(color)
            soft.setAlpha(60)
            painter.fillRect(self.rect(), soft)
            painter.setPen(QtGui.QPen(color, 2))
            painter.drawRect(self.rect().adjusted(1, 1, -1, -1))
        else:
            painter.fillRect(self.rect(), color)
        painter.end()


class CursorFrame(QtCore.QObject):
    """Marks a spot on top of the window: a filled box, or just a ring.

    locate() -> (widget, rect inside it) or None.
    """

    def __init__(self, locate, parent, ring=False):
        super().__init__(parent)
        self.locate, self.ring, self.parts = locate, ring, []
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(120)  # follows scrolling and layout changes
        self.timer.timeout.connect(self.update)

    def visible(self):
        return bool(self.parts) and self.parts[0].isVisible()

    def hide(self):
        self.timer.stop()
        for part in self.parts:
            part.hide()

    def update(self):
        try:
            spot = self.locate()
            if spot is None or spot[1].isEmpty() or not spot[0].isVisible():
                self.hide()
                return
            widget, rect = spot
            window = widget.window()
            rect = QtCore.QRect(widget.mapTo(window, rect.topLeft()), rect.size())
            if self.parts and self.parts[0].parentWidget() is not window:
                for part in self.parts:
                    part.deleteLater()
                self.parts = []
            if not self.parts:
                self.parts = [_Paint(window, not self.ring) for _ in range(4 if self.ring else 1)]
            w = 2
            if self.ring:  # four thin bars: nothing lies over the 3D view
                areas = [
                    (rect.x(), rect.y(), rect.width(), w),
                    (rect.x(), rect.bottom() - w + 1, rect.width(), w),
                    (rect.x(), rect.y(), w, rect.height()),
                    (rect.right() - w + 1, rect.y(), w, rect.height()),
                ]
                areas = [QtCore.QRect(*a) for a in areas]
            else:
                areas = [rect]
            for part, area in zip(self.parts, areas):
                if part.geometry() != area:
                    part.setGeometry(area)
                if not part.isVisible():
                    part.show()
                    part.raise_()
            if self.covered(window, rect):
                self.on_top()
            if not self.timer.isActive():
                self.timer.start()
        except RuntimeError:  # FreeCAD deleted the widget or its window
            self.parts = []
            self.timer.stop()

    def covered(self, window, rect):
        """FreeCAD keeps raising its overlay panels: is one above the mark?"""
        missing = len(self.parts)
        for child in reversed(window.children()):  # topmost first
            if isinstance(child, _Paint):
                missing -= child in self.parts
                if not missing:
                    return False
            elif (
                isinstance(child, QtGui.QWidget)
                and not child.isWindow()
                and child.isVisible()
                and child.geometry().intersects(rect)
                and not child.objectName().startswith("Vim")
            ):
                return True
        return False

    def on_top(self):
        for part in self.parts:
            part.raise_()

    def repaint(self):
        for part in self.parts:
            part.update()
