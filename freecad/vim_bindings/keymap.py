# SPDX-License-Identifier: MIT
"""Key notation, mappings and their lookup. No Qt or FreeCAD imports.

A key is one string: a character as typed ("j", "G", " "), or a name in nvim's
notation ("<CR>", "<Esc>", "<C-d>", "<F7>"). A mapping has a tuple of them.
"""

import re
import sys

MAC = sys.platform == "darwin"
LEADER = "<leader>"
MODES = ("n", "i", "v")
PANELS = {  # name -> heading in the help
    "tree": "Tree",
    "properties": "Properties",
    "tasks": "Tasks",
    "list": "Lists in the task panel and in dialogs, and dropdown lists",
    "sheet": "Spreadsheet",
    "view": "3D view",
    "text": "Text fields",
    "picker": "Search dialogs",
    "cmdline": "Command line",
}
OTHER = "other"  # any widget that belongs to none of these panels
OWN_KEYS = ("text", "picker", "cmdline")  # a mapping has to name these panels

NAMES = {
    "space": " ",
    "lt": "<",
    "bar": "|",
    "bslash": "\\",
    "cr": "<CR>",
    "enter": "<CR>",
    "return": "<CR>",
    "esc": "<Esc>",
    "tab": "<Tab>",
    "bs": "<BS>",
    "del": "<Del>",
    "up": "<Up>",
    "down": "<Down>",
    "left": "<Left>",
    "right": "<Right>",
    "home": "<Home>",
    "end": "<End>",
    "pageup": "<PageUp>",
    "pagedown": "<PageDown>",
}
SHOWN = {" ": "Space", "<CR>": "Enter", "<BS>": "Backspace"}


class KeymapError(ValueError):
    """A key, mode or panel that does not exist."""


def with_modifiers(key, ctrl=False, shift=False):
    """The name of a key pressed with Ctrl or Shift."""
    if not ctrl and shift and len(key) == 1 and key.isalpha():
        return key.upper()
    if not ctrl and not shift:
        return key
    base = {" ": "Space", "<": "lt"}.get(key, key.strip("<>") or key)
    if len(base) == 1:
        base = base.lower()
    return "<%s%s%s>" % ("C-" if ctrl else "", "S-" if shift else "", base)


def pressed(name, code, text, ctrl=False, shift=False, alt=False, meta=False, mac=MAC):
    """The key of an event, or "" if it is none of ours (e.g. Shift alone).

    name: notation of a key without a character, or None. code and text: Qt's.
    On macOS, Qt calls the Command key Ctrl and the Control key Meta. <C-...> is
    the Control key everywhere; Command belongs to FreeCAD.
    """
    if mac:
        ctrl, meta = meta, ctrl
        if meta:
            return ""  # with a letter as its text
    if name:
        if alt or meta:
            return ""
        return with_modifiers(name, ctrl, shift and name not in ("<CR>", "<Esc>", "<S-Tab>"))
    if ctrl and not (alt or meta):
        return with_modifiers(chr(code), True, shift) if 32 <= code < 127 else ""
    if not text or not text.isprintable():  # AltGr characters are printable
        return ""
    return "<S-Space>" if text == " " and shift else text


def _special(name):
    """The key that <name> stands for."""
    if name.lower() == "leader":
        return LEADER
    ctrl = shift = False
    while len(name) > 2 and name[1] == "-":
        modifier, name = name[0].lower(), name[2:]
        if modifier == "c":
            ctrl = True
        elif modifier == "s":
            shift = True
        else:
            raise KeymapError(
                "<%s-...> is not supported, only <C-...> and <S-...>" % modifier.upper()
            )
    if re.fullmatch(r"[fF]([1-9]|[12]\d|3[0-5])", name):
        key = "<%s>" % name.upper()
    elif name.lower() in NAMES:
        key = NAMES[name.lower()]
    elif len(name) == 1 and (ctrl or shift):
        key = name
    else:
        raise KeymapError("Unknown key: <%s>" % name)
    return with_modifiers(key, ctrl, shift)


def parse(lhs):
    """The keys in nvim's notation: "<leader>sf" -> ("<leader>", "s", "f")."""
    if not isinstance(lhs, str) or not lhs:
        raise KeymapError("Expected keys such as '<leader>sf', got %r" % (lhs,))
    return tuple(
        _special(part[1:-1]) if len(part) > 2 else part for part in re.findall(r"<[^<>\s]+>|.", lhs)
    )


def show(keys):
    """For people: ("<C-d>",) -> "Ctrl+d"."""
    result = []
    for key in keys:
        if key in SHOWN:
            key = SHOWN[key]
        elif len(key) > 2 and key[0] == "<":
            key = key[1:-1].replace("C-", "Ctrl+").replace("S-", "Shift+")
            key = key.replace("CR", "Enter").replace("BS", "Backspace")
        result.append(key)
    plain = all(len(k) == 1 for k in result)
    return ("" if plain else " ").join(result)


def _joined(shown):
    """Ten macro slots are too many to list."""
    return "%s ... %s" % (shown[0], shown[-1]) if len(shown) > 8 else "  ".join(shown)


class Action:
    """Something a key can do. Either run it, or give code to the panel's module."""

    def __init__(self, name, desc, panels=None, code=None):
        self.name, self.desc, self.panels, self.code = name, desc, panels, code
        self.modes = set()  # those of its built-in keys
        self.run = None  # set by vimnav for the actions that have no code

    def __call__(self):
        perform(self)


def perform(_action):
    """Run an action from a user's function. Set by vimnav."""
    raise RuntimeError("FreeCAD is not running")


class Mapping:
    def __init__(self, mode, keys, action, desc="", panels=None, user=False, explicit=False):
        self.mode, self.keys, self.action, self.desc = mode, keys, action, desc
        self.panels = panels  # None: everywhere but in OWN_KEYS
        self.user = user  # from the config file
        self.explicit = explicit  # the user named the panel

    @property
    def code(self):
        return getattr(self.action, "code", None)

    @property
    def name(self):
        return getattr(self.action, "name", "")

    def applies(self, panel):
        return panel not in OWN_KEYS if self.panels is None else panel in self.panels


class Keymap:
    def __init__(self):
        self.mappings, self.groups, self.leader = [], {}, ("\\",)  # vim's default
        self.log = None  # a list: collects the changes, see keychanges.merge()

    def copy(self):
        new = Keymap()
        new.replace(self)
        return new

    def replace(self, other):
        """Take over everything from other, so that references to self stay valid."""
        self.mappings = list(other.mappings)
        self.groups, self.leader = dict(other.groups), other.leader

    def expand(self, keys):
        return tuple(k for key in keys for k in (self.leader if key == LEADER else (key,)))

    # -- changing ---------------------------------------------------------
    def add(self, new):
        """Add a mapping. It replaces those for the same keys and panels."""
        if self.log is not None:
            self.log.append((Keymap.add, (new,)))
        at = None
        for old in list(self.mappings):
            if old.mode != new.mode or self.expand(old.keys) != self.expand(new.keys):
                continue
            if old.panels == new.panels:
                at = self.mappings.index(old)
                self.mappings.remove(old)
            elif old.panels and new.panels:
                self._take_away(old, new.panels)
        if at is None:
            self.mappings.append(new)
        else:
            self.mappings.insert(at, new)

    def remove(self, mode, keys, panels=None):
        """Remove a mapping. False if there was none."""
        if self.log is not None:
            self.log.append((Keymap.remove, (mode, keys, panels)))
        found = [
            m
            for m in self.mappings
            if m.mode == mode
            and self.expand(m.keys) == self.expand(keys)
            and (
                m.panels is not None and any(p in panels for p in m.panels)
                if panels
                else mode == "i" or m.panels is None or not set(m.panels) <= set(OWN_KEYS)
            )
        ]
        for m in found:
            if not panels:
                self.mappings.remove(m)
            else:
                self._take_away(m, panels)
        return bool(found)

    def _take_away(self, m, panels):
        at, left = self.mappings.index(m), tuple(p for p in m.panels if p not in panels)
        self.mappings.remove(m)
        if left:
            self.mappings.insert(
                at, Mapping(m.mode, m.keys, m.action, m.desc, left, m.user, m.explicit)
            )

    # -- looking up -------------------------------------------------------
    def _candidates(self, mode, panel, typed, everywhere=True):
        for m in self.mappings:
            if m.mode == mode and m.applies(panel) and (everywhere or m.panels is not None):
                keys = self.expand(m.keys)
                if keys[: len(typed)] == typed:
                    yield m, len(keys) == len(typed)

    def resolve(self, mode, panel, typed, everywhere=True):
        """(mapping for typed or None, could more keys follow?)

        The config file wins over built-in keys, then the panel over everywhere.
        A mapping from the config file also hides longer built-in ones.
        """
        best, longer = None, []
        for m, complete in self._candidates(mode, panel, typed, everywhere):
            if not complete:
                longer.append(m)
            elif best is None or self._rank(m) > self._rank(best):
                best = m
        if best is not None and best.user:
            longer = [m for m in longer if m.user]
        return best, bool(longer)

    @staticmethod
    def _rank(m):
        return m.user, m.panels is not None

    def following(self, mode, panel, typed):
        """[(next key, mapping, or name of the group)] for the which-key box."""
        rows, seen = [], set()
        for m, complete in self._candidates(mode, panel, typed):
            keys = self.expand(m.keys)
            if complete or keys[len(typed)] in seen:
                continue
            key = keys[len(typed)]
            seen.add(key)
            exact, _ = self.resolve(mode, panel, typed + (key,))
            rows.append((key, exact or self.group(typed + (key,))))
        return rows

    def starting(self, mode, panel, typed):
        return [m for m, _ in self._candidates(mode, panel, typed)]

    def is_shared(self, mode, panel, typed):
        """Do these keys belong only to mappings without a panel?"""
        found = self.starting(mode, panel, typed)
        return bool(found) and all(m.panels is None for m in found)

    def keys_for(self, mode, panel, name):
        """The key tuples that lead to an action."""
        return [
            self.expand(m.keys)
            for m in self.mappings
            if m.mode == mode and m.name == name and m.applies(panel)
        ]

    def group(self, typed):
        for keys, name in self.groups.items():
            if self.expand(keys) == typed:
                return name
        return "..."

    def keys_of(self, name):
        """How to reach an action, for messages; "" if no key does it."""
        found = next((m for m in self.mappings if m.name == name), None)
        return show(self.expand(found.keys)) if found else ""

    # -- the help ---------------------------------------------------------
    def rows(self, notes=()):
        """[(heading, [(keys, description)])] of everything that is mapped."""
        sections = {"Everywhere": {}, "Leader": {}}
        for m in self.mappings:
            if not m.user and self._hidden(m):
                continue
            shown = show(self.expand(m.keys))
            for heading in self._headings(m):
                keys = sections.setdefault(heading, {}).setdefault(m.desc or m.name, [])
                if shown not in keys:
                    keys.append(shown)
        for heading, keys, desc in notes:
            sections.setdefault(heading, {}).setdefault(desc, []).append(keys)
        leader = "%s (leader)" % show(self.leader)
        return [
            (leader if heading == "Leader" else heading, [(_joined(k), d) for d, k in rows.items()])
            for heading, rows in sections.items()
            if rows
        ]

    def _hidden(self, m):
        """Does a mapping from the config file take these keys everywhere?"""
        keys = self.expand(m.keys)
        for panel in m.panels or (OTHER,):
            if self.resolve(m.mode, panel, keys)[0] is m:
                return False
        return True

    @staticmethod
    def _headings(m):
        if m.keys[0] == LEADER:
            return ["Leader"]
        if m.panels is None or len(m.panels) > 2:
            return ["Everywhere"]
        mode = {"n": "normal", "i": "insert", "v": "visual"}[m.mode]
        return [
            "Text fields, %s mode" % mode if p == "text" else PANELS[p]
            for p in m.panels
            if p in PANELS
        ]


class Sequence:
    """Collects keys until they form a mapping."""

    def __init__(self, keymap):
        self.keymap = keymap
        self.clear()

    def clear(self):
        self.typed, self.exact = (), None  # exact: mapping that typed already completes

    def peek(self, key, mode, panel, everywhere=True):
        """(mappings to run, typed, exact) after this key, or None if it is not used."""
        typed = self.typed + (key,)
        exact, longer = self.keymap.resolve(mode, panel, typed, everywhere)
        if longer:
            return [], typed, exact
        if exact is not None:
            return [exact], (), None
        if not self.typed:
            return None
        # the keys so far lead nowhere
        if self.exact is None and self.keymap.is_shared(mode, panel, self.typed):
            return [], (), None  # like which-key: an unknown key cancels
        done = [self.exact] if self.exact is not None else []
        fresh = Sequence(self.keymap).peek(key, mode, panel, everywhere)
        if fresh is None:
            return (done, (), None) if done else None
        return done + fresh[0], fresh[1], fresh[2]

    def feed(self, key, mode, panel, everywhere=True):
        """Like peek, and remember the result. Returns the mappings to run or None."""
        result = self.peek(key, mode, panel, everywhere)
        self.clear()
        if result is None:
            return None
        run, self.typed, self.exact = result
        return run
