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

### 6. Border around selected spreadsheet cells
The selection is a background colour today. Cells with an alias have a background too, and in some themes it is the same colour.
- [ ] Selected cells get a border in the accent colour, and keep their own background.
- [ ] A range from `v` or `V` gets one border around all of it.
- [ ] The border follows scrolling and zooming.
- [ ] A GUI test checks the pixels of a selected cell with an alias.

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

### 10. Find formulas
For when you roughly remember a formula, but not exactly or not where it is. Two fuzzy searches in a small popup, on leader keys, so that they also work while a sketch is open.
- [ ] **In this sketch**, `<leader>se`: lists the constraints of the open sketch with name, formula and value. Enter selects the constraint and shows it in the 3D view.
- [ ] **In the whole document**, `<leader>sE`: lists every formula: constraints of all sketches, properties such as the length of a Pad, and spreadsheet cells. Enter goes to the object or cell.
- [ ] Typing matches the formula, the name and the object, for example `width / 2`, `Sheet.width` or `Pad Length`.
- [ ] Constraints and cells that have a name but no formula are listed, too.
- [ ] The search in a sketch leaves the sketch open, and Esc restores the selection and the focus from before.

### 11. Key editor in the settings
A page in FreeCAD's preferences that lists every key and can change it, for people who do not want to write an `init.py`.
- [ ] Whatever the user changed wins over the defaults. If the page and `init.py` set the same key, the later change wins.
- [ ] Its changes are stored in FreeCAD's settings. The addon never rewrites the user's `init.py`.
- [ ] It lists all actions with their keys, can be searched, and shows which keys come from `init.py`.
- [ ] It records a new key by pressing it, and warns about conflicts with the addon and with FreeCAD.
- [ ] A single key or all keys can be reset to the defaults.
- [ ] Changes work without a restart.

### 12. Leave a sketch or tool with one key
Closes what is being edited, such as a sketch, a Pad or another tool, and keeps the document open. `ZZ` and `:q` close the whole document.
- [ ] Agree on the key, for example `Ctrl+q`. On Linux it usually quits the whole program.
- [ ] Agree on what it does in a tool such as Pad: OK, Cancel, or ask. A sketch keeps its changes.
- [ ] It works from the 3D view, the tree, the properties and the task panel. In a text field it does not lose what was typed without asking.
- [ ] The focus returns to where the sketch or tool was opened.
- [ ] With nothing open, it does nothing. It never closes the document or FreeCAD.
- [ ] A GUI test covers a sketch, a Pad and a tool of another workbench.

### 13. Open or reveal from a search
Enter opens files and documents, but in the object searches it only selects the object and shows it in the tree.
- [ ] Enter opens the object, like `o` in the tree: a sketch or Pad for editing, a spreadsheet in its tab. An object that cannot be opened is shown in the tree instead.
- [ ] `Shift+Enter` shows the object in the tree, as Enter does today.
- [ ] In the file and document searches, `Shift+Enter` shows the document in the tree if it is open.
- [ ] If another sketch is open, Enter closes it, keeps its changes, and opens the object.
- [ ] If a tool such as Pad is open, an option decides, in `init.py` and with `:set`. Either Enter cancels the tool, says so in the status bar and opens the object (default), or it only shows a message to finish the tool first.
- [ ] Both keys work in insert and normal mode and can be changed in `init.py`. The search box shows them.
- [ ] The formula searches (item 10) use the same two keys.
- [ ] A GUI test covers a sketch, a spreadsheet and an object that cannot be opened, each also with a sketch and with a Pad open, and both values of the option.

## Known bugs

None at the moment.

## Later

- `j` and `k` in open dropdown lists.
- Selecting tree items that are not next to each other. Agree on the keys first.
- Test opening IGES, BREP, STL, 3MF, OBJ and DXF files from the file search.
- Test FreeCAD versions older than 1.1.1, if they are worth supporting, then lower `freecadmin`.
- Test macOS. There, Qt swaps Ctrl and Cmd.
- Apply to FreeCAD's Addon Index.
