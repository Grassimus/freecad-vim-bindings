# SPDX-License-Identifier: MIT
"""What the keys do in the real program. Add a test_... function per feature."""

import os
import re
import sys
import tempfile
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
import shiboken6
import Sketcher
from PySide import QtCore, QtGui
from PySide6.QtTest import QTest as QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import (  # noqa: E402
    CONTROL,
    MAC,
    SPECIAL,
    app,
    equal,
    finish,
    focus,
    keys,
    launch,
    main,
    view_3d,
    wait,
)

from freecad.vim_bindings import keys as keys_module  # noqa: E402
from freecad.vim_bindings import (  # noqa: E402
    table,
    vimcmd,
    vimconfig,
    vimline,
    vimmacro,
    vimnav,
    vimpanels,
    vimpaste,
    vimpick,
    vimprefs,
    vimsheet,
    vimtasks,
    vimtree,
    vimui,
)

Qt = QtCore.Qt
MATCH = Qt.MatchExactly | Qt.MatchRecursive
FOLDER = tempfile.mkdtemp(dir=os.environ["HOME"])


# never the user's own file: run.py sends all paths into a temporary folder
assert os.path.realpath(vimconfig.PATH).startswith(os.path.realpath(os.environ["HOME"]))
ORIGINAL_CONFIG = None
if os.path.isfile(vimconfig.PATH):
    with open(vimconfig.PATH, encoding="utf-8") as _file:
        ORIGINAL_CONFIG = _file.read()


def use_config(text):
    """Replace the config file and read it. None: no file."""
    if text is None:
        if os.path.exists(vimconfig.PATH):
            os.remove(vimconfig.PATH)
    else:
        os.makedirs(os.path.dirname(vimconfig.PATH), exist_ok=True)
        with open(vimconfig.PATH, "w", encoding="utf-8") as f:
            f.write(text)
    vimcmd.execute("source")


def key(name, mode="n", panel=None):
    """How to type an action's key, so that the tests also run with a config file."""
    km = keys_module.active
    for m in sorted(km.mappings, key=lambda m: not m.user):
        if m.mode == mode and m.name == name and (panel is None or m.applies(panel)):
            typed = {"<CR>": "\r", "<Esc>": "\x1b"}
            return "".join(
                typed.get(k) or re.sub("^<C-(.)>$", r"^\1", k) for k in km.expand(m.keys)
            )
    raise AssertionError("no key for " + name)


def shown_error():
    return vimui._toast.text() if vimui._toast else ""


def document(*boxes):
    doc = App.newDocument("T")
    for name in boxes:
        doc.addObject("Part::Box", name)
    doc.recompute()
    wait(300)
    return doc


def tree_at(label):
    tree = next(
        t
        for t in main.findChildren(QtGui.QTreeWidget)
        if t.isVisible() and t.metaObject().className() == "Gui::TreeWidget"
    )
    match = QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive
    tree.setFocus()
    tree.setCurrentItem(tree.findItems(label, match)[-1])
    wait(100)
    return tree


def selected():
    return sorted(o.Name for o in Gui.Selection.getSelection())


def dialog():
    return app.activeModalWidget()


def test_start_without_warnings():
    text = panel("Report view").findChild(QtGui.QTextEdit).toPlainText()
    equal([line for line in text.splitlines() if "QStatusBar" in line], [])


def test_rename():
    doc = document("A")
    normal = key("text_normal", "i", "text")
    cancel = "\x1b\x1b" if normal == "\x1b" else "\x1b"
    for typed, label in (
        ("New\r", "New"),
        (normal + "0iX\r", "XNew"),  # keeps the preselected name
        ("foo" + cancel, "XNew"),  # Esc cancels from insert mode
        ("foo" + normal + "\x1b", "XNew"),  # ... and from normal mode
        (normal + "ciwpad\r", "pad"),
        ("HJKL\r", "HJKL"),  # capitals are text here
    ):
        tree_at(doc.A.Label)
        keys(key("tree_rename") + typed)
        wait(150)
        equal((typed, doc.A.Label, focus()), (typed, label, "TreeWidget"))


def test_tree_moves_and_visual_mode():
    document("A", "B", "C")
    tree_at("A")
    keys("j")
    equal(selected(), ["B"])
    keys("kvj")
    equal(selected(), ["A", "B"])
    keys("\x1b")
    equal(selected(), ["B"])
    keys("j")
    equal(selected(), ["C"])


def marks():
    """The marked items as the tree and FreeCAD see them, the cursor, and the mode."""
    tree = app.focusWidget()
    shown = sorted(i.text(0) for i in tree.selectedItems())
    equal(shown, sorted(o.Label for o in Gui.Selection.getSelection()))
    return "".join(shown), current_item(), vimui._label.text()


def test_tree_marks():
    doc = document("A", "B", "C", "D", "E")
    down, up, mark = key("tree_down"), key("tree_up"), key("tree_mark")
    equal(key("tree_mark", "v"), mark)
    vimnav._filter.tree.query = "a"
    tree = tree_at("A")
    for typed, expected in (
        (mark, ("A", "A", "MARK")),
        (down * 2, ("A", "C", "MARK")),
        (mark, ("AC", "C", "MARK")),
        (down * 2 + mark, ("ACE", "E", "MARK")),
        (up * 2 + mark, ("AE", "C", "MARK")),
        (key("tree_first") + key("tree_last"), ("AE", "E", "MARK")),
        (key("tree_half_up") + key("tree_half_down"), ("AE", "E", "MARK")),
        (key("tree_next"), ("AE", "A", "MARK")),
        (key("tree_search") + "d\r", ("AE", "D", "MARK")),
        (key("tree_search") + "b\x1b", ("AE", "D", "MARK")),
        ("y\x1b" if len(key("tree_copy")) > 1 else "", ("AE", "D", "MARK")),
        (key("tree_unmark"), ("D", "D", "NORMAL")),
        (up, ("C", "C", "NORMAL")),
        (mark + down + up + mark, ("C", "C", "NORMAL")),  # the last mark is gone
        (down, ("D", "D", "NORMAL")),
    ):
        keys(typed, 60)
        wait(250)  # FreeCAD may answer late
        equal((typed, marks(), focus()), (typed, expected, "TreeWidget"))
    keys(up * 3 + mark + down * 2 + mark + up, 60)
    keys(key("tree_cut"), 500)
    equal([o.Name for o in doc.Objects], ["B", "D", "E"])
    equal(vimui._label.text(), "NORMAL")
    keys(key("tree_undo"), 500)
    equal(len(doc.Objects), 5)
    tree_at("A")
    keys(mark + down * 2 + mark + down, 60)
    keys(key("tree_copy"), 1500)
    equal(marks(), ("AC", "C", "NORMAL"))  # the cursor is on a copied item
    keys(key("tree_paste"), 1200)
    equal(len(doc.Objects), 7)
    equal(tree.hasFocus(), True)


def test_tree_range_is_added_to_the_marks():
    document("A", "B", "C", "D", "E")
    mark, visual = key("tree_mark"), key("tree_visual")
    down, up = key("tree_down", "v"), key("tree_up", "v")
    tree_at("A")
    for typed, expected in (
        (mark + key("tree_down") * 2 + visual, ("AC", "C", "VISUAL")),
        (down * 2, ("ACDE", "E", "VISUAL")),
        (up, ("ACD", "D", "VISUAL")),
        (up * 3, ("ABC", "A", "VISUAL")),
        (key("tree_leave_visual", "v"), ("ABC", "A", "MARK")),
        (key("tree_down") + mark, ("AC", "B", "MARK")),
        (key("tree_unmark"), ("B", "B", "NORMAL")),
        (visual + down + key("tree_mark", "v"), ("BC", "C", "MARK")),  # a range becomes marks
        (key("tree_down") * 2 + mark, ("BCE", "E", "MARK")),
        (key("tree_unmark") + visual + up, ("DE", "D", "VISUAL")),
        (key("tree_leave_visual", "v"), ("D", "D", "NORMAL")),
    ):
        keys(typed, 60)
        wait(250)
        equal((typed, marks(), focus()), (typed, expected, "TreeWidget"))


def test_tree_marks_end_with_another_selection():
    doc = document("A", "B", "C", "D")
    mark, down = key("tree_mark"), key("tree_down")

    def click():
        spot = tree.visualItemRect(tree.findItems("D", MATCH)[-1]).center()
        QtTest.mouseClick(tree.viewport(), Qt.LeftButton, Qt.NoModifier, spot)

    def select():
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection("T", "D", "Face1")

    for act in (click, select, lambda: App.newDocument("Other"), lambda: keys(":x\x1b\x1b", 60)):
        App.setActiveDocument("T")
        wait(300)
        tree = tree_at("A")
        keys(mark + down * 2 + mark + down, 60)
        equal((selected(), vimnav._filter.tree.marking), (["A", "C"], True))
        act()
        wait(400)
        equal((vimnav._filter.tree.marking, vimnav._filter.tree.view), (False, None))
        if act in (click, select):
            equal((selected(), focus()), (["D"], "TreeWidget"))
            equal(vimui._label.text(), "NORMAL")
    tree = tree_at("A")
    keys(mark + down * 2 + mark, 60)
    before = [o.ViewObject.Visibility for o in doc.Objects]
    vimnav._filter.toggle_visibility()
    wait(300)
    after = [o.ViewObject.Visibility for o in doc.Objects]
    equal([a != b for a, b in zip(before, after)], [True, False, True, False])


def test_tree_marks_across_groups_and_documents():
    doc = document("A")
    group = doc.addObject("App::DocumentObjectGroup", "G")
    group.addObject(doc.addObject("Part::Box", "B"))
    doc.recompute()
    wait(500)
    other = App.newDocument("Other")
    other.addObject("Part::Box", "Z")
    other.recompute()
    wait(500)
    App.setActiveDocument("T")
    wait(500)
    tree = tree_at("G")
    tree.currentItem().setExpanded(True)
    mark, toggle = key("tree_mark"), key("tree_expand") + key("tree_collapse")
    for typed, expected in (
        (key("tree_down") + mark, ("B", "B", "MARK")),
        (key("tree_collapse") * 2, ("B", "G", "MARK")),
        (toggle, ("B", "G", "MARK")),
        (mark, ("BG", "G", "MARK")),
        (key("tree_last") + key("tree_expand") * 2, ("BG", "Z", "MARK")),
    ):
        keys(typed, 100)
        wait(200)
        equal((typed, marks()), (typed, expected))
    keys(mark, 600)  # another document: new marks
    equal((App.ActiveDocument.Name, focus()), ("Other", "TreeWidget"))
    equal((marks(), [i.text(0) for i in tree.selectedItems()]), (("Z", "Z", "MARK"), ["Z"]))


def test_tree_marks_show_the_cursor():
    document("A", "B", "C")
    tree = tree_at("A")

    def framed():
        """The items with a frame in the accent colour."""
        found, width = [], tree.viewport().width()
        for label in "ABC":
            rect = tree.visualItemRect(tree.findItems(label, MATCH)[-1])
            spot = tree.viewport().mapTo(main, QtCore.QPoint(0, rect.top()))
            image = main.grab(QtCore.QRect(spot, QtCore.QSize(width, 2))).toImage()
            row = [image.pixelColor(x, 0).name() for x in range(image.width())]
            if row.count(vimui.accent().name()) > len(row) * 0.9:
                found.append(label)
        return found

    keys(key("tree_mark") + key("tree_down"), 200)
    equal((marks(), framed()), (("A", "B", "MARK"), ["B"]))
    keys(key("tree_down"), 200)
    equal((marks(), framed()), (("A", "C", "MARK"), ["C"]))
    keys(key("tree_unmark"), 200)
    equal((marks(), framed()), (("C", "C", "NORMAL"), []))


def test_tree_marks_in_a_sketch():
    pad_document()
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    view_3d().setFocus()
    vimnav.move_focus(view_3d(), "h")
    if focus() != "TreeWidget":
        keys(key("window_up"), 100)
    keys(key("tree_first") + key("tree_down"), 60)
    first = current_item()
    keys(key("tree_mark") + key("tree_down") * 2 + key("tree_mark"), 60)
    wait(400)
    equal((len(selected()), focus(), vimui._label.text()), (2, "TreeWidget", "MARK"))
    keys(key("tree_unmark"), 200)
    equal((vimnav.is_editing(), vimui._label.text()), (True, "NORMAL"))
    keys(key("tree_first") + key("tree_down"), 60)
    equal((current_item(), focus()), (first, "TreeWidget"))


def test_toggle_visibility():
    doc = document("A")
    tree_at("A")
    before = doc.A.ViewObject.Visibility
    if keys_module.active.leader == (" ",):
        keys(key("toggle_visibility"), 200)
    else:
        wait(400)  # FreeCAD enables its command a moment after the selection
        keys(" ", 200)  # FreeCAD's own key
    equal(doc.A.ViewObject.Visibility, not before)


def test_panels_and_focus_ring():
    document("A")
    tree_at("A")
    keys("^j")
    equal(focus(), "PropertyEditor")
    keys("^k")
    equal(focus(), "TreeWidget")
    keys("^l", 200)
    equal(focus(), "View3DInventorViewer")
    view = view_3d()
    corner = view.mapTo(main, QtCore.QPoint(view.width() // 2, view.height() - 1))
    equal(main.grab().toImage().pixelColor(corner).name(), vimui.accent().name())
    vimcmd.execute("set noring")
    wait(150)
    equal(vimnav._filter.ring.visible(), False)
    vimcmd.execute("set ring")


def test_sketch_keeps_its_letters():
    Gui.activateWorkbench("SketcherWorkbench")
    doc = document()
    sketch = doc.addObject("Sketcher::SketchObject", "S")
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(10, 3, 0)), False)
    doc.recompute()
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    view_3d().setFocus()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("T", "S", "Edge1")
    wait(200)
    keys("h", 400)
    equal([c.Type for c in sketch.Constraints], ["Horizontal"])
    keys(key("documents"), 200)  # the leader works here, too
    equal(dialog().windowTitle(), "Open documents")
    dialog().close()
    equal(Gui.ActiveDocument.getInEdit() is not None, True)


def test_find_file():
    os.makedirs(FOLDER + "/sub")
    doc = document("A")
    doc.saveCopy(FOLDER + "/sub/motor_bracket.FCStd")
    doc.saveCopy(FOLDER + "/gear.FCStd")
    os.chdir(FOLDER)
    view_3d().setFocus()
    keys(key("find_files"))
    wait(500)
    keys("mobr")
    equal(
        [dialog().results.item(i).text() for i in range(dialog().results.count())],
        ["sub/motor_bracket.FCStd"],
    )
    keys("\r")
    wait(900)
    equal(App.ActiveDocument.Label, "motor_bracket")


DXF = """0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC
0\nSECTION\n2\nENTITIES
0\nLINE\n8\n0\n10\n0.0\n20\n0.0\n30\n0.0\n11\n10.0\n21\n5.0\n31\n0.0
0\nENDSEC\n0\nEOF\n"""


def check_opens(suffix, write):
    """The file search opens this type: a document, its 3D view and no dialog."""
    path = os.path.join(FOLDER, "part_%s.%s" % (suffix, suffix))
    write(path)
    box = document("Box")
    before, dialogs = set(App.listDocuments()), []

    def close_dialogs():  # it would block FreeCAD, and this test
        w = app.activeModalWidget()
        if w is not None:
            texts = [t.text()[:200] for t in w.findChildren(QtGui.QLabel)]
            dialogs.append((w.metaObject().className(), w.windowTitle(), texts))
            w.close()

    timer = QtCore.QTimer()
    timer.timeout.connect(close_dialogs)
    timer.start(200)
    vimpick.open_file(path)
    wait(900)
    timer.stop()
    equal(dialogs, [])
    equal(app.overrideCursor(), None)
    new = [App.getDocument(n) for n in App.listDocuments() if n not in before]
    equal((len(new), App.ActiveDocument is box), (1, False))
    equal((App.ActiveDocument, len(new[0].Objects) > 0), (new[0], True))
    equal(isinstance(app.focusWidget(), QtGui.QGraphicsView), True)
    w = app.focusWidget()
    while not isinstance(w, QtGui.QMdiSubWindow):
        w = w.parentWidget()
    equal(w.windowTitle().split(" : ")[0], new[0].Label)


def write_shape(path):
    Part.makeBox(10, 20, 30).exportBrep(path)


def write_iges(path):
    Part.makeBox(10, 20, 30).exportIges(path)


def write_step(path):
    Part.makeBox(10, 20, 30).exportStep(path)


def write_mesh(path):
    import MeshPart

    MeshPart.meshFromShape(Shape=Part.makeBox(10, 20, 30), LinearDeflection=1).write(path)


def write_dxf(path):
    with open(path, "w") as f:
        f.write(DXF)


def test_open_step():
    check_opens("step", write_step)


def test_open_iges():
    check_opens("iges", write_iges)
    check_opens("igs", write_iges)


def test_open_brep():
    check_opens("brep", write_shape)
    check_opens("brp", write_shape)


def test_open_stl():
    check_opens("stl", write_mesh)


def test_open_3mf():
    check_opens("3mf", write_mesh)


def test_open_obj():
    check_opens("obj", write_mesh)


def test_open_dxf():
    draft = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft")
    check_opens("dxf", write_dxf)
    equal(draft.GetBool("dxfShowDialog", True), True)  # the user's setting is untouched


def test_write_and_quit():
    doc = document("A")
    path = FOLDER + "/saved.FCStd"
    vimcmd.execute("sav " + path)
    equal((os.path.isfile(path), Gui.ActiveDocument.Modified), (True, False))
    doc.A.Length = 33
    view_3d().setFocus()
    keys(":w\r", 150)
    equal(Gui.ActiveDocument.Modified, False)
    doc.A.Length = 44
    vimcmd.execute("q!")
    wait(200)
    equal(list(App.listDocuments()), [])
    again = App.openDocument(path)
    equal(again.A.Length.Value, 33.0)


def test_substitute():
    doc = document("Old1", "Old2")
    vimcmd.execute("%s/Old/New/")
    equal([o.Label for o in doc.Objects], ["New1", "New2"])
    doc.undo()
    equal([o.Label for o in doc.Objects], ["Old1", "Old2"])


def test_spreadsheet():
    doc = document()
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    doc.recompute()
    Gui.ActiveDocument.setEdit("Sheet")
    wait(800)
    keys("ia .b\r", 150)
    equal(sheet.getContents("A1").strip("'"), "a .b")


def test_macro_slot():
    doc = document()
    vimcmd.execute('macro 2 py doc.addObject("Part::Box", "FromSlot")')
    equal(vimmacro.title("2")[:3], ":py")
    view_3d().setFocus()
    keys(key("macro_run_2"), 100)
    wait(200)
    equal(doc.getObject("FromSlot") is not None, True)


def sheet_cells(**cells):
    doc = document()
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    for cell, value in cells.items():
        sheet.set(cell, value)
    doc.recompute()
    Gui.ActiveDocument.setEdit("Sheet")
    wait(800)
    return sheet


def current_cell():
    index = vimsheet.table_of(app.focusWidget()).currentIndex()
    return "%s%d" % (chr(65 + index.column()), index.row() + 1)


def test_spreadsheet_moves_with_counts():
    sheet_cells(A1="1", C1="3", A5="5")
    for typed, cell in (
        ("gg", "A1"),
        ("G", "A5"),
        ("gg$", "C1"),
        ("0", "A1"),
        ("3G", "A3"),
        ("2gg", "A2"),
        ("2jl", "B4"),
        ("10l", "L4"),  # 0 continues a count
        ("gk", "L3"),  # an unfinished gg is dropped
        ("h", "K3"),
        ("^d", "K13"),
        ("^u", "K3"),
    ):
        keys(typed, 60)
        equal((typed, current_cell()), (typed, cell))


def test_spreadsheet_copy_and_paste():
    sheet = sheet_cells(A1="1", A2="2")
    for typed, cell, value in (
        ("ggyyjjp", "A3", "1"),
        ("ggjddjjp", "A4", "2"),
        ("ggvjyGjp", "A5", "1"),
    ):
        keys(typed, 120)
        equal((typed, sheet.getContents(cell)), (typed, value))


def current_item():
    return app.focusWidget().currentItem().text(0)


def test_tree_first_last_and_delete():
    doc = document("A", "B", "C")
    tree_at("B")
    keys("G")
    equal(current_item(), "C")
    keys("ggllj", 60)
    equal(selected(), ["B"])
    keys(key("tree_cut"), 300)
    equal([o.Name for o in doc.Objects], ["A", "C"])
    keys("u", 300)
    equal(sorted(o.Name for o in doc.Objects), ["A", "B", "C"])


def test_enter_expands_and_collapses_in_the_tree():
    doc = document("A")
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    for name in ("One", "Two"):
        group.addObject(doc.addObject("Part::Box", name))
    doc.recompute()
    wait(500)
    if all(m.name != "tree_toggle" for m in keys_module.active.mappings):
        use_config(None)  # the user's file has another job for Enter
    toggle = key("tree_toggle")
    tree = tree_at("Group")
    item = tree.currentItem()
    item.setExpanded(False)
    for expanded in (True, False, True):
        keys(toggle, 200)
        equal((item.isExpanded(), current_item(), focus()), (expanded, "Group", "TreeWidget"))
    keys(key("tree_rename") + "New\r", 300)
    equal((group.Label, item.isExpanded(), focus()), ("New", True, "TreeWidget"))
    keys(key("tree_down") + toggle, 400)  # nothing to expand, and nothing opens
    equal((current_item(), selected(), focus()), ("One", ["One"], "TreeWidget"))
    equal((Gui.ActiveDocument.getInEdit(), Gui.Control.activeDialog()), (None, False))
    # in visual mode, with the start of the range inside the item that collapses
    keys(key("tree_visual") + key("tree_up", "v") + key("tree_toggle", "v"), 200)
    equal((item.isExpanded(), vimnav._filter.tree.view is tree), (False, True))
    equal(selected(), ["Group"])
    keys(key("tree_up", "v"), 200)
    equal(selected(), ["A", "Group"])


def test_tree_next_match():
    document("Lid", "Gear", "Gear2")
    tree_at("Lid")
    vimnav._filter.tree.query = "gea"
    for typed, item in (("n", "Gear"), ("n", "Gear2"), ("N", "Gear"), ("nn", "Gear")):
        keys(typed, 60)
        equal((typed, current_item()), (typed, item))


def yank(label):
    """Copy an object with the tree's key, and accept FreeCAD's question about what it needs."""
    tree_at(label)
    wait(300)  # FreeCAD enables its commands a moment after the selection

    def accept(left=40):
        if dialog():
            dialog().accept()
        elif left:
            QtCore.QTimer.singleShot(50, lambda: accept(left - 1))

    accept()
    keys(key("tree_copy"), 100)
    wait(2200)


def put(label):
    tree_at(label)
    wait(300)
    keys(key("tree_paste"), 100)
    wait(700)


def names(container):
    return [o.Name for o in container.Group]


def test_paste_next_to_the_selected_object():
    doc = document("A")
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    part = doc.addObject("App::Part", "Part")
    for name in ("One", "Two"):
        group.addObject(doc.addObject("Part::Box", "G" + name))
        part.addObject(doc.addObject("Part::Box", "P" + name))
    doc.recompute()
    yank("A")
    for target, container, expected in (
        ("GOne", group, ["GOne", "A001", "GTwo"]),
        ("Group", group, ["GOne", "GTwo", "A001"]),
        ("POne", part, ["POne", "A001", "PTwo"]),
        ("Part", part, ["POne", "PTwo", "A001"]),
    ):
        steps, before = doc.UndoCount, names(container)
        put(target)
        equal((target, names(container)), (target, expected))
        equal((selected(), current_item(), focus()), (["A001"], "A001", "TreeWidget"))
        equal(doc.UndoCount, steps + 1)
        keys(key("tree_undo"), 400)
        equal((names(container), doc.getObject("A001")), (before, None))
    put("A")  # not in any container
    equal((names(group), names(part)), (["GOne", "GTwo"], ["POne", "PTwo"]))
    equal(selected(), ["A001"])


def test_paste_after_cut():
    doc = document()
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    for name in "ABC":
        group.addObject(doc.addObject("Part::Box", name))
    doc.recompute()
    wait(500)  # until the tree shows them
    tree_at("C")
    wait(300)
    keys(key("tree_cut"), 600)
    equal(names(group), ["A", "B"])
    keys(key("tree_paste"), 800)  # FreeCAD selected B
    equal((names(group), selected()), (["A", "B", "C"], ["C"]))
    tree_at("C")
    wait(300)
    keys(key("tree_cut"), 600)
    put("A")
    equal((names(group), selected()), (["A", "C", "B"], ["C"]))


def body_with_pads(doc, name, *centres):
    body = doc.addObject("PartDesign::Body", name)
    for n, x in enumerate(centres, 1):
        sketch = body.newObject("Sketcher::SketchObject", "%sSketch%d" % (name, n))
        sketch.addGeometry(Part.Circle(App.Vector(x, 0, 0), App.Vector(0, 0, 1), 5))
        pad = body.newObject("PartDesign::Pad", "%sPad%d" % (name, n))
        pad.Profile, pad.Length = sketch, 5
    doc.recompute()
    wait(500)  # until the tree shows them
    return body


def test_paste_in_a_body():
    doc = document()
    body = body_with_pads(doc, "B", 0, 3)
    old = names(body)
    yank("BPad1")
    for target, at, tip in (("BPad1", 2, "BPad2"), ("BPad2", 4, None), ("B", 4, None)):
        steps = doc.UndoCount
        put(target)
        copy = Gui.Selection.getSelection()[0]
        equal((target, copy.TypeId), (target, "PartDesign::Pad"))
        sketch = copy.Profile[0].Name
        equal(sketch in old, False)
        equal((target, names(body)), (target, old[:at] + [sketch, copy.Name] + old[at:]))
        equal((target, body.Tip.Name), (target, tip or copy.Name))
        equal(copy.BaseFeature.Name, old[at - 1])
        equal([o.Name for o in doc.Objects if not o.isValid()], [])
        equal(doc.UndoCount, steps + 1)
        keys(key("tree_undo"), 500)
        equal((names(body), body.Tip.Name), (old, "BPad2"))
        equal(doc.BPad2.BaseFeature.Name, "BPad1")


def test_paste_never_breaks_a_body():
    doc = document()
    body = body_with_pads(doc, "B", 0)
    body_with_pads(doc, "Far", 100)
    body.AllowCompound = False  # so that a second solid is an error
    doc.recompute()
    wait(500)
    yank("FarPad1")
    steps = doc.UndoCount
    put("BPad1")
    equal((names(body), body.Tip.Name), (["BSketch1", "BPad1"], "BPad1"))
    equal(body.isValid() and doc.BPad1.isValid(), True)
    equal(vimpaste._command.failed, True)
    copy = Gui.Selection.getSelection()[0]
    equal((copy.TypeId, copy.getParentGeoFeatureGroup()), ("PartDesign::Pad", None))
    equal(doc.UndoCount, steps + 1)


def test_tree_cut_and_paste():
    doc = document("A", "B")
    tree_at("B")
    keys(key("tree_cut"), 300)
    equal([o.Name for o in doc.Objects], ["A"])
    tree_at("A")
    keys(key("tree_paste"), 500)
    equal([o.Label for o in doc.Objects], ["A", "B"])


def panel(name):
    return main.findChild(QtGui.QDockWidget, name)


def shown(name):
    return vimpanels.seen(panel(name))


def show_panels():
    """The panels as they are after FreeCAD's start."""
    for name in ("Model", "Tasks"):
        if not shown(name):
            vimpanels.show(panel(name))
    for name in ("Python console", "Report view", "Selection view"):
        panel(name).hide()
    wait(400)


PANELS = (
    ("toggle_tasks", "Tasks"),
    ("toggle_python", "Python console"),
    ("toggle_report", "Report view"),
    ("toggle_selection", "Selection view"),
)


def test_toggle_the_model_panel():
    doc = pad_document()
    show_panels()
    try:
        for sketch in (False, True):
            if sketch:
                Gui.ActiveDocument.setEdit(doc.S.Name)
                wait(900)
            view_3d().setFocus()
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection("T", "Pad")
            wait(300)
            for _ in range(2):  # visible, then hidden
                keys(key("toggle_tree"), 60)
                wait(500)
                equal((sketch, shown("Model"), focus()), (sketch, True, "TreeWidget"))
                equal(current_item(), "Pad")
                keys(key("toggle_tree"), 60)
                wait(500)
                equal((sketch, shown("Model")), (sketch, False))
                equal((sketch, focus()), (sketch, "View3DInventorViewer"))
            equal(edited(), "S" if sketch else None)
    finally:
        show_panels()


def test_toggle_each_panel_keeps_the_focus():
    doc = pad_document()
    show_panels()
    try:
        for place in ("view", "tree", "sketch"):
            if place == "sketch":
                Gui.ActiveDocument.setEdit(doc.S.Name)
                wait(900)
            if place == "tree":
                tree_at("Pad")
            else:
                view_3d().setFocus()
                wait(100)
            before = app.focusWidget()
            for action, name in PANELS:
                old = shown(name)
                for expected in (not old, old):
                    keys(key(action), 60)
                    wait(500)
                    equal((place, name, shown(name)), (place, name, expected))
                    equal((place, name, app.focusWidget() is before), (place, name, True))
            equal(edited(), "S" if place == "sketch" else None)
    finally:
        show_panels()


def test_toggle_tasks_while_a_tool_is_open():
    doc = pad_document()
    show_panels()
    try:
        tree_at("Pad")
        keys(key("tree_open"), 900)
        equal(vimpanels.dock_of(app.focusWidget()), panel("Tasks"))
        keys("^a7", 60)
        keys_module.ACTIONS["toggle_tasks"]()  # from the length field
        wait(1500)
        equal((shown("Tasks"), focus(), edited()), (False, "View3DInventorViewer", "Pad"))
        keys(key("toggle_tasks"), 60)
        wait(700)
        equal((shown("Tasks"), focus(), edited()), (True, "View3DInventorViewer", "Pad"))
        close_tool("Ok")
        equal((edited(), doc.Pad.Length.Value), (None, 7))
        # a tool that opens shows the panel again
        keys_module.ACTIONS["toggle_tasks"]()
        wait(500)
        equal(shown("Tasks"), False)
        tree_at("Pad")
        keys(key("tree_open"), 900)
        equal((edited(), shown("Tasks")), ("Pad", True))
        # the tree is hidden when the tool closes: the focus cannot return there
        vimpanels.hide(panel("Model"), vimnav._filter.focus_view)
        wait(300)
        close_tool("Cancel")
        wait(600)
        equal((shown("Model"), focus()), (False, "View3DInventorViewer"))
    finally:
        show_panels()


def test_toggle_panels_tabbed_or_floating():
    document("A")
    show_panels()
    model, report = panel("Model"), panel("Report view")
    try:
        report.show()
        main.tabifyDockWidget(model, report)
        report.raise_()
        wait(400)
        view_3d().setFocus()
        equal((shown("Model"), shown("Report view")), (False, True))
        Gui.Selection.addSelection("T", "A")
        wait(200)
        keys(key("toggle_tree"), 60)  # behind a tab: to the front
        wait(500)
        equal((shown("Model"), shown("Report view"), focus()), (True, False, "TreeWidget"))
        keys(key("toggle_report"), 60)
        wait(500)
        equal((shown("Model"), shown("Report view")), (False, True))
        equal(focus(), "View3DInventorViewer")
        report.setFloating(True)
        wait(400)
        for expected in (False, True):
            keys(key("toggle_report"), 60)
            wait(500)
            equal((shown("Report view"), focus()), (expected, "View3DInventorViewer"))
    finally:
        report.setFloating(False)
        main.addDockWidget(QtCore.Qt.BottomDockWidgetArea, report)
        show_panels()


def test_toggle_panels_in_overlay_mode():
    document("A")
    show_panels()
    try:
        for _ in range(3):
            if vimpanels.in_overlay(panel("Model")):
                break
            Gui.runCommand("Std_DockOverlayAll", 0)
            wait(1200)
        equal(vimpanels.in_overlay(panel("Model")), True)
        view_3d().setFocus()
        wait(100)
        for action, name in PANELS:
            old = shown(name)
            for expected in (not old, old):
                keys(key(action), 60)
                wait(900)
                equal((name, shown(name)), (name, expected))
                equal((name, focus()), (name, "View3DInventorViewer"))
        Gui.Selection.addSelection("T", "A")
        wait(200)
        keys(key("toggle_tree"), 60)
        wait(900)
        equal((shown("Model"), focus()), (True, "TreeWidget"))
        keys(key("toggle_tree"), 60)
        wait(900)
        equal((shown("Model"), focus()), (False, "View3DInventorViewer"))
        keys(key("toggle_tree"), 60)
        wait(900)
        equal((shown("Model"), focus()), (True, "TreeWidget"))
        # folded by FreeCAD's own menu, next to another panel
        if not shown("Selection view"):
            keys(key("toggle_selection"), 60)
            wait(900)
        view_3d().setFocus()
        panel("Model").toggleViewAction().trigger()
        wait(900)
        equal(shown("Model"), False)
        keys(key("toggle_tree"), 60)
        wait(900)
        equal((shown("Model"), focus()), (True, "TreeWidget"))
    finally:
        if vimpanels.in_overlay(panel("Model")):
            Gui.runCommand("Std_DockOverlayAll", 0)
            wait(1200)
        show_panels()


def close_next_dialog(tries=100):
    """Close the next dialog a moment after it opened, however long that takes."""

    def look(left):
        if dialog():
            QtCore.QTimer.singleShot(100, lambda: dialog() and dialog().reject())
        elif left:
            QtCore.QTimer.singleShot(50, lambda: look(left - 1))

    look(tries)


def give_up(name, seconds=120):
    """End FreeCAD if a test waits for a dialog that nobody closes."""

    def stop():
        w = dialog()
        stack = "".join(traceback.format_stack())
        finish({name: "Stuck. Open dialog: %s\n%s" % (w and w.windowTitle(), stack)})

    timer = QtCore.QTimer(app)
    timer.setSingleShot(True)
    timer.timeout.connect(stop)
    timer.start(seconds * 1000)
    return timer


def test_focus_returns_after_a_dialog():
    doc = document("A", "B")
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    doc.recompute()
    for view in ("3D view", "spreadsheet"):
        if view == "spreadsheet":
            Gui.ActiveDocument.setEdit(sheet.Name)
            wait(800)
        for panel in ("TreeWidget", "PropertyEditor"):
            for name, act in (
                ("search", lambda: keys(key("commands"), 100)),
                ("help", lambda: vimcmd.execute("help")),
                ("question", lambda: vimcmd.execute("bd T")),
                ("FreeCAD's dialog", lambda: Gui.runCommand("Std_DlgParameter")),
            ):
                tree_at("A")
                if panel == "PropertyEditor":
                    keys("^j", 60)
                start = app.focusWidget()
                close_next_dialog()
                act()
                wait(900)
                equal((view, name, focus()), (view, name, panel))
                equal(app.focusWidget() is start, True)


def test_focus_returns_if_the_window_still_counts_as_active():
    """In some sessions, Qt says so while the dialog has the focus already."""
    document("A")
    tree_at("A")
    main.isActiveWindow = lambda: True
    try:
        close_next_dialog()
        keys(key("commands"), 100)
        wait(900)
    finally:
        del main.isActiveWindow
    equal(focus(), "TreeWidget")


def test_dialog_that_changes_the_document_keeps_the_new_focus():
    document("A")
    other = App.newDocument("Other")
    wait(200)
    App.setActiveDocument("T")
    tree_at("A")
    keys(key("documents") + "Other\r", 60)
    wait(400)
    equal((App.ActiveDocument.Name, focus()), (other.Name, "View3DInventorViewer"))


def test_tree_search():
    document("Lid", "Gear", "Gear2")
    tree_at("Lid")
    keys("/gear2\r", 60)
    equal((focus(), selected()), ("TreeWidget", ["Gear2"]))
    keys("/lid", 60)
    equal((focus(), selected()), ("SearchField", ["Lid"]))
    keys("\x1b", 60)
    equal((focus(), selected()), ("TreeWidget", ["Gear2"]))


def test_tree_search_colours_the_matching_letters():
    doc = document("Lid", "HHH", "HHHH")
    long = "Gg" + 50 * "H"  # too long for the panel
    doc.addObject("Part::Box", long)
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    group.addObject(doc.HHHH)
    wait(300)
    tree = tree_at("Lid")
    old = tree.font()
    font = QtGui.QFont(old)  # not the application's, and without coloured edges
    font.setPixelSize(16)
    font.setStyleStrategy(QtGui.QFont.NoAntialias)
    tree.setFont(font)

    def item(label):
        match = QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive
        return tree.findItems(label, match)[-1]

    used = set()  # colours of matching letters

    def ink(label):
        """The pixels of an item that are not background, and the matching letters."""
        rect = tree.visualItemRect(item(label)).adjusted(48, 1, -2, -1)
        start = tree.viewport().mapTo(main, rect.topLeft())
        image = main.grab(QtCore.QRect(start, rect.size())).toImage()
        spots = [(x, y) for x in range(image.width()) for y in range(image.height())]
        colours = {spot: image.pixelColor(*spot).getRgb()[:3] for spot in spots}
        back = max(set(colours.values()), key=list(colours.values()).count)
        for matches in tree.findChildren(vimtree.Matches):
            used.update(c.getRgb()[:3] for c in matches.colours.values())
        near = [
            s for s in spots for c in used if max(abs(a - b) for a, b in zip(colours[s], c)) < 30
        ]
        return {s for s in spots if colours[s] != back}, near

    equal(ink("HHH")[1], [])
    keys("/hh", 100)
    equal((focus(), selected()), ("SearchField", ["HHH"]))
    equal((bool(ink("HHH")[1]), ink("Lid")[1]), (True, []))
    item("Group").setExpanded(True)  # the search is still open
    wait(100)
    equal(bool(ink("HHHH")[1]), True)
    before = [ink(label)[0] for label in ("HHHH", long)]
    keys("\x1b", 100)
    for label, was in zip(("HHHH", long), before):
        now, near = ink(label)  # the coloured letters lie exactly on the tree's own
        equal((label, near, len(was ^ now) <= len(now) // 10), (label, [], True))
    keys("/hh\r", 100)
    equal((focus(), ink("HHH")[1], ink("HHHH")[1]), ("TreeWidget", [], []))
    tree.setFont(old)


def test_key_box_is_as_tall_as_its_rows():
    def height(rows):
        vimui.which_key([("a", "extrude")] * rows)
        return vimui._toast.height()

    row = height(5) - height(4)
    equal((row > 0, height(2) - height(1)), (True, row))
    vimui.hide_box()


def test_shift_does_not_extend_the_selection():
    document("Gear", "Lid", "Gear2")
    tree_at("Gear")
    keys("G", 60)
    equal(selected(), ["Gear2"])
    vimnav._filter.tree.query = "gear"
    keys("N", 60)
    equal(selected(), ["Gear"])


def test_spreadsheet_empties_cells():
    sheet = sheet_cells(A1="1", A2="2", A3="3", A4="4")
    sheet.setAlias("A3", "width")
    sheet.setStyle("A3", "bold")
    sheet.setBackground("A3", (1.0, 0.0, 0.0))
    sheet.setAlignment("A3", "right")
    for typed, left in (
        ("ggdd", ["", "2", "3", "4"]),
        ("ggjx", ["", "", "3", "4"]),
        ("3Gcc7\r", ["", "", "7", "4"]),
        ("4Gs8\r", ["", "", "7", "8"]),
        ("4Gs9\x1b\x1b", ["", "", "7", "8"]),  # cancelling keeps the value
        ("ggVGd", ["", "", "", ""]),
        ("u", ["", "", "7", "8"]),
    ):
        keys(typed, 120)
        cells = [sheet.getContents("A%d" % n) for n in (1, 2, 3, 4)]
        equal((typed, cells), (typed, left))
    keys("3Gdd", 120)  # an emptied cell keeps its name and format
    equal(sheet.getContents("A3"), "")
    equal(
        (sheet.getAlias("A3"), sheet.getStyle("A3"), sheet.getBackground("A3")[:3]),
        ("width", {"bold"}, (1.0, 0.0, 0.0)),
    )
    equal("right" in sheet.getAlignment("A3"), True)
    keys("3Gi9\r", 120)
    equal((sheet.getContents("A3"), sheet.width), ("9", 9))


def search(action, query, enter="\r"):
    """Search for something and press Enter (or \\n: Shift+Enter)."""
    keys(key(action), 100)
    for _ in range(60):
        if dialog():
            break
        wait(50)
    keys(query, 30)
    keys(enter, 100)
    wait(1200)


def status():
    return main.statusBar().currentMessage()


def edited():
    e = Gui.ActiveDocument.getInEdit()
    return e and e.Object.Name


def test_search_opens_or_reveals_an_object():
    doc = pad_document()
    doc.addObject("Spreadsheet::Sheet", "Sheet")
    doc.addObject("App::FeaturePython", "Plain")
    doc.recompute()
    wait(300)
    view_3d().setFocus()
    search("objects", "Pad", "\n")
    equal((edited(), selected(), focus()), (None, ["Pad"], "TreeWidget"))
    view_3d().setFocus()
    search("objects", "Pad")
    equal((edited(), Gui.Control.activeDialog()), ("Pad", True))
    keys("^a7", 60)
    vimnav.leave_editing()
    wait(600)
    equal((edited(), doc.Pad.Length.Value), (None, 10))  # Cancel undoes it
    search("objects_everywhere", "S")
    equal(edited(), "S")
    Gui.ActiveDocument.resetEdit()
    wait(600)
    search("objects", "Plain")  # cannot be opened: shown in the tree
    equal((vimnav.tool_open(), selected(), focus()), (False, ["Plain"], "TreeWidget"))
    search("objects", "Sheet")
    tab = vimnav._filter.view_state()[0].widget()
    equal(tab.metaObject().className(), "SpreadsheetGui::SheetView")


def test_search_opens_an_object_while_another_is_open():
    doc = pad_document()
    for w in ("view", "tree"):
        tree_at("S")
        keys(key("tree_open"), 900)
        points = len(doc.S.Geometry)
        doc.S.addGeometry(Part.Point(App.Vector(points, 1, 0)), False)
        if w == "view":
            view_3d().setFocus()
            vimpick.pick_object("Pad")
            wait(300)
            keys("\r", 1500)
        else:
            tree_at("Other")
            vimnav._filter.explicit = app.focusWidget()
            search("objects", "Pad")
        equal((w, edited(), len(doc.S.Geometry)), (w, "Pad", points + 1))
        # now a tool is open: it is cancelled, or stays
        keys("^a7", 60)
        vimui.set_option("autocancel", False)
        vimpick.open_object(("T", "S"))
        wait(900)
        equal((edited(), "finish it first" in status()), ("Pad", True))
        vimui.set_option("autocancel", True)
        vimpick.open_object(("T", "S"))
        wait(1200)
        equal((edited(), doc.Pad.Length.Value), ("S", 10))
        equal("Pad was cancelled" in status(), True)
        Gui.ActiveDocument.resetEdit()
        wait(700)


def test_search_opens_an_object_without_the_tree():
    doc = pad_document()
    panel = vimpick.tree_view()
    while not isinstance(panel, QtGui.QDockWidget):
        panel = panel.parentWidget()
    panel.hide()
    try:
        wait(200)
        vimpick.open_object(("T", "Pad"))
        wait(900)
        equal(edited(), "Pad")
        doc.Pad.Length = 7
        close_tool("Cancel")
        equal((edited(), doc.Pad.Length.Value), (None, 10))
    finally:
        panel.show()
        wait(200)


def start_tool(name, ms=1500):
    """Type a tool's key. Loading its workbench can take seconds, so load it before."""
    workbench = keys_module.TOOLS[name].workbench
    if workbench and workbench not in LOADED:
        before = Gui.activeWorkbench().name()
        for w in (workbench, before):
            Gui.activateWorkbench(w)
            wait(300)
        LOADED.add(workbench)
    keys(key(name), 60)
    wait(ms)


LOADED = set()


def open_profile():
    """The sketch that the open pad or pocket uses."""
    editing = Gui.ActiveDocument.getInEdit()
    return editing and (editing.Object.TypeId, editing.Object.Profile[0].Name)


def test_every_tool_exists():
    document()
    for name, tool in keys_module.TOOLS.items():
        if tool.workbench and Gui.activeWorkbench().name() != tool.workbench:
            Gui.activateWorkbench(tool.workbench)
        equal((name, tool.command in Gui.listCommands()), (name, True))


def test_tool_starts_from_another_workbench():
    doc = pad_document()
    doc.removeObject("Pad")
    doc.recompute()
    Gui.activateWorkbench("PartWorkbench")
    Gui.Selection.addSelection(doc.S)
    view_3d().setFocus()
    wait(300)
    start_tool("partdesign_pad")
    equal(open_profile(), ("PartDesign::Pad", "S"))
    equal(Gui.activeWorkbench().name(), "PartDesignWorkbench")
    vimnav.leave_editing()
    wait(700)
    view_3d().setFocus()
    start_tool("partdesign_add_wedge")  # the last entry of a menu
    equal(edited() and Gui.ActiveDocument.getInEdit().Object.TypeId, "PartDesign::AdditiveWedge")


def test_enter_in_a_list_that_closes():
    """The new sketch closes the list of planes while the key is still pressed."""
    Gui.activateWorkbench("PartDesignWorkbench")
    doc = document()
    body = doc.addObject("PartDesign::Body", "Body")
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
    report = panel("Report view").findChild(QtGui.QTextEdit)
    report.clear()
    view_3d().setFocus()
    start_tool("partdesign_sketch")
    planes = next(w for w in main.findChildren(QtGui.QListWidget) if w.isVisible() and w.count())
    planes.setFocus()
    vimnav.allow_keys(vimtasks.panel_of(planes))
    planes.setCurrentRow(0)
    keys(key("list_choose"), 1500)
    equal(edited(), "Sketch")
    equal([line for line in report.toPlainText().splitlines() if "Error" in line], [])


def test_tool_uses_the_open_sketch():
    doc = pad_document()
    doc.removeObject("Pad")
    other = doc.Body.newObject("Sketcher::SketchObject", "Second")
    other.addGeometry(Part.Circle(App.Vector(), App.Vector(0, 0, 1), 3), False)
    doc.recompute()
    wait(300)
    tree_at("S")
    keys(key("tree_open"), 900)
    equal(edited(), "S")
    points = len(doc.S.Geometry)
    doc.S.addGeometry(Part.Point(App.Vector(3, 1, 0)), False)
    view_3d().setFocus()
    start_tool("view_top")  # needs no room
    equal(edited(), "S")
    start_tool("partdesign_pad")
    equal((open_profile(), len(doc.S.Geometry)), (("PartDesign::Pad", "S"), points + 1))
    # another open tool is cancelled, or stays
    vimui.set_option("autocancel", False)
    view_3d().setFocus()
    start_tool("partdesign_pocket")
    equal((open_profile()[0], "finish it first" in status()), ("PartDesign::Pad", True))
    vimui.set_option("autocancel", True)
    view_3d().setFocus()
    start_tool("partdesign_sketch")
    equal(("Pad" in [o.Name for o in doc.Objects], vimnav.tool_open()), (False, True))


def test_tool_says_what_it_needs():
    doc = document("A", "B")
    view_3d().setFocus()
    start_tool("part_cut")
    equal(status(), "Cut needs two selected shapes")
    start_tool("techdraw_view")
    equal(status(), "View needs a drawing page")
    for box in (doc.A, doc.B):
        Gui.Selection.addSelection(box)
    wait(300)
    start_tool("part_cut")
    equal([o.TypeId for o in doc.Objects][-1], "Part::Cut")
    tool = keys_module.TOOLS["part_cut"]
    vimnav.start_tool(tool._replace(command="Part_Gone"))
    wait(200)
    equal(status(), "Cut: this FreeCAD has no Part_Gone")
    vimnav.start_tool(tool._replace(workbench="GoneWorkbench"))
    equal(status(), "Cut: this FreeCAD has no GoneWorkbench")


def test_assembly_tools_keep_the_assembly_active():
    def active():
        provider = Gui.ActiveDocument.getInEdit()
        return provider and doc.findObjects("Assembly::AssemblyObject")[0].Name

    doc = document()
    view_3d().setFocus()
    start_tool("assembly_fixed")
    equal(status(), "Fixed joint needs an active assembly with a grounded part")
    start_tool("assembly_new")
    assembly = active()
    equal(assembly, doc.findObjects("Assembly::AssemblyObject")[0].Name)
    view_3d().setFocus()
    start_tool("assembly_insert")
    equal((active(), Gui.Control.activeDialog()), (assembly, True))
    view_3d().setFocus()
    start_tool("assembly_insert")  # again: the first one is cancelled
    equal((active(), Gui.Control.activeDialog()), (assembly, True))
    for _ in range(2):  # the panel, then the assembly: closing the document would not
        vimnav.leave_editing()
        wait(500)
    equal(vimnav.tool_open(), False)


def test_many_next_keys_fit():
    document()
    view_3d().setFocus()
    typed = key("techdraw_page")
    keys(typed[:-1], 60)
    box = vimui._toast
    equal("projection group" in box.text() and "TechDraw:" not in box.text(), True)
    equal((box.x() >= 0, box.y() >= 0, box.height() < main.height() / 2), (True, True, True))
    keys("\x1b")
    equal(shown_error(), "")


def formula_document():
    """Constraints: 1 geometric, 2 named with a formula, 3 with a formula, 4 a number."""
    doc = pad_document()
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    sheet.set("A1", "20")
    sheet.setAlias("A1", "width")
    sheet.set("C12", "=A1 / 4")
    doc.recompute()
    doc.S.addConstraint(
        [
            Sketcher.Constraint("Horizontal", 0),
            Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10),
            Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 10),
            Sketcher.Constraint("DistanceX", 2, 2, 2, 1, 10),
        ]
    )
    doc.S.renameConstraint(1, "side")
    doc.S.setExpression("Constraints[2]", "Sheet.width / 2")
    doc.Pad.setExpression("Length", "Sheet.width / 5")
    doc.Other.setExpression("Placement.Base.z", "Sheet.width")
    doc.recompute()
    wait(300)
    return doc


def found_rows(action):
    """The rows of a search, which is then left with Esc."""
    keys(key(action), 100)
    for _ in range(60):
        if dialog():
            break
        wait(50)
    rows = [(text, extra) for text, extra, _value in dialog().rows]
    while dialog():
        keys("\x1b", 60)
    wait(300)
    return rows


def selected_parts():
    return [(s.ObjectName, s.SubElementNames) for s in Gui.Selection.getSelectionEx()]


def test_search_formulas_in_a_sketch():
    doc = formula_document()
    keys(key("formulas_sketch"), 200)
    equal((dialog(), "select a sketch" in shown_error() + status()), (None, True))
    rows = [
        ("side\t\t", "10.00 mm"),
        ("Constraint3\tSheet.width / 2\t", "10.00 mm"),
        ("Constraint4\t\t", "10.00 mm"),
    ]
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    view_3d().setFocus()
    Gui.Selection.addSelection("T", "S", "Edge2")
    wait(300)  # the focus follows late
    equal(found_rows("formulas_sketch"), rows)
    equal((focus(), selected_parts()), ("View3DInventorViewer", [("S", ("Edge2",))]))
    view = Gui.ActiveDocument.ActiveView
    view.getCameraNode().height.setValue(1)  # how far FreeCAD zooms depends on its version
    wait(100)
    corner = view.getPointOnViewport(App.Vector(10, 5, 0))
    size = view.getSize()
    equal(corner[0] < size[0] and corner[1] < size[1], False)  # out of view at first
    constraints = main.findChild(QtGui.QListWidget, "listWidgetConstraints")
    for query, name, row in (("width / 2", "Constraint3", 2), ("side", "Constraint2", 1)):
        search("formulas_sketch", query)
        equal((edited(), selected_parts()), ("S", [("S", (name,))]))
        equal([constraints.row(i) for i in constraints.selectedItems()], [row])
    corner = view.getPointOnViewport(App.Vector(10, 5, 0))
    equal(0 <= corner[0] < size[0] and 0 <= corner[1] < size[1], True)
    # a constraint in the other virtual space: the view switches, the document stays
    doc.S.setVirtualSpace(2, True)
    wait(200)
    search("formulas_sketch", "width / 2")
    equal(
        (selected_parts(), doc.S.Constraints[2].InVirtualSpace), ([("S", ("Constraint3",))], True)
    )
    equal(constraints.item(2).checkState(), QtCore.Qt.Checked)
    search("formulas", "side")  # the other search stays in the sketch, too
    equal((edited(), selected_parts()), ("S", [("S", ("Constraint2",))]))
    Gui.ActiveDocument.resetEdit()
    wait(600)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.S)
    equal(found_rows("formulas_sketch"), rows)
    equal(selected(), ["S"])
    search("formulas_sketch", "side")
    equal((edited(), selected_parts()), ("S", [("S", ("Constraint2",))]))


def test_search_formulas_in_the_document():
    doc = formula_document()
    view_3d().setFocus()
    equal(
        sorted(found_rows("formulas")),
        sorted(
            [
                ("Placement.Base.z\tSheet.width\tOther", "20"),
                ("Length\tSheet.width / 5\tPad", "4.00 mm"),
                ("Constraint3\tSheet.width / 2\tS", "10.00 mm"),
                ("side\t\tS", "10.00 mm"),
                ("A1 width\t\tSheet", "20"),
                ("C12\tA1 / 4\tSheet", "5"),
            ]
        ),
    )
    equal((focus(), selected()), ("View3DInventorViewer", []))
    search("formulas", "Pad Length", "\n")
    equal((edited(), selected(), focus()), (None, ["Pad"], "TreeWidget"))
    search("formulas", "Pad Length")
    equal((edited(), Gui.Control.activeDialog()), ("Pad", True))
    view_3d().setFocus()
    search("formulas", "width / 2")  # cancels the Pad
    equal((edited(), selected_parts()), ("S", [("S", ("Constraint3",))]))
    points = len(doc.S.Geometry)
    doc.S.addGeometry(Part.Point(App.Vector(1, 1, 0)), False)
    for query, cell in (("A1 / 4", "C12"), ("Sheet A1 width", "A1")):
        search("formulas", query)
        equal((vimnav.tool_open(), current_cell()), (False, cell))
    equal(len(doc.S.Geometry), points + 1)


def copied(action, name, typed="yy"):
    """Copy the path of the row with this name. Says whether the dialog has closed."""
    app.clipboard().setText("before")
    keys(key(action), 100)
    for _ in range(60):
        if dialog():
            break
        wait(50)
    picker = dialog()
    if typed == "yy":  # first, because the letters of jj filter the list for a moment
        keys(key("text_normal", "i", "picker"), 60)
    picker.results.setCurrentRow([row[0].split("\t")[0] for row in picker.rows].index(name))
    if typed == "^\r":
        QtTest.keyClick(picker.prompt, QtCore.Qt.Key_Return, CONTROL)
    else:
        keys(typed, 60)
    wait(150)
    closed = dialog() is None
    while dialog():
        keys("\x1b", 60)
    wait(100)
    return app.clipboard().text(), closed


def test_copy_the_path_of_a_formula():
    doc = document("Other")
    box = doc.addObject("Part::Box", "Box")
    box.setExpression("Placement.Base.x", "3 mm")
    box.setExpression("Length", "4 mm")
    unit = doc.addObject("Part::Box", "mm")  # FreeCAD cannot read this name
    unit.Label = 'my \\ "box"'
    unit.setExpression("Height", "6 mm")
    rival = doc.addObject("Part::Box", "Rival")
    rival.Label = "Box"
    box.Label, rival.Label = "it's a box", "Box"  # the label of one is the name of the other
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    for cell, text in (("A1", "20 mm"), ("B2", "=A1 / 2"), ("C3", "")):
        sheet.set(cell, text)
    sheet.setAlias("A1", "width")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(10, 0, 0)), False)
    sketch.addGeometry(Part.LineSegment(App.Vector(20, 5, 0), App.Vector(31, 12, 0)), False)
    for n, name in enumerate(("level", "Width", "", "my height", "cm")):
        sketch.addConstraint(
            (
                Sketcher.Constraint("Horizontal", 0),
                Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10),
                Sketcher.Constraint("DistanceX", 1, 1, 1, 2, 11),
                Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 7),
                Sketcher.Constraint("DistanceX", 0, 1, 1, 1, 20),
            )[n]
        )
        if name:
            sketch.renameConstraint(n, name)
    values = doc.addObject("App::VarSet", "VarSet")
    values.addProperty("App::PropertyLength", "Depth", "Base")
    values.addProperty("App::PropertyVector", "Offset", "Base")
    values.addProperty("App::PropertyLength", "Twice", "Base")
    values.Depth, values.Offset = 7, App.Vector(1, 2, 3)
    values.setExpression("Twice", "Depth * 2")
    doc.recompute()
    wait(300)
    view_3d().setFocus()
    equal(
        sorted(row for row in found_rows("formulas") if row[0].endswith("VarSet")),
        [
            ("Depth\t\tVarSet", "7.00 mm"),
            ("Offset\t\tVarSet", "Vector (1.0, 2.0, 3.0)"),
            ("Twice\tDepth * 2\tVarSet", "14.00 mm"),
        ],
    )
    for name, text, value in (
        ("Width", "Sketch.Constraints.Width", 10),
        ("my height", "Sketch.Constraints[3]", 7),
        ("cm", "Sketch.Constraints[4]", 20),
        ("Length", "Box.Length", 4),
        ("Placement.Base.x", "Box.Placement.Base.x", 3),
        ("Height", '<<my \\\\ "box">>.Height', 6),
        ("A1 width", "Sheet.width", 20),
        ("B2", "Sheet.B2", 10),
        ("Depth", "VarSet.Depth", 7),
        ("Twice", "VarSet.Twice", 14),
    ):
        equal(copied("formulas", name), (text, True))
        equal((status(), focus()), ("Copied " + text, "View3DInventorViewer"))
        doc.Other.setExpression("Length", text)
        doc.recompute()
        equal((name, round(doc.Other.Length.Value, 6)), (name, value))
        doc.Other.setExpression("Length", None)
    equal(copied("formulas", "Offset", "^\r"), ("VarSet.Offset", True))
    equal(doc.Other.evalExpression("VarSet.Offset"), App.Vector(1, 2, 3))
    equal(copied("formulas", "level"), ("before", False))  # it has no value
    equal("Nothing copied" in status(), True)
    Gui.Selection.addSelection(sketch)
    wait(300)
    equal(copied("formulas_sketch", "Constraint3", "^\r"), ("Sketch.Constraints[2]", True))
    equal(doc.Other.evalExpression("Sketch.Constraints[2]").Value, 11)


def test_copy_only_works_in_the_formula_searches():
    document("A", "B")
    view_3d().setFocus()
    for action, name in (("objects", "A"), ("commands", None), ("documents", "T"), ("keys", None)):
        for typed in ("yy", "^\r"):
            if name is None:
                keys(key(action), 200)
                name = dialog().rows[0][0].split("\t")[0]
                equal("copy" in dialog().info.text(), False)
                keys("\x1b\x1b", 60)
                wait(100)
            equal((action, copied(action, name, typed)), (action, ("before", False)))
    doc = App.ActiveDocument
    values = doc.addObject("App::VarSet", "VarSet")
    for name in ("One", "Two"):
        values.addProperty("App::PropertyLength", name)
    keys(key("formulas") + key("text_normal", "i", "picker"), 200)
    picker = dialog()
    equal("Ctrl+Enter: copy the path" in picker.info.text(), True)
    keys("yj", 60)  # y waits for another y, and any other key does its job
    equal((dialog() is picker, picker.results.currentRow()), (True, 1))
    keys("y" + key("picker_first") + "q", 100)
    equal((dialog(), app.clipboard().text()), (None, "before"))


def test_search_reveals_a_document():
    document("A")
    App.newDocument("Second")
    wait(300)
    view_3d().setFocus()
    search("documents", "T", "\n")
    equal((App.ActiveDocument.Name, focus(), current_item()), ("T", "TreeWidget", "T"))
    vimpick.reveal_file("C:/not/open.FCStd")
    equal("not open" in status(), True)


def shown_document():
    """The active document, and the one whose tab is in front."""
    tab = main.centralWidget().activeSubWindow()
    names = [n for n in App.listDocuments() if n in tab.windowTitle()] if tab else []
    return App.ActiveDocument and App.ActiveDocument.Name, names


def front_view():
    """The 3D view of the tab in front; view_3d() may find one behind it."""
    tab = main.centralWidget().activeSubWindow()
    return next(v for v in tab.findChildren(QtGui.QGraphicsView) if v.isVisible())


def three_documents():
    for name in ("Uno", "Dos", "Tres"):
        doc = App.newDocument(name)
        doc.addObject("Part::Box", name + "Box")
        doc.recompute()
        wait(300)


def test_document_keys_in_the_view():
    following, previous = key("next_document"), key("previous_document")
    three_documents()
    front_view().setFocus()
    for typed, name in (
        (following, "Uno"),
        (following, "Dos"),
        (previous, "Uno"),
        (previous, "Tres"),
        (following * 2, "Dos"),  # without waiting for the first
    ):
        keys(typed)
        wait(500)
        equal((typed, shown_document()), (typed, (name, [name])))
        equal(app.focusWidget() is front_view(), True)


def test_document_keys_in_the_tree():
    following, previous = key("next_document"), key("previous_document")
    three_documents()
    tree_at("TresBox")
    for typed, name in (
        (following, "Uno"),
        (following, "Dos"),
        (previous * 2, "Tres"),
        (key("tree_visual") + following, "Uno"),  # also from visual mode
    ):
        keys(typed)
        wait(500)
        found = shown_document(), focus(), current_item(), vimui._label.text()
        equal((typed, found), (typed, ((name, [name]), "TreeWidget", name, "NORMAL")))
    keys(key("tree_expand") * 2)
    wait(300)
    equal((selected(), shown_document()[0], focus()), (["UnoBox"], "Uno", "TreeWidget"))


def test_document_keys_in_the_properties():
    three_documents()
    tree_at("TresBox")
    keys(key("window_down"), 100)
    equal(focus(), "PropertyEditor")
    keys(key("next_document"))
    wait(500)
    equal((shown_document(), focus()), (("Uno", ["Uno"]), "PropertyEditor"))


def test_document_keys_with_one_or_no_document():
    report = panel("Report view").findChild(QtGui.QTextEdit)
    before = report.toPlainText()
    names = "next_document", "previous_document"
    for name in names:
        main.setFocus()
        keys(key(name))
        wait(300)
        equal("No open documents" in status(), True)
    document("A")
    for name in names:
        front_view().setFocus()
        keys(key(name))
        wait(300)
        equal((App.ActiveDocument.Name, focus()), ("T", "View3DInventorViewer"))
        tree_at("A")
        keys(key(name))
        wait(300)
        equal((selected(), current_item(), focus()), (["A"], "A", "TreeWidget"))
    equal("Traceback" in report.toPlainText()[len(before) :], False)


def test_document_keys_keep_an_open_sketch():
    doc = pad_document()
    other = App.newDocument("Second")
    wait(300)
    App.setActiveDocument("T")
    following, previous = key("next_document"), key("previous_document")
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    doc.S.addGeometry(Part.Point(App.Vector(3, 1, 0)), False)
    points = len(doc.S.Geometry)
    for place in ("view", "tree"):
        front_view().setFocus()
        if place == "tree":
            vimnav.move_focus(front_view(), "h")
            if focus() != "TreeWidget":
                keys(key("window_up"), 100)
        there = focus()
        keys(following)
        wait(700)
        equal((place, shown_document(), focus()), (place, ("Second", ["Second"]), there))
        equal(Gui.getDocument("T").getInEdit().Object.Name, "S")
        keys(previous)
        wait(700)
        equal((place, shown_document(), focus()), (place, ("T", ["T"]), there))
        equal((edited(), len(doc.S.Geometry)), ("S", points))
    keys(key("tree_down"), 100)  # the tree still has its keys
    equal((focus(), current_item() != "T"), ("TreeWidget", True))
    vimnav.leave_editing()
    wait(700)
    equal((edited(), len(doc.S.Geometry), other.Name), (None, points, "Second"))


def test_document_keys_keep_an_open_tool():
    doc = pad_document()
    App.newDocument("Second")
    wait(300)
    App.setActiveDocument("T")
    tree_at("Pad")
    keys(key("tree_open"))  # as the user does, so that Cancel can undo it
    wait(900)
    tasks = panel("Tasks")
    button = next(b for b in tasks.findChildren(QtGui.QAbstractButton) if b.isVisible())
    button.setFocus()
    vimnav._filter.explicit = tasks.widget()
    vimnav._filter.step_document(1)  # leader keys do not start on a button
    wait(700)
    equal(shown_document(), ("Second", ["Second"]))
    w = app.focusWidget()
    equal((w is not None and w.isVisible(), vimnav.takes_text(w)), (True, False))
    vimnav._filter.step_document(-1)
    wait(700)
    equal((shown_document(), edited()), (("T", ["T"]), "Pad"))
    doc.Pad.Length = 7
    vimnav.leave_editing()
    wait(700)
    equal((edited(), doc.Pad.Length.Value), (None, 10))


def test_picker_shows_its_keys():
    document("A")
    vimpick.pick_object()
    wait(100)
    equal("Shift+Enter" in dialog().info.text(), True)
    dialog().close()
    vimpick.pick_command()
    wait(100)
    equal("Shift+Enter" in dialog().info.text(), False)
    dialog().close()


def column_starts(picker, row):
    """Where the columns of a row start, from its pixels."""
    results = picker.results
    rect = results.visualItemRect(results.item(row))
    image = results.viewport().grab(rect).toImage()
    ratio = image.devicePixelRatio()
    back, starts, empty = image.pixelColor(2, image.height() // 2), [], 99
    for x in range(4, image.width() - 4):
        if all(image.pixelColor(x, y) == back for y in range(4, image.height() - 4)):
            empty += 1
        else:
            if empty > 14 * ratio:
                starts.append(round(x / ratio))
            empty = 0
    return starts


def has_colour(picker, row, colour):
    results = picker.results
    image = results.viewport().grab(results.visualItemRect(results.item(row))).toImage()
    return any(
        max(abs(a - b) for a, b in zip(image.pixelColor(x, y).getRgb(), colour.getRgb())) < 12
        for x in range(image.width())
        for y in range(image.height())
    )


def test_picker_columns_line_up():
    document("H", "H_long_name_of_a_box", "Hq")
    vimpick.pick_object_everywhere()
    wait(200)
    picker = dialog()
    try:
        starts = [column_starts(picker, row) for row in (1, 2)]
        equal([len(s) for s in starts], [2, 2])
        equal(abs(starts[0][1] - starts[1][1]) <= 1, True)
        picker.prompt.setText("hq")
        wait(100)
        equal(picker.results.count(), 1)
        equal(abs(column_starts(picker, 0)[1] - starts[0][1]) <= 1, True)
    finally:
        picker.close()


def test_picker_colours_the_matching_letters():
    document("HHH", "HHHH")
    for sheet in ("", "QMainWindow QListView { background: #ffffff; color: #202020 }"):
        old = app.styleSheet()
        app.setStyleSheet(old + sheet)
        vimpick.pick_object()
        wait(200)
        picker = dialog()
        font = picker.results.font()  # thin letters may be all smoothed edges
        font.setPixelSize(28)
        font.setBold(True)
        picker.results.setFont(font)
        try:
            if sheet:  # the text colours depend on it
                equal(picker.table.back.name(), "#ffffff")
            for query, found in (("", False), ("hh", True)):
                picker.prompt.setText(query)
                wait(100)
                colours = picker.table.colours
                equal({k[0] for k in colours}, {True, False})
                for selected, *rest in list(colours):
                    match = colours[(selected, *rest)][2]
                    equal((query, has_colour(picker, 0 if selected else 1, match)), (query, found))
        finally:
            picker.close()
            app.setStyleSheet(old)
            wait(100)


def back_and_contrast(w, rect):
    """The background colour of a part of a widget, and the contrast of the text on it."""
    start = w.mapTo(main, rect.topLeft())
    image = main.grab(QtCore.QRect(start, rect.size())).toImage()
    pixels = [
        image.pixelColor(x, y).getRgb()[:3]
        for x in range(image.width())
        for y in range(image.height())
    ]
    back = max(set(pixels), key=pixels.count)
    share = [tuple(c / 255 for c in rgb) for rgb in set(pixels) | {back}]
    most = max(table.contrast(rgb, [c / 255 for c in back]) for rgb in share)
    return QtGui.QColor(*back).name(), most


def test_markers_are_readable_in_light_and_dark_themes():
    old, accent = app.styleSheet(), vimui.settings().GetString("Accent")
    doc = document("HHH", "HHHH")
    try:
        for base, text, colour in (
            ("#1e1e2e", "#cdd6f4", "#cba6f7"),  # Catppuccin Mocha
            ("#eff1f5", "#4c4f69", "#8839ef"),  # Catppuccin Latte
        ):
            app.setStyleSheet(
                "QWidget {background-color: %s; color: %s} QTreeView::item:selected,"
                " QLineEdit {background: %s; color: %s; selection-background-color: %s}"
                % (base, text, colour, base, colour)
            )
            vimcmd.execute("set accent=" + colour)
            tree = tree_at("HHH")
            keys("vj", 200)  # the cursor lies over the text of the item
            rect = tree.visualItemRect(tree.currentItem()).adjusted(48, 3, -4, -3)
            contrast = back_and_contrast(tree.viewport(), rect)[1]
            equal((colour, contrast, contrast >= 4), (colour, contrast, True))
            keys("\x1b", 60)
            keys(key("tree_rename") + key("text_normal", "i", "text"), 100)
            field = app.focusWidget()
            inside = field.rect().adjusted(4, 4, -4, -4)
            back, contrast = back_and_contrast(field, inside)
            equal((back, contrast, contrast >= 4.5), (colour, contrast, True))
            keys("v0", 100)  # the selection must stand out from the field
            inside.setWidth(field.fontMetrics().horizontalAdvance("HHHH") - 4)
            back, contrast = back_and_contrast(field, inside)
            equal((back != colour, contrast >= 4.5), (True, True))
            keys("\x1b\x1b", 100)
            equal((focus(), doc.HHHH.Label), ("TreeWidget", "HHHH"))
    finally:
        app.setStyleSheet(old)
        vimui.set_option("accent", accent)
        wait(100)


def test_theme_accent_is_readable():
    """A theme may have a pale accent, or leave the one of the theme before it."""
    old, theme = app.styleSheet(), App.ParamGet("User parameter:BaseApp/Preferences/Themes")
    accent, own = theme.GetUnsigned("ThemeAccentColor1", 0), vimui.option("accent")
    vimui.set_option("accent", "")
    theme.SetUnsigned("ThemeAccentColor1", 0x4AA5FFFF)  # FreeCAD's own
    document("Lid")
    try:
        for back, text, chosen in (
            ("#1e1e2e", "#cdd6f4", "#1e1e2e"),  # Catppuccin Mocha
            ("#eff1f5", "#4c4f69", "#eff1f5"),  # Catppuccin Latte
            ("#f0f0f0", "#000000", "#8cc3f9"),  # FreeCAD Light
        ):
            app.setStyleSheet(
                "QWidget {background-color: %s; color: %s}"
                " QListView::item:selected {background-color: %s; color: %s}"
                % (back, text, chosen, text)
            )
            wait(100)
            tree_at("Lid")
            wait(200)
            tree = app.focusWidget()
            corner = tree.mapTo(main, QtCore.QPoint(tree.width() // 2, tree.height() - 1))
            ring = main.grab().toImage().pixelColor(corner)
            equal(ring.name(), vimui.accent().name())
            ratio = table.contrast(ring.getRgbF()[:3], QtGui.QColor(back).getRgbF()[:3])
            equal((back, ratio, ratio >= 4.49), (back, ratio, True))
            vimpick.pick_object()
            wait(200)
            picker = dialog()
            picker.prompt.setText("li")
            wait(100)
            behind = QtGui.QColor(chosen).getRgbF()[:3]
            (colours,) = picker.table.colours.values()
            ratios = [table.contrast(c.getRgbF()[:3], behind) for c in colours]
            picker.close()
            equal((chosen, ratios, min(ratios) >= 4.49), (chosen, ratios, True))
    finally:
        app.setStyleSheet(old)
        theme.SetUnsigned("ThemeAccentColor1", accent)
        vimui.set_option("accent", own)
        wait(100)


def test_picker_keys():
    document("A", "B", "C")
    view_3d().setFocus()
    keys(key("objects"), 150)
    results = dialog().results
    row = results.currentRow
    keys("^n^n")
    equal(row(), 2)
    keys("^p")
    equal(row(), 1)
    normal = key("text_normal", "i", "picker")
    keys("x" + normal)  # leaves the x, and only that
    equal((dialog().prompt.text(), dialog().normal), ("x", True))
    keys("i")
    QtGui.QApplication.focusWidget().clear()
    keys(normal + "G", 60)
    equal(row(), 2)
    keys(key("picker_first"))
    equal(row(), 0)
    keys("jk", 60)
    equal(row(), 0)
    keys("q", 150)
    equal(dialog(), None)


def test_command_line_keys():
    doc = document("Old1")
    view_3d().setFocus()
    keys(":%s/Old/Mid/\r", 60)
    wait(150)
    keys(":junk more^w^wu")
    equal(app.focusWidget().text(), "u")
    keys("^unonsense^c", 60)
    equal(focus(), "View3DInventorViewer")
    keys(":")
    QtTest.keyClick(app.focusWidget(), QtCore.Qt.Key_Up)
    equal(app.focusWidget().text(), "%s/Old/Mid/")
    keys("\x1b", 60)
    equal((focus(), doc.Old1.Label), ("View3DInventorViewer", "Mid1"))


def test_text_operators():
    doc = document("A")
    for start, typed, label in (
        ("one two three", "jj0dw", "two three"),
        ("one two three", "jj02dw", "three"),
        ("one two three", "jj0wdiw", "one  three"),
        ("a(bc)d", "jj0di(", "a()d"),
        ("one two", "jj0ftx", "one wo"),
        ("one two", "jj0f ;D", "one"),
        ("abc", "jj0rx", "xbc"),
        ("abc", "jj0vld", "c"),
        ("abc", "jj0xu", "abc"),
        ("one two", "jj0dwu", "one two"),
        ("one", "jj0yyP", "oneone"),
        ("one", "jj02~", "ONe"),
    ):
        doc.A.Label = start
        wait(100)
        tree_at(start)
        keys(key("tree_rename") + typed.replace("jj", key("text_normal", "i", "text"), 1), 40)
        keys("\r", 150)
        equal((typed, doc.A.Label), (typed, label))


def pad_document():
    Gui.activateWorkbench("PartDesignWorkbench")
    doc = document("Other")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "S")
    points = [App.Vector(*p, 0) for p in ((0, 0), (10, 0), (10, 10), (0, 10), (0, 0))]
    for a, b in zip(points, points[1:]):
        sketch.addGeometry(Part.LineSegment(a, b), False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    doc.recompute()
    Gui.Selection.clearSelection()
    wait(300)
    return doc


def close_tool(button):
    """Press OK or Cancel in the task panel."""
    box = next(
        b
        for b in main.findChildren(QtGui.QDialogButtonBox)
        if b.isVisible() and b.button(getattr(QtGui.QDialogButtonBox, button))
    )
    box.button(getattr(QtGui.QDialogButtonBox, button)).click()
    wait(600)


def test_config_leave_a_sketch_or_tool():
    # a default only on Windows, so map it here
    use_config(
        'for mode, panel in (("nv", None), ("nv", "view"), ("niv", "text")):\n'
        "    vim.keymap.set(list(mode), '<C-q>', fc.leave_editing, panel=panel)"
    )
    doc = pad_document()
    Gui.activateWorkbench("PartDesignWorkbench")

    def pocket():
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection("T", "S")
        Gui.runCommand("PartDesign_Pocket")

    def new_length():
        tree_at("Pad")  # setEdit() alone records nothing that Cancel could undo
        keys(key("tree_open"), 900)
        keys("^a7", 60)
        equal(app.focusWidget().text(), "7")

    def assembly():
        Gui.activateWorkbench("AssemblyWorkbench")
        Gui.runCommand("Assembly_CreateAssembly")

    def draft():
        Gui.activateWorkbench("DraftWorkbench")
        Gui.runCommand("Draft_Line")

    for name, start, where in (
        ("sketch", lambda: Gui.ActiveDocument.setEdit("S"), "view"),
        ("sketch", lambda: Gui.ActiveDocument.setEdit("S"), "tree"),
        ("sketch", lambda: Gui.ActiveDocument.setEdit("S"), "tasks"),
        ("Pad", new_length, "where it is"),
        ("Pad", new_length, "properties"),
        ("new Pocket", pocket, "where it is"),
        ("Draft line", draft, "where it is"),
        ("assembly", assembly, "view"),
    ):
        tree, count = tree_at("Other"), len(doc.Objects)
        QtTest.keyClick(tree, QtCore.Qt.Key_Shift)  # the user is here
        start()
        wait(900)
        equal((name, vimnav.tool_open()), (name, True))
        if name == "sketch":
            doc.S.addGeometry(Part.Point(App.Vector(count, 1, 0)), False)
            points = len(doc.S.Geometry)
        if where == "view":
            view_3d().setFocus()
        elif where in ("tree", "properties"):
            tree.setFocus()
            if where == "properties":
                keys("^j", 60)
        elif where == "tasks":
            view_3d().setFocus()
            keys("^h", 60)
            panel = next(p for p in vimnav._panels() if p[0] == "Tasks")
            vimnav._filter.tasks.enter(panel[1])
        wait(100)
        keys("^q", 60)
        wait(700)
        at = (name, where)
        equal((at, vimnav.tool_open(), dialog()), (at, False, None))
        equal((at, "T" in App.listDocuments(), doc.Pad.Length.Value), (at, True, 10))
        if name == "sketch":  # keeps its changes
            equal((at, len(doc.S.Geometry)), (at, points))
        elif name != "assembly":  # a cancelled tool leaves nothing behind
            equal((at, len(doc.Objects)), (at, count))
        if where != "properties":
            equal((at, focus()), (at, "TreeWidget"))
            equal((at, vimnav._filter.acted is tree), (at, True))
    # nothing is open: nothing happens
    for w in (view_3d(), tree_at("Other")):
        w.setFocus()
        keys("^q", 300)
        equal(("T" in App.listDocuments(), dialog(), main.isVisible()), (True, None, True))


def test_focus_returns_if_it_moves_right_after_a_tool_closes():
    pad_document()
    tree = tree_at("Pad")
    keys(key("tree_open"), 900)
    vimnav.leave_editing()
    view_3d().setFocus()  # FreeCAD does this, sooner or later
    wait(700)
    equal((vimnav.tool_open(), app.focusWidget() is tree), (False, True))


def test_leave_keeps_a_spreadsheet_open():
    sheet_cells(A1="1")
    vimnav.leave_editing()
    wait(300)
    equal(
        vimnav._filter.view_state()[0].widget().metaObject().className(),
        "SpreadsheetGui::SheetView",
    )


def test_focus_returns_after_a_tool():
    pad_document()
    for label, typed, leave in (
        ("Pad", key("tree_open"), lambda: close_tool("Cancel")),
        ("Pad", key("tree_open"), lambda: close_tool("Ok")),
        ("Pad", key("tree_open"), lambda: keys("\x1b\x1b", 400)),
        ("S", key("tree_open"), lambda: Gui.ActiveDocument.resetEdit()),
        ("S", ":PartDesign_Pocket\r", lambda: close_tool("Cancel")),
    ):
        tree = tree_at(label)
        keys(typed, 60)
        wait(900)
        equal((typed, vimnav.is_editing(), focus() == "TreeWidget"), (typed, True, False))
        leave()
        wait(600)
        equal((label, typed, vimnav.is_editing()), (label, typed, False))
        equal((label, typed, app.focusWidget() is tree), (label, typed, True))


def test_focus_returns_after_a_tool_opened_by_mouse():
    pad_document()
    tree = tree_at("Pad")
    spot = tree.visualItemRect(tree.currentItem()).center()
    view_3d().setFocus()
    QtTest.keyClick(view_3d(), QtCore.Qt.Key_Shift)  # the user was here before
    before = QtGui.QCursor.pos()
    QtGui.QCursor.setPos(tree.viewport().mapToGlobal(spot))  # QtTest leaves it where it was
    wait(100)
    QtTest.mouseClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    QtTest.mouseDClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    wait(900)
    # Qt on Linux still counts the button as pressed, also in the tests after this
    QtTest.mouseRelease(main, QtCore.Qt.LeftButton)
    QtGui.QCursor.setPos(before)
    equal(app.mouseButtons() == QtCore.Qt.NoButton, True)
    equal(vimnav.is_editing(), True)
    close_tool("Cancel")
    equal(app.focusWidget() is tree, True)


def test_focus_returns_after_a_tool_over_a_spreadsheet():
    doc = pad_document()
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    doc.recompute()
    Gui.ActiveDocument.setEdit(sheet.Name)
    wait(800)
    tree = tree_at("Pad")
    keys(key("tree_open"), 900)
    close_tool("Cancel")
    equal((vimnav.tool_open(), app.focusWidget() is tree), (False, True))


def leave_search(action):
    """Open a search and leave it with the keyboard, as a user does."""
    keys(key(action), 60)
    for _ in range(60):
        if dialog():
            break
        wait(50)
    equal(dialog() is not None, True)
    while dialog():
        keys("\x1b", 60)


def check_keys_reach_the_tree_after_popups(edited):
    """The user moved into the tree while something is edited. Its keys must stay."""
    pad_document()
    Gui.ActiveDocument.setEdit(edited)
    wait(900)
    for name, act in (
        ("search", lambda: keys(key("commands") + "x", 60) or dialog().reject()),
        ("search, Esc key", lambda: leave_search("commands")),
        ("files, Esc key", lambda: leave_search("find_files")),
        ("help", lambda: close_next_dialog() or vimcmd.execute("help")),
        ("FreeCAD's dialog", lambda: close_next_dialog() or Gui.runCommand("Std_DlgParameter")),
        ("command line", lambda: keys(":x\x1b\x1b", 60)),
        ("command", lambda: keys(":pwd\r", 60)),
        ("tree search", lambda: keys("/Other\x1b", 60)),
        ("rename", lambda: keys(key("tree_rename") + "x\x1b\x1b", 60)),
        ("object search", lambda: keys(key("objects") + "Other\n", 60)),
    ):
        view_3d().setFocus()
        wait(100)
        vimnav.move_focus(view_3d(), "h")
        if focus() != "TreeWidget":
            keys("^k", 100)
        equal((name, focus()), (name, "TreeWidget"))
        keys("ggj", 60)
        equal((name, current_item()), (name, "Other"))
        act()
        wait(600)
        equal((name, focus(), vimnav.is_editing()), (name, "TreeWidget", True))
        keys("gg", 60)
        first = current_item()
        keys("j", 60)
        second = current_item()
        keys("j", 60)  # selecting an object must not end it
        equal((name, len({first, second, current_item()})), (name, 3))
        equal((name, focus(), vimnav.is_editing()), (name, "TreeWidget", True))


def test_keys_reach_the_tree_after_popups_in_a_sketch():
    check_keys_reach_the_tree_after_popups("S")


def test_keys_reach_the_tree_after_popups_in_a_pad():
    check_keys_reach_the_tree_after_popups("Pad")


def test_searches_return_to_the_panel_in_a_sketch():
    pad_document()
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    for panel in ("TreeWidget", "PropertyEditor"):
        for action in ("find_files", "objects", "commands", "documents"):
            tree = tree_at("Other")
            vimnav._filter.explicit = tree
            keys("ggj", 40)
            if panel == "PropertyEditor":
                keys("^j", 60)
            start = app.focusWidget()
            leave_search(action)
            wait(400)
            where = (panel, action, focus(), vimnav.explicit() is start)
            equal(where, (panel, action, panel, True))


def grab_late(start, delay):
    """Let the 3D view take the focus some time after it came back to start.

    Windows may activate the main window late, and Qt's document area then
    takes the focus. When that happens depends on the computer.
    """

    def moved(_old, new):
        if new is start:
            app.focusChanged.disconnect(moved)
            QtCore.QTimer.singleShot(delay, view_3d().setFocus)

    app.focusChanged.connect(moved)


def test_a_late_window_activation_does_not_take_the_focus():
    pad_document()
    for edited in (None, "S"):
        if edited:
            Gui.ActiveDocument.setEdit(edited)
            wait(900)
        for delay in (0, 30, 200):
            tree = tree_at("Other")
            vimnav._filter.explicit = tree
            keys("ggj", 40)
            grab_late(tree, delay)
            leave_search("objects")
            wait(700)
            where = (edited, delay, focus(), vimnav.explicit() is tree)
            equal(where, (edited, delay, "TreeWidget", True))
    # but the user may leave at once
    leave_search("objects")
    for _ in range(50):  # drawing a sketch can delay the return
        if focus() == "TreeWidget":
            break
        wait(10)
    keys("^l", 500)
    equal(focus(), "View3DInventorViewer")


def test_entering_a_tree_without_a_current_row_in_a_sketch():
    pad_document()
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    tree = next(p[2] for p in vimnav._panels() if p[0] == "Tree")
    tree.setCurrentItem(None)
    view_3d().setFocus()
    wait(100)
    vimnav.move_focus(view_3d(), "h")
    equal((focus(), vimnav.explicit() is tree), ("TreeWidget", True))
    keys("ggj", 60)
    equal(current_item(), "Other")


def test_entering_a_tree_without_a_current_row_keeps_the_selection():
    doc = pad_document()
    tree = tree_at("Pad")
    view_3d().setFocus()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Other)
    wait(300)
    tree.selectionModel().setCurrentIndex(QtCore.QModelIndex(), QtCore.QItemSelectionModel.NoUpdate)
    vimnav.move_focus(view_3d(), "h")
    wait(200)
    equal((focus(), selected(), current_item()), ("TreeWidget", ["Other"], "Other"))


def test_only_the_entered_panel_gets_the_keys_in_a_sketch():
    pad_document()
    tree = tree_at("Other")
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    tree.setFocus()  # not entered with a window key
    row = current_item()
    keys("j", 100)
    equal(current_item(), row)
    vimnav.move_focus(tree, "j")
    keys("^k", 100)
    keys("ggj", 100)
    equal((focus(), current_item()), ("TreeWidget", "Other"))
    keys("^j", 100)
    equal(focus(), "PropertyEditor")
    close_next_dialog()
    Gui.runCommand("Std_DlgParameter")
    wait(500)
    rows = []
    for _ in range(3):
        rows.append(app.focusWidget().currentIndex())
        keys("j", 60)
    equal((focus(), len({(i.row(), i.internalId()) for i in rows})), ("PropertyEditor", 3))
    view_3d().setFocus()
    QtTest.keyClick(view_3d(), QtCore.Qt.Key_Shift)  # the user is here now
    wait(100)
    equal((vimnav.explicit(), vimnav._filter.plain_keys_allowed(tree)), (None, False))
    close_next_dialog()
    Gui.runCommand("Std_DlgParameter")
    wait(500)
    equal((focus(), vimnav.explicit()), ("View3DInventorViewer", None))


def test_focus_returns_when_it_moved_before_the_dialog():
    document("A")

    def steal_then_ask():  # what some FreeCAD commands do
        view_3d().setFocus()
        close_next_dialog()
        Gui.runCommand("Std_DlgParameter")

    for start in ("tree", "view"):
        tree_at("A") if start == "tree" else view_3d().setFocus()
        wait(100)
        before = app.focusWidget()
        QtTest.keyClick(before, QtCore.Qt.Key_Shift)  # the user is here
        steal_then_ask()
        wait(500)
        equal((start, app.focusWidget() is before), (start, True))
    # a dialog that a search opens
    tree_at("A")
    keys(key("commands") + "Std_DlgParameter", 30)
    QtCore.QTimer.singleShot(900, lambda: dialog() and dialog().reject())
    keys("\r", 1200)
    equal((dialog(), focus()), (None, "TreeWidget"))


def open_list():
    """The open dropdown list, if any."""
    w = app.focusWidget()
    return w if isinstance(w, QtGui.QAbstractItemView) and app.activePopupWidget() else None


def pick_in_list(entries, value, title):
    """Try the keys in the open list; it starts at the first entry. Ends with the second."""
    popup = open_list()
    equal((title, popup is not None), (title, True))

    def at(typed):
        keys(typed, 60)
        equal((title, typed, open_list().currentIndex().data()), (title, typed, entries[row]))

    for action, row in (
        ("list_down", 1),
        ("list_up", 0),
        ("list_last", len(entries) - 1),
        ("list_first", 0),
        ("list_down", 1),
    ):
        at(key(action))
        shown, row_at = open_list().viewport(), open_list().visualRect(open_list().currentIndex())
        middle = shown.mapTo(shown.window(), QtCore.QPoint(row_at.center().x(), row_at.top()))
        # themes hardly mark the row
        found = shown.window().grab().toImage().pixelColor(middle)
        equal((title, action, found.name()), (title, action, vimui.accent().name()))
    equal((title, value()), (title, entries[0]))


def property_row(objects, label):
    """Select the objects and put the cursor of the visible property list on a row."""
    Gui.Selection.clearSelection()
    for obj in objects:
        Gui.Selection.addSelection(obj)
    for _ in range(60):  # FreeCAD fills the list a while after the selection
        wait(50)
        view = next(p[1] for p in vimnav._panels() if p[0] == "Properties")
        view.expandAll()
        index = view.model().index(0, 0)
        while index.isValid() and index.data() != label:
            index = view.indexBelow(index)
        if index.isValid():
            break
    wait(300)
    view.setFocus()
    vimnav.allow_keys(view)
    view.setCurrentIndex(index)
    equal(view.currentIndex().data(), label)
    return view


def test_escape_restores_a_property():
    doc = pad_document()
    pad, things = doc.Pad, [doc.addObject("App::FeaturePython", n) for n in ("Thing", "Twin")]
    thing = things[0]
    for obj in things:
        for kind, name, value in (
            ("Integer", "Count", 1),
            ("Float", "Ratio", 1.23456),
            ("Length", "Size", 1.23456),
            ("String", "Words", "old"),
            ("Vector", "Spot", App.Vector(1, 2, 3)),
        ):
            obj.addProperty("App::Property" + kind, name, "AA")
            setattr(obj, name, value)
    doc.recompute()
    doc.clearUndos()
    normal = key("text_normal", "i", "text")
    for objects, label, name, typed in (
        ([thing], "Count", "Count", "7"),
        ([thing], "Ratio", "Ratio", "7"),
        ([thing], "Size", "Size", "7"),
        ([thing], "Words", "Words", "xy" + normal),
        ([thing], "x", "Spot", "7"),
        (things, "Size", "Size", "7"),
        ([pad], "Length", "Length", "7"),
    ):
        before = [getattr(o, name) for o in objects]
        view = property_row(objects, label)
        keys(key("property_edit"), 200)
        keys(typed, 60)
        at = (label, len(objects))
        if label != "Words":  # FreeCAD 26.3 writes text only when the field closes
            equal((at, [getattr(o, name) for o in objects] == before), (at, False))
        equal((at, focus() == "PropertyEditor"), (at, False))  # normal mode keeps it open
        keys(("" if label == "Words" else normal) + "\x1b", 300)
        after = [getattr(o, name) for o in objects]
        equal((at, after, app.focusWidget() is view), (at, before, True))
        equal((at, doc.UndoNames, doc.HasPendingTransaction), (at, [], False))
        view.setCurrentIndex(view.model().index(0, 0))
        wait(100)
        equal((at, [getattr(o, name) for o in objects]), (at, before))
        equal((at, "Touched" in objects[0].State), (at, False))
    equal(round(pad.Shape.Volume), 1000)

    # Enter confirms, also from normal mode
    for typed, words in (("one\r", "one"), ("two" + normal + "\r", "two")):
        property_row([thing], "Words")
        keys(key("property_edit"), 200)
        keys(typed, 200)
        view_3d().setFocus()
        wait(200)
        equal((typed, thing.Words), (typed, words))
    doc.undo()
    equal(thing.Words, "one")

    # an expression set in its dialog stays
    property_row([thing], "Size")
    keys(key("property_edit"), 200)
    thing.setExpression("Size", "2 mm + 3 mm")
    keys(normal + "\x1b", 300)
    equal(len(thing.ExpressionEngine), 1)


def test_escape_in_a_property_keeps_the_work_of_a_tool():
    doc = pad_document()
    doc.clearUndos()
    doc.openTransaction("Tool")
    doc.Pad.Midplane = True
    property_row([doc.Pad], "Length")
    keys(key("property_edit"), 200)
    keys("7", 60)
    equal(doc.Pad.Length.Value, 7)
    keys(key("text_normal", "i", "text") + "\x1b", 300)
    equal((focus(), doc.Pad.Length.Value, doc.Pad.Midplane), ("PropertyEditor", 10, True))
    equal(doc.HasPendingTransaction, True)
    doc.commitTransaction()
    equal(doc.UndoNames, ["Tool"])


def test_dropdown_in_the_properties():
    fruits = ["Apple", "Banana", "Cherry", "Date", "Elder", "Fig", "Grape", "Jam"]
    pad = pad_document().getObject("Pad")
    thing = App.ActiveDocument.addObject("App::FeaturePython", "Thing")
    thing.addProperty("App::PropertyEnumeration", "Fruit", "AA")
    thing.addProperty("App::PropertyInteger", "Size", "AA")
    thing.Fruit, thing.Size = fruits, 1
    App.ActiveDocument.recompute()
    for edited in (None, pad):
        thing.Fruit = "Apple"
        if edited is not None:
            Gui.ActiveDocument.setEdit(edited)
            wait(900)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(thing)
        wait(400)
        view_3d().setFocus()
        wait(100)
        vimnav.move_focus(view_3d(), "h")
        if focus() == "TreeWidget":
            keys("^j", 100)
        equal(focus(), "PropertyEditor")
        view = app.focusWidget()
        for _ in range(60):  # FreeCAD fills the list a while after the selection
            view.setCurrentIndex(view.model().index(0, 0, view.model().index(0, 0)))
            if view.currentIndex().data() == "Fruit":
                break
            wait(50)
        equal(view.currentIndex().data(), "Fruit")

        def again():
            keys(key("property_edit"), 200)

        def closed(value):
            wait(200)
            equal((open_list(), focus(), thing.Fruit), (None, "PropertyEditor", value))

        again()
        pick_in_list(fruits, lambda: thing.Fruit, "properties")
        keys(key("list_leave"))
        closed("Apple")
        again()
        keys(key("list_down") + key("list_choose"), 60)
        closed("Banana")
        again()
        keys(key("list_half_down"), 60)
        equal(open_list().currentIndex().data() > "Banana", True)
        keys(key("list_half_up"), 60)
        equal(open_list().currentIndex().data(), "Banana")
        keys(key("list_search") + "j", 60)
        equal(open_list().currentIndex().data(), "Jam")
        keys("\x1b")
        closed("Banana")
        again()
        keys("c" + key("list_choose"), 60)  # letters without a meaning search at once
        closed("Cherry")
        keys(key("tree_down"), 100)  # the panel still has its keys
        equal(view.currentIndex().data(), "Size")
        for typed, size in (("3\r", 3), ("4\r", 4)):  # other values, too
            keys(key("property_edit"), 200)
            keys(typed, 100)
            view.setFocus()
            wait(100)
            equal((typed, thing.Size), (typed, size))
        if edited is None:
            App.ActiveDocument.undo()
            App.ActiveDocument.undo()
            App.ActiveDocument.undo()
            wait(200)
            equal((thing.Fruit, thing.Size), ("Banana", 1))
        thing.Size = 1


def test_dropdown_in_the_task_panel():
    pad_document()
    Gui.ActiveDocument.setEdit("Pad")
    wait(900)
    tasks = vimnav._filter.tasks
    panel = next(p for p in vimnav._panels() if "Task" in p[0])
    combo = next(
        c
        for c in main.findChildren(QtGui.QComboBox)
        if c.isVisible() and c.objectName() == "changeMode"
    )
    entries = [combo.itemText(i) for i in range(combo.count())]
    tasks.enter(panel[1])
    wait(100)
    tasks.cursor = combo
    keys(key("task_press"), 200)
    pick_in_list(entries, combo.currentText, "tasks")
    keys(key("list_leave"), 200)
    equal((open_list(), combo.currentText()), (None, entries[0]))
    equal((vimnav._filter.explicit is panel[1], tasks.cursor is combo), (True, True))
    keys(key("task_press"), 200)
    keys(key("list_down") + key("list_choose"), 200)
    equal((open_list(), combo.currentText()), (None, entries[1]))
    keys(key("task_first"), 60)
    equal((vimnav.is_editing(), tasks.cursor is combo), (True, False))


def test_dropdown_in_a_dialog():
    box = QtGui.QDialog(main)
    layout = QtGui.QVBoxLayout(box)
    combos = [QtGui.QComboBox(box), QtGui.QComboBox(box)]
    for combo in combos:
        combo.addItems(["one", "two", "three"])
        layout.addWidget(combo)
    combos[1].setEditable(True)
    box.setModal(True)
    box.show()
    wait(200)
    for combo in combos:
        combo.setFocus()
        combo.showPopup()
        wait(200)
        pick_in_list(["one", "two", "three"], combo.currentText, "dialog")
        keys(key("list_leave"), 100)
        equal((open_list(), combo.currentText(), box.isVisible()), (None, "one", True))
        combo.showPopup()
        wait(200)
        keys(key("list_down") + key("list_choose"), 100)
        equal((open_list(), combo.currentText(), box.isVisible()), (None, "two", True))
    combos[1].lineEdit().selectAll()
    keys("jk", 60)
    equal(combos[1].currentText(), "jk")
    box.close()


def spot(view):
    """Row, column and parent's text of the current item."""
    at = view.currentIndex()
    return at.row(), at.column(), at.parent().data()


def press(view, code):
    """An arrow key or the like, and where it leads."""
    QtTest.keyClick(view, code)
    wait(60)
    return spot(view)


def typed_in(view, text, pause=60):
    keys(text, pause)
    return spot(view)


def list_keys():
    return {n: key("list_" + n) for n in ("down", "up", "first", "last", "half_down", "half_up")}


def page_tree(box):
    """The tree of pages in the preferences."""
    return min(
        (v for v in box.findChildren(QtGui.QTreeView) if v.isVisible()),
        key=lambda v: v.mapTo(box, QtCore.QPoint(0, 0)).x(),
    )


def test_dialog_list_in_the_preferences():
    document("Lid")
    k, search = list_keys(), key("list_search")
    close, unfold = key("list_left"), key("list_right")

    def pages(box):
        return [s.currentIndex() for s in box.findChildren(QtGui.QStackedWidget) if s.isVisible()]

    def moves(box):
        view = page_tree(box)
        view.setFocus()
        first, shown = press(view, Qt.Key_Home), pages(box)
        below = press(view, Qt.Key_Down)
        last = press(view, Qt.Key_End)
        for typed, expected in (
            (k["first"], first),
            (k["down"], below),
            (k["up"], first),
            (k["last"], last),
            (k["first"] + k["down"], below),
        ):
            equal((typed, typed_in(view, typed)), (typed, expected))
        equal(pages(box), shown)
        typed_in(view, k["down"] * 2)
        wait(50)
        equal(pages(box) != shown, True)  # the page follows
        press(view, Qt.Key_Home)
        down, groups = [first], set()
        for _ in range(12):
            down.append(typed_in(view, k["down"]))
            if down[-1][2] is None:
                groups.add(pages(box)[0])
        equal(len(groups) > 1, True)
        for expected in down[-2::-1]:  # no group closes or keeps the cursor on the way
            equal(typed_in(view, k["up"]), expected)
        equal(pages(box), shown)
        press(view, Qt.Key_Home)
        half = typed_in(view, k["half_down"])
        equal(half not in (first, below), True)
        equal(typed_in(view, k["half_up"]), first)
        item = view.currentIndex()
        for typed, is_open in ((close, False), (unfold, True), (close, False), (unfold, True)):
            typed_in(view, typed)
            equal((typed, view.isExpanded(item), spot(view)), (typed, is_open, first))

    def others(box):
        view = page_tree(box)
        before = press(view, Qt.Key_Home)
        keys("^j^l^k^h", 60)
        keys("\\", 60)
        equal((spot(view), app.focusWidget() is view), (before, True))
        equal((vimnav._filter.keys.typed, vimui._toast), ((), None))

    def searches(box):
        view = page_tree(box)
        index, names = view.model().index(0, 0), []
        while index.isValid():
            names.append(index.data())
            index = view.indexBelow(index)
        letters = "".join(k.values()) + close + unfold
        name = next(n for n in names[2:] if n[0].lower() in letters)
        for end in "\r\x1b":
            press(view, Qt.Key_Home)
            wait(app.keyboardInputInterval() + 50)
            keys(search + name[:3].lower(), 30)
            equal(view.currentIndex().data()[:3], name[:3])
            keys(end, 60)
            equal((dialog() is box, view.currentIndex().data()[:3]), (True, name[:3]))
            equal(typed_in(view, k["first"]), press(view, Qt.Key_Home))
        keys(search, 30)
        below = press(view, Qt.Key_Down)  # ends the search, too
        press(view, Qt.Key_Home)
        equal(typed_in(view, k["down"]), below)

    def leaves(end):
        def do(box):
            page_tree(box).setFocus()
            close_by_keys(k["down"] + end)(box)

        return do

    def show():
        Gui.runCommand("Std_DlgPreferences")

    with_dialog(show, moves, others, searches, leaves("\x1b"))
    with_dialog(show, leaves("\r"))


def test_dialog_list_of_the_keys_page():
    def check(box):
        page = next(p for p in box.findChildren(QtGui.QWidget) if hasattr(p, "reset_all"))
        page.search.setFocus()
        wait(300)
        keys("half", 30)
        equal(page.search.text(), "half")
        page.table.setFocus()
        first = press(page.table, Qt.Key_Home)
        below = press(page.table, Qt.Key_Down)
        press(page.table, Qt.Key_Home)
        equal(typed_in(page.table, key("list_down")), below)  # only what the search shows
        equal("half" in page.row().label, True)
        equal(typed_in(page.table, key("list_first")), first)
        equal(page.changes, [])

    with_dialog(lambda: Gui.showPreferences(vimprefs.GROUP, 0), check)


def test_dialog_list_in_the_parameter_editor():
    def check(box):
        view = next(v for v in box.findChildren(QtGui.QTreeView) if v.model().rowCount())
        view.setFocus()
        first = press(view, Qt.Key_Home)
        below = press(view, Qt.Key_Down)
        equal(first != below, True)
        for typed, expected in (("first", first), ("down", below), ("up", first)):
            equal((typed, typed_in(view, key("list_" + typed))), (typed, expected))
        keys(key("list_down"))

    with_dialog(lambda: Gui.runCommand("Std_DlgParameter"), check, close_by_keys("\x1b"))


def test_dialog_list_in_a_window_that_is_not_modal():
    doc = document("Lid")
    Gui.Selection.addSelection(doc.Lid)
    before = set(app.topLevelWidgets())
    Gui.runCommand("Std_DlgCustomize")
    wait(900)
    box = next(
        w
        for w in app.topLevelWidgets()
        if w not in before and w.isVisible() and isinstance(w, QtGui.QDialog)
    )
    try:
        equal(app.activeModalWidget(), None)
        views = [
            v
            for v in box.findChildren(QtGui.QAbstractItemView)
            if v.isVisible() and v.model().rowCount() > 2
        ]
        equal(bool(views), True)
        k = list_keys()
        for view in views:
            view.setFocus()
            first, below = press(view, Qt.Key_Home), press(view, Qt.Key_Down)
            last = press(view, Qt.Key_End)
            for name, expected in (
                ("first", first),
                ("down", below),
                ("up", first),
                ("last", last),
            ):
                equal((name, typed_in(view, k[name])), (name, expected))
            for letter in "jgv/":  # none of them is a shortcut of FreeCAD now
                ev = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, 0, Qt.NoModifier, letter)
                ev.ignore()
                app.sendEvent(view, ev)
                equal((letter, ev.isAccepted()), (letter, True))
        keys("\x1b", 300)
        equal(shiboken6.isValid(box) and box.isVisible(), False)
    finally:
        if shiboken6.isValid(box):
            box.close()


def test_dialog_list_as_a_table():
    box = QtGui.QDialog(main)
    table_view = QtGui.QTableWidget(5, 3, box)
    for row in range(5):
        for column in range(3):
            table_view.setItem(row, column, QtGui.QTableWidgetItem("%d%d" % (row, column)))
    table_view.setRowHidden(0, True)
    table_view.setRowHidden(4, True)
    QtGui.QVBoxLayout(box).addWidget(table_view)
    box.setModal(True)
    box.show()
    wait(200)
    k = list_keys()
    table_view.setFocus()
    table_view.setCurrentCell(1, 1)
    for typed, row, column in (
        (k["down"], 2, 1),
        (k["last"], 3, 1),
        (k["first"], 1, 1),
        (key("list_right"), 1, 2),
        (key("list_left") * 2, 1, 0),
        (k["half_down"], 3, 0),
        (k["half_up"], 1, 0),
    ):
        equal((typed, typed_in(table_view, typed)[:2]), (typed, (row, column)))
        equal([i.text() for i in table_view.selectedItems()], ["%d%d" % (row, column)])
    table_view.editItem(table_view.currentItem())
    app.focusWidget().selectAll()
    keys("jkgg\r", 60)
    equal((table_view.item(1, 0).text(), box.isVisible()), ("jkgg", True))
    box.close()


def test_dialog_list_in_the_file_dialog():
    for name in ("one", "two", "three"):
        open(os.path.join(FOLDER, name + ".txt"), "w").close()
    box = QtGui.QFileDialog(main, "Open", FOLDER)
    box.setOption(QtGui.QFileDialog.DontUseNativeDialog)
    box.setModal(True)
    box.show()
    wait(500)
    views = [box.findChild(QtGui.QAbstractItemView, n) for n in ("listView", "treeView")]
    view = next(v for v in views if v.isVisible())
    view.setFocus()
    first, below = press(view, Qt.Key_Home), press(view, Qt.Key_Down)
    equal(typed_in(view, key("list_first")), first)
    equal(typed_in(view, key("list_down")), below)
    keys("\x1b", 100)
    equal(box.isVisible(), False)


def test_config_dialog_list():
    use_config(
        "vim.g.mapleader = ' '\n"
        "map = vim.keymap.set\n"
        "map('i', 'jj', fc.text_normal)\n"
        "map('n', '<leader><leader>', fc.toggle_visibility)\n"
        "map('n', 'e', fc.list_down, panel='list')\n"
        "map('n', 'q', fc.list_leave, panel='list')\n"
    )
    for modal in (True, False):
        box = QtGui.QDialog(main)
        view = QtGui.QListWidget(box)
        view.addItems(["ant", "bee", "elk", "hen"])
        for row in range(4):
            view.item(row).setCheckState(Qt.Unchecked)
        QtGui.QVBoxLayout(box).addWidget(view)
        box.setModal(modal)
        box.show()
        box.activateWindow()
        wait(200)
        view.setFocus()
        view.setCurrentRow(0)
        equal(typed_in(view, "e")[0], 1)
        keys(" ", 60)
        equal(view.item(1).checkState(), Qt.Checked)
        equal(vimnav._filter.keys.typed, ())
        equal(typed_in(view, "/h\x1b")[0], 3)
        equal(box.isVisible(), True)
        wait(app.keyboardInputInterval() + 50)
        equal(typed_in(view, "b")[0], 1)  # without a meaning: Qt's search
        keys("q", 100)
        equal(box.isVisible(), False)


def test_letters_of_dialog_lists_search_in_a_dropdown():
    box = QtGui.QDialog(main)
    combo = QtGui.QComboBox(box)
    combo.addItems(["one", "hat", "lid"])
    box.setModal(True)
    box.show()
    wait(200)
    combo.setFocus()
    for letter, row in (("h", 1), ("l", 2)):
        combo.showPopup()
        wait(200)
        wait(app.keyboardInputInterval() + 50)
        keys(letter, 60)
        equal((letter, open_list().currentIndex().row()), (letter, row))
        keys(key("list_leave"), 100)
    box.close()


def test_deleted_fields_of_a_task_panel_are_known():
    """FreeCAD's panels in Python: PySide took their deleted fields for living ones, and crashed."""
    document("Lid")
    Gui.activateWorkbench("DraftWorkbench")
    Gui.runCommand("Draft_Line")
    wait(900)
    tasks = next(p for p in vimnav._panels() if p[0] == "Tasks")[1]
    fields = vimtasks.controls(vimtasks.panel_of(tasks))
    equal(sum(w.metaObject().className() == "Gui::InputField" for w in fields) > 2, True)
    vimnav.leave_editing()
    wait(700)
    # only counted, because looking at one of them can crash
    equal((vimnav.tool_open(), sum(map(shiboken6.isValid, fields))), (False, 0))


def test_task_panel():
    pad_document()
    Gui.ActiveDocument.setEdit("Pad")
    wait(900)
    tasks = vimnav._filter.tasks
    field = next(
        w
        for w in main.findChildren(QtGui.QAbstractSpinBox)
        if w.isVisible() and w.objectName() == "lengthEdit"
    )
    field.setFocus()
    wait(100)
    normal = key("text_normal", "i", "text")
    keys(normal, 60)
    equal((app.focusWidget() is field, vimline.mode_of(field)), (True, "normal"))
    keys("j", 60)  # out of the number field that the tool focused
    equal((app.focusWidget() is field, tasks.cursor is field), (False, False))
    keys("k", 60)
    equal(tasks.cursor is field, True)
    before = field.text()
    keys("\r", 100)
    equal(app.focusWidget() is field, True)
    keys("25" + normal + "\x1b", 100)  # Esc restores the value
    equal((app.focusWidget() is field, field.text()), (False, before))
    keys("gg", 60)
    first = tasks.cursor
    keys("G", 60)
    equal(tasks.cursor is first, False)


def test_config_mappings():
    use_config("""
map = vim.keymap.set
vim.g.mapleader = ","
map("n", "<leader>n", "<cmd>new FromConfig<CR>", desc="new document")
map("n", "gz", lambda: App_new("FromFunction"), panel="tree")
map("i", "jk", "<Esc>")
map("n", "x", fc.tree_open, panel="tree")
map("n", "c", "<cmd>noh<CR>", panel="tree")
vim.keymap.delete("i", "<Esc>")

def App_new(name):
    import FreeCAD
    FreeCAD.newDocument(name)
""")
    equal(shown_error(), "")
    doc = document("A")
    view_3d().setFocus()
    keys(",", 60)
    equal("new document" in vimui._toast.text(), True)
    keys("n", 200)
    equal(App.ActiveDocument.Label, "FromConfig")
    App.closeDocument(App.ActiveDocument.Name)
    App.setActiveDocument(doc.Name)
    wait(200)
    tree_at("A")
    keys("c", 100)  # does not wait for the built-in cc
    equal((focus(), selected()), ("TreeWidget", []))
    keys("gz", 200)
    equal(App.ActiveDocument.Label, "FromFunction")
    view_3d().setFocus()
    keys(":")
    equal(app.focusWidget().property("vim_mode"), "command")
    keys("\x1b")


def test_config_escape_cancels_a_tool_from_its_field():
    use_config(
        "vim.keymap.set('i', 'jj', fc.text_normal)\nvim.keymap.delete('i', '<Esc>', panel='text')"
    )
    pad = pad_document().Pad
    for typed in ("^a27", "^a27jj"):
        tree_at("Pad")
        keys(key("tree_open"), 900)
        keys(typed, 60)
        keys("\x1b", 500)
        equal((typed, vimnav.is_editing(), pad.Length.Value), (typed, False, 10))
        equal((typed, focus(), round(pad.Shape.Volume)), (typed, "TreeWidget", 1000))


def test_config_escape_keeps_the_row_of_a_search():
    use_config("vim.keymap.set('i', 'jj', fc.text_normal)")
    document("A", "Ajar", "Ajax")
    view_3d().setFocus()
    vimpick.pick_object()
    wait(200)
    picker = dialog()
    for query in ("", "Aja"):
        keys(query, 60)
        picker.results.setCurrentRow(1)
        keys("jj", 60)
        state = picker.normal, picker.prompt.text(), picker.results.currentRow()
        equal(state, (True, query, 1))
        keys("i", 60)
    picker.close()


JJ = "vim.keymap.set('i', 'jj', fc.text_normal)\nvim.keymap.delete('i', '<Esc>', panel='text')"
# (config file, key for normal mode, what cancels from insert mode)
MODES = (("", "\x1b", "\x1b\x1b"), (JJ, "jj", "\x1b"))


def field_state():
    """(mode, text) of the focused field."""
    field = vimline.field_of(app.focusWidget())
    return (field.property("vim_mode"), field.text()) if field else (None, focus())


def test_config_modes_in_a_tool():
    doc = pad_document()
    tasks = vimnav._filter.tasks

    def open_pad():
        tree_at("Pad")
        keys(key("tree_open"), 900)
        return app.focusWidget()

    for config, normal, cancel in MODES:
        use_config(config)
        doc.clearUndos()
        field = open_pad()
        equal((field.objectName(), *field_state()), ("lengthEdit", "insert", "10.00 mm"))
        keys("27", 60)
        equal(field_state(), ("insert", "27 mm"))
        keys(normal, 60)
        equal(field_state(), ("normal", "27 mm"))
        image = vimline.field_of(field).grab().toImage()
        pixel = image.pixelColor(image.width() // 2, image.height() // 2)
        equal(pixel.name(), vimui.accent().name())
        keys("0x", 60)
        equal(field_state(), ("normal", "7 mm"))
        keys("0cw35" + normal, 60)
        equal(field_state(), ("normal", "35 mm"))
        QtTest.keyClick(field, Qt.Key_Up)
        equal(doc.Pad.Length.Value, 36)
        QtTest.keyClick(field, Qt.Key_Down)
        keys("123h", 60)  # a count
        equal((field_state()[0], doc.Pad.Length.Value), ("normal", 35))
        keys("j", 60)  # to the next control
        equal((app.focusWidget() is field, tasks.cursor is field), (False, False))
        wait(100)
        equal(vimline.mode_of(field), "insert")  # and no colours
        keys("k\r", 100)
        equal((app.focusWidget() is field, field_state()[0]), (True, "insert"))
        keys(normal + "gg", 60)  # another key of the panel
        equal((app.focusWidget() is field, tasks.cursor is field), (False, False))
        tasks.cursor = field
        keys("\r5" + cancel, 100)  # a field opened from the panel: back to it
        equal((app.focusWidget() is field, doc.Pad.Length.Value), (False, 35))
        equal(vimnav.is_editing(), True)
        keys("\x1b", 600)
        equal((vimnav.is_editing(), doc.Pad.Length.Value), (False, 10))

        doc.Pad.Length = 12.3456  # the field shows less
        doc.recompute()
        field = open_pad()
        exact = field.property("rawValue")  # FreeCAD 1.1 rounds it as the tool opens
        keys(normal + "jk\r5" + cancel, 60)
        equal((app.focusWidget() is field, vimline.field_of(field).text()), (False, "12.35 mm"))
        close_tool("Ok")
        equal((vimnav.is_editing(), doc.Pad.Length.Value), (False, exact))
        doc.Pad.Length = 10
        doc.recompute()
        doc.clearUndos()

        open_pad()
        keys("27" + cancel, 60)
        wait(500)
        equal((vimnav.is_editing(), doc.Pad.Length.Value), (False, 10))
        equal((doc.UndoNames, round(doc.Pad.Shape.Volume)), ([], 1000))

        open_pad()
        keys("^a4 cm" + normal + "\r", 60)
        wait(600)
        equal((vimnav.is_editing(), doc.Pad.Length.Value), (False, 40))
        doc.undo()
        doc.recompute()
        equal(doc.Pad.Length.Value, 10)


def test_config_modes_in_a_property():
    doc = pad_document()

    def edit():
        view = property_row([doc.Pad], "Length")
        keys(key("property_edit"), 200)
        return view

    for config, normal, cancel in MODES:
        use_config(config)
        doc.clearUndos()
        view = edit()
        keys("27" + normal, 60)
        equal((field_state()[0], field_state()[1][:2]), ("normal", "27"))
        keys("3$", 60)
        equal((field_state()[0], doc.Pad.Length.Value), ("normal", 27))
        keys("0x", 60)
        equal(doc.Pad.Length.Value, 7)
        keys("u", 60)
        equal(doc.Pad.Length.Value, 27)
        keys("\x1b", 300)
        equal((app.focusWidget() is view, doc.Pad.Length.Value), (True, 10))
        edit()
        keys("27" + cancel, 60)
        wait(300)
        equal((app.focusWidget() is view, doc.Pad.Length.Value), (True, 10))
        equal((doc.UndoNames, doc.HasPendingTransaction), ([], False))
        edit()
        keys("27" + normal + "\r", 60)
        wait(300)
        equal(doc.Pad.Length.Value, 27)
        view_3d().setFocus()
        wait(200)
        doc.undo()
        equal(doc.Pad.Length.Value, 10)


def test_config_modes_in_a_dimension():
    doc = pad_document()
    sketch = doc.S
    sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
    doc.recompute()
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    rows = next(
        w
        for w in main.findChildren(QtGui.QListWidget)
        if w.isVisible() and w.objectName() == "listWidgetConstraints"
    )

    def open_it():
        rows.itemActivated.emit(rows.item(0))
        wait(300)

    def typed(text, *expected):
        def step(_box):
            keys(text, 60)
            equal(field_state(), expected)

        return step

    for config, normal, cancel in MODES:
        use_config(config)
        doc.clearUndos()
        with_dialog(
            open_it,
            typed("27", "insert", "27 mm"),
            typed(normal, "normal", "27 mm"),
            typed("0x", "normal", "7 mm"),
            close_by_keys("\x1b"),
        )
        equal((dialog(), sketch.Constraints[0].Value, doc.UndoNames), (None, 10, []))
        with_dialog(open_it, close_by_keys("27" + cancel))
        equal((dialog(), sketch.Constraints[0].Value, doc.UndoNames), (None, 10, []))
        with_dialog(open_it, close_by_keys("27" + normal + "\r"))
        equal((dialog(), sketch.Constraints[0].Value), (None, 27))
        sketch.setDatum(0, 10)


def test_modes_in_the_search_of_the_preferences():
    """FreeCAD filters the keys of this field for the whole application, and keeps Esc."""

    def results(box):
        lists = box.findChildren(QtGui.QListWidget)
        return [v for v in lists if v.isWindow() and v.isVisible()]

    def typed(text, mode, value, listed=None):
        def step(box):
            keys(text, 60)
            wait(200)
            equal((app.focusWidget().objectName(), *field_state()), ("searchBox", mode, value))
            if listed is not None:
                equal(bool(results(box)), listed)

        return step

    def start(box):
        box.findChild(QtGui.QLineEdit, "searchBox").setFocus()
        wait(100)

    def choose(box):
        """Arrows and Enter in the list are FreeCAD's."""
        rows = results(box)[0]
        before = rows.currentRow()
        QtTest.keyClick(app.focusWidget(), Qt.Key_Down)
        if rows.currentRow() == before:
            raise AssertionError("Down does not move")
        QtTest.keyClick(app.focusWidget(), Qt.Key_Up)
        equal(rows.currentRow(), before)
        keys("\r", 300)
        equal((bool(dialog()), results(box)), (True, []))

    def open_it():
        Gui.runCommand("Std_DlgPreferences")

    for config, normal, cancel in MODES:
        use_config(config)
        with_dialog(
            open_it,
            start,
            typed("grid", "insert", "grid", True),
            typed(normal, "normal", "grid", False),
            typed("x", "normal", "gri", True),  # a change searches again
            typed("v", "visual", "gri"),
            typed("\x1b", "normal", "gri"),
            typed("a", "insert", "gri"),
            typed("d", "insert", "grid", True),
            choose,
        )
        for text in ("", "grid"):  # without and with results
            with_dialog(open_it, start, close_by_keys(text + normal + "\x1b"))
            equal(dialog(), None)
        with_dialog(open_it, start, close_by_keys("zzzzzz" + cancel))
        equal(dialog(), None)
        if cancel == "\x1b":  # Esc in insert mode closes only the list, as in FreeCAD
            with_dialog(
                open_it, start, typed("grid\x1b", "insert", "grid", False), close_by_keys("\x1b")
            )
            equal(dialog(), None)


def test_config_modes_in_a_formula():
    doc = pad_document()
    thing = doc.addObject("App::FeaturePython", "Thing")
    thing.addProperty("App::PropertyLength", "Size", "AA")
    doc.recompute()

    def open_it():
        property_row([thing], "Size")
        keys(key("property_edit"), 200)
        keys("=", 600)
        equal(focus(), "ExpressionTextEdit")

    for config, normal, cancel in MODES:
        use_config(config)
        open_it()
        keys("2 mm + 3 mm" + normal, 60)
        equal(field_state(), ("normal", "2 mm + 3 mm"))
        keys("bbcw4" + normal, 60)
        equal(field_state(), ("normal", "2 mm + 4 mm"))
        keys("0ylA" + normal + "p", 60)
        equal(field_state(), ("normal", "2 mm + 4 mm2"))
        keys("u0vld", 60)
        equal(field_state(), ("normal", "mm + 4 mm"))
        keys("u\r", 60)
        wait(400)
        equal(thing.ExpressionEngine, [("Size", "2 mm + 4 mm")])
        keys("\x1b\x1b", 200)
        thing.setExpression("Size", None)
        open_it()
        keys("7 mm" + cancel, 60)
        wait(400)
        equal((focus(), thing.ExpressionEngine), ("QuantitySpinBox", []))
        keys("\x1b\x1b", 200)
        open_it()
        keys("Pad.Le", 100)
        equal(app.activePopupWidget() is None, False)
        for k in normal:  # Qt sends the keys to the open list of suggestions
            QtTest.keyClick(app.activePopupWidget() or app.focusWidget(), SPECIAL.get(k) or k)
            wait(60)
        equal((field_state(), app.activePopupWidget()), (("normal", "Pad.Le"), None))
        keys("\x1b", 400)
        equal((focus(), thing.ExpressionEngine), ("QuantitySpinBox", []))
        keys("\x1b\x1b", 200)


def test_config_modes_next_to_the_cursor():
    Gui.activateWorkbench("SketcherWorkbench")
    doc = document()
    sketch = doc.addObject("Sketcher::SketchObject", "S")
    doc.recompute()

    def start():
        """Draw a line up to its length field."""
        Gui.runCommand("Sketcher_CreateLine")
        wait(400)
        view = view_3d()
        view.setFocus()
        middle = view.viewport().rect().center()
        for dx in (0, 5, 10):
            QtTest.mouseMove(view.viewport(), middle + QtCore.QPoint(dx, dx))
            wait(60)
        at = middle + QtCore.QPoint(10, 10)
        QtTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, at)
        for dx in (60, 100, 120):
            QtTest.mouseMove(view.viewport(), middle + QtCore.QPoint(dx, dx // 2))
            wait(100)
        equal((focus(), field_state()[0]), ("QuantitySpinBox", "insert"))

    for config, normal, _cancel in MODES:
        use_config(config)
        sketch.deleteAllGeometry()
        Gui.ActiveDocument.setEdit("S")
        wait(900)
        start()
        keys("27", 60)
        equal(field_state(), ("insert", "27 mm"))
        if normal == "jj":
            keys("jj", 60)
            equal(field_state(), ("normal", "27 mm"))
            keys("0x", 60)
            equal(field_state(), ("normal", "7 mm"))
            keys("i2", 60)
            equal(field_state(), ("insert", "27 mm"))
        keys("\x1b", 300)
        if App.Version()[0] == "1":  # FreeCAD 1.1 ignores Esc in this field
            equal(field_state(), ("insert", "27 mm"))
        else:  # ends the line at once
            equal((focus() == "QuantitySpinBox", len(sketch.Geometry)), (False, 0))
        equal(vimnav.is_editing(), True)
        start()
        keys("27" + ("jj" if normal == "jj" else "") + "\r", 100)
        keys("30\r", 400)
        equal((len(sketch.Geometry), round(sketch.Geometry[0].length(), 3)), (1, 27))
        keys("\x1b", 200)
        Gui.ActiveDocument.resetEdit()
        wait(300)


def test_config_escape_keys():
    use_config("""
vim.keymap.set("i", "jk", "<Esc>")
vim.keymap.set("i", "kjl", "<Esc>")
vim.keymap.set("n", "r", fc.tree_rename)
vim.keymap.delete("i", "<Esc>")
""")
    doc = document("A")
    for typed, label in (
        ("rfoojkiX\r", "foXo"),
        ("rjkiX\r", "foXXo"),  # keeps the preselected name
        ("rkjliY\r", "foXXYo"),
        ("rjjxkjx\r", "jjxkjx"),
    ):
        tree_at(doc.A.Label)
        keys(typed)
        wait(150)
        equal((typed, doc.A.Label), (typed, label))


def test_config_view_key_beats_sketcher():
    use_config('vim.keymap.set("n", "h", "<cmd>new Mine<CR>", panel="view")')
    Gui.activateWorkbench("SketcherWorkbench")
    doc = document()
    sketch = doc.addObject("Sketcher::SketchObject", "S")
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(10, 3, 0)), False)
    doc.recompute()
    Gui.ActiveDocument.setEdit("S")
    wait(900)
    view_3d().setFocus()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("T", "S", "Edge1")
    wait(200)
    use_config('vim.keymap.set("n", "h", "<cmd>new Mine<CR>")')
    keys("h", 400)  # without panel="view", Sketcher keeps its key
    equal(([c.Type for c in sketch.Constraints], App.ActiveDocument.Label), (["Horizontal"], "T"))
    use_config('vim.keymap.set("n", "h", "<cmd>new Mine<CR>", panel="view")')
    keys("h", 400)
    equal((len(sketch.Constraints), App.ActiveDocument.Label), (1, "Mine"))


def test_config_errors_keep_the_old_mappings():
    use_config(
        'vim.g.mapleader = " "\nvim.keymap.set("n", "<leader>n", "<cmd>new Good<CR>")\nvim.o.ring = False'
    )
    equal(vimnav._filter.ring_spot(), None)
    for broken, line, words in (
        ("\nmap(", 2, "SyntaxError"),
        ("vim.o.timeoutlen = 50\n1/0", 2, "ZeroDivisionError"),
        ("fc.find_flies", 1, "fc.find_files"),
    ):
        use_config(broken)
        equal("%s:%d: " % (vimconfig.PATH, line) in shown_error(), True)
        equal(words in shown_error(), True)
        equal((vimui.option("timeoutlen"), vimui.option("ring")), (300, False))
    document("A")
    view_3d().setFocus()
    keys(" n", 200)
    equal(App.ActiveDocument.Label, "Good")
    vimui.hide_box()
    vimconfig.start()  # as at startup: a broken file must not stop it
    wait(2200)  # shown once the main window is visible
    equal(shown_error().startswith("Built-in keys only. " + vimconfig.PATH), True)
    use_config("def broken():\n    1/0\nvim.keymap.set('n', 'gz', broken, panel='view')")
    view_3d().setFocus()
    keys("gz", 200)
    equal("%s:2: ZeroDivisionError" % vimconfig.PATH in shown_error(), True)


def test_config_options_and_set():
    use_config('vim.o.accent = "#ff0000"\nvim.o.startmode = "normal"\nvim.o.timeoutlen = 200')
    equal(vimui.accent().name(), "#ff0000")
    doc = document("A")
    tree_at("A")
    keys(key("tree_rename") + "SA2\r", 60)
    wait(150)
    equal(doc.A.Label, "A2")
    vimcmd.execute("set startmode=insert")
    equal(vimui.option("startmode"), "insert")  # :set wins until the file is read again
    vimcmd.execute("source")
    equal(vimui.option("startmode"), "normal")
    vimcmd.execute("set timeoutlen=0")
    equal((vimui.option("timeoutlen"), "timeoutlen" in shown_error()), (200, True))


def test_config_command_creates_an_example():
    use_config(None)
    opened, ask, editor = [], vimcmd.ask, vimconfig.open_editor
    vimconfig.open_editor = opened.append
    try:
        vimcmd.ask = lambda *_: None
        vimcmd.execute("config")
        equal((opened, os.path.exists(vimconfig.PATH)), ([], False))
        vimcmd.ask = lambda *_: "Yes"
        vimcmd.execute("config")
        equal((opened, os.path.exists(vimconfig.PATH)), ([vimconfig.PATH], True))
        vimcmd.execute("source")
        equal(shown_error(), "")
    finally:
        vimcmd.ask, vimconfig.open_editor = ask, editor


def test_config_keys_are_in_the_help():
    use_config('vim.keymap.set("n", "<leader>p", "<cmd>PartDesign_Pad<CR>", desc="[P]ad")')
    text = vimui.help_html()
    for part in ("\\sf", "\\p", "[P]ad", "Ctrl+w h", "Ctrl+h", "gg", "ZZ"):
        equal((part, part in text), (part, True))
    for action in keys_module.ACTIONS.values():
        equal((action.name, bool(action.code or action.run)), (action.name, True))


def close_by_keys(text, pause=60):
    """A last step for with_dialog(): the last of these keys closes the dialog.

    Do not wait after it: on macOS, FreeCAD then never returns from the closed dialog.
    """

    def step(_box):
        keys(text[:-1], pause)
        keys(text[-1], 0)
        equal(dialog(), None)

    return step


def with_dialog(open_it, *steps):
    """Open a modal dialog and call the steps in it, one after the other."""
    problems, left = [], list(steps)

    def step():
        try:
            left.pop(0)(dialog())
        except Exception:
            problems.append(traceback.format_exc())
            left.clear()
        if left:
            QtCore.QTimer.singleShot(200, step)
        elif dialog():
            dialog().reject()

    QtCore.QTimer.singleShot(700, step)
    open_it()
    if problems or left:
        raise AssertionError(problems[0] if problems else "%d steps left" % len(left))


def keys_page():
    page = vimprefs.Page()
    page.setParent(main)  # a window of its own would keep the focus
    page.setGeometry(100, 100, 900, 600)
    return page


def select_row(page, action, mode="n"):
    """Select the first row of an action that has a key."""
    for i, row in enumerate(page.rows):
        if row.action == action and row.typed and mode in row.modes:
            page.table.setCurrentItem(page.table.topLevelItem(i))
            return row
    raise AssertionError("no row for " + action)


def test_keys_page_changes_a_key():
    doc = document("Lid", "Mid", "Nut")
    page = keys_page()
    page.show()
    try:
        old = key("tree_last", panel="tree")
        row = select_row(page, "tree_last")
        with_dialog(
            page.edit,
            lambda box: keys("zq"),
            lambda box: equal((box.field.typed, box.use.isEnabled()), (("z", "q"), True)),
            lambda box: box.use.click(),
        )
        equal(page.row().shown, "zq")
        equal(key("tree_last", panel="tree"), old)  # not before Apply
        page.save()
        page.hide()
        wait(700)  # the addon watches the focus for a while after a dialog
        for _ in range(2):
            equal(key("tree_last", panel="tree"), "zq")
            tree_at("Lid")
            keys("zq", 60)
            equal(current_item(), "Nut")
            equal("<code>zq</code>" in vimui.help_html(), True)
            vimcmd.execute("source")  # the change stays
        tree_at("Lid")
        keys(old, 60)
        equal(current_item(), "Lid")
        equal(select_row(page, "tree_last").source, "changed here, was " + row.shown)
        page.reset_key()
        page.save()
        equal(key("tree_last", panel="tree"), old)
        equal(vimui.settings().GetString(vimconfig.STORED, ""), "")
        equal(doc.Name, "T")
    finally:
        vimconfig.store_changes([])
        page.close()
        page.deleteLater()


def test_keys_page_broken_entries_are_reported():
    good = '{"action": "tree_last", "modes": "n", "old": null, "new": "zq", "time": 9e9}'
    try:
        for stored, found in (("[7, %s]" % good, True), ("{", False)):
            vimui.settings().SetString(vimconfig.STORED, stored)
            vimconfig.start()
            wait(2300)
            equal("tored key" in shown_error(), True)
            mapping = keys_module.active.resolve("n", "tree", ("z", "q"))[0]
            equal(mapping is not None and mapping.name == "tree_last", found)
    finally:
        vimconfig.store_changes([])


def test_keys_page_records_every_key():
    document("Lid")
    page = keys_page()
    page.show()
    try:
        select_row(page, "help")
        send = QtTest.keyClick

        def press(box):
            for code in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Tab, Qt.Key_Space, Qt.Key_J):
                send(app.focusWidget(), code)
            send(app.focusWidget(), Qt.Key_N, CONTROL)
            expected = "<Esc>", "<CR>", "<Tab>", " ", "j", "<C-n>"
            equal(box.field.typed, expected)
            box.field.put(())
            equal(box.use.isEnabled(), False)

        def conflict(box):
            keys("v")
            text = box.notes.text()
            equal(("In the 3D view, FreeCAD keeps" in text, box.use.isEnabled()), (True, True))
            box.panels.setCurrentIndex(box.panels.findData("view"))
            equal("takes the key from FreeCAD" in box.notes.text(), True)

        def rule(box):
            box.panels.setCurrentIndex(box.panels.findData("text"))
            box.field.put(("<CR>",))
            equal(
                (box.notes.text(), box.use.isEnabled()),
                ("Enter always confirms a text field", False),
            )

        def cancel(box):
            if MAC:  # has no such keys for buttons
                box.reject()
            else:
                send(app.focusWidget(), Qt.Key_C, Qt.AltModifier)

        with_dialog(page.add_key, press, conflict, rule, cancel)
        equal((page.changes, len(App.listDocuments())), ([], 1))
    finally:
        page.close()
        page.deleteLater()


def test_keys_page_in_the_preferences():
    document("Lid")
    old = key("save_close")

    def page_of(box):
        return next(p for p in box.findChildren(QtGui.QWidget) if hasattr(p, "reset_all"))

    def change(box):
        page = page_of(box)
        page.put(page.edited(select_row(page, "save_close"), ("Z", "y")), page.row())

    def click(name):
        def do(box):
            buttons = box.findChildren(QtGui.QDialogButtonBox)[0]
            buttons.button(getattr(QtGui.QDialogButtonBox, name)).click()

        return do

    def show():
        Gui.showPreferences(vimprefs.GROUP, 0)

    try:
        with_dialog(show, change, click("Cancel"))
        equal(key("save_close"), old)
        with_dialog(show, change, click("Apply"), lambda box: equal(key("save_close"), "Zy"))
        with_dialog(show, lambda box: vimconfig.store_changes([]), change, click("Ok"))
        equal(key("save_close"), "Zy")
    finally:
        vimconfig.store_changes([])


def cursor():
    """The control with the cursor in a window of FreeCAD, or None."""
    windows = vimnav._filter.windows
    return windows.cursor if windows.marked(app.focusWidget()) else None


def child(box, name):
    return box.findChild(QtGui.QWidget, name)


def put_cursor(w):
    """Give the control w of a window the cursor, as Ctrl+hjkl does."""
    vimnav._filter.windows.cursor = w
    vimnav._filter.windows.enter(w.window())
    wait(50)


def test_config_fields_in_the_preferences():
    document("Lid")
    recent = App.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
    before = recent.GetInt("RecentFiles", 4)
    windows = vimnav._filter.windows

    def into_the_fields(box):
        for _ in range(50):  # it loads all its pages first
            if not box.isAncestorOf(app.focusWidget() or main):
                wait(100)
        pages = next(v for v in box.findChildren(QtGui.QTreeView) if v.isVisible())
        pages.setFocus()
        keys("^l", 60)
        equal((cursor() is None, cursor() is windows.ordered(box)[0]), (False, False))
        equal(vimtasks.outer_area(cursor()) is None, False)
        equal((windows.frame.visible(), vimui._label.text()), (True, "NORMAL"))
        first = cursor()
        keys("j", 60)
        equal(cursor() in (None, first), False)
        keys("k", 60)
        equal(cursor() is first, True)
        keys("^h", 60)  # the list of pages
        equal((app.focusWidget() is pages, cursor()), (True, None))
        keys("^l", 60)
        equal(cursor() is first, True)
        keys("G", 60)
        equal(isinstance(cursor(), QtGui.QPushButton), True)
        keys("gg", 60)
        equal(cursor() is windows.ordered(box)[0], True)
        put_cursor(child(box, "RecentFiles"))
        keys("^h^l", 60)
        equal(cursor() is child(box, "RecentFiles"), True)

    def check_box(box):
        w = child(box, "SplashScreen")
        put_cursor(w)
        old = w.isChecked()
        keys("\r", 100)
        equal((w.isChecked(), cursor() is w, dialog() is box), (not old, True, True))

    def dropdown(box):
        w = next(c for c in windows.controls(box) if isinstance(c, QtGui.QComboBox))
        put_cursor(w)
        old = w.currentText()
        keys("\r", 200)
        equal(open_list() is None, False)
        keys("jk\x1b", 100)
        equal((open_list(), cursor() is w, w.currentText()), (None, True, old))
        equal(windows.frame.visible(), True)

    def number(normal, cancel):
        def step(box):
            w = child(box, "RecentFiles")
            w.setValue(4)
            put_cursor(w)
            keys("\r7\r", 100)  # keeps the value
            equal((w.value(), cursor() is w, dialog() is box), (7, True, True))
            keys("\r9" + cancel, 100)
            equal((w.value(), cursor() is w, dialog() is box), (7, True, True))
            keys("\r9" + normal, 100)
            equal((app.focusWidget() is w, vimline.mode_of(w)), (True, "normal"))
            keys("j", 60)  # goes on and keeps the value
            equal((w.value(), cursor() in (None, w)), (9, False))

        return step

    def by_hand(box):
        """Without the cursor, the keys are the window's."""
        w = child(box, "SplashScreen")
        put_cursor(w)
        old = w.isChecked()
        w.setFocus()
        wait(50)
        equal((cursor(), windows.frame.visible()), (None, False))
        keys("jG ", 60)
        equal((app.focusWidget() is w, w.isChecked()), (True, not old))

    def another_page(box):
        w = child(box, "RecentFiles")
        put_cursor(w)
        pages = next(v for v in box.findChildren(QtGui.QTreeView) if v.isVisible())
        keys("^h", 60)
        row = pages.visualRect(pages.model().index(1, 0))
        QtTest.mouseClick(pages.viewport(), Qt.LeftButton, pos=row.center())
        wait(200)
        keys("^l", 100)
        equal((w.isVisible(), cursor() in (None, w)), (False, False))
        seen = []
        for _ in range(5):
            keys("j", 30)
            seen.append(cursor())
        equal(None in seen, False)

    for config, normal, cancel in MODES:
        use_config(config)
        with_dialog(
            lambda: Gui.runCommand("Std_DlgPreferences"),
            into_the_fields,
            check_box,
            dropdown,
            number(normal, cancel),
            by_hand,
            another_page,
            close_by_keys("\x1b"),
        )
        equal((dialog(), recent.GetInt("RecentFiles", 4)), (None, before))
        wait(200)
        equal((windows.box, windows.frame.timer.isActive()), (None, False))


def test_lists_and_fields_of_a_window_together():
    document("Lid")
    windows = vimnav._filter.windows

    def pages_and_fields(box):
        for _ in range(50):  # it loads all its pages first
            if not box.isAncestorOf(app.focusWidget() or main):
                wait(100)
        pages = next(v for v in box.findChildren(QtGui.QTreeView) if v.isVisible())

        def row():
            return pages.currentIndex().row(), pages.currentIndex().parent().row()

        pages.setFocus()
        keys("gg", 60)
        top = row()
        keys("^l", 60)
        first = cursor()
        equal(first is None, False)
        keys("^hj", 60)  # the next page
        equal(row() == top, False)
        keys("gg", 60)  # the second g belongs to the list, too
        equal((app.focusWidget() is pages, row()), (True, top))
        keys("jj^l", 60)
        equal((cursor() in (None, first), first.isVisible()), (False, False))
        keys("^wh", 60)
        equal(app.focusWidget() is pages, True)
        keys("/x\x1b", 60)  # ends only the search
        equal((dialog() is box, app.focusWidget() is pages), (True, True))

    def opened_list(box):
        pages = next(v for v in box.findChildren(QtGui.QTreeView) if v.isVisible())
        put_cursor(pages)
        keys("\r", 100)
        equal(app.focusWidget() is pages, True)
        keys("ggjgg/x\x1b", 60)
        equal((app.focusWidget() is pages, cursor()), (True, None))
        keys("\x1b", 60)  # back to the cursor
        equal((cursor() is pages, dialog() is box), (True, True))

    with_dialog(
        lambda: Gui.runCommand("Std_DlgPreferences"),
        pages_and_fields,
        opened_list,
        close_by_keys("\x1b"),
    )
    equal((dialog(), windows.box), (None, None))


def test_config_fields_in_other_windows():
    windows = vimnav._filter.windows
    document("Lid")
    tree_at("Lid")
    for config, normal, cancel in MODES:
        use_config(config)
        Gui.runCommand("Std_UnitsCalculator")  # not modal
        wait(700)
        box = app.focusWidget().window()
        equal(box is main, False)
        value, copy = child(box, "ValueInput"), child(box, "pushButton_Copy")
        value.setFocus()
        keys("^j", 60)
        equal(cursor() in (None, value), False)
        put_cursor(value)
        keys_module.active.add(  # other actions of the task panel do not work here
            vimnav.Mapping("n", ("x",), keys_module.ACTIONS["help"], "", ("tasks",))
        )
        keys("x", 200)
        equal((dialog(), cursor() is value), (None, True))
        keys("\r^a25" + cancel, 60)
        equal((cursor() is value, value.text()), (True, "10.00 mm"))
        keys("G", 60)
        equal(isinstance(cursor(), QtGui.QPushButton), True)
        keys("h\r", 100)
        equal((cursor() is copy, box.isVisible()), (True, True))
        value.setFocus()
        keys(normal + "\x1b", 300)  # Esc closes the window as before
        equal(shiboken6.isValid(box) and box.isVisible(), False)
        wait(600)
        equal((focus(), windows.box), ("TreeWidget", None))


def small_window(*widgets):
    """A modal window with these widgets and OK and Cancel. Its result ends in closed."""
    box, closed = QtGui.QDialog(main), []
    layout = QtGui.QVBoxLayout(box)
    for w in widgets:
        layout.addWidget(w)
    buttons = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Cancel)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    box.finished.connect(closed.append)
    box.setModal(True)
    box.show()
    widgets[0].setFocus()
    wait(300)
    return box, closed


def test_config_fields_in_a_window_with_one_field():
    for config, normal, cancel in MODES:
        use_config(config)
        for typed, result in (("5\r", 1), ("5" + normal + "\r", 1), ("5" + cancel, 0)):
            box, closed = small_window(QtGui.QLineEdit())
            keys(typed, 60)
            equal((typed, closed), (typed, [result]))
        field = QtGui.QLineEdit("ab")
        box, closed = small_window(field)
        keys("^j", 60)
        equal((isinstance(cursor(), QtGui.QPushButton), closed), (True, []))
        keys("^k", 60)
        equal((cursor() is field, closed), (True, []))
        keys("\r", 60)
        equal((app.focusWidget() is field, field.selectedText(), closed), (True, "ab", []))
        keys("x\r", 60)
        equal((field.text(), cursor() is field, closed), ("x", True, []))
        keys("x :", 60)  # no leader, no command line
        equal((cursor() is field, field.text(), dialog() is box), (True, "x", True))
        keys("\x1b", 60)
        equal(closed, [0])


def test_fields_in_a_window_of_all_kinds():
    group = QtGui.QGroupBox("Group")
    group.setCheckable(True)
    inner, off, comment = QtGui.QCheckBox("Inner"), QtGui.QLineEdit(), QtGui.QTextEdit()
    layout = QtGui.QVBoxLayout(group)
    layout.addWidget(inner)
    off.setEnabled(False)
    rows = QtGui.QListWidget()
    rows.addItems(["one", "two"])
    edit = QtGui.QLineEdit("a")
    box, closed = small_window(edit, group, off, comment, rows)
    normal = key("text_normal", "i", "text")
    keys(normal + "j", 60)
    equal(cursor() is group, True)
    keys("\r", 60)
    equal((group.isChecked(), inner.isEnabled()), (False, False))
    keys("\rj", 60)
    equal(cursor() is inner, True)
    keys("j", 60)
    equal(cursor() is comment, True)  # the disabled field is skipped
    keys("\rx\ry\x1b", 60)
    equal((comment.toPlainText(), cursor() is comment), ("x\ny", True))
    keys("j\r", 60)
    equal((app.focusWidget() is rows, cursor()), (True, None))
    keys("\x1b", 60)
    equal((cursor() is rows, closed), (True, []))
    keys("^k^j", 60)
    equal(app.focusWidget() is rows, True)
    keys("^j", 60)
    equal(isinstance(cursor(), QtGui.QPushButton), True)
    keys("k", 60)
    # a dialog on top, e.g. for a colour: the cursor is back afterwards
    top, _ = small_window(QtGui.QLineEdit())
    equal(cursor(), None)
    top.close()
    wait(200)
    equal((cursor() is rows, closed), (True, []))
    box.close()


def test_a_closed_window_is_forgotten():
    """On macOS, the focus leaves a window before it is hidden, and does not change again."""
    windows = vimnav._filter.windows
    for end in ("reject", "accept"):
        box, _ = small_window(QtGui.QLineEdit())
        keys("^j", 60)
        equal(windows.box is box, True)
        windows.focused = lambda w: None
        try:
            getattr(box, end)()
            wait(100)
        finally:
            del windows.focused
        equal((windows.box, windows.cursor, vimnav._filter.explicit is box), (None, None, False))
        equal(windows.frame.timer.isActive(), False)


def test_own_dialogs_have_no_cursor():
    document("Lid")
    box = None

    def step(w):
        nonlocal box
        box = w
        keys("^j", 60)
        equal((vimui.dialog_of(w), cursor()), (None, None))

    with_dialog(vimui.show_help, step)
    with_dialog(lambda: (keys(key("commands"), 60), wait(1500)), step)
    question = QtGui.QMessageBox(main)
    equal(vimui.dialog_of(question), None)


def test_config_none_escape():
    use_config("")
    doc = document("A")
    tree_at("A")
    keys("ccfoo\x1b", 60)
    editor = app.focusWidget()
    equal((focus(), editor.property("vim_mode"), editor.text()), ("ExpLineEdit", "normal", "foo"))
    keys("v", 60)
    equal(editor.property("vim_mode"), "visual")
    keys("\x1b", 60)
    equal(editor.property("vim_mode"), "normal")
    keys("\x1b", 100)
    equal((focus(), doc.A.Label), ("TreeWidget", "A"))
    view_3d().setFocus()
    keys("\\/x\x1b", 100)
    equal((dialog().normal, dialog().prompt.text()), (True, "x"))
    keys("\x1b", 100)
    equal(dialog(), None)


def test_config_none_escape_in_a_cell():
    use_config("")
    sheet = sheet_cells(B1="1")
    keys("ggiab\x1b0x\r", 100)
    equal(sheet.getContents("A1").strip("'"), "b")


def test_config_none_window_keys():
    use_config("")
    document("A")
    view_3d().setFocus()
    # on Linux, Ctrl+W closes the window, and FreeCAD's shortcuts win in the 3D view
    actions = main.findChildren(QtGui.QAction)
    taken = not MAC and any(a.shortcut().toString() == "Ctrl+W" for a in actions)
    keys("^h" if taken else "^wh", 100)
    equal(focus() in ("TreeWidget", "PropertyEditor"), True)
    tree_at("A")
    keys("^wj", 100)
    equal(focus(), "PropertyEditor")
    keys("^wk^wl", 100)
    equal(focus(), "View3DInventorViewer")


def test_config_none_tree_keys():
    use_config("")
    doc = document("Lid", "Gear", "Gear2")
    tree_at("Lid")
    keys("yyp", 400)
    equal(len(doc.Objects), 4)
    vimnav._filter.tree.query, vimnav._filter.tree.backwards = "gea", True
    for typed, item in (("n", "Gear2"), ("n", "Gear")):  # after ?, n goes back
        keys(typed, 60)
        equal((typed, current_item()), (typed, item))
    vimnav._filter.tree.find(app.focusWidget(), app.focusWidget().currentIndex(), False)
    equal(current_item(), "Gear")
    vimnav._filter.tree.backwards = False
    before = doc.Gear.ViewObject.Visibility
    view_3d().setFocus()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("T", "Gear")
    wait(200)
    keys(" ", 200)  # with the leader on \\, FreeCAD has Space back
    equal(doc.Gear.ViewObject.Visibility, not before)


def run():
    result, number, part = {}, -1, os.environ.get("PART", "")
    for name, test in list(globals().items()):
        if not name.startswith("test_") or os.environ.get("ONLY", "") not in name:
            continue
        if os.environ.get("NO_DEFAULTS") and name.startswith("test_config"):
            continue  # these replace the config file
        number += 1
        if part and number % int(part.split("/")[1]) != int(part.split("/")[0]) - 1:
            continue
        timer = give_up(name)
        try:
            test()
            result[name] = ""
        except Exception:
            result[name] = traceback.format_exc()
        timer.stop()
        use_config(ORIGINAL_CONFIG)
        vimui.hide_box()
        while dialog():
            dialog().close()
            wait(50)
        if Gui.ActiveDocument:
            Gui.ActiveDocument.resetEdit()
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
        wait(200)
    return result


launch(run)
