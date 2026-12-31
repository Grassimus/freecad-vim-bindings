# SPDX-License-Identifier: MIT
"""Searches for formulas: in a sketch, and in the whole document."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import formulas, vimpick, vimui

ADDED = 21  # the status of a property that the user added. FreeCAD has no name for it.


def _is_sketch(obj):
    return obj is not None and obj.isDerivedFrom("Sketcher::SketchObject")


def _edited():
    doc = Gui.activeDocument()
    return getattr(doc.getInEdit() if doc else None, "Object", None)


def _shown(function, *args):
    """A value as text with its unit. None if there is no value."""
    try:
        value = function(*args)
    except Exception:  # FreeCAD raises many kinds, e.g. for a broken formula
        return None
    return str(getattr(value, "UserString", value))


# -- rows ------------------------------------------------------------------
# The value is (document, object, part). The part is the index of a constraint,
# the address of a cell, or the path of a property with a dot in front.
def _constraints(sketch, everything):
    data = [(c.Name, _shown(sketch.getDatum, n)) for n, c in enumerate(sketch.Constraints)]
    return formulas.constraint_rows(sketch.Label, data, sketch.ExpressionEngine, everything)


def _cells(sheet):
    data = []
    for cell in sheet.getUsedCells():
        content = sheet.getContents(cell)
        shown = (_shown(sheet.get, cell) or "") if content else ""
        data.append((cell, sheet.getAlias(cell), content, shown))
    return formulas.cell_rows(sheet.Label, data)


def _properties(obj):
    found, whole = [], set()
    for path, formula in obj.ExpressionEngine:
        name = path.lstrip(".")
        if _is_sketch(obj) and formulas.CONSTRAINT.match(path):
            continue
        if name in obj.PropertiesList:
            whole.add(name)
            shown = _shown(obj.getPropertyByName, name)
        else:  # part of a property, such as Placement.Base.z
            shown = _shown(obj.evalExpression, formula)
        found.append(formulas.row(formula, name, obj.Label, shown or "", "." + name))
    if obj.isDerivedFrom("App::VarSet"):
        for name in obj.PropertiesList:
            if name not in whole and ADDED in obj.getPropertyStatus(name):
                shown = _shown(obj.getPropertyByName, name)
                found.append(formulas.row(None, name, obj.Label, shown or "", "." + name))
    return found


def _add(picker, obj, rows):
    where = (obj.Document.Name, obj.Name)
    picker.rows += [(text, extra, (*where, part)) for text, extra, part in rows]


@vimpick.remember
def pick_in_sketch():
    sketch = _edited()
    if not _is_sketch(sketch):
        chosen = [o for o in Gui.Selection.getSelection() if _is_sketch(o)]
        if len(chosen) != 1:
            vimui.message("Open or select a sketch first")
            return None
        sketch = chosen[0]
    picker = vimpick.Picker("Constraints in " + sketch.Label, open_formula, copy_value=copy_path)
    rows = _constraints(sketch, True)
    # the title names the sketch, so that column stays empty
    _add(picker, sketch, [(t.rpartition("\t")[0] + "\t", v, n) for t, v, n in rows])
    return picker


@vimpick.remember
def pick_in_document():
    doc = App.ActiveDocument
    if doc is None:
        vimui.message("No open documents")
        return None
    picker = vimpick.Picker(
        "Formulas in " + doc.Label,
        open_formula,
        lambda v: vimpick.go_to_object(v[:2]),
        copy_path,
    )
    for obj in doc.Objects:
        if _is_sketch(obj):
            _add(picker, obj, _constraints(obj, False))
        elif obj.isDerivedFrom("Spreadsheet::Sheet"):
            _add(picker, obj, _cells(obj))
        _add(picker, obj, _properties(obj))
    return picker


# -- copying ---------------------------------------------------------------
def _reference(obj, part):
    """An expression that means this value, or None."""
    if _is_sketch(obj) and isinstance(part, int):
        if _shown(obj.getDatum, part) is None:
            return None  # FreeCAD would give 0
        paths = formulas.constraint_paths([c.Name for c in obj.Constraints], part)
    elif part.startswith("."):
        paths = [part[1:]]
    else:
        paths = [obj.getAlias(part) or part]
    for path in paths:
        for text in formulas.references(obj.Name, obj.Label, path):
            if _shown(obj.evalExpression, text) is not None:
                return text
    return None


def copy_path(value):
    """Copy an expression for this value. False if there is none."""
    doc, name, part = value
    obj = _find(doc, name)
    text = _reference(obj, part) if obj is not None else None
    if text is None:
        vimui.message("Nothing copied: no expression can refer to this", 3000)
        return False
    QtGui.QApplication.clipboard().setText(text)
    vimui.message("Copied " + text, 3000)
    return True


# -- opening ---------------------------------------------------------------
def _find(doc, name):
    return App.getDocument(doc).getObject(name) if doc in App.listDocuments() else None


def open_formula(value):
    """Open the object, and select the constraint or cell in it."""
    doc, name, part = value
    obj = _find(doc, name)
    if obj is None:
        return
    if isinstance(part, str) and part.startswith("."):
        vimpick.open_object((doc, name))
    elif not _is_sketch(obj):
        vimpick.open_object((doc, name))
        _when_open(value, _sheet_view, _select_cell)
    elif _edited() is obj:
        _select_constraint(obj, part)
    else:
        vimpick.open_object((doc, name))
        _when_open(value, lambda o: _edited() is o, _select_constraint)


def _when_open(value, is_open, then, tries=30):
    """Objects open with a delay. Gives up if this one does not."""
    doc, name, part = value

    def check():
        obj = _find(doc, name)
        if obj is None:
            return
        if is_open(obj):
            then(obj, part)
        elif tries:
            _when_open(value, is_open, then, tries - 1)

    QtCore.QTimer.singleShot(100, check)


def _sheet_view(sheet):
    """The view of this sheet, if it is in front."""
    view = Gui.getDocument(sheet.Document.Name).ActiveView
    return view if hasattr(view, "getSheet") and view.getSheet().Name == sheet.Name else None


def _select_cell(sheet, cell):
    _sheet_view(sheet).setCurrentIndex(cell)
    name = sheet.Document.Name
    # a new view only becomes visible a moment later
    QtCore.QTimer.singleShot(100, lambda: vimpick.focus_view(name))


def _select_constraint(sketch, index):
    """Like a click in Sketcher's list of constraints."""
    if index >= len(sketch.Constraints):
        return
    Gui.Selection.clearSelection()
    items = Gui.getMainWindow().findChild(QtGui.QListWidget, "listWidgetConstraints")
    item = items.item(index) if items is not None else None
    if item is not None and item.checkState() == QtCore.Qt.Unchecked:
        # it is in the other virtual space. Without a selection, this only switches the view.
        Gui.runCommand("Sketcher_SwitchVirtualSpace")
    _bring_into_view(sketch, sketch.Constraints[index])
    Gui.Selection.addSelection(sketch.Document.Name, sketch.Name, "Constraint%d" % (index + 1))


def _bring_into_view(sketch, constraint):
    view = Gui.getDocument(sketch.Document.Name).ActiveView
    if not hasattr(view, "getPointOnViewport"):
        return
    width, height = view.getSize()
    for n in (constraint.First, constraint.Second):
        if 0 <= n < len(sketch.Geometry):  # others are axes and external geometry
            center = sketch.Geometry[n].toShape().BoundBox.Center
            x, y = view.getPointOnViewport(sketch.getGlobalPlacement().multVec(center))
            if not (0 <= x < width and 0 <= y < height):
                Gui.SendMsgToActiveView("ViewFit")
                return
