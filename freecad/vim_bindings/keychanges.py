# SPDX-License-Identifier: MIT
"""Changes to keys made on the preferences page. No Qt or FreeCAD imports.

They are stored apart from init.py, each with its time, and merged with it: for
the same key, the later change wins. A change is a dict:

action  name in keys.ACTIONS, "<cmd>...<CR>", or FUNCTION, which can only be removed
modes   e.g. "nv"
panel   list of panels, or None for those of the action
old     the key that it takes away, or None
new     the key that it adds, or None
time    in seconds, comparable with the modification time of init.py
desc    only if it differs from that of the action
"""

import json

from . import keys
from .config import Command, _KeymapApi
from .keymap import (
    LEADER,
    MAC,
    MODES,
    OTHER,
    OWN_KEYS,
    PANELS,
    KeymapError,
    parse,
    show,
    with_modifiers,
)

FUNCTION = "function"  # a Python function in init.py
MODE_NAMES = {"n": "normal", "i": "insert", "v": "visual"}
DEFAULT, FILE, PAGE = "default", "init.py", "changed here"


def notation(typed):
    """The opposite of parse(): (" ", "p") -> "<Space>p"."""
    return "".join({" ": "<Space>", "<": "<lt>"}.get(key, key) for key in typed)


def with_leader(typed, leader):
    """Write the leader as such, so that the key follows it when it changes."""
    if len(typed) > len(leader) and typed[: len(leader)] == leader:
        return (LEADER,) + typed[len(leader) :]
    return typed


# -- storing --------------------------------------------------------------
def dumps(changes):
    return json.dumps(changes) if changes else ""


def loads(text):
    """(changes, problems). Entries that make no sense are left out."""
    if not text:
        return [], []
    try:
        stored = json.loads(text)
        if not isinstance(stored, list):
            raise ValueError("not a list")
    except ValueError as error:
        return [], ["The stored keys cannot be read: %s" % error]
    changes, problems = [], []
    for entry in stored:
        try:
            changes.append(_checked(entry))
        except (KeymapError, KeyError, TypeError, ValueError) as error:
            problems.append("Skipped a stored key (%s): %s" % (_about(entry), error))
    return changes, problems


def _about(entry):
    if not isinstance(entry, dict):
        return repr(entry)[:60]
    return "%s %s" % (entry.get("action"), entry.get("new") or entry.get("old"))


def _checked(entry):
    if not isinstance(entry, dict):
        raise KeymapError("not an entry")
    change = {name: entry.get(name) for name in ("action", "modes", "panel", "old", "new")}
    change["time"] = float(entry["time"])
    if entry.get("desc"):
        change["desc"] = str(entry["desc"])
    action, modes, panel = change["action"], change["modes"], change["panel"]
    known = isinstance(action, str) and (
        action in keys.ACTIONS or action == FUNCTION or action.startswith("<cmd>")
    )
    if not known:
        raise KeymapError("Unknown action")
    if not isinstance(modes, str) or not modes or set(modes) - set(MODES):
        raise KeymapError("Unknown mode %r" % (modes,))
    if panel is not None and (not isinstance(panel, list) or not panel or set(panel) - set(PANELS)):
        raise KeymapError("Unknown panel %r" % (panel,))
    if change["old"] is None and change["new"] is None:
        raise KeymapError("no key")
    for lhs in (change["old"], change["new"]):
        if lhs is not None:
            parse(lhs)
    return change


# -- merging --------------------------------------------------------------
def action_id(m):
    """How a change names what a mapping does."""
    if m.name:
        return m.name
    if isinstance(m.action, Command):
        return "<cmd>%s<CR>" % m.action.line
    return FUNCTION


def _panels(change):
    if change["panel"] is not None:
        return tuple(change["panel"])
    panels = getattr(keys.ACTIONS.get(change["action"]), "panels", None)
    if panels is None and change["modes"] == "i":
        return ("text",)
    return panels


def _concerns(change, lhs, m, keymap):
    """Is this the mapping that the change took away (old) or added (new)?"""
    panels = _panels(change)
    return (
        m.mode in change["modes"]
        and action_id(m) == change["action"]
        and keymap.expand(m.keys) == keymap.expand(parse(lhs))
        and (panels == m.panels or bool(panels and m.panels and set(panels) & set(m.panels)))
    )


def make(keymap, change, execute=None):
    """Make one change. Raises KeymapError if it breaks a rule."""
    if change["old"] is not None:
        for m in list(keymap.mappings):
            if _concerns(change, change["old"], m, keymap):
                if m.panels is None:
                    keymap.mappings.remove(m)
                else:
                    keymap._take_away(m, _panels(change))
    if change["new"] is not None:
        action = change["action"]
        if action == FUNCTION:
            raise KeymapError("Its function is in init.py: change the key there")
        _KeymapApi(keymap, execute).set(
            list(change["modes"]),
            change["new"],
            keys.ACTIONS.get(action, action),
            desc=change.get("desc", ""),
            panel=change["panel"],
        )


def apply(keymap, changes, execute=None):
    """Make the changes. Returns what was wrong with those that were skipped."""
    problems = []
    for change in changes:
        trial = keymap.copy()
        try:
            make(trial, change, execute)
        except KeymapError as error:
            problems.append("Skipped a stored key (%s): %s" % (_about(change), error))
        else:
            keymap.replace(trial)
    return problems


def merge(file, file_time, changes, execute=None):
    """(keymap, problems) of the defaults, init.py and the page's changes.

    file is the keymap from config.load(), or None. Its changes are made again
    after the page's older ones and before the newer ones.
    """
    keymap = keys.default_keymap()
    if file is None:
        return keymap, apply(keymap, changes, execute)
    keymap.leader, keymap.groups = file.leader, dict(file.groups)
    problems = apply(keymap, [c for c in changes if c["time"] < file_time], execute)
    for function, args in file.log:
        function(keymap, *args)
    problems += apply(keymap, [c for c in changes if c["time"] >= file_time], execute)
    return keymap, problems


# -- the table ------------------------------------------------------------
class Row:
    """A key and what it does, an action without a key, or a key that was removed."""

    def __init__(self, action, desc, panels, modes, typed=(), source="", change=None, own=False):
        self.action, self.desc, self.panels, self.modes = action, desc, panels, modes
        self.typed, self.source, self.change = typed, source, change
        self.own_desc = own  # the desc comes from init.py

    @property
    def group(self):
        if self.panels is None or len(self.panels) > 2:
            return "Everywhere"
        return ", ".join(PANELS[p] for p in self.panels if p in PANELS)

    @property
    def shown(self):
        return show(self.typed)

    @property
    def mode_names(self):
        return ", ".join(MODE_NAMES[m] for m in self.modes)

    def panel(self):
        """The panels as a change stores them: None for those of the action."""
        action = keys.ACTIONS.get(self.action)
        if self.panels is None or self.panels == getattr(action, "panels", None):
            return None
        return [p for p in self.panels if p in PANELS] or None


def rows(keymap, changes):
    """Everything that the page lists."""
    found, live = {}, []
    for m in keymap.mappings:
        if not m.user and keymap._hidden(m):
            continue
        change = next(
            (c for c in reversed(changes) if c["new"] and _concerns(c, c["new"], m, keymap)), None
        )
        change = change if m.user else None
        source, typed, action = FILE if m.user else DEFAULT, keymap.expand(m.keys), action_id(m)
        if change is not None:
            live.append(change)
            source = PAGE
            if change["old"]:
                source += ", was " + show(keymap.expand(parse(change["old"])))
        key = action, m.panels, typed, id(change), m.user, m.desc
        if key in found:
            found[key].modes += m.mode
        else:
            own = m.desc != getattr(m.action, "desc", None)
            found[key] = Row(action, m.desc or m.name, m.panels, m.mode, typed, source, change, own)
    result = list(found.values())
    for change in changes:
        if any(change is c for c in live):
            continue
        action = keys.ACTIONS.get(change["action"])
        if change["new"]:
            source = "changed here, but %s is used for something else" % show(
                keymap.expand(parse(change["new"]))
            )
        else:
            source = "removed here, was " + show(keymap.expand(parse(change["old"])))
        desc = change.get("desc") or getattr(action, "desc", change["action"])
        result.append(
            Row(change["action"], desc, _panels(change), change["modes"], (), source, change)
        )
    listed = {row.action for row in result}
    for name, action in keys.ACTIONS.items():
        if name not in listed:
            result.append(Row(name, action.desc, action.panels, "", source=DEFAULT))
    order = {name: i for i, name in enumerate(keys.ACTIONS)}
    for row in result:
        row.modes = "".join(m for m in "niv" if m in row.modes)
    _tell_apart(result)
    places = list(PANELS)
    result.sort(
        key=lambda r: (
            r.group != "Everywhere",
            places.index(r.panels[0]) if r.panels and r.panels[0] in places else 0,
            order.get(r.action, len(order)),
        )
    )
    return result


def _tell_apart(result):
    """Add the name where several actions of a panel have the same description."""
    names = {}
    for row in result:
        names.setdefault((row.group, row.desc), set()).add(row.action)
    for row in result:
        row.label = row.desc
        if len(names[row.group, row.desc]) > 1 and row.action in keys.ACTIONS:
            words = [w for w in row.action.split("_") if w not in row.desc.split()]
            row.label = "%s (%s)" % (row.desc, " ".join(words))


def matches(row, words):
    text = " ".join((row.group, row.label, row.action, row.mode_names, row.shown, row.source))
    return all(word in text.lower() for word in words.lower().split())


# -- editing --------------------------------------------------------------
def edited(changes, row, new, now, modes=None, panel=None, adding=False):
    """The changes after giving a row another key, or None to remove it."""
    if adding:
        change = {"action": row.action, "modes": modes, "panel": panel, "old": None}
        left = list(changes)
    elif row.change is not None:
        change = dict(row.change)
        left = without(changes, row)
    else:
        change = {
            "action": row.action,
            "modes": row.modes,
            "panel": row.panel(),
            "old": notation(row.typed),
        }
        left = list(changes)
    if row.own_desc and "desc" not in change:
        change["desc"] = row.desc
    change["new"] = notation(new) if new else None
    change["time"] = now
    if change["old"] == change["new"]:  # as before, or added and removed again
        return left
    return left + [change]


def without(changes, row):
    return [c for c in changes if c is not row.change]


def mode_choices(row):
    """The modes that a new key for this action can have, most useful first."""
    action = keys.ACTIONS.get(row.action)
    if action is None:
        possible = row.modes
    elif action.panels and action.code:
        possible = "".join(m for m in "niv" if m in action.modes)
    else:
        possible = "niv"
    choices = [row.modes] if row.modes else []
    if {"n", "v"} <= set(possible):
        choices.append("nv")
    return list(dict.fromkeys(choices + list(possible)))


def panel_choices(row):
    """The panels, one by one, that a new key can be limited to."""
    action = keys.ACTIONS.get(row.action)
    return [p for p in getattr(action, "panels", None) or PANELS if p in PANELS]


# -- conflicts ------------------------------------------------------------
def _names(titles):
    titles = list(dict.fromkeys(titles))
    text = ", ".join(titles[:3])
    return text if len(titles) < 4 else "%s and %d more" % (text, len(titles) - 3)


def conflicts(keymap, change, shortcuts=()):
    """Warnings about the new key of a change; the keymap is that without it.

    shortcuts: [(keys, title)] of FreeCAD.
    """
    panels, new = _panels(change), keymap.expand(parse(change["new"]))
    places = panels or [p for p in (*PANELS, OTHER) if p not in OWN_KEYS]
    same, kept, hidden, waiting, slower = [], [], [], [], []
    for m in keymap.mappings:
        if m.mode not in change["modes"] or not any(m.applies(p) for p in places):
            continue
        if not m.user and keymap._hidden(m):
            continue
        typed, about = keymap.expand(m.keys), m.desc or m.name
        where = [PANELS[p] for p in m.panels or () if p in PANELS]
        about = "%s (%s)" % (about, ", ".join(where)) if where and len(where) < 3 else about
        if typed == new:
            (kept if m.user and m.panels and not panels else same).append(about)
        elif typed[: len(new)] == new:
            (waiting if m.user else hidden).append("%s: %s" % (show(typed), about))
        elif new[: len(typed)] == typed:
            slower.append("%s: %s" % (show(typed), about))
    key, warnings = show(new), []
    for found, text in (
        (same, "%s already does this: %s. The new key replaces it."),
        (kept, "%s keeps doing this in its panel: %s."),
        (hidden, "Longer keys start with %s and stop working: %s."),
        (waiting, "Longer keys start with %s, so it runs only after a short pause: %s."),
        (slower, "%s starts with a shorter key, which then waits a moment: %s."),
    ):
        if found:
            warnings.append(text % (key, _names(found)))
    leader = (" ",) if keymap.leader[0] == " " else ()  # the addon has that key already
    taken = [
        "%s (%s)" % (title, show(typed))
        for typed, title in shortcuts
        if typed[: len(new)] == new or new[: len(typed)] == typed
    ]
    if taken and "n" in change["modes"] and "view" in places and new[:1] != leader:
        if change["panel"] and "view" in change["panel"]:
            warnings.append("In the 3D view, it takes the key from FreeCAD: %s." % _names(taken))
        else:
            warnings.append(
                "In the 3D view, FreeCAD keeps the key for: %s. To use it there, too, "
                'add it again only for the panel "3D view".' % _names(taken)
            )
    return warnings


def shortcut_keys(text, mac=MAC):
    """FreeCAD's "V, Shift+F" as keymap.py names keys; () if it cannot.

    On macOS, Qt's "Ctrl" is the Command key, which no mapping has.
    """
    result, ctrl = [], "Meta" if mac else "Ctrl"
    for part in text.split(", "):
        plus = part.endswith("+")
        *modifiers, name = (part[:-1] if plus else part).split("+")
        modifiers, name = [m for m in modifiers if m], "+" if plus else name
        if not name or set(modifiers) - {ctrl, "Shift"}:
            return ()
        try:
            name = {"PgUp": "PageUp", "PgDown": "PageDown"}.get(name, name)
            key = name.lower() if len(name) == 1 else parse("<%s>" % name)[0]
        except KeymapError:
            return ()
        result.append(with_modifiers(key, ctrl in modifiers, "Shift" in modifiers))
    return tuple(result)
