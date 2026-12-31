# SPDX-License-Identifier: MIT
"""Telescope-like pickers: open documents and files below a folder."""

import heapq
import os
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import keys, table, vimline, vimui
from .fuzzy import fuzzy, matched
from .keymap import Sequence, show

Qt = QtCore.Qt
FILE_TYPES = (
    ".fcstd",
    ".step",
    ".stp",
    ".iges",
    ".igs",
    ".brep",
    ".brp",
    ".stl",
    ".3mf",
    ".obj",
    ".dxf",
)
SKIP_FOLDERS = {"node_modules", "__pycache__"}  # hidden ones are skipped too
MAX_FILES = 50000
SHOWN = 200


def focus_back(w):
    """Return to where the dialog was opened, if the focus got lost."""
    try:
        if QtGui.QApplication.focusWidget() is None and w is not None:
            w.window().activateWindow()
            w.setFocus(Qt.OtherFocusReason)
    except RuntimeError:
        pass  # closed in the meantime


# -- dialog ----------------------------------------------------------------
class _Columns(QtGui.QStyledItemDelegate):
    """Paints the results as a table, with the matching letters in colour.

    The theme only draws the background. The colours of the text are chosen for
    what is really behind it, because the palette does not know a stylesheet's colours.
    """

    MARGIN, GAP, PADDING = 8, 24, 4

    def __init__(self, picker):
        super().__init__(picker)
        self.picker, self.list = picker, picker.results
        self.blank, self.back = False, None
        self.colours, self.measured, self.natural = {}, None, []

    def look(self):
        """Find out the background of the list. Not possible while it paints."""
        self.colours, self.blank = {}, True
        corner = self.list.viewport().mapTo(self.picker, QtCore.QPoint(0, 0))
        image = self.picker.grab(QtCore.QRect(corner, QtCore.QSize(4, 4))).toImage()
        self.back, self.blank = image.pixelColor(1, 1), False

    def sizeHint(self, _option, _index):
        height = QtGui.QFontMetrics(self.list.font()).height()
        return QtCore.QSize(0, height + 2 * self.PADDING)

    def widths(self):
        """Width of each column. All rows count, so that nothing jumps while typing."""
        rows, font = self.picker.rows, self.list.font()
        key = (len(rows), font.key())
        if self.measured is None or self.measured[0] is not rows or self.measured[1] != key:
            self.measured = (rows, key)
            columns = {}
            for row in rows:
                for n, text in enumerate(self.picker.columns(row)):
                    columns.setdefault(n, set()).add(text)
            wide = QtGui.QFontMetrics(font).horizontalAdvance
            self.natural = [  # measuring every text would take too long
                max(wide(text) for text in heapq.nlargest(30, columns[n], len))
                for n in sorted(columns)
            ]
        gaps = self.GAP * (sum(1 for w in self.natural if w) - 1)
        return table.fit(
            self.natural, max(0, self.list.viewport().width() - 2 * self.MARGIN - gaps)
        )

    def text_colours(self, option):
        """Colours of the name, the details and the matching letters."""
        State = QtGui.QStyle
        selected = bool(option.state & State.State_Selected)
        key = (
            selected,
            bool(option.state & State.State_MouseOver),
            bool(option.state & State.State_Active),
        )
        if key not in self.colours:
            sample = QtGui.QStyleOptionViewItem(option)
            sample.rect = QtCore.QRect(0, 0, 40, 20)
            image = QtGui.QImage(40, 20, QtGui.QImage.Format_RGB32)
            image.fill(self.back or option.palette.base().color())
            painter = QtGui.QPainter(image)
            self.list.style().drawControl(State.CE_ItemViewItem, sample, painter, self.list)
            painter.end()
            back = image.pixelColor(20, 10).getRgbF()[:3]
            palette = option.palette
            usual = [palette.highlightedText(), palette.text()][not selected :]
            usual = [brush.color().getRgbF()[:3] for brush in usual] + [(0, 0, 0), (1, 1, 1)]
            text = next(c for c in usual if table.contrast(c, back) >= 4)
            dim = tuple(0.65 * t + 0.35 * b for t, b in zip(text, back))
            match = table.complement(vimui.accent().getRgbF()[:3])
            # more contrast on the selected row would leave nearly white, like the name
            match = table.readable(match, back, 3 if selected else 4.5)
            self.colours[key] = [
                QtGui.QColor.fromRgbF(*c) for c in (text, table.readable(dim, back, 4), match)
            ]
        return self.colours[key]

    def paint(self, painter, option, index):
        if self.blank or index.row() >= len(self.picker.shown_rows):
            return
        option = QtGui.QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        option.text = ""
        option.state &= ~QtGui.QStyle.State_HasFocus
        self.list.style().drawControl(QtGui.QStyle.CE_ItemViewItem, option, painter, self.list)
        row = self.picker.shown_rows[index.row()]
        places = matched(self.picker.query(), row[0])
        spans = table.cells(row[0], self.picker.paths)
        name, dim, match = self.text_colours(option)
        x = option.rect.left() + self.MARGIN
        for n, (text, width) in enumerate(zip(self.picker.columns(row), self.widths())):
            if not width:
                continue
            start, end = spans[n] if n < len(spans) else (0, 0)
            inside = [p - start for p in places if start <= p < end]
            area = QtCore.QRect(x, option.rect.top(), width, option.rect.height())
            self.write(painter, area, text, inside, dim if n else name, match)
            x += width + self.GAP

    def write(self, painter, area, text, places, colour, match):
        font = self.list.font()
        shown = QtGui.QFontMetrics(font).elidedText(text, Qt.ElideMiddle, area.width())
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


class Picker(QtGui.QDialog):
    """Rows are (text, extra, value). accept_value gets the chosen value.

    text is searched. Tabs split it into columns; with paths set, it is a path.
    extra is one more column, or a tuple of them.
    """

    paths = False

    def __init__(self, title, accept_value, reveal_value=None):
        super().__init__(Gui.getMainWindow())
        self.setWindowTitle(title)
        self.setModal(True)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.accept_value, self.reveal_value = accept_value, reveal_value
        self.came_from = QtGui.QApplication.focusWidget()
        self.rows, self.shown_rows, self.normal = [], [], False
        self.typed, self.sequence = vimline.InsertKeys(), Sequence(keys.active)
        self.results = QtGui.QListWidget()
        self.results.setFocusPolicy(Qt.NoFocus)
        self.results.setUniformItemSizes(True)
        self.table = _Columns(self)
        self.results.setItemDelegate(self.table)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.itemClicked.connect(self.choose)
        self.info = QtGui.QLabel()
        self.prompt = QtGui.QLineEdit()
        self.prompt.setProperty("vim_off", True)
        self.prompt.setPlaceholderText("> type to filter")
        self.prompt.installEventFilter(self)
        self.prompt.textChanged.connect(lambda _t: self.refresh(True))
        layout = QtGui.QVBoxLayout(self)
        for w in (self.prompt, self.results, self.info):
            layout.addWidget(w)
        main = Gui.getMainWindow()
        self.resize(max(500, main.width() * 6 // 10), max(300, main.height() * 6 // 10))
        self.set_normal(False)

    def query(self):
        return self.prompt.text().strip()

    def columns(self, row):
        """The texts of a row's columns."""
        text, extra = row[0], row[1]
        texts = [text[start:end] for start, end in table.cells(text, self.paths)]
        return texts + ([extra] if isinstance(extra, str) else list(extra))

    def showEvent(self, ev):
        super().showEvent(ev)
        self.table.look()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() in (QtCore.QEvent.StyleChange, QtCore.QEvent.PaletteChange):
            if self.isVisible():
                self.table.look()

    def refresh(self, to_top=False):
        query = self.query()
        kept = self.results.currentItem()
        kept = None if to_top or kept is None else kept.data(Qt.UserRole)
        if query:
            scored = [(fuzzy(query, r[0]), r) for r in self.rows]
            rows = [
                r for s, r in sorted((x for x in scored if x[0] is not None), key=lambda x: -x[0])
            ]
        else:
            rows = self.rows
        self.results.clear()
        self.shown_rows = rows[:SHOWN]
        select = 0
        for n, row in enumerate(self.shown_rows):
            text, extra, value = row
            extra = (extra,) if isinstance(extra, str) else extra
            item = QtGui.QListWidgetItem("    ".join(x for x in (text, *extra) if x))
            item.setData(Qt.UserRole, value)
            self.results.addItem(item)
            if value == kept:
                select = n
        self.results.setCurrentRow(select)
        self.info.setText(self.describe(len(rows)) + self.key_hint())

    def describe(self, matches):
        return "%d / %d" % (matches, len(self.rows))

    def key_hint(self):
        """The two keys, for the searches where they differ."""
        found = []
        if self.reveal_value is not None:
            for action, does in (("picker_choose", "open"), ("picker_reveal", "show in the tree")):
                typed = keys.active.keys_for("i", "picker", action)
                if typed:
                    found.append("%s: %s" % (show(typed[0]), does))
        return "".join("   " + text for text in found)

    def set_normal(self, normal):
        self.normal = normal
        self.prompt.setStyleSheet(vimline.NORMAL_STYLE if normal else "")
        vimui.show_mode("NORMAL" if normal else "INSERT")

    def move(self, step):
        count = self.results.count()
        if count:
            row = self.results.currentRow() + step
            if abs(step) == 1:
                row %= count
            self.results.setCurrentRow(max(0, min(row, count - 1)))

    def choose(self, *_, reveal=False):
        item = self.results.currentItem()
        if item is None:
            return
        value, action = item.data(Qt.UserRole), self.accept_value
        if reveal and self.reveal_value is not None:
            action = self.reveal_value
        self.close()
        if action is not None:
            QtCore.QTimer.singleShot(0, lambda: action(value))

    def backspace_on_empty(self):
        pass

    def closeEvent(self, ev):
        global _last_query
        _last_query = self.prompt.text()
        super().closeEvent(ev)
        QtCore.QTimer.singleShot(0, lambda w=self.came_from: focus_back(w))

    def eventFilter(self, _w, ev):
        if ev.type() == QtCore.QEvent.ShortcutOverride:
            ev.accept()
            return True
        if ev.type() != QtCore.QEvent.KeyPress:
            return False
        key = vimui.key_name(ev)
        if not key:
            return False
        mode = "n" if self.normal else "i"
        if key == "<CR>" and ev.modifiers() & Qt.ShiftModifier:  # elsewhere like Enter
            if keys.active.resolve(mode, "picker", ("<S-CR>",))[0] is not None:
                key = "<S-CR>"
        if self.normal:
            mappings = self.sequence.feed(key, "n", "picker")
            for mapping in mappings or ():
                self.run(mapping)
            vimui.after_timeout(self.sequence, self.run)
            return mappings is not None or bool(ev.text())
        mapping = self.typed.feed(self.prompt, key, "picker", ev.isAutoRepeat())
        if mapping is not None:
            self.run(mapping)
        elif key == "<BS>" and not self.prompt.text():
            self.backspace_on_empty()
        else:
            return False
        return True

    def run(self, mapping):
        code, half = mapping.code, max(1, self.results.height() // 40)
        if code == "choose":
            self.choose()
        elif code == "reveal":
            self.choose(reveal=True)
        elif code == "close":
            self.close()
        elif code in ("down", "up"):
            self.move(1 if code == "down" else -1)
        elif code in ("half_down", "half_up"):
            self.move(half if code == "half_down" else -half)
        elif code == "first":
            self.results.setCurrentRow(0)
        elif code == "last":
            self.results.setCurrentRow(self.results.count() - 1)
        elif code in ("insert", "normal"):
            self.set_normal(code == "normal")
        else:
            from . import vimnav

            self.close()
            vimnav.run(mapping)


# -- open documents --------------------------------------------------------
_recent = []  # document names, most recently used first


class _Observer:
    def slotActivateDocument(self, doc):
        if doc.Name in _recent:
            _recent.remove(doc.Name)
        _recent.insert(0, doc.Name)

    def slotDeletedDocument(self, doc):
        if doc.Name in _recent:
            _recent.remove(doc.Name)


_observer = _Observer()


def watch_documents():
    App.addDocumentObserver(_observer)


def _chosen(w):
    from . import vimnav

    vimnav.chosen(w)


def go_to_document(name):
    if name not in App.listDocuments():
        return
    App.setActiveDocument(name)
    # a new view only becomes visible a moment later
    QtCore.QTimer.singleShot(50, lambda: focus_view(name))


def focus_view(name):
    if name not in App.listDocuments():
        return
    view = Gui.getDocument(name).ActiveView
    mdi = Gui.getMainWindow().centralWidget()
    if view is not None and isinstance(mdi, QtGui.QMdiArea):
        sub = mdi.activeSubWindow()
        canvas = sub and next(
            (v for v in sub.findChildren(QtGui.QGraphicsView) if v.isVisible()), None
        )
        if canvas:
            canvas.setFocus(Qt.OtherFocusReason)
            _chosen(canvas)


def reveal_document(name):
    """Make a document active and show it in the tree."""
    from .vimtree import OBJECT_ITEM

    if name not in App.listDocuments():
        return
    App.setActiveDocument(name)

    def reveal():
        view, label = tree_view(), App.getDocument(name).Label
        if view is None:
            vimui.message("The model tree is hidden")
            return
        same = [n for n, d in App.listDocuments().items() if d.Label == label]
        found = [
            item
            for item in view.findItems(label, Qt.MatchExactly | Qt.MatchRecursive)
            if item.type() != OBJECT_ITEM
        ]
        if found:  # the items are in the order in which the documents were opened
            view.setCurrentItem(found[min(same.index(name), len(found) - 1)])
            view.scrollToItem(view.currentItem())
        view.setFocus(Qt.OtherFocusReason)
        _chosen(view)

    QtCore.QTimer.singleShot(150, reveal)


def documents():
    return [d for d in App.listDocuments().values() if not getattr(d, "Temporary", False)]


_last_picker, _last_query = None, ""


def remember(function):
    """Decorator: resume() reopens the last picker with its query."""

    def run(query=""):
        global _last_picker
        _last_picker = run
        picker = function()
        if picker is not None:
            picker.refresh()
            picker.show()
            picker.prompt.setText(query)
            picker.prompt.setFocus()

    return run


def resume():
    if _last_picker is None:
        vimui.message("Nothing to resume")
    else:
        _last_picker(_last_query)


@remember
def pick_document():
    docs = {d.Name: d for d in documents()}
    if not docs:
        vimui.message("No open documents")
        return None
    active = App.ActiveDocument.Name if App.ActiveDocument else None
    order = sorted(
        docs, key=lambda n: (n == active, _recent.index(n) if n in _recent else len(_recent))
    )
    picker = Picker("Open documents", go_to_document, reveal_document)
    for n in order:
        gui = Gui.getDocument(n)
        marks = ("[+] " if gui and gui.Modified else "") + ("(current)" if n == active else "")
        picker.rows.append((docs[n].Label, (marks.strip(), short(docs[n].FileName)), n))
    return picker


# -- files -----------------------------------------------------------------
def short(path):
    home = os.path.expanduser("~")
    if path == home or path.startswith(home + os.sep):
        return "~" + path[len(home) :]
    return path


chosen_folder = None  # set by :cd


def start_folder():
    """Where FreeCAD was started from, unless that is just the home folder."""
    if chosen_folder and os.path.isdir(chosen_folder):
        return chosen_folder
    home = os.path.realpath(os.path.expanduser("~"))
    try:
        cwd = os.path.realpath(os.getcwd())
    except OSError:
        cwd = home
    program = os.path.realpath(App.getHomePath())
    if cwd not in (home, "/") and not (cwd + os.sep).startswith(program + os.sep):
        return cwd
    doc = App.ActiveDocument
    if doc is not None and doc.FileName:
        return os.path.dirname(os.path.realpath(doc.FileName))
    last = App.ParamGet("User parameter:BaseApp/Preferences/General").GetString("FileOpenSavePath")
    return os.path.realpath(last) if last and os.path.isdir(last) else home


def walk(top):
    """Yield (mtime, path) of CAD files, and None after every folder.

    Breadth first, so that close files show up early.
    """
    queue = [top]
    while queue:
        following = []
        for folder in queue:
            try:
                with os.scandir(folder) as entries:
                    for e in entries:
                        if e.name.startswith("."):
                            continue
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if e.name not in SKIP_FOLDERS:
                                    following.append(e.path)
                            elif e.name.lower().endswith(FILE_TYPES) and e.is_file():
                                yield e.stat().st_mtime, e.path
                        except OSError:
                            pass
            except OSError:
                pass
            yield None
        queue = following


class FilePicker(Picker):
    paths = True
    SLICE = 0.012  # seconds of searching between key presses

    def __init__(self, folder):
        super().__init__("Find files", open_file, reveal_file)
        self.searching = False
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self.collect)
        self.scan(folder)

    def scan(self, folder):
        self.folder, self.rows, self.found = folder, [], []
        self.search, self.searching = walk(folder), True
        self.shown_at, self.shown = 0.0, 0
        self.timer.start()
        self.refresh()

    def collect(self):
        end = time.monotonic() + self.SLICE
        while self.searching and time.monotonic() < end:
            try:
                file = next(self.search)
            except StopIteration:
                self.searching = False
                break
            if file is not None:
                self.found.append(file)
                self.searching = len(self.found) < MAX_FILES
        now = time.monotonic()
        if not self.searching:
            self.timer.stop()
        elif now - self.shown_at < 0.4 or len(self.found) == self.shown:
            return
        self.shown_at, self.shown = now, len(self.found)
        self.found.sort(reverse=True)  # newest first until something is typed
        self.rows = [
            (os.path.relpath(p, self.folder).replace(os.sep, "/"), "", p) for _, p in self.found
        ]
        self.refresh()

    def describe(self, matches):
        state = "   searching..." if self.searching else ""
        return "%s   in %s   (Backspace: parent folder)%s" % (
            super().describe(matches),
            short(self.folder),
            state,
        )

    def backspace_on_empty(self):
        parent = os.path.dirname(self.folder)
        if parent != self.folder:
            self.scan(parent)

    def closeEvent(self, ev):
        self.timer.stop()
        super().closeEvent(ev)


def document_of(path):
    """Name of the open document with this file, or None."""
    for name, doc in App.listDocuments().items():
        if doc.FileName and os.path.realpath(doc.FileName) == os.path.realpath(path):
            return name
    return None


def reveal_file(path):
    name = document_of(path)
    if name is None:
        vimui.message("%s is not open" % os.path.basename(path), 3000)
    else:
        reveal_document(name)


def import_file(path):
    suffix = path.rsplit(".", 1)[-1].lower()
    modules = App.getImportType(suffix)
    if not modules:
        raise RuntimeError("FreeCAD cannot open this file type")
    # FreeCAD's first choice for IGES, ImportGui, gives an empty document in 1.1.1
    name = "Part" if suffix in ("iges", "igs") else modules[0]
    draft = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft")
    asks = suffix == "dxf" and draft.GetBool("dxfShowDialog", True)
    if asks:
        draft.SetBool("dxfShowDialog", False)
    try:
        __import__(name, fromlist=["open"]).open(path)
    finally:
        if asks:
            draft.SetBool("dxfShowDialog", True)


def open_file(path):
    name = document_of(path)
    if name is not None:
        go_to_document(name)
        return
    QtGui.QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        before = set(App.listDocuments())
        if path.lower().endswith(".fcstd"):
            Gui.loadFile(path)  # also adds it to FreeCAD's recent files
        else:  # directly, without FreeCAD's import settings dialog
            import_file(path)
        added = [n for n in App.listDocuments() if n not in before]
        if path.lower().endswith(".fcstd"):
            added = [
                n
                for n in added
                if os.path.realpath(App.getDocument(n).FileName) == os.path.realpath(path)
            ]
            if not added:
                raise RuntimeError("FreeCAD could not read this file")
        name = added[0] if added else App.ActiveDocument and App.ActiveDocument.Name
        if name:
            go_to_document(name)
            if not path.lower().endswith(".fcstd"):
                Gui.SendMsgToActiveView("ViewFit")
    except Exception as error:
        QtGui.QApplication.restoreOverrideCursor()
        QtGui.QMessageBox.warning(
            Gui.getMainWindow(), "Could not open file", "%s\n\n%s" % (path, error)
        )
        return
    QtGui.QApplication.restoreOverrideCursor()


@remember
def pick_file():
    return FilePicker(start_folder())


@remember
def pick_recent():
    group = App.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
    names = [group.GetString("MRU%d" % i) for i in range(group.GetInt("RecentFiles", 0))]
    picker = Picker("Recent files", open_file, reveal_file)
    picker.paths = True
    picker.rows = [
        (short(n).replace(os.sep, "/"), "", n)
        for n in names
        if n.lower().endswith(FILE_TYPES) and os.path.isfile(n)
    ]
    return picker


# -- objects ---------------------------------------------------------------
def open_object(value):
    """Open an object like a double-click in the tree does."""
    from . import vimnav

    doc, name = value
    obj = App.getDocument(doc).getObject(name) if doc in App.listDocuments() else None
    if obj is None or not vimnav.make_room(obj):
        return
    go_to_object(value, lambda: _open(doc, name))


def _open(doc, name):
    from .vimtree import TreeKeys

    view = tree_view()
    if view is not None:
        TreeKeys.open(view)
        return
    # what a double-click does, so that Cancel can undo it
    document = App.getDocument(doc)
    document.openTransaction("Edit " + document.getObject(name).Label)
    if not Gui.getDocument(doc).setEdit(name):
        document.abortTransaction()
        vimui.message("%s cannot be opened" % document.getObject(name).Label)


def go_to_object(value, then=None):
    """Select an object and show it in the tree."""
    doc, name = value
    if doc not in App.listDocuments() or App.getDocument(doc).getObject(name) is None:
        return
    if App.ActiveDocument is None or App.ActiveDocument.Name != doc:
        App.setActiveDocument(doc)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.getDocument(doc).getObject(name))
    # the tree follows the selection with a short delay

    def reveal():
        if then is None or tree_view() is not None:
            reveal_in_tree()
        if then is not None:
            then()

    QtCore.QTimer.singleShot(150, reveal)


def tree_view():
    from . import vimtree

    return next(
        (
            v
            for v in Gui.getMainWindow().findChildren(QtGui.QTreeView)
            if vimtree.is_tree(v) and v.isVisible()
        ),
        None,
    )


def reveal_in_tree():
    view = tree_view()
    if view is None:
        vimui.message("The model tree is hidden")
        return
    chosen = view.selectionModel().selectedRows(0)
    if chosen:
        parent = chosen[0].parent()
        while parent.isValid():
            view.expand(parent)
            parent = parent.parent()
        view.setCurrentIndex(chosen[0])
        view.scrollTo(chosen[0])
    view.setFocus(Qt.OtherFocusReason)
    _chosen(view)


def _objects(title, docs, wanted=lambda o: True, extra=None):
    picker = Picker(title, open_object, go_to_object)
    for d in docs:
        where = "" if len(docs) == 1 else d.Label
        for o in d.Objects:
            if wanted(o):
                about = extra(o) if extra else o.TypeId.split("::")[-1]
                picker.rows.append((o.Label, (about, where), (d.Name, o.Name)))
    return picker


@remember
def pick_object():
    if App.ActiveDocument is None:
        vimui.message("No open documents")
        return None
    return _objects("Objects in " + App.ActiveDocument.Label, [App.ActiveDocument])


@remember
def pick_object_everywhere():
    return _objects("Objects in all documents", documents())


def pick_same_name():
    selected = Gui.Selection.getSelection()
    pick_object_everywhere(selected[0].Label.rstrip("0123456789") if selected else "")


@remember
def pick_error():
    picker = _objects(
        "Objects with errors", documents(), lambda o: not o.isValid(), lambda o: o.getStatusString()
    )
    if not picker.rows:
        picker.deleteLater()
        vimui.message("No errors", 3000)
        return None
    return picker


# -- commands and keys -----------------------------------------------------
def command_rows():
    rows = []
    for name in Gui.listCommands():
        try:
            info = Gui.Command.get(name).getInfo()
        except Exception:
            continue
        title = (info.get("menuText") or name).replace("&", "")
        shortcut = info.get("shortcut") or ""
        rows.append(("%s\t%s" % (title, name), shortcut, name))
    return sorted(rows, key=lambda row: row[0].lower())


@remember
def pick_command():
    picker = Picker("Commands", Gui.runCommand)
    picker.rows = command_rows()
    return picker


@remember
def pick_keys():
    picker = Picker("Keys", None)
    picker.rows = [
        ("%s\t%s" % (shown, about), title, shown + title)
        for title, rows in keys.active.rows(keys.NOTES)
        for shown, about in rows
    ]
    return picker


@remember
def pick_picker():
    from . import vimformula

    picker = Picker("Searches", lambda f: f())
    picker.rows = [
        (about, "", f)
        for about, f in (
            ("Files", pick_file),
            ("Recent files", pick_recent),
            ("Open documents", pick_document),
            ("Objects in this document", pick_object),
            ("Objects in all documents", pick_object_everywhere),
            ("Objects with errors", pick_error),
            ("Constraints in this sketch", vimformula.pick_in_sketch),
            ("Formulas in this document", vimformula.pick_in_document),
            ("Commands", pick_command),
            ("Keys", pick_keys),
        )
    ]
    return picker
