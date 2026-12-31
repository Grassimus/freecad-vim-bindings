#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Record docs/demo.gif, the animation in the README. Needs ffmpeg.

It runs FreeCAD in a throwaway profile with invented files and the built-in
keys. Only FreeCAD's own windows are drawn, never the screen. One picture is
taken after each key and shown for a set time, so the speed of the computer
does not matter.

record_demo.py [folder]   folder: keep the single pictures there
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(os.environ.get("DEMO_ROOT") or Path(__file__).resolve().parents[1])
WIDTH, HEIGHT, BAR = 900, 590, 54  # the window and the caption below it
TOOLBARS = ("File", "Edit", "Workbench", "View", "Part Design Modeling Features")
SCALE = "1.25"  # keeps the text sharp in the README


def record():
    """Start FreeCAD with this script, then turn the pictures into a GIF."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from freecad_env import CMD, GUI, WINDOWS, make_link, mod_folder, program, remove_link

    with tempfile.TemporaryDirectory(prefix="vim-demo-", ignore_cleanup_errors=True) as home:
        home = Path(home).resolve()
        frames = Path(sys.argv[1] if len(sys.argv) > 1 else home / "frames").resolve()
        frames.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        env |= dict.fromkeys(
            ("HOME", "USERPROFILE", "FREECAD_USER_HOME", "LOCALAPPDATA"), str(home)
        )
        env |= {
            "RESULT": str(home / "result.json"),
            "DEMO_ROOT": str(ROOT),
            "DEMO_FRAMES": str(frames),
            "QT_SCALE_FACTOR": SCALE,
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        mod = mod_folder(env)
        if home not in mod.resolve().parents:
            raise SystemExit(f"Stopped: FreeCAD would use your real profile ({mod})")
        code = "import FreeCAD; print('RES=' + FreeCAD.getResourceDir())"
        (home / "projects").mkdir()
        out = subprocess.run(
            [program(CMD, "FREECADCMD"), "-c", code],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=env,
        ).stdout
        resources = Path(out.split("RES=", 1)[1].splitlines()[0].strip())
        settings = home / "demo.cfg"
        shutil.copy(resources / "Gui/PreferencePacks/FreeCAD Dark/FreeCAD Dark.cfg", settings)
        mod.mkdir(parents=True, exist_ok=True)
        link = mod / ROOT.name
        command = [program(GUI, "FREECAD"), "--user-cfg", str(settings), __file__]
        if not WINDOWS:
            env["QT_QPA_PLATFORM"] = "xcb"
            env.pop("WAYLAND_DISPLAY", None)
            if shutil.which("openbox"):
                command = ["sh", "-c", 'openbox & exec "$@"', "sh", *command]
            command = ["xvfb-run", "-a", "-s", "-screen 0 1600x1000x24", *command]
        make_link(link, ROOT)
        try:
            done = subprocess.run(
                command, env=env, cwd=home / "projects", capture_output=True, text=True, timeout=300
            )
        finally:
            remove_link(link)  # before the temporary folder is deleted
        result = home / "result.json"
        if not result.exists() or result.read_text() != "{}":
            print(result.read_text() if result.exists() else "no result")
            raise SystemExit((done.stdout + done.stderr)[-3000:])
        target = ROOT / "docs/demo.gif"
        colours = "split[a][b];[a]palettegen=max_colors=128:stats_mode=full[p];[b][p]"
        colours += "paletteuse=dither=none:diff_mode=rectangle"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", "frames.txt"]
            + ["-vf", colours, "-fps_mode", "vfr", "-loop", "0", str(target)],
            cwd=frames,
            check=True,
        )
        print(f"{target}: {target.stat().st_size / 1e6:.2f} MB")


def play():
    """Runs inside FreeCAD."""
    sys.path.insert(0, str(ROOT / "tests/gui"))
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    from FreeCAD import Vector
    from harness import app, keys, launch, main, wait
    from PySide import QtCore, QtGui

    frames = Path(os.environ["DEMO_FRAMES"])
    projects = Path(os.environ["HOME"], "projects")
    shown = []  # (file, seconds)

    def picture(pressed, about, seconds):
        """Draw the main window, the windows above it and the caption."""
        wait(60)
        size = QtCore.QSize(WIDTH, HEIGHT + BAR)
        ratio = main.devicePixelRatioF()
        image = QtGui.QPixmap(size * ratio)
        image.setDevicePixelRatio(ratio)
        image.fill(QtGui.QColor("#16181c"))
        p = QtGui.QPainter(image)
        p.drawPixmap(0, 0, main.grab())
        origin = main.mapToGlobal(QtCore.QPoint(0, 0))
        for w in app.topLevelWidgets():
            if w is main or not w.isVisible() or w.width() < 5:
                continue
            at = w.mapToGlobal(QtCore.QPoint(0, 0)) - origin
            if isinstance(w, QtGui.QDialog):  # with a title bar, as on the screen
                box = QtCore.QRect(at.x() - 1, at.y() - 27, w.width() + 2, w.height() + 28)
                p.fillRect(box, QtGui.QColor("#5a5f68"))
                bar = QtCore.QRect(at.x(), at.y() - 26, w.width(), 26)
                p.fillRect(bar, QtGui.QColor("#2b2e34"))
                p.setPen(QtGui.QColor("#e6e6e6"))
                p.drawText(bar, QtCore.Qt.AlignCenter, w.windowTitle())
            p.drawPixmap(at, w.grab())
        font = QtGui.QFont("DejaVu Sans" if sys.platform != "win32" else "Segoe UI")
        font.setPixelSize(21)
        font.setBold(True)
        p.setFont(font)
        x, middle = 18, HEIGHT + BAR // 2
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        for key in pressed.split():
            wide = max(34, p.fontMetrics().horizontalAdvance(key) + 20)
            cap = QtCore.QRect(x, middle - 17, wide, 34)
            p.setPen(QtGui.QColor("#8a919c"))
            p.setBrush(QtGui.QColor("#343942"))
            p.drawRoundedRect(cap, 6, 6)
            p.setPen(QtGui.QColor("#ffffff"))
            p.drawText(cap, QtCore.Qt.AlignCenter, key)
            x += wide + 7
        font.setBold(False)
        p.setFont(font)
        p.setPen(QtGui.QColor("#d5d9e0"))
        p.drawText(x + 9, HEIGHT, WIDTH, BAR, QtCore.Qt.AlignVCenter, about)
        p.end()
        name = f"{len(shown):03}.png"
        image.save(str(frames / name))
        shown.append((name, seconds))

    def type_text(text, pressed, about, seconds=0.11):
        for c in text:
            keys(c)
            picture(pressed, about, seconds)

    def press(typed, pressed, about, seconds, patience=300):
        keys(typed)
        wait(patience)
        picture(pressed, about, seconds)

    def body(name, outline, thick, holes, plane):
        """A document with one pad, one row of holes and round edges."""
        doc = App.newDocument(name)
        part = doc.addObject("PartDesign::Body", "Body")

        def sketch(label, shapes, support):
            s = part.newObject("Sketcher::SketchObject", label)
            s.AttachmentSupport = [(doc.getObject(support), "")]
            s.MapMode = "FlatFace"
            s.addGeometry(shapes)
            s.Visibility = False
            return s

        corners = [Vector(*c) for c in outline]
        lines = [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]
        pad = part.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch("Profile", lines, plane)
        pad.Length, pad.SideType = thick, "Symmetric"
        doc.recompute()
        for label, support, places in holes:
            circles = [Part.Circle(Vector(x, y), Vector(0, 0, 1), r) for x, y, r in places]
            pocket = part.newObject("PartDesign::Pocket", label)
            pocket.Profile = sketch(label + "Sketch", circles, support)
            pocket.Type, pocket.SideType = "ThroughAll", "Symmetric"
            doc.recompute()
        return doc, part

    def finish_part(doc, part, corners, colour, file):
        """Round the corners, which are given as points on their edges, and save."""
        last = part.Tip
        edges = [
            f"Edge{n}"
            for n, e in enumerate(last.Shape.Edges, 1)
            if any(e.distToShape(Part.Vertex(*c))[0] < 0.01 for c in corners)
        ]
        fillet = part.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base, fillet.Radius = (last, edges), 8
        doc.recompute()
        part.ViewObject.ShapeAppearance = [App.Material(DiffuseColor=colour)]
        for o in part.Group:
            o.Visibility = o is fillet
            if o.isDerivedFrom("PartDesign::Feature"):
                o.ViewObject.ShapeAppearance = [App.Material(DiffuseColor=colour)]
        view = Gui.getDocument(doc.Name).ActiveView
        view.viewIsometric()
        view.fitAll()
        doc.saveAs(str(projects / file))
        Gui.getDocument(doc.Name).Modified = False

    def set_up():
        """Two parts, some more file names, and a tidy window."""
        app.setCursorFlashTime(0)  # the text cursor must not blink between pictures
        view = App.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("EnableSelection", False)  # keep the part in its own colour
        notes = App.ParamGet("User parameter:BaseApp/Preferences/NotificationArea")
        notes.SetBool("NotificationAreaEnabled", False)
        main.showNormal()
        main.resize(WIDTH, HEIGHT)
        for file in (
            "gearbox/housing",
            "gearbox/input-shaft",
            "gearbox/output-shaft",
            "lamp/arm",
            "lamp/base",
            "lamp/shade",
            "printer/fan-duct",
            "printer/spool-holder",
        ):
            (projects / file).parent.mkdir(parents=True, exist_ok=True)
            (projects / f"{file}.FCStd").touch()
        (projects / "shelf").mkdir()
        doc, part = body(
            "Plate",
            [(-32, 0), (32, 0), (32, 6), (-32, 6)],
            48,
            [
                ("Holes", "XY_Plane", [(x, y, 3.5) for x in (-22, 22) for y in (-14, 14)]),
                ("Bore", "XY_Plane", [(0, 0, 11)]),
            ],
            "XZ_Plane",
        )
        corners = [(x, y, 3) for x in (-32, 32) for y in (-24, 24)]
        finish_part(doc, part, corners, (0.85, 0.6, 0.3), "lamp/wall-plate.FCStd")
        App.closeDocument(doc.Name)
        doc, part = body(
            "Shelf",
            [(0, 0), (60, 0), (60, 8), (8, 8), (8, 50), (0, 50)],
            50,
            [
                ("Holes", "XY_Plane", [(38, -12, 4.5), (38, 12, 4.5)]),
                ("Bore", "YZ_Plane", [(0, 30, 9)]),
            ],
            "XZ_Plane",
        )
        ends = [(60, y, 4) for y in (-25, 25)] + [(4, y, 50) for y in (-25, 25)]
        finish_part(doc, part, ends, (0.55, 0.68, 0.82), "shelf/shelf.FCStd")
        for bar in main.findChildren(QtGui.QToolBar):
            bar.setVisible(bar.objectName() in TOOLBARS)
        for area in main.findChildren(QtGui.QMdiArea):
            for tab in area.subWindowList():
                if "Start" in tab.windowTitle():
                    tab.close()
        wait(300)
        tree = next(
            t
            for t in main.findChildren(QtGui.QTreeWidget)
            if t.isVisible() and t.metaObject().className() == "Gui::TreeWidget"
        )
        tree.setFocus()
        tree.setCurrentItem(tree.findItems("Body", QtCore.Qt.MatchRecursive)[0])
        wait(500)
        for dock in main.findChildren(QtGui.QDockWidget):
            if dock.objectName() == "Tasks":  # its overlay would come back
                dock.setParent(None)
            dock.setVisible(dock.objectName() == "Model")
        for w in main.findChildren(QtGui.QWidget):
            if w.metaObject().className().startswith("Gui::Overlay"):
                w.hide()
        Gui.getDocument(doc.Name).ActiveView.fitAll()
        main.statusBar().clearMessage()
        wait(500)

    def scene():
        set_up()
        picture("", "Vim keys for FreeCAD", 1.5)
        press("cc", "c c", "rename the selected object", 0.9)
        type_text("Bracket", "c c", "rename the selected object")
        press("\r", "Enter", "keep the new name", 0.9)
        press("^l", "Ctrl+l", "go right, to the 3D view", 1.2)
        press("^h", "Ctrl+h", "go left, back to the tree", 1.2)
        press(":", ":", "command line", 0.6)
        press("w", ": w", "save", 0.7)
        press("\r", ": w Enter", "save", 1.0)
        press("\\", "\\", "leader key: a box lists the next keys", 1.4, 1200)
        press("s", "\\ s", "search ...", 0.9, 1200)
        press("f", "\\ s f", "find a file", 1.0, 500)
        type_text("plate", "\\ s f", "find a file", 0.16)
        shown[-1] = (shown[-1][0], 0.8)
        press("\r", "Enter", "open it", 1.8, 1500)
        lines = [f"file '{name}'\nduration {seconds}" for name, seconds in shown]
        lines.append(f"file '{shown[-1][0]}'")  # or the last duration is ignored
        (frames / "frames.txt").write_text("\n".join(lines))
        return {}

    launch(scene)


if "DEMO_FRAMES" in os.environ:
    play()
else:
    record()
