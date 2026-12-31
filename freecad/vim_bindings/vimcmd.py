# SPDX-License-Identifier: MIT
"""The : command line, with completion and live preview for :s."""

import os
import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import keys, vimconfig, vimmacro, vimpick, vimui

Qt = QtCore.Qt


class CommandError(Exception):
    pass


# -- helpers ---------------------------------------------------------------
def active():
    doc = App.ActiveDocument
    if doc is None:
        raise CommandError("No open document")
    return doc


def gui_of(doc):
    return Gui.getDocument(doc.Name)


def full_path(text):
    path = os.path.expanduser(os.path.expandvars(text.strip()))
    if not os.path.isabs(path):
        path = os.path.join(vimpick.start_folder(), path)
    return os.path.normpath(path)


def ask(text, buttons):
    """vim-style :confirm dialog. Returns the chosen label or None."""
    box = QtGui.QMessageBox(Gui.getMainWindow())
    box.setIcon(QtGui.QMessageBox.Question)
    box.setWindowTitle("Confirm")
    box.setText(text)
    made = {}
    for label in buttons:
        role = QtGui.QMessageBox.RejectRole if label == "Cancel" else QtGui.QMessageBox.AcceptRole
        made[label] = box.addButton("&" + label, role)
    box.setDefaultButton(made[buttons[0]])
    box.setEscapeButton(made["Cancel"])
    (box.exec if hasattr(box, "exec") else box.exec_)()
    clicked = box.clickedButton()
    return next((name for name, b in made.items() if b is clicked and name != "Cancel"), None)


def finish_editing(doc, force):
    """Leave a sketch; other open tasks need a decision by the user."""
    gui = gui_of(doc)
    editing = gui.getInEdit() if gui else None
    if not editing:
        return
    kind = getattr(getattr(editing, "Object", None), "TypeId", "")
    if not kind.startswith("Sketcher") and Gui.Control.activeDialog():
        if not force:
            raise CommandError("A task is still open: finish it first (add ! to override)")
        Gui.Control.closeDialog()
    gui.resetEdit()


# -- writing ---------------------------------------------------------------
def save(doc):
    """Save doc, asking for a name if it has none. False if cancelled."""
    if doc.FileName:
        if doc is App.ActiveDocument:
            Gui.runCommand("Std_Save")
        else:
            doc.save()
            gui_of(doc).Modified = False
    else:
        App.setActiveDocument(doc.Name)
        Gui.runCommand("Std_Save")  # opens FreeCAD's own dialog
    return bool(doc.FileName) and not gui_of(doc).Modified


def may_write(path, bang):
    if not os.path.isdir(os.path.dirname(path)):
        raise CommandError("No such folder: " + vimpick.short(os.path.dirname(path)))
    if os.path.isdir(path):
        raise CommandError("Is a folder: " + vimpick.short(path))
    return (
        bang
        or not os.path.exists(path)
        or ask("Overwrite %s?" % vimpick.short(path), ["Yes", "Cancel"]) == "Yes"
    )


def write_to(doc, name, bang, rename=False):
    """:w name / :saveas name. Other file types are exported."""
    path = full_path(name)
    ending = os.path.splitext(path)[1].lower()
    if ending in vimpick.FILE_TYPES and ending != ".fcstd":
        objects = Gui.Selection.getSelection(doc.Name) or [
            o for o in doc.RootObjects if o.ViewObject and o.ViewObject.Visibility
        ]
        if not objects:
            raise CommandError("Nothing to export")
        modules = App.getExportType(ending[1:])
        if not modules:
            raise CommandError("Cannot export to " + ending)
        if may_write(path, bang):
            __import__(modules[0], fromlist=["export"]).export(objects, path)
            vimui.message('"%s" %d object(s) exported' % (vimpick.short(path), len(objects)))
        return True
    if ending != ".fcstd":
        path += ".FCStd"
    own = doc.FileName and os.path.realpath(doc.FileName) == os.path.realpath(path)
    if own:
        return save(doc)
    for other in App.listDocuments().values():
        if other.FileName and os.path.realpath(other.FileName) == os.path.realpath(path):
            raise CommandError("That file is open in another document")
    if not may_write(path, bang):
        return False
    if rename or not doc.FileName:
        doc.saveAs(path)
        gui_of(doc).Modified = False
    else:
        doc.saveCopy(path)  # like vim: keep editing the original
    vimui.message('"%s" written' % vimpick.short(path))
    return True


def write(arg, bang):
    doc = active()
    if arg:
        return write_to(doc, arg, bang)
    if save(doc):
        vimui.message('"%s" written' % vimpick.short(doc.FileName))
        return True
    return False


def write_all(_arg="", _bang=False):
    count = 0
    for doc in vimpick.documents():
        if gui_of(doc).Modified:
            if not save(doc):
                return False
            count += 1
    vimui.message("%d document(s) written" % count)
    return True


# -- closing ---------------------------------------------------------------
def close(doc, force):
    finish_editing(doc, force)
    if not force and gui_of(doc).Modified:
        answer = ask('Save changes to "%s"?' % doc.Label, ["Yes", "No", "Cancel"])
        if answer is None or answer == "Yes" and not save(doc):
            return False
    App.closeDocument(doc.Name)
    left = [n for n in vimpick._recent if n in App.listDocuments()]
    if left:
        QtCore.QTimer.singleShot(0, lambda: vimpick.go_to_document(left[0]))
    return True


def side_tab():
    """The active tab, if it is a spreadsheet, drawing page or start page."""
    mdi = Gui.getMainWindow().centralWidget()
    sub = mdi.activeSubWindow() if isinstance(mdi, QtGui.QMdiArea) else None
    if sub is None or sub.widget() is None or not App.listDocuments():
        return None
    is_3d = sub.widget().metaObject().className() == "Gui::View3DInventor"
    return None if is_3d else sub


def quit_(_arg, bang):
    tab = side_tab()
    if tab is not None:
        tab.close()
        QtCore.QTimer.singleShot(
            50, lambda: App.ActiveDocument and vimpick.focus_view(App.ActiveDocument.Name)
        )
    elif App.ActiveDocument is None:
        Gui.getMainWindow().close()
    else:
        close(App.ActiveDocument, bang)


def delete_buffer(arg, bang):
    close(find_document(arg) if arg else active(), bang)


def write_quit(arg, bang):
    doc = active()
    if side_tab() is None:
        finish_editing(doc, False)
    if write(arg, bang):
        quit_("", False)


def exit_(arg, bang):
    doc = active()
    if side_tab() is None:
        finish_editing(doc, False)
    if arg or gui_of(doc).Modified or not doc.FileName:
        if not write(arg, bang):
            return
    quit_("", False)


def quit_all(_arg, bang):
    if bang:
        for doc in vimpick.documents():
            finish_editing(doc, True)
            App.closeDocument(doc.Name)
    Gui.getMainWindow().close()  # asks about unsaved documents by itself


def write_quit_all(_arg, _bang):
    for doc in vimpick.documents():
        finish_editing(doc, False)
    if write_all():
        Gui.getMainWindow().close()


# -- opening and switching -------------------------------------------------
def edit(arg, bang):
    if arg:
        path = full_path(arg)
        if not os.path.splitext(path)[1] and not os.path.exists(path):
            path += ".FCStd"
        if not os.path.isfile(path):
            raise CommandError("No such file: %s  (:enew for a new document)" % vimpick.short(path))
        vimpick.open_file(path)
        return
    doc = active()
    if not doc.FileName:
        raise CommandError("No file name")
    if (
        gui_of(doc).Modified
        and not bang
        and ask('Discard changes to "%s"?' % doc.Label, ["Yes", "Cancel"]) != "Yes"
    ):
        return
    path = doc.FileName
    if not os.path.isfile(path):
        raise CommandError("The file no longer exists: " + vimpick.short(path))
    finish_editing(doc, bang)
    App.closeDocument(doc.Name)
    vimpick.open_file(path)


def new(arg, _bang):
    doc = App.newDocument(arg or "Unnamed")
    vimpick.go_to_document(doc.Name)


def find_document(text):
    docs = vimpick.documents()
    if text.isdigit() and 1 <= int(text) <= len(docs):
        return docs[int(text) - 1]
    if text == "#":
        others = [n for n in vimpick._recent if n in App.listDocuments()][1:]
        if others:
            return App.getDocument(others[0])
    scored = [(vimpick.fuzzy(text, d.Label), d) for d in docs]
    scored = [s for s in scored if s[0] is not None]
    if not scored:
        raise CommandError("No matching document for " + text)
    return max(scored, key=lambda s: s[0])[1]


def buffer(arg, _bang):
    if arg:
        vimpick.go_to_document(find_document(arg).Name)
    else:
        vimpick.pick_document()


def neighbour(direction):
    """Name of the next (1) or previous (-1) open document; None without any."""
    docs = [d.Name for d in vimpick.documents()]
    if not docs:
        return None
    name = App.ActiveDocument and App.ActiveDocument.Name
    if name not in docs:
        return docs[0 if direction > 0 else -1]
    return docs[(docs.index(name) + direction) % len(docs)]


def step(direction):
    def run(_arg, _bang):
        name = neighbour(direction)
        if name:
            vimpick.go_to_document(name)

    return run


def change_folder(arg, _bang):
    path = full_path(arg or "~")
    if not os.path.isdir(path):
        raise CommandError("No such folder: " + vimpick.short(path))
    os.chdir(path)
    vimpick.chosen_folder = path
    show_folder()


def show_folder(*_):
    vimui.message(vimpick.short(vimpick.start_folder()), 4000)


# -- the rest --------------------------------------------------------------
def workbench(arg, _bang):
    if not arg:
        vimui.message(Gui.activeWorkbench().name(), 4000)
        return
    found = [(vimpick.fuzzy(arg, w.MenuText), n) for n, w in Gui.listWorkbenches().items()]
    found = [f for f in found if f[0] is not None]
    if not found:
        raise CommandError("No such workbench: " + arg)
    Gui.activateWorkbench(max(found)[1])


def python(arg, _bang):
    space = {
        "App": App,
        "FreeCAD": App,
        "Gui": Gui,
        "FreeCADGui": Gui,
        "doc": App.ActiveDocument,
        "sel": Gui.Selection.getSelection(),
    }
    try:
        try:
            result = eval(arg, space)
        except SyntaxError:
            result = exec(arg, space)
    except Exception as error:
        raise CommandError("%s: %s" % (type(error).__name__, error))
    if result is not None:
        App.Console.PrintMessage("%r\n" % (result,))
        vimui.message(repr(result), 6000)


def set_option(arg, _bang):
    from . import vimnav

    name, equals, value = arg.partition("=")
    name, value = name.strip(), value.strip()
    if not name:
        vimui.message(
            "%sring  accent=%s  timeoutlen=%d  startmode=%s  %sautocancel"
            % (
                "" if vimui.option("ring") else "no",
                vimui.accent().name(),
                vimui.option("timeoutlen"),
                vimui.option("startmode"),
                "" if vimui.option("autocancel") else "no",
            ),
            6000,
        )
        return
    switch = name[2:] if name.startswith("no") else name
    if switch in ("ring", "autocancel") and not equals:
        name, value = switch, name == switch
    elif value.isdigit():
        value = int(value)
    try:
        vimui.set_option(name, value)
    except ValueError as error:
        raise CommandError(str(error))
    vimnav.refresh_marks()


def source(arg, _bang):
    if arg:
        raise CommandError("Only the config file can be read: " + vimpick.short(vimconfig.PATH))
    vimconfig.source()


def run_command(name):
    return lambda _arg, _bang: Gui.runCommand(name)


SUBSTITUTE = re.compile(r"^(%|'<,'>)?s([^\w\s\"|])(.*)$")


def parse_substitute(text):
    """(whole document?, pattern, replacement, every match?) or None."""
    m = SUBSTITUTE.match(text)
    if not m:
        return None
    mark = m.group(2)
    parts = [
        p.replace("\\" + mark, mark) for p in re.split(r"(?<!\\)" + re.escape(mark), m.group(3))
    ]
    pattern, new_text = parts[0], parts[1] if len(parts) > 1 else None
    flags = parts[2] if len(parts) > 2 else ""
    fold = "i" in flags or ("I" not in flags and pattern == pattern.lower())
    return (m.group(1) == "%", re.compile(pattern, re.I if fold else 0), new_text, "g" in flags)


def substitutions(text):
    """[(object, new label)] for a :s command, or None if it is none."""
    parsed = parse_substitute(text)
    if parsed is None:
        return None
    everything, pattern, new_text, every = parsed
    if not pattern.pattern or App.ActiveDocument is None:
        return []
    objects = App.ActiveDocument.Objects if everything else Gui.Selection.getSelection()
    result = []
    for o in objects:
        if new_text is None:
            if pattern.search(o.Label):
                result.append((o, o.Label))
        else:
            label = pattern.sub(
                re.sub(r"(?<!\\)&", r"\\g<0>", new_text), o.Label, count=0 if every else 1
            )
            if label != o.Label and label:
                result.append((o, label))
    return result


def substitute(text):
    try:
        changes = substitutions(text)
        if parse_substitute(text)[2] is None:
            raise CommandError("Use :s/old/new/ (selection) or :%s/old/new/g (all)")
    except re.error as error:
        raise CommandError("Bad pattern: %s" % error)
    except IndexError:
        raise CommandError("Bad replacement")
    if not changes:
        raise CommandError("Pattern not found")
    doc = active()
    doc.openTransaction("Rename labels")
    for o, label in changes:
        o.Label = label
    doc.commitTransaction()
    vimui.message("%d label(s) changed" % len(changes))


# (shortest form, full name, function, kind of argument, description)
COMMANDS = [
    ("w", "write", write, "file", "save; with a name: save a copy or export"),
    ("wa", "wall", write_all, "", "save all documents"),
    ("q", "quit", quit_, "", "close the document (or the sheet tab)"),
    ("qa", "qall", quit_all, "", "quit FreeCAD"),
    ("wq", "wq", write_quit, "file", "save and close"),
    ("x", "xit", exit_, "file", "save if changed, and close"),
    ("wqa", "wqall", write_quit_all, "", "save everything and quit FreeCAD"),
    ("xa", "xall", write_quit_all, "", "same as :wqa"),
    ("e", "edit", edit, "file", "open a file; without a name: reload"),
    ("ene", "enew", new, "", "new document"),
    ("new", "new", new, "", "new document"),
    (
        "sav",
        "saveas",
        lambda a, b: write_to(active(), need(a), b, True),
        "file",
        "save under a new name",
    ),
    ("b", "buffer", buffer, "doc", "switch document (name, number or #)"),
    ("ls", "ls", buffer, "", "list documents"),
    ("buffers", "buffers", buffer, "", "list documents"),
    ("bn", "bnext", step(1), "", "next document"),
    ("bp", "bprevious", step(-1), "", "previous document"),
    ("bN", "bNext", step(-1), "", "previous document"),
    ("bd", "bdelete", delete_buffer, "doc", "close a document"),
    ("ol", "oldfiles", lambda a, b: vimpick.pick_recent(), "", "recent files"),
    ("u", "undo", run_command("Std_Undo"), "", "undo"),
    ("red", "redo", run_command("Std_Redo"), "", "redo"),
    ("noh", "nohlsearch", lambda a, b: Gui.Selection.clearSelection(), "", "clear the selection"),
    ("cd", "cd", change_folder, "folder", "set the folder for :e, :w and the file search"),
    ("pw", "pwd", show_folder, "", "show that folder"),
    ("wb", "workbench", workbench, "workbench", "switch workbench"),
    ("py", "python", python, "", "run Python (App, Gui, doc, sel)"),
    ("mac", "macro", vimmacro.command, "", "macros: :macro 1 w | Std_ViewFitAll"),
    (
        "se",
        "set",
        set_option,
        "option",
        "ring, noring, accent=#cba6f7, timeoutlen=300, startmode=insert, autocancel",
    ),
    ("conf", "config", lambda a, b: vimconfig.edit(), "", "edit the config file"),
    ("so", "source", source, "", "read the config file again"),
    ("map", "map", lambda a, b: vimpick.pick_keys(), "", "list all keys"),
    ("h", "help", lambda a, b: vimui.show_help(), "", "show all keys"),
]


def need(arg):
    if not arg:
        raise CommandError("Argument required")
    return arg


PARTS = re.compile(r"^\s*:*\s*('<,'>)?([A-Za-z]\w*)(!?)\s*(.*?)\s*$")


def find(name):
    for short, full, *rest in COMMANDS:
        if full.startswith(name) and len(name) >= len(short) or name == short:
            return (full, *rest)
    return None


def execute(text):
    """Run a line; several commands are separated by " | "."""
    text = text.strip().lstrip(":").strip()
    m = PARTS.match(text)
    entry = find(m.group(2)) if m else None
    whole = SUBSTITUTE.match(text) or entry and entry[0] in ("python", "macro")
    for part in [text] if whole else text.split(" | "):
        if part.strip() and not execute_one(part.strip().lstrip(":").strip()):
            return False
    return True


def execute_one(text):
    try:
        if SUBSTITUTE.match(text):
            substitute(text)
            return True
        m = PARTS.match(text)
        entry = find(m.group(2)) if m else None
        if entry is not None:
            entry[1](m.group(4), bool(m.group(3)))
        elif m and m.group(2) in Gui.listCommands():
            Gui.runCommand(m.group(2))
        else:
            raise CommandError("Not an editor command: " + text)
        return True
    except CommandError as error:
        vimui.error(str(error))
    except Exception as error:
        vimui.error("%s: %s" % (type(error).__name__, error))
    return False


# -- completion ------------------------------------------------------------
def complete(text):
    """[(shown, whole line after accepting)]"""
    try:
        changes = substitutions(text)
    except (re.error, IndexError):
        return []
    if changes is not None:  # preview, like inccommand
        return [
            (o.Label if o.Label == new_label else "%s  \u2192  %s" % (o.Label, new_label), None)
            for o, new_label in changes[:100]
        ]
    m = re.match(r"^((?:'<,'>)?([A-Za-z]\w*)(!?))(\s+)?(.*)$", text)
    if not m:
        return []
    head, name, bang, space, arg = m.groups()
    if space is None:
        if bang:
            return []
        rows = [
            ("%-12s %s" % (full, about), full)
            for short, full, _f, _k, about in COMMANDS
            if full.startswith(name)
        ]
        exact = [r for r in rows if find(name) and r[1] == find(name)[0]]
        rows = exact + [r for r in rows if r not in exact]
        if name[0].isupper():
            rows += [
                (c, c) for c in sorted(Gui.listCommands()) if vimpick.fuzzy(name, c) is not None
            ][:50]
        return rows
    entry = find(name)
    if entry is None:
        return []
    kind, start = entry[2], head + " "
    if kind in ("file", "folder"):
        folder, _, begun = arg.rpartition("/")
        prefix = folder + "/" if "/" in arg else ""
        base = full_path(prefix or ".")
        rows = []
        try:
            entries = sorted(os.scandir(base), key=lambda e: e.name.lower())
        except OSError:
            return []
        for e in entries:
            if e.name.startswith(".") and not begun.startswith("."):
                continue
            if not e.name.lower().startswith(begun.lower()):
                continue
            if e.is_dir():
                rows.append((e.name + "/", start + prefix + e.name + "/"))
            elif kind == "file" and e.name.lower().endswith(vimpick.FILE_TYPES):
                rows.append((e.name, start + prefix + e.name))
        return rows[:100]
    names = []
    if kind == "doc":
        names = [d.Label for d in vimpick.documents()]
    elif kind == "option":
        names = ["ring", "noring", "accent=", "timeoutlen=", "startmode="]
        names += ["autocancel", "noautocancel"]
    elif kind == "workbench":
        names = sorted(w.MenuText for w in Gui.listWorkbenches().values())
    return [(n, start + n) for n in names if not arg or vimpick.fuzzy(arg, n) is not None]


# -- widget ----------------------------------------------------------------
_history = []


class CommandLine(QtGui.QFrame):
    def __init__(self, text=""):
        main = Gui.getMainWindow()
        super().__init__(main)
        from . import vimnav

        self.came_from = QtGui.QApplication.focusWidget()
        self.explicit = vimnav.explicit()
        self.setObjectName("VimCommandLine")
        self.setFrameShape(QtGui.QFrame.StyledPanel)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(
            "#VimCommandLine {background: %s; border-top: 1px"
            " solid %s;}" % (vimui.window_colour().name(), vimui.accent().name())
        )
        self.at, self.closing = len(_history), False
        self.list = QtGui.QListWidget()
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.itemClicked.connect(self.accept)
        self.prompt = QtGui.QLineEdit()
        self.prompt.setProperty("vim_off", True)
        self.prompt.setProperty("vim_mode", "command")
        self.prompt.installEventFilter(self)
        self.prompt.textChanged.connect(self.update_list)
        row = QtGui.QHBoxLayout()
        row.addWidget(QtGui.QLabel("<b>:</b>"))
        row.addWidget(self.prompt)
        layout = QtGui.QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.addWidget(self.list)
        layout.addLayout(row)
        self.prompt.setText(text)
        self.update_list()
        self.show()
        self.raise_()
        main.activateWindow()
        self.prompt.setFocus()

    def update_list(self, *_):
        self.list.clear()
        for shown, line in complete(self.prompt.text()) if self.prompt.text() else []:
            item = QtGui.QListWidgetItem(shown)
            item.setData(Qt.UserRole, line)
            self.list.addItem(item)
        count = self.list.count()
        self.list.setVisible(count > 0)
        self.list.setCurrentRow(-1)
        main = Gui.getMainWindow()
        line = self.prompt.sizeHint().height() + 12
        rows = min(count, 10) * (self.list.sizeHintForRow(0) if count else 0)
        height = line + (rows + 14 if count else 0)
        bottom = main.height() - main.statusBar().height()
        self.setGeometry(0, bottom - height, main.width(), height)

    def accept(self, *_):
        """Put the highlighted (or first) completion into the line."""
        item = self.list.currentItem() or self.list.item(0)
        if item is not None and item.data(Qt.UserRole):
            self.prompt.setText(item.data(Qt.UserRole))

    def move(self, step):
        count = self.list.count()
        if count:
            row = self.list.currentRow()
            row = (row + step) % count if row >= 0 else (0 if step > 0 else count - 1)
            self.list.setCurrentRow(row)

    def recall(self, step):
        if _history:
            self.at = max(0, min(len(_history), self.at + step))
            self.prompt.setText(_history[self.at] if self.at < len(_history) else "")

    def finish(self, run=""):
        if self.closing:
            return
        self.closing = True
        if self.prompt.hasFocus():
            try:
                if self.came_from is not None:
                    from . import vimnav

                    self.came_from.setFocus(Qt.OtherFocusReason)
                    vimnav.allow_keys(self.explicit)
                elif App.ActiveDocument is not None:
                    vimpick.focus_view(App.ActiveDocument.Name)
            except RuntimeError:
                pass  # closed in the meantime
        self.hide()
        self.deleteLater()
        if run.strip():
            if run in _history:
                _history.remove(run)
            _history.append(run)
            QtCore.QTimer.singleShot(0, lambda: execute(run))

    def eventFilter(self, _w, ev):
        kind = ev.type()
        if kind == QtCore.QEvent.ShortcutOverride:
            ev.accept()
            return True
        if kind == QtCore.QEvent.FocusOut and ev.reason() not in (
            Qt.ActiveWindowFocusReason,
            Qt.PopupFocusReason,
        ):
            self.finish()
            return False
        if kind != QtCore.QEvent.KeyPress:
            return False
        key = vimui.key_name(ev)
        mapping = keys.active.resolve("i", "cmdline", (key,))[0] if key else None
        code = mapping.code if mapping is not None else None
        if mapping is not None and code is None:
            self.finish()
            from . import vimnav

            vimnav.run(mapping)
        elif code == "run":
            if self.list.currentRow() >= 0:
                self.accept()
            self.finish(self.prompt.text())
        elif code == "cancel" or key == "<BS>" and not self.prompt.text():
            self.finish()
        elif code == "complete":
            self.accept()
        elif code == "previous":
            self.move(-1)
        elif code == "next":
            self.move(1)
        elif code in ("older", "newer"):
            self.recall(-1 if code == "older" else 1)
        elif code == "delete_word":
            text = self.prompt.text()[: self.prompt.cursorPosition()]
            rest = self.prompt.text()[self.prompt.cursorPosition() :]
            kept = re.sub(r"(\w+|[^\w\s]+)\s*$", "", text)
            self.prompt.setText(kept + rest)
            self.prompt.setCursorPosition(len(kept))
        elif code == "clear":
            self.prompt.clear()
        else:
            return False
        return True


def open_line():
    # like vim: with a visual or multiple selection, start with that range
    text = "'<,'>" if len(Gui.Selection.getSelection()) > 1 else ""
    from . import vimnav

    vimnav.leave_visual()
    CommandLine(text)


def close_saved():  # ZZ
    execute("x")


def close_discard():  # ZQ
    execute("q!")
