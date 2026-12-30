# SPDX-License-Identifier: MIT
"""Telescope-like pickers: open documents and files below a folder."""

import os
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import vimline, vimui
from .fuzzy import fuzzy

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
class Picker(QtGui.QDialog):
    """Rows are (text, extra, value). accept_value gets the chosen value."""

    def __init__(self, title, accept_value):
        super().__init__(Gui.getMainWindow())
        self.setWindowTitle(title)
        self.setModal(True)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.accept_value = accept_value
        self.came_from = QtGui.QApplication.focusWidget()
        self.rows, self.last_j, self.normal = [], 0.0, False
        self.results = QtGui.QListWidget()
        self.results.setFocusPolicy(Qt.NoFocus)
        self.results.setTextElideMode(Qt.ElideMiddle)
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

    def refresh(self, to_top=False):
        query = self.prompt.text().strip()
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
        select = 0
        for n, (text, extra, value) in enumerate(rows[:SHOWN]):
            item = QtGui.QListWidgetItem(text + ("    " + extra if extra else ""))
            item.setData(Qt.UserRole, value)
            self.results.addItem(item)
            if value == kept:
                select = n
        self.results.setCurrentRow(select)
        self.info.setText(self.describe(len(rows)))

    def describe(self, matches):
        return "%d / %d" % (matches, len(self.rows))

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

    def choose(self, *_):
        item = self.results.currentItem()
        if item is None:
            return
        value, action = item.data(Qt.UserRole), self.accept_value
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
        key, text = ev.key(), ev.text()
        ctrl = ev.modifiers() == Qt.ControlModifier
        half = max(1, self.results.height() // 40)
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self.choose()
        elif key == Qt.Key_Escape:
            self.close()
        elif key == Qt.Key_Down or ctrl and key in (Qt.Key_N, Qt.Key_J):
            self.move(1)
        elif key == Qt.Key_Up or ctrl and key in (Qt.Key_P, Qt.Key_K):
            self.move(-1)
        elif ctrl and key in (Qt.Key_D, Qt.Key_U):
            self.move(half if key == Qt.Key_D else -half)
        elif self.normal:
            if text in ("j", "k"):
                self.move(1 if text == "j" else -1)
            elif text == "g":
                self.results.setCurrentRow(0)
            elif text == "G":
                self.results.setCurrentRow(self.results.count() - 1)
            elif text in ("i", "a"):
                self.set_normal(False)
            elif text == "q":
                self.close()
            elif not text:
                return False
        elif text == vimline.ESCAPE_KEY and text:
            now = time.monotonic()
            before = self.prompt.text()[: self.prompt.cursorPosition()]
            if (
                now - self.last_j <= vimline.ESCAPE_TIMEOUT
                and before.endswith(text)
                and not ev.isAutoRepeat()
            ):
                self.last_j = 0.0
                self.prompt.backspace()
                self.set_normal(True)
                return True
            self.last_j = now
            return False
        elif key == Qt.Key_Backspace and not self.prompt.text():
            self.backspace_on_empty()
        else:
            self.last_j = 0.0
            return False
        return True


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


def documents():
    return [d for d in App.listDocuments().values() if not getattr(d, "Temporary", False)]


_last_picker, _last_query = None, ""


def remember(function):
    """Decorator: Space s r reopens the last picker with its query."""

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
    picker = Picker("Open documents", go_to_document)
    for n in order:
        gui = Gui.getDocument(n)
        marks = ("[+] " if gui and gui.Modified else "") + ("(current) " if n == active else "")
        picker.rows.append((docs[n].Label, marks + short(docs[n].FileName), n))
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
    SLICE = 0.012  # seconds of searching between key presses

    def __init__(self, folder):
        super().__init__("Find files", open_file)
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


def open_file(path):
    for name, doc in App.listDocuments().items():
        if doc.FileName and os.path.realpath(doc.FileName) == os.path.realpath(path):
            go_to_document(name)
            return
    QtGui.QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        before = set(App.listDocuments())
        if path.lower().endswith(".fcstd"):
            Gui.loadFile(path)  # also adds it to FreeCAD's recent files
        else:  # directly, without FreeCAD's import settings dialog
            modules = App.getImportType(path.rsplit(".", 1)[-1])
            if not modules:
                raise RuntimeError("FreeCAD cannot open this file type")
            __import__(modules[0], fromlist=["open"]).open(path)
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
    picker = Picker("Recent files", open_file)
    picker.rows = [
        (short(n), "", n) for n in names if n.lower().endswith(FILE_TYPES) and os.path.isfile(n)
    ]
    return picker


# -- objects ---------------------------------------------------------------
def go_to_object(value):
    doc, name = value
    if doc not in App.listDocuments() or App.getDocument(doc).getObject(name) is None:
        return
    if App.ActiveDocument is None or App.ActiveDocument.Name != doc:
        App.setActiveDocument(doc)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.getDocument(doc).getObject(name))
    # the tree follows the selection with a short delay
    QtCore.QTimer.singleShot(150, reveal_in_tree)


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


def _objects(title, docs, wanted=lambda o: True, extra=None):
    picker = Picker(title, go_to_object)
    for d in docs:
        where = "" if len(docs) == 1 else d.Label
        for o in d.Objects:
            if wanted(o):
                about = extra(o) if extra else o.TypeId.split("::")[-1]
                picker.rows.append(
                    (o.Label, "  ".join(x for x in (about, where) if x), (d.Name, o.Name))
                )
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
        keys = info.get("shortcut") or ""
        rows.append(("%s  (%s)" % (title, name), keys, name))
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
        ("%s   %s" % (keys, about), "[%s]" % title, keys + title)
        for title, rows in vimui.KEYS
        for keys, about in rows
    ]
    return picker


@remember
def pick_picker():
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
            ("Commands", pick_command),
            ("Keys", pick_keys),
        )
    ]
    return picker
