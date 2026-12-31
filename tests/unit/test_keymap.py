# SPDX-License-Identifier: MIT
import pytest
from vim_bindings.keymap import (
    LEADER,
    OTHER,
    Keymap,
    KeymapError,
    Mapping,
    Sequence,
    parse,
    pressed,
    show,
)
from vim_bindings.keys import ACTIONS, DEFAULTS, GROUPS, OTHER_MODES, TOOLS, default_keymap


@pytest.mark.parametrize(
    "lhs, expected",
    [
        ("<leader>sf", ("<leader>", "s", "f")),
        ("<C-h>", ("<C-h>",)),
        ("<c-H>", ("<C-h>",)),
        ("<S-h>", ("H",)),
        ("<C-S-x>", ("<C-S-x>",)),
        ("<Space>x", (" ", "x")),
        ("<cr>", ("<CR>",)),
        ("<Esc>", ("<Esc>",)),
        ("<F7>", ("<F7>",)),
        ("<S-F12>", ("<S-F12>",)),
        ("<S-Tab>", ("<S-Tab>",)),
        ("<S-Space>", ("<S-Space>",)),
        ("<C-Space>", ("<C-Space>",)),
        ("<lt>", ("<",)),
        ("<", ("<",)),
        ("a<b", ("a", "<", "b")),
        ("\\", ("\\",)),
        ("ZQ", ("Z", "Q")),
    ],
)
def test_parse(lhs, expected):
    assert parse(lhs) == expected


@pytest.mark.parametrize("lhs", ["", None, "<foo>", "<A-x>", "<F99>"])
def test_parse_rejects(lhs):
    with pytest.raises(KeymapError):
        parse(lhs)


@pytest.mark.parametrize("mac", [False, True])
def test_control_is_the_same_key_on_every_system(mac):
    control, command = ("meta", "ctrl") if mac else ("ctrl", "meta")

    def key(name, text, *held, **more):
        code = ord(text.upper()) if name is None else 0
        return pressed(name, code, text, **dict.fromkeys(held, True), **more, mac=mac)

    assert key(None, "w", control) == "<C-w>"
    assert key(None, "s", control, shift=True) == "<C-S-s>"
    assert key("<Left>", "", control) == "<C-Left>"
    assert key("<Left>", "", command) == ""
    assert key("<Tab>", "", "alt") == ""
    assert key(None, "[", "alt") == "["  # Option and AltGr type characters
    assert (key(None, "j"), key(None, " ", shift=True)) == ("j", "<S-Space>")


def test_command_on_macos_is_left_to_freecad():
    assert pressed(None, ord("D"), "d", ctrl=True, mac=True) == ""
    assert pressed(None, ord("D"), "d", ctrl=True, meta=True, mac=True) == ""


def test_show():
    assert show((" ", "s", "f")) == "Space s f"
    assert show(("<C-d>",)) == "Ctrl+d"
    assert show(("Z", "Q")) == "ZQ"


def keymap(*rows):
    result = Keymap()
    for lhs, action, panels, user in rows:
        result.add(Mapping("n", parse(lhs), action, action, panels, user))
    return result


def found(km, lhs, panel="tree"):
    mapping, longer = km.resolve("n", panel, parse(lhs))
    return mapping and mapping.action, longer


def test_config_beats_built_in_and_panel_beats_everywhere():
    km = keymap(("x", "all", None, False), ("x", "tree", ("tree",), False))
    assert found(km, "x") == ("tree", False)
    assert found(km, "x", "tasks") == ("all", False)
    km.add(Mapping("n", ("x",), "mine", "", None, True))
    assert found(km, "x") == ("mine", False)


def test_a_short_key_from_the_config_hides_longer_built_in_ones():
    km = keymap(("dd", "cut", ("tree",), False), ("d", "delete", ("tree",), True))
    assert found(km, "d") == ("delete", False)
    km.add(Mapping("n", ("d", "x"), "own", "", ("tree",), True))
    assert found(km, "d") == ("delete", True)


def test_replacing_a_key_in_one_panel_keeps_it_in_the_others():
    km = default_keymap()
    km.add(Mapping("n", ("j",), "mine", "", ("tree",), True))
    assert km.resolve("n", "tree", ("j",))[0].action == "mine"
    assert km.resolve("n", "properties", ("j",))[0].name == "tree_down"


def test_remove():
    km = default_keymap()
    assert km.remove("n", parse("ZQ"))
    assert not km.remove("n", parse("ZQ"))
    assert km.remove("n", ("j",), ("tree",))
    assert km.resolve("n", "tree", ("j",))[0] is None
    assert km.resolve("n", "properties", ("j",))[0].name == "tree_down"
    assert km.remove("n", ("w",)) is False  # a text field's key needs panel="text"


def feed(sequence, typed, panel="tree"):
    return [
        None if run is None else [m.action for m in run]
        for run in (sequence.feed(k, "n", panel) for k in parse(typed))
    ]


def test_sequences():
    km = keymap(
        ("gg", "first", ("tree",), False),
        ("j", "down", ("tree",), False),
        ("<leader>sf", "files", None, False),
    )
    s = Sequence(km)
    assert feed(s, "gg") == [[], ["first"]]
    assert feed(s, "gj") == [[], ["down"]]  # a broken start is dropped
    assert feed(s, "gx") == [[], None]
    assert feed(s, "\\sf") == [[], [], ["files"]]
    assert feed(s, "\\j") == [[], []]  # an unknown leader key only cancels
    assert feed(s, "j") == [["down"]]


def test_a_complete_key_runs_when_a_longer_one_fails():
    km = keymap(
        ("d", "delete", ("tree",), True), ("dd", "cut", ("tree",), True), ("j", "down", None, False)
    )
    s = Sequence(km)
    assert feed(s, "dj") == [[], ["delete", "down"]]
    assert feed(s, "dd") == [[], ["cut"]]


def test_leader_can_change():
    km = default_keymap()
    km.leader = (",",)
    assert km.resolve("n", "view", (",", "s", "f"))[0].name == "find_files"
    assert km.resolve("n", "view", (" ", "s", "f")) == (None, False)
    assert ", (leader)" in [title for title, _ in km.rows()]


def test_every_default_is_reachable():
    """No built-in key hides another one."""
    km = default_keymap()
    for m in km.mappings:
        for panel in m.panels or (OTHER,):
            best, longer = km.resolve(m.mode, panel, km.expand(m.keys))
            assert best is m, (m.name, panel)
            assert not longer, (m.name, panel)  # would have to wait for a second key


def test_table():
    assert {row[0] for row in DEFAULTS} | set(OTHER_MODES) == set(ACTIONS)
    for action in ACTIONS.values():
        assert action.desc
        assert action.panels or not action.code or action.name.startswith("window_")


def test_tool_keys():
    """At most three keys after the leader, in their own groups, none hides another."""
    typed = [parse(tool.keys) for tool in TOOLS.values()]
    assert len(set(typed)) == len(typed)
    others = [parse(k) for row in DEFAULTS if row[0] not in TOOLS for k in row[2].split(" ")]
    for keys in typed:
        assert keys[0] == LEADER and 3 <= len(keys) <= 4
        assert keys[1] in "pbadwv"  # s t m M q e / and the leader are taken
        for other in typed + others:
            assert other == keys or other != keys[: len(other)], (keys, other)
    groups = {parse(keys) for keys in GROUPS}
    assert {keys[:n] for keys in typed for n in range(2, len(keys))} <= groups
    assert len({ACTIONS[name].desc for name in TOOLS}) == len(TOOLS)  # one row each in :h


@pytest.mark.parametrize(
    "mode, panel, lhs, name",
    [
        ("n", "view", "\\sf", "find_files"),
        ("n", "view", "<C-w>h", "window_left"),
        ("n", "text", "<C-w>l", "window_right"),
        ("i", "text", "<Esc>", "text_normal"),
        ("i", "picker", "<Esc>", "text_normal"),
        ("n", "picker", "<Esc>", "picker_close"),
        ("n", "picker", "gg", "picker_first"),
        ("n", "tree", "cc", "tree_rename"),
        ("n", "tree", "yy", "tree_copy"),
        ("n", "tree", "dd", "tree_cut"),
        ("v", "tree", "d", "tree_cut"),
        ("n", "tree", "?", "tree_search_back"),
        ("n", "sheet", "g?", "help"),
    ],
)
def test_defaults_are_those_of_vim(mode, panel, lhs, name):
    assert default_keymap().resolve(mode, panel, parse(lhs))[0].name == name


@pytest.mark.parametrize("panel", ["view", "tree", "tasks", "sheet", "text"])
def test_keys_that_vim_does_not_have_are_free(panel):
    km = default_keymap()
    for key in (" ", "H", "J", "K", "L") + (("r", ".") if panel != "text" else ()):
        assert km.resolve("n", panel, (key,)) == (None, False)
    assert km.resolve("i", "text", ("j",)) == (None, False)


def test_modified_enter_is_shown_like_enter():
    assert show(parse("<S-CR>")) == "Shift+Enter"
    assert show(parse("<C-CR>")) == "Ctrl+Enter"
