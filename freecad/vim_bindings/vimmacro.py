# SPDX-License-Identifier: MIT
"""Ten macro slots, by default on <leader>m and <leader>M."""

import os
import sys

import FreeCAD as App
import FreeCADGui as Gui

from . import keys, vimpick, vimui
from .keys import SLOTS

ENDINGS = (".fcmacro", ".py")


def _get(slot):
    """(kind, content); kind is 'file', 'cmd', 'ex' or ''."""
    kind, _, content = vimui.settings().GetString("Macro" + slot, "").partition(":")
    return kind, content


def _set(slot, kind, content):
    if kind:
        vimui.settings().SetString("Macro" + slot, kind + ":" + content)
        vimui.message("%s: %s" % (shown(slot), title(slot)), 4000)
    else:
        vimui.settings().RemString("Macro" + slot)
        vimui.message("%s is empty now" % shown(slot), 4000)


def shown(slot):
    return keys.active.keys_of("macro_run_" + slot) or "macro " + slot


def title(slot):
    kind, content = _get(slot)
    if kind == "file":
        return os.path.splitext(os.path.basename(content))[0]
    if kind == "cmd":
        try:
            text = Gui.Command.get(content).getInfo().get("menuText") or content
            return text.replace("&", "")
        except Exception:
            return content
    return ":" + content if kind == "ex" else "-"


def macro_files():
    found = {}
    for top in (App.getUserMacroDir(True), App.getUserMacroDir()):
        for folder, folders, names in os.walk(top):
            folders[:] = [f for f in folders if not f.startswith((".", "__"))]
            for name in names:
                if name.lower().endswith(ENDINGS):
                    path = os.path.join(folder, name)
                    found[os.path.realpath(path)] = os.path.relpath(path, top)
    return sorted(((shown, path) for path, shown in found.items()), key=lambda f: f[0].lower())


def run_file(path):
    if not os.path.isfile(path):
        vimui.error("Macro file not found: " + path)
        return
    folder = os.path.dirname(path)
    sys.path.insert(0, folder)
    try:
        with open(path, encoding="utf-8") as f:
            code = compile(f.read(), path, "exec")
        exec(
            code,
            {
                "__name__": "__main__",
                "__file__": path,
                "App": App,
                "FreeCAD": App,
                "Gui": Gui,
                "FreeCADGui": Gui,
            },
        )
    except SystemExit:
        pass
    except Exception as error:
        import traceback

        App.Console.PrintError(traceback.format_exc())
        vimui.error("%s: %s: %s" % (os.path.basename(path), type(error).__name__, error))
    finally:
        if folder in sys.path:
            sys.path.remove(folder)


def run(slot):
    kind, content = _get(slot)
    if kind == "file":
        run_file(content)
    elif kind == "cmd":
        if content in Gui.listCommands():
            Gui.runCommand(content)
        else:
            vimui.error("%s is not loaded: open its workbench once" % content)
    elif kind == "ex":
        from . import vimcmd

        vimcmd.execute(content)
    else:
        assign(slot)


def assign(slot):
    """Pick a macro file or a FreeCAD command for this slot."""
    picker = vimpick.Picker("Assign " + shown(slot), lambda v: _set(slot, *v))
    if _get(slot)[0]:
        picker.rows.append(("Clear this slot", "now: " + title(slot), ("", "")))
    picker.rows += [(shown, "macro", ("file", path)) for shown, path in macro_files()]
    picker.rows += [(text, about, ("cmd", name)) for text, about, name in vimpick.command_rows()]
    picker.refresh()
    picker.show()
    picker.prompt.setFocus()


def command(arg, bang):
    """:macro            list      :macro 3           choose
    :macro 3 w | Std_ViewFitAll    :macro! 3          clear"""
    from .vimcmd import CommandError

    slot, _, text = arg.partition(" ")
    text = text.strip()
    if not slot:
        picker = vimpick.Picker("Macros", run)
        picker.rows = [("%s   %s" % (s, title(s)), "", s) for s in SLOTS]
        picker.refresh()
        picker.show()
        picker.prompt.setFocus()
        return
    if len(slot) != 1 or slot not in SLOTS:
        raise CommandError("Macro slots are 1 to 9 and 0")
    if bang:
        _set(slot, "", "")
    elif not text:
        assign(slot)
    else:
        files = {shown.lower(): path for shown, path in macro_files()}
        path = os.path.expanduser(text)
        if text.lower() in files:
            _set(slot, "file", files[text.lower()])
        elif path.lower().endswith(ENDINGS) and os.path.isfile(path):
            _set(slot, "file", os.path.abspath(path))
        elif text in Gui.listCommands():
            _set(slot, "cmd", text)
        else:
            _set(slot, "ex", text.lstrip(":"))
