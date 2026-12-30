# SPDX-License-Identifier: MIT
"""Read the user's init.py. No Qt or FreeCAD imports.

The file gets two names: vim, with the few parts of nvim's that exist here, and
fc, with this addon's actions. Nothing is applied until the whole file worked.
"""

import difflib
import os
import re
import tokenize
import traceback

from . import keys
from .keymap import LEADER, MODES, OWN_KEYS, PANELS, KeymapError, Mapping, parse


class ConfigError(Exception):
    """A mistake in the config file; the message names the file and line."""


def path(environ=os.environ, windows=os.name == "nt"):
    home = os.path.expanduser("~")
    if windows:
        base = environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    else:
        base = environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return os.path.join(base, "freecad-vim", "init.py")


def _missing(where, name, known):
    close = difflib.get_close_matches(name, known, 1)
    hint = "did you mean %s.%s?" % (where, close[0]) if close else "see docs/SPEC.md"
    if len(known) < 6:
        hint = "there is only " + ", ".join("%s.%s" % (where, k) for k in known)
    return KeymapError("%s.%s does not exist here: %s" % (where, name, hint))


class _Names:
    """An object that only has the given names, and says so."""

    def __init__(self, where, **names):
        self.__dict__.update(names)
        self.__dict__["_where"], self.__dict__["_known"] = where, sorted(names)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        raise _missing(self._where, name, self._known)

    def __setattr__(self, name, _value):
        if name in self._known:
            raise KeymapError("%s.%s cannot be replaced" % (self._where, name))
        raise _missing(self._where, name, self._known)


class _Globals:
    """vim.g"""

    def __init__(self, keymap):
        self.__dict__["_keymap"] = keymap

    def __setattr__(self, name, value):
        if name != "mapleader":
            raise _missing("vim.g", name, ["mapleader"])
        leader = parse(value)
        if LEADER in leader:
            raise KeymapError("mapleader cannot be <leader>")
        self._keymap.leader = leader

    def __getattr__(self, name):
        if name != "mapleader":
            raise _missing("vim.g", name, ["mapleader"])
        return "".join(self._keymap.leader)


class _Options:
    """vim.o"""

    def __init__(self, options, check, names):
        self.__dict__.update(_options=options, _check=check, _names=names)

    def __setattr__(self, name, value):
        if name not in self._names:
            raise _missing("vim.o", name, self._names)
        self._check(name, value)
        self._options[name] = value

    def __getattr__(self, name):
        if name in self._options:
            return self._options[name]
        if name in self._names:
            raise KeymapError("vim.o.%s is not set in this file" % name)
        raise _missing("vim.o", name, self._names)


def _modes(mode):
    modes = [mode] if isinstance(mode, str) else list(mode)
    for m in modes:
        if m not in MODES:
            raise KeymapError("Unknown mode %r: use 'n', 'i', 'v' or a list of them" % (m,))
    if not modes:
        raise KeymapError("No mode given")
    return modes


def _panels(panel):
    if panel is None:
        return None
    panels = (panel,) if isinstance(panel, str) else tuple(panel)
    for p in panels:
        if p not in PANELS:
            raise KeymapError("Unknown panel %r: there are %s" % (p, ", ".join(PANELS)))
    return panels or None


class Command:
    """What "<cmd>...<CR>" stands for."""

    def __init__(self, execute, line):
        self.execute, self.line = execute, line

    def __call__(self):
        self.execute(self.line)


class _KeymapApi:
    """vim.keymap"""

    def __init__(self, keymap, execute):
        self._keymap, self._execute = keymap, execute

    def set(self, mode, lhs, rhs, *, desc="", panel=None):
        modes, typed, named = _modes(mode), parse(lhs), _panels(panel)
        action, about = self._action(rhs)
        for m in modes:
            panels = named or getattr(action, "panels", None)
            if m == "i":
                panels = panels or ("text",)
            self._check(m, typed, action, named, panels)
            self._keymap.add(
                Mapping(m, typed, action, desc or about, panels, True, named is not None)
            )

    def delete(self, mode, lhs, *, panel=None):
        typed, panels = parse(lhs), _panels(panel)
        for m in _modes(mode):
            if not self._keymap.remove(m, typed, panels):
                raise KeymapError("No such mapping: %s in mode %s" % (lhs, m))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        raise _missing("vim.keymap", name, ["delete", "set"])

    def _action(self, rhs):
        """(action or function, description)"""
        if isinstance(rhs, keys.Action):
            return rhs, rhs.desc
        if callable(rhs):
            return rhs, getattr(rhs, "__name__", "").replace("<lambda>", "Python function")
        if isinstance(rhs, str):
            command = re.fullmatch(r"<cmd>\s*:*(.+?)\s*<cr>", rhs, re.I | re.S)
            if command:
                line = command.group(1)
                return Command(self._execute, line), ":" + line
            if rhs.lower() == "<esc>":
                return keys.ACTIONS["text_normal"], keys.ACTIONS["text_normal"].desc
        raise KeymapError(
            "Cannot map to %r: use '<cmd>...<CR>', an action such as fc.find_files, "
            "a function, or '<Esc>' in insert mode" % (rhs,)
        )

    @staticmethod
    def _check(mode, typed, action, named, panels):
        if panels and set(panels) & set(OWN_KEYS):
            if typed[0] == "<CR>" and "text" in panels:
                raise KeymapError("Enter always confirms a text field")
            if typed == ("<Esc>",) and "text" in panels and mode == "n":
                raise KeymapError("Esc always cancels a text field")
        if mode == "i" and panels and not set(panels) <= set(OWN_KEYS):
            raise KeymapError("Insert mode exists only in the panels " + ", ".join(OWN_KEYS))
        if not isinstance(action, keys.Action):
            return
        name = "fc." + action.name
        if named and action.panels and not set(named) <= set(action.panels):
            raise KeymapError(
                "%s works only in: %s" % (name, ", ".join(p for p in action.panels if p in PANELS))
            )
        if action.panels and action.code and mode not in action.modes:
            raise KeymapError(
                "%s works only in mode %s" % (name, " and ".join(sorted(action.modes)))
            )


def load(file, check_option, option_names, execute, base=None):
    """(keymap, options) after running the file on top of the built-in keys.

    check_option(name, value) raises ValueError. execute(line) runs a : command.
    """
    keymap = base.copy() if base is not None else keys.default_keymap()
    keymap.log = []
    options = {}

    def group(lhs, name):
        """fc.group("<leader>w", "[W]orkbench") for the which-key box."""
        keymap.groups[parse(lhs)] = str(name)

    names = {
        "__name__": "freecad_vim_config",
        "__file__": file,
        "vim": _Names(
            "vim",
            g=_Globals(keymap),
            o=_Options(options, check_option, list(option_names)),
            keymap=_KeymapApi(keymap, execute),
        ),
        "fc": _Names("fc", group=group, **keys.ACTIONS),
    }
    try:
        with tokenize.open(file) as f:
            source = f.read()
        exec(compile(source, file, "exec"), names)
    except (Exception, SystemExit) as error:
        raise ConfigError(describe(error, file)) from error
    return keymap, options


def describe(error, file):
    """ "init.py:12: what is wrong", with the full path."""
    line = error.lineno if isinstance(error, SyntaxError) else None
    for frame in traceback.extract_tb(error.__traceback__):
        if frame.filename == file:
            line = frame.lineno
    text = str(error) if isinstance(error, KeymapError) else type(error).__name__ + ": "
    if isinstance(error, SyntaxError):
        text += error.msg
    elif not isinstance(error, KeymapError):
        text += str(error)
    return "%s:%s: %s" % (file, line or "?", text)


EXAMPLE = """\
# Keys and options for the Vim Bindings addon. This is Python, with nvim's names.
# :source reads it again. docs/SPEC.md, "Config file", explains everything.

# vim.g.mapleader = " "
# vim.o.timeoutlen = 300        # milliseconds for jj and similar keys
# vim.o.ring = True             # ring around the focused panel
# vim.o.accent = "#cba6f7"
# vim.o.startmode = "insert"    # or "normal"
# vim.o.autocancel = True       # opening an object from a search cancels an open tool

# map = vim.keymap.set

# map("i", "jk", "<Esc>")
# map("n", "<leader>P", "<cmd>PartDesign_Pad<CR>", desc="[P]ad")
# map("n", "<leader>W", "<cmd>wa | qa<CR>", desc="[W]rite all and quit")
# map("n", "o", fc.tree_open, panel="tree", desc="[O]pen")
# fc.group("<leader>o", "[O]pen workbench")
# map("n", "<leader>op", "<cmd>wb Part Design<CR>", desc="[P]art Design")
# vim.keymap.delete("n", "ZQ")
"""
