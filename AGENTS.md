# AGENTS.md

FreeCAD addon that adds vim-style keyboard control. `docs/SPEC.md` says what it must do; read the section you are changing before you start. Parts marked **Planned** are not built yet. `docs/ROADMAP.md` lists the open work.

## Commands

```sh
ruff check . && ruff format --check .   # lint
pytest                                  # pure logic, no FreeCAD needed, < 1 s
python3 tests/gui/run.py                # real FreeCAD in a throwaway profile, ~1 min
python3 tests/gui/run.py -k tree        # only GUI tests with "tree" in the name; no match also prints 0 failed
python3 tests/gui/run.py --part 1/2     # half of them; run 2/2 at the same time
python3 tests/gui/run.py --shortcuts    # only the shortcut comparison
python3 tests/gui/run.py --config F     # with F as the user's config file; add --no-defaults to test F alone
python3 scripts/dev_install.py          # link this repo into FreeCAD's Mod folder
python3 scripts/record_demo.py          # record docs/demo.gif again; needs ffmpeg
```

If FreeCAD is not on PATH, set `FREECAD` and `FREECADCMD` to the two programs. On Linux the GUI tests need `xvfb-run`, or `--show`. On Windows, use `py` instead of `python3`; FreeCAD is found in its install folder, and the tests open a real window.

## Rules that must not break

1. **FreeCAD's shortcuts win in the 3D view.** No key is taken from FreeCAD there. The shortcut comparison in `tests/gui/run.py` enforces this. Never add to its `TAKEN` set without the user's agreement. The exceptions come from the user's own config file: a key mapped for `panel="view"`, and `Space` as leader.
2. **While a sketch or tool is being edited, plain letters belong to FreeCAD**, unless the user moved into a panel with Ctrl+w or Ctrl+hjkl (`NavFilter.explicit`).
3. **Enter confirms a text field from every mode. Esc goes from insert to normal mode and cancels from there**, so Esc twice always cancels.
4. **Unsaved work is never lost silently.** Only commands with `!` and `ZQ` discard changes without asking.
5. **Document changes can be undone.** Wrap them in `openTransaction` / `commitTransaction`.

## Code map

All code is in `freecad/vim_bindings/`. Never create `freecad/__init__.py`: other addons share that namespace.

| File | Job |
|---|---|
| `init_gui.py` | startup |
| `keys.py` | every action and built-in key; `:h` and the which-key box read it |
| `keymap.py` | key notation, mappings and their lookup |
| `config.py`, `vimconfig.py` | read the user's `init.py`; apply it, `:config`, `:source` |
| `vimnav.py` | main event filter, panel focus, leader keys; passes keys to the modules below |
| `vimline.py` | insert, normal and visual mode in text, number and formula fields |
| `vimtree.py`, `vimtasks.py`, `vimsheet.py` | model tree and properties, task panel and the fields of windows, spreadsheets |
| `vimcmd.py` | the `:` line; the `COMMANDS` table defines every command |
| `vimpick.py` | search dialogs: files, documents, objects, commands |
| `vimmacro.py` | the ten macro slots |
| `vimui.py` | settings, colours, focus ring, message boxes and the help window |
| `engine.py`, `fuzzy.py` | vim motions, fuzzy search |
| `vimformula.py`, `formulas.py` | formula searches; their rows |
| `vimpanels.py` | show and hide FreeCAD's panels |
| `vimpaste.py` | paste next to the selected object |
| `keychanges.py`, `vimprefs.py` | keys changed in the preferences: storing, merging, conflicts; the page |
| `table.py` | columns and colours of the search results |

`keys.py`, `keymap.py`, `config.py`, `engine.py`, `fuzzy.py`, `keychanges.py`, `formulas.py` and `table.py` are pure logic: no Qt or FreeCAD imports. Logic that needs no widget goes into a pure module with a unit test.

## Qt and FreeCAD traps

- A key arrives twice: first as `ShortcutOverride`, then as `KeyPress`. Accept the override to keep FreeCAD's shortcut from firing, and act only on `KeyPress`.
- Events bubble from child to parent. Ignore those where `w` is not the focus widget, or Enter in a rename field also hits the tree.
- Whenever the main window is activated, e.g. after a dialog, Qt's document area takes the focus. FreeCAD also moves the focus before it opens a tool. `NavFilter.acted` is where the user last was, and `go_back` returns there. Windows may activate the window late, so `restore_focus` watches for half a second. Selecting an object in the tree also visits the 3D view and comes back, so `NavFilter.explicit` must be kept with `allow_keys`.
- A number field hands over its value when it loses the focus. Focus the Cancel button before pressing it by code, or the value is written after the tool was cancelled.
- A number field has the focus, but its text is in a `QLineEdit` inside it, and it passes keys on without our event filter. Filter the outer widget, edit the inner one: `vimline.field_of`. PySide drops the inner wrapper together with the outer one, so `NumberField` keeps both. Never store a widget as an attribute of another one: PySide can crash on such reference cycles.
- In the property editor, emit `activated` instead of calling `view.edit()`, or the change cannot be undone and nothing can be edited afterwards.
- Qt puts its own event filter before ours each time a property field writes its value. `PropertyField` puts ours first again.
- FreeCAD deletes widgets at any time. Catch `RuntimeError` when using a stored widget.
- In task panels made in Python (Draft, Assembly), PySide takes deleted widgets for living ones: no `RuntimeError`, but a crash later. Search such a panel with `vimui.inside`, never with `findChildren`.
- FreeCAD keeps raising its overlay panels, and themes override stylesheets. Paint markers yourself, as `_Paint` does, and check real pixels in the test.
- A rename starts with the whole name selected, so with `jj` mapped, the first `j` overwrites it. `InsertKeys.take_back` restores it.
- Import Qt from `PySide`, FreeCAD's shim. Only tests may import `PySide6`.
- Settings live under `User parameter:Plugins/VimBindings`. Do not rename it, or users lose their macro slots.
- Match letters by `ev.text()`, not by physical key. Every key must also work on keyboard layouts where `[`, `]`, `{`, `}`, `\` and `@` need AltGr and `^` and `~` are dead keys.

## Workflow

1. Work on one roadmap item or issue at a time, on a branch named `feat/...` or `fix/...`. Never commit to `main`.
2. For a new feature, post a short plan first: the keys, conflicts with existing keys, and the tests. Wait for approval.
3. For a bug, write a test that fails before you fix it.
4. Make the smallest change that works. No drive-by refactoring and no new dependencies. Use only what FreeCAD ships.
5. When a key or command changes, update `DEFAULTS` in `keys.py`, `docs/SPEC.md`, the README if it lists the key, and `CHANGELOG.md`.
6. Run all three checks before you say it is done, and report their real output. If one could not run, say so.
7. List what the user should try by hand. Do not push, merge, tag or release unless asked.

Commit messages: `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`, `refactor: ...` or `chore: ...`, in the imperative.

## Using the FreeCAD MCP server

Use it to look things up in the running program: widget class names, focus, command names, API behaviour. Do not guess those.

- It controls the user's live session. Create your own scratch document, and never change, save or close theirs.
- It does not replace the tests. Turn anything you learn into a test.
- FreeCAD loads the addon only at startup. Ask the user to restart it before you judge changed code through MCP.
