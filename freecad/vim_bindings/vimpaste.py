# SPDX-License-Identifier: MIT
"""p in the tree: paste next to the selected object, not at the bottom of the document."""

import FreeCAD as App
import FreeCADGui as Gui

COMMAND = "VimBindings_Paste"
BODY = "PartDesign::Body"
CONTAINERS = ("App::DocumentObjectGroup", "App::Part", BODY)


def _is_container(obj):
    return any(obj.isDerivedFrom(kind) for kind in CONTAINERS)


def _places(obj):
    """[container, object to put the copy below], from the inside out."""
    places = [[obj, None]] if _is_container(obj) else []
    while True:
        parent = obj.getParentGroup() or obj.getParentGeoFeatureGroup()
        if parent is None or not _is_container(parent):
            return places
        places.append([parent, obj])
        obj = parent


def _roots(new):
    """The objects that no other new object uses."""
    return [o for o in new if not any(user in new for user in o.InList)]


def _invalid(doc):
    return {o.Name for o in doc.Objects if not o.isValid()}


def _put_in_body(body, root, below, new):
    """False if FreeCAD does not allow the object in a body."""
    tip = body.Tip
    try:
        if below is not None and below in body.Group:
            body.insertObject(root, below, True)
        else:
            body.addObject(root)
    except Exception:  # FreeCAD's exceptions have no common class
        return False
    # what it was made from, e.g. its sketch, comes first
    parts = [o for o in root.OutListRecursive if o in new and o not in body.Group]
    for part in reversed(parts):
        try:
            body.insertObject(part, root, False)
        except Exception:
            pass  # e.g. a spreadsheet: it stays outside the body
    if root.isDerivedFrom("PartDesign::Feature"):
        if tip is None or below == tip:
            body.Tip = root
        root.ViewObject.Visibility = body.Tip == root
    return True


def _put_in_group(group, root, below):
    if root.isDerivedFrom("PartDesign::Feature"):
        return False  # works only in a body
    old = [o for o in group.Group if o != root]
    if root not in group.Group:
        group.addObject(root)
    if root not in group.Group:
        return False
    if below in old:
        added = [o for o in group.Group if o not in old and o != root]
        at = old.index(below) + 1
        group.Group = old[:at] + added + [root] + old[at:]
    return True


class _Paste:
    """FreeCAD's own paste, and the move. A command, because FreeCAD makes one undo step of it."""

    def __init__(self):
        self.running, self.roots, self.failed = False, [], False

    def GetResources(self):
        return {
            "MenuText": "Paste next to the selected object",
            "ToolTip": "Paste into the same folder, part or body as the selected object",
        }

    def IsActive(self):
        return Gui.isCommandActive("Std_Paste")

    def Activated(self):
        from PySide import QtCore

        if not self.running:  # from the command search
            QtCore.QTimer.singleShot(0, paste)
            return
        doc = App.ActiveDocument
        selection = Gui.Selection.getSelection()
        before, invalid = {o.Name for o in doc.Objects}, _invalid(doc)
        Gui.runCommand("Std_Paste")
        new = [o for o in doc.Objects if o.Name not in before]
        self.roots = _roots(new)
        if not selection or selection[-1].Document != doc:
            return
        try:
            self.move(doc, new, _places(selection[-1]), invalid)
        except Exception as error:
            App.Console.PrintLog("Vim bindings: paste: %s\n" % error)
            self.failed = True

    def move(self, doc, new, places, invalid):
        bodies = False
        for root in self.roots:
            for place in places:
                container, below = place
                if container.isDerivedFrom(BODY):
                    done = _put_in_body(container, root, below, new)
                    bodies = bodies or done
                else:
                    done = _put_in_group(container, root, below)
                if done:
                    place[1] = root
                    break
        if bodies:
            doc.recompute()
            self.failed = bool(_invalid(doc) - invalid)


_command = _Paste()


def paste():
    """Paste and select the new objects. False if there are none to select."""
    doc = App.ActiveDocument
    if doc is None or not doc.UndoMode:
        Gui.runCommand("Std_Paste")
        return False
    if COMMAND not in Gui.listCommands():
        Gui.addCommand(COMMAND, _command)
    _command.running, _command.roots, _command.failed = True, [], False
    try:
        Gui.runCommand(COMMAND)
    finally:
        _command.running = False
    if _command.failed:  # never leave a broken body: keep FreeCAD's own result
        doc.undo()
        before = {o.Name for o in doc.Objects}
        Gui.runCommand("Std_Paste")
        roots = _roots([o for o in doc.Objects if o.Name not in before])
    else:
        roots = _command.roots
    if roots:
        Gui.Selection.clearSelection()
        for root in roots:
            Gui.Selection.addSelection(root)
    return bool(roots)
