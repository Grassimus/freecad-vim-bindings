# Roadmap

Each item becomes one GitHub issue and one pull request. Remove it here when it is done.

## 0.1.0: first public release

### 3. Show and hide panels
SPEC: "Showing and hiding panels".
- [ ] Choose a default key for the Model panel: `\` is the leader now.
- [ ] It and `<leader>tt/tc/tr/ts` work from the 3D view, the tree and a sketch.
- [ ] Focus never ends up in a hidden panel.
- [ ] A GUI test hides Tasks while Pad is open, shows it again, and finishes the Pad.
- [ ] Overlay mode is tested.

### 4. Enter in the tree
SPEC: "Tree and properties".
- [ ] Enter expands and collapses, `o` opens, and Enter on an item without children does nothing.
- [ ] Enter that confirms a rename does not also collapse the item.
- [ ] Enter in properties still edits.

### 5. Paste next to the selected object
`p` in the tree puts the copy at the bottom of the document. It lands in the right place only if a folder is selected.
- [ ] With an object selected, the copy goes into the same folder or body, directly below that object if FreeCAD allows it.
- [ ] With a folder selected, the copy still goes into that folder.
- [ ] One `u` undoes the paste and the move together.
- [ ] Cut and paste works the same way, and a GUI test covers each case.

### 7. Check Catppuccin and other themes
Highlights were tested with the default theme and an imitation of a dark one, not the real Catppuccin.
- [ ] Focus ring, task cursor and visual mode are readable in Catppuccin Mocha and Latte.
- [ ] Text-field normal mode uses the accent colour instead of the fixed `NORMAL_STYLE`.
- [ ] A GUI test checks the normal-mode colour.

### 8. Show it in the README
- [ ] A GIF of about 15 seconds: rename, panel movement, `\sf`, `:w`.

### 9. Release
- [ ] CI is green on `main`, and the CHANGELOG has a date.
- [ ] The addon installs in a clean profile through a custom repository in the Addon Manager.
- [ ] Tag `v0.1.0`.

## 0.2.0

### 11. Key editor in the settings
A page in FreeCAD's preferences that lists every key and can change it, for people who do not want to write an `init.py`.
- [ ] Whatever the user changed wins over the defaults. If the page and `init.py` set the same key, the later change wins.
- [ ] Its changes are stored in FreeCAD's settings. The addon never rewrites the user's `init.py`.
- [ ] It lists all actions with their keys, can be searched, and shows which keys come from `init.py`.
- [ ] It records a new key by pressing it, and warns about conflicts with the addon and with FreeCAD.
- [ ] A single key or all keys can be reset to the defaults.
- [ ] Changes work without a restart.

### 14. Highlight the matching letters in the tree's `/` search
The search dialogs do it already. The tree is FreeCAD's own widget, so it needs its own way of painting.
- [ ] The matching letters have the same colour as in the search dialogs, and disappear when the search ends.

## Known bugs

None at the moment.

## Later

- `j` and `k` in open dropdown lists.
- Selecting tree items that are not next to each other. Agree on the keys first.
- Test opening IGES, BREP, STL, 3MF, OBJ and DXF files from the file search.
- Test FreeCAD versions older than 1.1.1, if they are worth supporting, then lower `freecadmin`.
- Test macOS. There, Qt swaps Ctrl and Cmd.
- Apply to FreeCAD's Addon Index.
