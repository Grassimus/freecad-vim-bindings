> [!NOTE]
> This code is written and reviewed by AI agents. Automated tests run it in the real FreeCAD, but I only look at changes broadly and test the addon in everyday use.

# Vim Bindings for FreeCAD

Move between panels, rename objects, edit spreadsheets, find files and run `:` commands without leaving the keyboard. FreeCAD's own shortcuts keep working, including every one in Sketcher.



![FreeCAD used with the keyboard: cc renames a part in the tree, Ctrl+l and Ctrl+h move between the tree and the 3D view, :w saves, and \\sf finds and opens another file.](docs/demo.gif)

## Keys

| Keys | Action |
|---|---|
| `Ctrl+w` then `h j k l`, or `Ctrl+h j k l` | move between tree, properties, tasks and 3D view |
| the same in a window, e.g. the preferences | mark a field; then `h j k l` move and `Enter` edits or presses |
| `Esc` | insert to normal mode in any text, number or formula field; again: cancel |
| `cc`, `dd`, `yy`, `p`, `v` | in the tree: rename, cut, copy, paste, select a range |
| `m` | in the tree: mark single items, to cut or copy them together |
| `Ctrl+q` | leave a sketch, or cancel a tool (Windows and macOS; on Linux, map `fc.leave_editing`) |
| `\\` | switch document |
| `\n`, `\N` | next, previous document |
| `\sf` | find and open a file |
| `\/` | find an object: `Enter` opens it, `Shift+Enter` shows it in the tree |
| `\se`, `\sE` | find a constraint in this sketch, a formula in the document; `Ctrl+Enter` or `yy` copies its path, to paste after `=` |
| `\e` | go to the model tree, or hide it |
| `\tt`, `\tc`, `\tr`, `\ts` | show or hide Tasks, Python console, Report view, Selection view |
| `\pp`, `\pk`, `\bc`, ... | Pad, Pocket, Cut and FreeCAD's other tools, grouped by workbench |
| `\sc` | search FreeCAD's commands |
| `\m1` … `\m0` | run one of ten macros |
| `:w` `:q` `:wq` `:e` | save, close, both, open |
| `:%s/old/new/` | rename objects, with live preview |

`:h` lists everything. `\` is the leader key, as in vim. To use `Space` or `jj` instead, see [Your own keys](#your-own-keys).

## Install

Needs FreeCAD 1.1.0 or newer. Tested with 26.3 and 1.1.0 on Linux and 1.1.1 on Windows.

1. In FreeCAD, open **Edit → Preferences → Addon Manager**.
2. Add `https://github.com/Grassimus/freecad-vim-bindings` with branch `main` as a custom repository.
3. Open **Tools → Addon Manager**, install `freecad-vim-bindings` and restart FreeCAD.

Updates need Git. Without it, uninstall the addon and install it again.

## Settings

- `:set noring` hides the ring around the focused panel.
- `:set accent=#cba6f7` sets the highlight colour. `:set accent=` returns to the theme's.

## Your own keys

Change any key in FreeCAD's preferences, under **Vim Bindings**, or in a Python file that reads like an nvim config. `:config` creates and opens it, `:source` reads it again.

- Linux: `~/.config/freecad-vim/init.py`
- Windows: `%LOCALAPPDATA%\freecad-vim\init.py`

```python
vim.g.mapleader = " "
vim.o.timeoutlen = 300
map = vim.keymap.set

map("i", "jj", "<Esc>")
vim.keymap.delete("i", "<Esc>", panel="text")  # Esc cancels at once
map("n", "<leader>p", "<cmd>PartDesign_Pad<CR>", desc="[P]ad")
map("n", "o", fc.tree_open, panel="tree")
vim.keymap.delete("n", "ZQ")
```

A mapping takes a key from FreeCAD in the 3D view only with `panel="view"`. The one exception is `Space` as leader. The [specification](docs/SPEC.md#config-file) has all the details, and [`keys.py`](freecad/vim_bindings/keys.py) lists the names of the actions.

## Development

AI agents write and review the code, and automated tests run it in the real FreeCAD. [AGENTS.md](AGENTS.md) has the commands and rules.

## License

[MIT](LICENSE)
