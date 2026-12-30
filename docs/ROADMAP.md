# Roadmap

Each item becomes one GitHub issue and one pull request. Remove it here when it is done.

## 0.1.0: first public release

### 1. Key registry (preparation for the config file)
Keys are spread over `LEADER`, `COMMANDS`, `wants()` and `key()` in several modules. The config file needs one place for them. Behaviour must not change.
- [ ] Every built-in key is registered once, with mode, keys, panel, action name and description.
- [ ] The which-key box, `Space s k` and `:h` read from the registry, and the separate `KEYS` list is gone.
- [ ] All existing tests pass unchanged.
- [ ] Do it in several pull requests, one module at a time.

### 2. Config file (important)
SPEC: "Config file".
- [ ] The example in the SPEC loads and every line in it works.
- [ ] Parsing of `lhs` and the lookup of mappings are pure Python with unit tests.
- [ ] `:config` and `:source` work.
- [ ] `:set` knows `timeoutlen` and `startmode` too.
- [ ] Tests cover: no file, a syntax error, a runtime error, an unknown action, and a failed `:source` that keeps the old mappings.
- [ ] With a config that maps no `panel="view"` key, the shortcut comparison still passes.
- [ ] The README explains the file.

### 3. Show and hide panels
SPEC: "Showing and hiding panels".
- [ ] `\` and `Space t t/c/r/s` work from the 3D view, the tree and a sketch.
- [ ] Focus never ends up in a hidden panel.
- [ ] A GUI test hides Tasks while Pad is open, shows it again, and finishes the Pad.
- [ ] Overlay mode is tested.

### 4. Enter in the tree
SPEC: "Tree and properties".
- [ ] Enter expands and collapses, `o` opens, and Enter on an item without children does nothing.
- [ ] Enter that confirms a rename does not also collapse the item.
- [ ] Enter in properties still edits.

### 5. Check Catppuccin and other themes
Highlights were tested with the default theme and an imitation of a dark one, not the real Catppuccin.
- [ ] Focus ring, task cursor and visual mode are readable in Catppuccin Mocha and Latte.
- [ ] Text-field normal mode uses the accent colour instead of the fixed `NORMAL_STYLE`.
- [ ] A GUI test checks the normal-mode colour.

### 6. Show it in the README
- [ ] A GIF of about 15 seconds: rename, panel movement, `Space s f`, `:w`.

### 7. Release
- [ ] CI is green on `main`, and the CHANGELOG has a date.
- [ ] The addon installs in a clean profile through a custom repository in the Addon Manager.
- [ ] Tag `v0.1.0`.

## Later

- `j` and `k` in open dropdown lists.
- Selecting tree items that are not next to each other. Agree on the keys first.
- Test opening IGES, BREP, STL, 3MF, OBJ and DXF files from `Space s f`.
- Test FreeCAD versions older than 1.1.1, if they are worth supporting, then lower `freecadmin`.
- Test macOS. There, Qt swaps Ctrl and Cmd.
- Apply to FreeCAD's Addon Index.
