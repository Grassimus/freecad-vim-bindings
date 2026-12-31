# SPDX-License-Identifier: MIT
import json

import pytest
from vim_bindings import config, keychanges, keys
from vim_bindings.keymap import parse


def change(action, old, new, time=100, modes="n", panel=None):
    return dict(action=action, old=old, new=new, time=time, modes=modes, panel=panel)


def does(keymap, lhs, panel="tree", mode="n"):
    found = keymap.resolve(mode, panel, keymap.expand(parse(lhs)))[0]
    return found and (found.name or found.desc)


def row(keymap, changes, action, shown=None):
    return next(
        r
        for r in keychanges.rows(keymap, changes)
        if r.action == action and shown in (None, r.shown)
    )


@pytest.fixture
def init(tmp_path):
    def read(text):
        file = tmp_path / "init.py"
        file.write_text(text, encoding="utf-8")
        return config.load(str(file), lambda *_: None, (), print)[0]

    return read


def merge(changes, file=None, time=0):
    keymap, problems = keychanges.merge(file, time, changes)
    assert problems == []
    return keymap


@pytest.mark.parametrize("lhs", ["<Space>pp", "<lt>a", "<C-Space>", "<S-CR>", "<leader>x", "<C-<>"])
def test_notation_is_the_opposite_of_parse(lhs):
    assert parse(keychanges.notation(parse(lhs))) == parse(lhs)


def test_store_and_read_back():
    changes = [change("tree_last", "G", "<Esc>", panel=["tree"])]
    assert keychanges.loads(keychanges.dumps(changes)) == (changes, [])
    assert keychanges.dumps([]) == "" and keychanges.loads("") == ([], [])


@pytest.mark.parametrize(
    "broken",
    [
        7,
        {},
        change("no_such_action", None, "x"),
        change("tree_last", None, None),
        change("tree_last", None, "<Nope>"),
        change("tree_last", None, "x", modes="q"),
        change("tree_last", None, "x", modes=["n"]),
        change("tree_last", None, "x", panel=["nowhere"]),
        change("tree_last", None, "x", panel=[[]]),
        change("tree_last", None, 5),
        change("tree_last", None, "x", time="late"),
        change([], None, "x"),
    ],
)
def test_broken_entries_are_reported_and_skipped(broken):
    good = change("tree_last", None, "x")
    changes, problems = keychanges.loads(json.dumps([broken, good]))
    assert changes == [good] and len(problems) == 1


@pytest.mark.parametrize("text", ["{", "3", '"x"', "null"])
def test_unreadable_settings(text):
    changes, problems = keychanges.loads(text)
    assert changes == [] and len(problems) == 1


def test_keys_that_break_a_rule_are_skipped_whole():
    changes = [
        change("tree_last", "G", "x", modes="ni"),  # exists only in n and v
        change("text_left", "h", "<CR>"),  # Enter always confirms
        change("<cmd>", None, "x"),
        change("tree_first", "gg", "z"),
    ]
    keymap, problems = keychanges.merge(None, 0, changes)
    assert len(problems) == 3
    assert does(keymap, "G") == "tree_last"
    assert does(keymap, "z") == "tree_first" and does(keymap, "gg") is None


def test_change_add_remove():
    keymap = merge(
        [
            change("tree_last", "G", "zl"),
            change("tree_first", None, "zf"),
            change("tree_undo", "u", None, modes="nv"),
        ]
    )
    assert [does(keymap, k) for k in ("zl", "G", "zf", "gg", "u")] == [
        "tree_last",
        None,
        "tree_first",
        "tree_first",
        None,
    ]
    assert does(keymap, "G", mode="v") == "tree_last"
    assert does(keymap, "u", "sheet") == "sheet_undo"


def test_two_keys_can_be_swapped():
    keymap = merge([change("tree_last", "G", "u"), change("tree_undo", "u", "G")])
    assert does(keymap, "u") == "tree_last" and does(keymap, "G") == "tree_undo"


def test_the_later_change_wins(init):
    file = init("vim.keymap.set('n', 'z', fc.tree_first)\nvim.keymap.set('n', 'Q', fc.tree_first)")
    changes = [change("tree_last", None, "z"), change("tree_last", None, "Z")]
    older, newer = merge(changes, file, 200), merge(changes, file, 100)
    assert does(older, "z") == "tree_first" and does(older, "Z") == "tree_last"
    assert does(newer, "z") == "tree_last" and does(newer, "Q") == "tree_first"


def test_init_py_can_delete_what_the_page_removed_or_added(init):
    file = init("vim.keymap.delete('n', 'ZQ')\nvim.keymap.delete('n', '/', panel='tree')")
    changes = [change("discard_close", "ZQ", None), change("tree_last", "G", "/", panel=["tree"])]
    keymap = merge(changes, file, 200)
    assert does(keymap, "ZQ") is None and does(keymap, "/") is None


def test_the_leader_of_init_py_counts(init):
    file = init("vim.g.mapleader = ' '\nvim.keymap.set('n', '<leader>x', fc.help)")
    assert keychanges.with_leader((" ", "x"), file.leader) == ("<leader>", "x")
    assert keychanges.with_leader((" ",), file.leader) == (" ",)
    assert does(merge([change("objects", None, "<Space>x")], file, 200), "<leader>x") == "help"
    keymap = merge([change("objects", None, "<leader>x")], file, 100)
    assert does(keymap, "<Space>x") == "objects"


def test_commands_of_init_py_can_move_and_functions_only_go(init):
    file = init(
        "vim.keymap.set('n', 'zc', '<cmd>w<CR>', desc='[W]rite')\n"
        "vim.keymap.set('n', 'zf', lambda: 1)"
    )
    keymap = merge([], file, 1)
    changes = keychanges.edited([], row(keymap, [], "<cmd>w<CR>"), ("Z", "c"), 9)
    changes = keychanges.edited(changes, row(keymap, [], keychanges.FUNCTION), None, 9)
    keymap = merge(changes, file, 1)
    assert does(keymap, "Zc") == "[W]rite"
    assert does(keymap, "zc") is None and does(keymap, "zf") is None


def test_rows_show_where_keys_come_from(init):
    file = init("vim.keymap.set('n', 'zf', fc.tree_first)")
    changes = [change("tree_last", "G", "zl", modes="nv"), change("tree_undo", "u", None)]
    keymap = merge(changes, file, 1)
    assert row(keymap, changes, "tree_first", "zf").source == "init.py"
    assert row(keymap, changes, "tree_first", "gg").source == "default"
    last = row(keymap, changes, "tree_last")
    assert (last.shown, last.modes, last.source) == ("zl", "nv", "changed here, was G")
    assert row(keymap, changes, "tree_undo", "").source == "removed here, was u"
    assert row(keymap, changes, "tree_delete").shown == ""  # has no key at all
    listed = keychanges.rows(keymap, changes)
    assert {r.action for r in listed} >= set(keys.ACTIONS)
    assert row(keymap, changes, "macro_run_1").label == "run macro (1)"
    assert keychanges.matches(last, "tree LAST zl") and not keychanges.matches(last, "sheet")


def test_a_change_without_effect_stays_in_the_list(init):
    file = init("vim.keymap.set('n', 'z', fc.tree_first)")
    changes = [change("tree_last", None, "z")]
    found = row(merge(changes, file, 200), changes, "tree_last", "")
    assert found.change is changes[0] and "something else" in found.source


def test_editing_a_row_again_and_back():
    def edit(changes, shown, new):
        return keychanges.edited(changes, row(merge(changes), changes, "tree_last", shown), new, 5)

    once = edit([], "G", ("z",))
    twice = edit(once, "z", ("Z",))
    assert [(c["old"], c["new"], c["modes"]) for c in twice] == [("G", "Z", "nv")]
    assert edit(twice, "Z", ("G",)) == []
    assert edit(twice, "Z", None)[0]["new"] is None
    added = keychanges.edited([], row(merge([]), [], "tree_last"), ("z",), 5, "n", None, True)
    assert edit(added, "z", None) == []
    assert keychanges.without(twice, row(merge(twice), twice, "tree_last")) == []


def test_conflicts():
    keymap = merge([])

    def warn(action, new, **options):
        return " ".join(keychanges.conflicts(keymap, change(action, None, new, **options), CAD))

    CAD = [(("v", "f"), "Front"), ((" ",), "Visibility"), (("<C-s>",), "Save")]
    assert "undo" in warn("tree_last", "u") and "already" in warn("tree_last", "u")
    assert warn("tree_last", "z") == ""
    assert "stop working: g?: help (Tree, Spreadsheet), gg: first" in warn("tree_undo", "g")
    assert "shorter key" in warn("tree_undo", "Gx")
    assert "FreeCAD keeps the key for: Front (vf)" in warn("help", "v")
    assert "FreeCAD keeps" in warn("help", "<C-s>")
    assert "takes the key from FreeCAD" in warn("help", "v", panel=["view"])
    assert "FreeCAD" not in warn("tree_undo", "<C-s>")
    keymap.leader = (" ",)
    assert "FreeCAD" not in warn("help", "<leader>zz")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("V, Shift+F", ("v", "F")),
        ("Ctrl+Shift+S", ("<C-S-s>",)),
        ("Ctrl+,, B", ("<C-,>", "b")),
        ("Ctrl++", ("<C-+>",)),
        ("Space", (" ",)),
        ("PgUp", ("<PageUp>",)),
        ("Alt+A", ()),
        ("", ()),
    ],
)
def test_shortcuts_of_freecad(text, expected):
    assert keychanges.shortcut_keys(text, mac=False) == expected


def test_shortcuts_of_freecad_on_macos():
    assert keychanges.shortcut_keys("Ctrl+S", mac=True) == ()  # Command
    assert keychanges.shortcut_keys("Meta+S", mac=True) == ("<C-s>",)  # Control
    assert keychanges.shortcut_keys("V, Shift+F", mac=True) == ("v", "F")
