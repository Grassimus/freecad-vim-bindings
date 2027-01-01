# SPDX-License-Identifier: MIT
"""Mode indicator, cursor frame and command lists (colours follow yazi)."""

import html

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

try:
    from shiboken6 import Shiboken
except ImportError:  # FreeCAD with Qt 5
    import shiboken2 as Shiboken

from . import keys, table
from .keymap import pressed

Qt = QtCore.Qt
STYLES = {
    "NORMAL": "background:#5b8def; color:black;",
    "VISUAL": "background:#2f5fc4; color:white;",
    "MARK": "background:#2f5fc4; color:white;",
    "COMMAND": "background:#e0a458; color:black;",
    "INSERT": "background:#6fbf73; color:black;",
}

SPECIAL = {
    Qt.Key_Return: "<CR>",
    Qt.Key_Enter: "<CR>",
    Qt.Key_Escape: "<Esc>",
    Qt.Key_Tab: "<Tab>",
    Qt.Key_Backtab: "<S-Tab>",
    Qt.Key_Backspace: "<BS>",
    Qt.Key_Delete: "<Del>",
    Qt.Key_Up: "<Up>",
    Qt.Key_Down: "<Down>",
    Qt.Key_Left: "<Left>",
    Qt.Key_Right: "<Right>",
    Qt.Key_Home: "<Home>",
    Qt.Key_End: "<End>",
    Qt.Key_PageUp: "<PageUp>",
    Qt.Key_PageDown: "<PageDown>",
}
SPECIAL.update({getattr(Qt, "Key_F%d" % n): "<F%d>" % n for n in range(1, 36)})


def key_name(ev):
    """The pressed key as keymap.py names it, or "" (e.g. for Shift alone)."""
    mods = ev.modifiers()
    held = Qt.ControlModifier, Qt.ShiftModifier, Qt.AltModifier, Qt.MetaModifier
    return pressed(SPECIAL.get(ev.key()), ev.key(), ev.text(), *(bool(mods & m) for m in held))


def dialog_of(w):
    """The window of FreeCAD that w is in, such as the preferences. None: the main
    window, a panel, a list that popped up, or a dialog of the addon itself."""
    window = w.window() if w is not None else None
    if not isinstance(window, QtGui.QDialog) or window.property("vim_off"):
        return None
    return None if isinstance(window, (QtGui.QMessageBox, QtGui.QFileDialog)) else window


def watch(child):
    """Tell PySide when Qt deletes this widget.

    PySide does not notice it for the widgets that FreeCAD loads for a panel made in
    Python, and findChildren keeps them. A new widget at the same place in memory
    then gets the old Python object, and FreeCAD crashes.
    """
    if not child.property("vim_watched"):
        child.setProperty("vim_watched", True)
        if b"_PySideInvalidatePtr" not in map(bytes, child.dynamicPropertyNames()):
            child.destroyed.connect(lambda *_, child=child: Shiboken.invalidate(child))


def inside(panel, kind):
    """panel.findChildren(kind), for a panel that may be made in Python."""
    found = []
    for child in panel.findChildren(QtCore.QObject):
        watch(child)
        if isinstance(child, kind):
            found.append(child)
    return found


def shown(window, whole):
    """The visible widgets in a window, without the parts of those of the kinds whole."""
    for child in window.children():
        watch(child)
        if isinstance(child, QtGui.QWidget) and child.isVisible() and not child.isWindow():
            yield child
            if not isinstance(child, whole):
                yield from shown(child, whole)


def after_timeout(sequence, run):
    """Run what was typed so far, unless another key follows in time."""
    typed = sequence.typed

    def finish():
        mapping = sequence.exact
        if mapping is not None and sequence.typed == typed:
            sequence.clear()
            run(mapping)

    if sequence.exact is not None:
        QtCore.QTimer.singleShot(option("timeoutlen"), finish)


def help_html():
    rows = []
    for title, mapped in keys.active.rows(keys.NOTES):
        rows.append("<tr><td colspan=2><b>%s</b></td></tr>" % html.escape(title))
        rows += [
            "<tr><td><code>%s</code></td><td>%s</td></tr>" % (html.escape(k), html.escape(about))
            for k, about in mapped
        ]
    return "<table cellspacing=4>%s</table>" % "".join(rows)


_label = None


def show_mode(text):
    """Show the mode, e.g. NORMAL, in the status bar; '' hides it."""
    global _label
    if _label is None:
        _label = QtGui.QLabel()
        _label.setObjectName("VimMode")
        Gui.getMainWindow().statusBar().addPermanentWidget(_label)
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
    main = Gui.getMainWindow()
    fits = (main.height() - 120) // (main.fontMetrics().lineSpacing() + 6)
    height = max(5, min(16, fits))  # more keys go into further columns
    cells = [
        "<td><b>%s</b>&nbsp;&nbsp;</td><td>%s&nbsp;&nbsp;&nbsp;</td>" % tuple(map(html.escape, r))
        for r in rows
    ]
    table = "".join(
        "<tr>%s</tr>" % "".join(cells[n::height]) for n in range(min(height, len(cells)))
    )
    _show_box(
        "<table>%s</table>" % table,
        "background:#1d2433; color:white; border:1px solid %s;" % accent().name(),
        0,
    )


def show_help():
    box = QtGui.QDialog(Gui.getMainWindow())
    box.setWindowTitle("Vim keys")
    box.setProperty("vim_off", True)
    text = QtGui.QTextBrowser()
    text.setHtml(help_html())
    layout = QtGui.QVBoxLayout(box)
    layout.addWidget(text)
    box.resize(620, 640)
    (box.exec if hasattr(box, "exec") else box.exec_)()


def settings():
    """Stored in FreeCAD's user settings, so addon updates keep them."""
    return App.ParamGet("User parameter:Plugins/VimBindings")


# name -> (type, name in the stored settings, default)
OPTIONS = {
    "ring": (bool, "FocusRing", True),
    "accent": (str, "Accent", ""),
    "timeoutlen": (int, "TimeoutLen", 300),
    "startmode": (str, "StartMode", "insert"),
    "autocancel": (bool, "AutoCancel", True),
}
from_config = {}  # options set in the config file: they win over stored ones


def option(name):
    if name in from_config:
        return from_config[name]
    kind, stored, default = OPTIONS[name]
    store = settings()
    get = {bool: store.GetBool, int: store.GetInt, str: store.GetString}[kind]
    return get(stored, default)


def check_option(name, value):
    """Raise ValueError if an option cannot have this value."""
    if name not in OPTIONS:
        raise ValueError("Unknown option: %s  (there are: %s)" % (name, ", ".join(OPTIONS)))
    kind = OPTIONS[name][0]
    if type(value) is not kind:
        wanted = {bool: "True or False", int: "a number", str: "a text"}[kind]
        raise ValueError("%s must be %s, not %r" % (name, wanted, value))
    if name == "accent" and value and not QtGui.QColor(value).isValid():
        raise ValueError("Not a colour: %s  (e.g. #cba6f7)" % value)
    if name == "timeoutlen" and not 0 < value <= 10000:
        raise ValueError("timeoutlen must be 1 to 10000 milliseconds")
    if name == "startmode" and value not in ("insert", "normal"):
        raise ValueError("startmode must be insert or normal")


def set_option(name, value):
    """Store an option. It wins over the config file until that is read again."""
    check_option(name, value)
    kind, stored, _ = OPTIONS[name]
    store = settings()
    {bool: store.SetBool, int: store.SetInt, str: store.SetString}[kind](stored, value)
    from_config.pop(name, None)


_window = (None, None)  # style sheet and palette, colour


def window_colour():
    """The theme's background. After a change of theme, FreeCAD 26.3 paints its windows
    in the new colour, but their palettes can keep the old one. A new window knows it."""
    global _window
    app = QtGui.QApplication.instance()
    theme = app.styleSheet(), app.palette().cacheKey()
    if _window[0] != theme:
        new = QtGui.QMainWindow()
        new.ensurePolished()
        _window = theme, new.palette().window().color()
        new.deleteLater()
    return _window[1]


def accent():
    """:set accent=..., else the theme's accent, else the highlight colour.

    The last two are made lighter or darker where they are hard to see: a theme may
    have an accent for fills only, or none and leave the one of the theme before it.
    """
    own = QtGui.QColor(option("accent"))
    if own.isValid():
        return own
    value = App.ParamGet("User parameter:BaseApp/Preferences/Themes").GetUnsigned(
        "ThemeAccentColor1", 0
    )
    if value:
        colour = QtGui.QColor(value >> 24 & 255, value >> 16 & 255, value >> 8 & 255)
    else:
        colour = QtGui.QApplication.palette().highlight().color()
    back = window_colour()
    if table.contrast(colour.getRgbF()[:3], back.getRgbF()[:3]) >= 4.5:
        return colour
    return QtGui.QColor.fromRgbF(*table.readable(colour.getRgbF()[:3], back.getRgbF()[:3]))


def text_on(back):
    """Black or white, whichever is easier to read on this colour."""
    rgb = back.getRgbF()[:3]
    light = table.contrast((1, 1, 1), rgb) > table.contrast((0, 0, 0), rgb)
    return QtGui.QColor("white" if light else "black")


def item_back(view, option, base):
    """The colour behind an item's text as (r, g, b), as the theme paints it.

    base is the colour of the empty view, or None for the palette's.
    """
    sample = QtGui.QStyleOptionViewItem(option)
    sample.rect, sample.text = QtCore.QRect(0, 0, 40, 20), ""
    sample.icon = QtGui.QIcon()
    image = QtGui.QImage(40, 20, QtGui.QImage.Format_RGB32)
    image.fill(base or option.palette.base().color())
    painter = QtGui.QPainter(image)
    view.style().drawControl(QtGui.QStyle.CE_ItemViewItem, sample, painter, view)
    painter.end()
    return image.pixelColor(20, 10).getRgbF()[:3]


def match_colour(back):
    """The colour of the letters that a search matched, on (r, g, b)."""
    match = table.complement(accent().getRgbF()[:3])
    # on a medium colour, such as a selected row, more would leave nearly white, like the name
    most = max(table.contrast(c, back) for c in ((0, 0, 0), (1, 1, 1)))
    return QtGui.QColor.fromRgbF(*table.readable(match, back, 4.5 if most >= 7 else 3))


def write(painter, area, text, places, colour, match, font, elide):
    """Write text into area, with the letters at places in the colour match."""
    shown = QtGui.QFontMetrics(font).elidedText(text, elide, area.width())
    layout = QtGui.QTextLayout(shown, font)
    ranges = []
    for p in table.moved(places, text, shown):
        part = QtGui.QTextLayout.FormatRange()
        part.start = len(shown[:p].encode("utf-16-le")) // 2  # as Qt counts
        part.length = len(shown[p].encode("utf-16-le")) // 2
        part.format.setForeground(match)
        ranges.append(part)
    layout.setFormats(ranges)
    layout.beginLayout()
    line = layout.createLine()
    layout.endLayout()
    if not line.isValid():
        return
    painter.save()
    painter.setPen(colour)
    top = area.top() + (area.height() - line.height()) / 2
    layout.draw(painter, QtCore.QPointF(area.left(), top))
    painter.restore()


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
            soft.setAlpha(12)  # more would hide the text below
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
