# SPDX-License-Identifier: MIT
import re
from pathlib import Path

import pytest
from vim_bindings import config
from vim_bindings.keymap import parse
from vim_bindings.keys import default_keymap

OPTIONS = ("ring", "accent", "timeoutlen", "startmode", "autocancel")
SPEC = Path(__file__).resolve().parents[2] / "docs/SPEC.md"


def check(name, value):
    if name == "timeoutlen" and type(value) is not int:
        raise ValueError("timeoutlen must be a number")


@pytest.fixture
def load(tmp_path):
    ran = []

    def run(text):
        file = tmp_path / "init.py"
        file.write_text(text, encoding="utf-8")
        keymap, options = config.load(str(file), check, OPTIONS, ran.append)
        return keymap, options

    run.ran = ran
    return run


def problem(load, text):
    with pytest.raises(config.ConfigError) as error:
        load(text)
    return str(error.value)


def get(keymap, mode, panel, lhs):
    return keymap.resolve(mode, panel, keymap.expand(parse(lhs)))[0]


def test_example_in_the_spec(load):
    text = re.search(r"```python\n(.*?)```", SPEC.read_text(encoding="utf-8"), re.S).group(1)
    keymap, options = load(text)
    assert options == {
        "timeoutlen": 300,
        "ring": True,
        "accent": "#cba6f7",
        "startmode": "insert",
        "autocancel": True,
    }
    assert get(keymap, "i", "text", "jk").name == "text_normal"
    assert get(keymap, "i", "picker", "jk").name == "text_normal"
    assert get(keymap, "n", "view", "<leader>sf").desc == "[S]earch [F]iles"
    get(keymap, "n", "view", "<leader>p").action()
    get(keymap, "n", "view", "<leader>W").action()
    assert load.ran == ["PartDesign_Pad", "wa | qa"]
    assert get(keymap, "n", "tree", "o").desc == "[O]pen"
    assert get(keymap, "n", "view", "ZQ") is None
    assert get(keymap, "n", "view", "ZZ").name == "save_close"


def test_commented_example_works(load):
    text = re.sub(r"^# (?=vim|map|fc)", "", config.EXAMPLE, flags=re.M)
    assert "\nmap(" in text
    keymap, _ = load(text)
    assert keymap.group((" ", "o")) == "[O]pen workbench"


def test_empty_file_changes_nothing(load):
    keymap, options = load("")
    assert options == {}
    assert keymap.rows() == default_keymap().rows()


def test_functions_and_modes(load):
    keymap, _ = load("vim.keymap.set(['n', 'v'], 'gx', lambda: 1/0, panel='tree')")
    assert get(keymap, "v", "tree", "gx").action is get(keymap, "n", "tree", "gx").action
    assert get(keymap, "n", "sheet", "gx") is None


def test_plain_mappings_stay_out_of_text_fields(load):
    keymap, _ = load("vim.keymap.set('n', 'w', '<cmd>w<CR>')")
    assert get(keymap, "n", "text", "w").name == "text_word"
    assert get(keymap, "n", "tree", "w").user


def test_leader_applies_to_built_in_keys(load):
    keymap, _ = load("vim.keymap.set('n', '<leader>x', fc.help)\nvim.g.mapleader = ','")
    assert get(keymap, "n", "view", ",sf").name == "find_files"
    assert get(keymap, "n", "view", ",x").name == "help"


@pytest.mark.parametrize(
    "text, line, words",
    [
        ("\nmap(", 2, "SyntaxError"),
        ("x = 1\n1/0", 2, "ZeroDivisionError"),
        ("def f():\n    undefined\nf()", 2, "NameError"),
        ("raise SystemExit", 1, "SystemExit"),
        ("fc.find_file", 1, "did you mean fc.find_files"),
        ("vim.api.nvim_command('x')", 1, "vim.api does not exist"),
        ("vim.keymap.del_('n', 'x')", 1, "vim.keymap.del_ does not exist"),
        ("vim.o.number = True", 1, "vim.o.number does not exist"),
        ("vim.o.timeoutlen = 'x'", 1, "timeoutlen must be a number"),
        ("vim.g.foo = 1", 1, "vim.g.foo does not exist"),
        ("vim.keymap.set('n', 'x', 'y')", 1, "Cannot map to 'y'"),
        ("vim.keymap.set('x', 'x', fc.help)", 1, "Unknown mode"),
        ("vim.keymap.set('n', '<foo>', fc.help)", 1, "Unknown key"),
        ("vim.keymap.set('n', 'x', fc.help, panel='foo')", 1, "Unknown panel"),
        ("vim.keymap.set('n', 'x', fc.tree_open, panel='sheet')", 1, "works only in: tree"),
        ("vim.keymap.set('v', 'x', fc.text_undo)", 1, "works only in mode n"),
        ("vim.keymap.set('n', 'x', fc.help, silent=True)", 1, "silent"),
        ("vim.keymap.set('n', '<CR>', fc.text_undo)", 1, "Enter always confirms"),
        ("vim.keymap.delete('n', 'gz')", 1, "No such mapping"),
    ],
)
def test_errors_name_the_line(load, tmp_path, text, line, words):
    message = problem(load, text)
    assert message.startswith("%s:%d: " % (tmp_path / "init.py", line))
    assert words in message


def test_path():
    windows = config.path({"LOCALAPPDATA": "base"}, windows=True)
    linux = config.path({"XDG_CONFIG_HOME": "base"}, windows=False)
    assert Path(windows) == Path(linux) == Path("base/freecad-vim/init.py")
    assert Path(config.path({}, windows=False)) == Path.home() / ".config/freecad-vim/init.py"
