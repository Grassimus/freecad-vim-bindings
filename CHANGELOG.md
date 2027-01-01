# Changelog

Follows [Keep a Changelog](https://keepachangelog.com) and [Semantic Versioning](https://semver.org).

## [0.1.0] - Unreleased

### Added
- Vim modes in text fields, the tree, the task panel and spreadsheets.
- Panel movement with a focus ring.
- Leader-key searches, the `:` command line and ten macro slots.
- Vim's own keys as defaults: `Esc`, `\` as leader, `Ctrl+w` and `hjkl`, `cc`, `dd`, `yy`. FreeCAD keeps `Space`.
- A config file for keys and options, with `:config` and `:source`.
- `Ctrl+q` leaves a sketch or cancels a tool, on Windows and macOS. `fc.leave_editing` maps it elsewhere.
- `Enter` in an object search opens the object, and `Shift+Enter` shows it in the tree. `:set noautocancel` keeps an open tool.
- Search results are a table: name first, details in aligned, dimmer columns. The matching letters have the complementary colour of the accent colour.
- Find a formula by fuzzy search: `<leader>se` in the open sketch, `<leader>sE` in the whole document.
- `Ctrl+Enter`, or `yy` in normal mode, copies the path of a constraint, property or cell in these searches, to paste into another formula. `<leader>sE` also lists the properties of VarSets.
- `<leader>e` goes to the selection in the tree, or hides the Model panel. `<leader>tt`, `tc`, `tr` and `ts` show or hide Tasks, Python console, Report view and Selection view.
- `<leader>n` and `<leader>N` go to the next and previous open document. The tree and the other panels keep the focus.
- `p` in the tree pastes next to the selected object, in the same folder, part or body.
- `Enter` in the tree expands and collapses; `o` opens.
- Leader keys start the tools of PartDesign (`<leader>p`), Part (`b`), Assembly (`a`), Draft (`d`) and TechDraw (`w`) from any workbench, and set the view (`v`). An open sketch is closed and used.
- A page in FreeCAD's preferences lists every key and can change it, with warnings about conflicts.
- `j k gg G Ctrl+d Ctrl+u` and `/` in open dropdown lists.
- `j k gg G Ctrl+d Ctrl+u` and `/` in the lists, trees and tables of FreeCAD's dialogs, such as the preferences. `h` and `l` close and open a branch.
- Text fields in normal mode have the accent colour, with readable text in light and dark themes.
- `m` in the tree marks items that are not next to each other. `v` adds a range, `Esc` clears the marks.
- Normal, insert and visual mode in number and formula fields, too: in tool panels, properties and dialogs. In a tool panel, `j` and `k` in normal mode go to the next or previous field.
- In FreeCAD's windows, such as the preferences, `Ctrl+hjkl` moves between lists and fields. Then `h j k l gg G` and `Enter` work as in a tool panel, and `j` and `k` in normal mode go on to the next field.
- Works with FreeCAD 1.1.0.
- Works on macOS. `<C-...>` is the Control key there, and Command stays with FreeCAD.
- The tree's `/` and `?` search colours the matching letters.
- `:set timeoutlen=` and `:set startmode=`.

### Fixed
- `Esc` works in the search field of FreeCAD's preferences: first normal mode, then it closes the window.
- FreeCAD no longer crashes some time after a tool with a panel made in Python, such as those of Draft and Assembly, was closed.
- No more errors in the report view when `Enter` in a list closes that list, e.g. when choosing the plane of a new sketch.
- `jj` or similar keys for normal mode keep the chosen row in a search.
- With another key than `Esc` for normal mode, `Esc` in a field of a tool cancels the tool without keeping the typed value.
- No more status bar warning in the report view at every start.
- The box with the next keys is only as tall as its entries.
- Focus ring, cursors and matching letters are readable in light themes such as Catppuccin Latte and FreeCAD Light. The current entry of an open dropdown list has a frame.
- `Esc` in a number or text property brings the old value back and leaves no undo step.
- The file search opens IGES files, and DXF files without a settings dialog.
- Changing a property with the keyboard can be undone, and works more than once.
- In FreeCAD 26.3, `Ctrl+q` and opening another object keep the changes of a sketch. They pressed Cancel there.
- A key with Ctrl from the config file works in every panel while a sketch is open. On Linux, `Ctrl+q` in the tree could quit FreeCAD.
- Moving into the tree keeps what you selected in the 3D view.
- `j` and `k` in the properties work right after FreeCAD has rebuilt the list.
- The focus returns after a search in every session. In some, it always stayed in the 3D view.
- After a dialog, a sketch or a tool the focus returns to where you were, instead of the 3D view or spreadsheet, also on a slow computer.
- While a sketch or tool is open, a panel you moved into keeps its keys after a popup and after selecting an object.
- `/` in the tree keeps the focus while you type.
- `dd`, `x`, `s` and `cc` in spreadsheets empty or replace the cell, which keeps its alias and format.
- `G` and `N` in the tree no longer extend the selection.
