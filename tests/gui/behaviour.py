# SPDX-License-Identifier: MIT
"""What the keys do in the real program. Add a test_... function per feature."""

import os
import sys
import tempfile
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import app, equal, focus, keys, launch, main, view_3d, wait  # noqa: E402

from freecad.vim_bindings import vimcmd, vimmacro, vimnav, vimui  # noqa: E402

FOLDER = tempfile.mkdtemp(dir=os.environ["HOME"])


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


def test_rename():
    doc = document("A")
    for typed, label in (
        ("rNew\r", "New"),
        ("rjj0iX\r", "XNew"),  # jj keeps the preselected name
        ("rfoo\x1b", "XNew"),  # Esc cancels from insert mode
        ("rfoojj\x1b", "XNew"),  # ... and from normal mode
        ("rjjciwpad\r", "pad"),
        ("rHJKL\r", "HJKL"),  # capitals are text here
    ):
        tree_at(doc.A.Label)
        keys(typed)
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


def test_dot_toggles_visibility():
    doc = document("A")
    tree_at("A")
    before = doc.A.ViewObject.Visibility
    keys(".", 200)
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
    keys("  ", 200)
    equal(dialog().windowTitle(), "Open documents")
    keys("\x1b", 200)
    equal(Gui.ActiveDocument.getInEdit() is not None, True)


def test_find_file():
    os.makedirs(FOLDER + "/sub")
    doc = document("A")
    doc.saveCopy(FOLDER + "/sub/motor_bracket.FCStd")
    doc.saveCopy(FOLDER + "/gear.FCStd")
    os.chdir(FOLDER)
    view_3d().setFocus()
    keys(" sf")
    wait(500)
    keys("mobr")
    equal(
        [dialog().results.item(i).text() for i in range(dialog().results.count())],
        ["sub/motor_bracket.FCStd"],
    )
    keys("\r")
    wait(900)
    equal(App.ActiveDocument.Label, "motor_bracket")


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
    keys(" m2", 100)
    wait(200)
    equal(doc.getObject("FromSlot") is not None, True)


def run():
    result = {}
    for name, test in list(globals().items()):
        if not name.startswith("test_") or os.environ.get("ONLY", "") not in name:
            continue
        try:
            test()
            result[name] = ""
        except Exception:
            result[name] = traceback.format_exc()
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
