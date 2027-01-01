# Specification

## Goal

Neovim and yazi users can use FreeCAD without reaching for the mouse between modelling steps, and without relearning FreeCAD's own shortcuts.

The defaults are vim's own keys: Esc leaves insert mode, `\` is the leader, and Ctrl+w with `hjkl` moves between panels. Where vim has no key, they follow common plugins: searches use Telescope's keys. Personal keys, such as `jj` or `Space` as leader, belong in the config file.

**Not goals:** drawing sketch geometry by keyboard, replacing FreeCAD's shortcuts, vim keys in the Python console or multi-line editors (except FreeCAD's formula editor), and a complete vim.

## Support

FreeCAD 26.3 on Linux and macOS, 1.1.0 on Linux and 1.1.1 on Windows are tested. `package.xml` requires 1.1.0. FreeCAD 1.0 is not supported.

On macOS, `Ctrl` in this document, in the help and in `<C-...>` is the Control key. Command belongs to FreeCAD: its `Ctrl+S` is Command+S there, and no mapping can use it.

## Behaviour

**Planned** marks what is not built yet. Remove the mark in the pull request that builds it.

### 3D view and sketches

- FreeCAD's shortcuts behave as they do without the addon. This includes `Space`, which shows and hides objects.
- The leader, Ctrl+w, Ctrl+hjkl, `:`, `ZZ` and `ZQ` work only where no FreeCAD shortcut uses them.
- `Ctrl+q` leaves what is being edited and keeps the document open. A sketch keeps its changes; any other tool is cancelled. It works from every panel and from the tool's own fields. With nothing open it does nothing. It is a default only on Windows and macOS, because `Ctrl+Q` usually quits the program on Linux; `fc.leave_editing` maps it.
- If the config file makes `Space` the leader, it is taken from FreeCAD in every workbench, also while a sketch or tool is open.

### Moving between panels

- Ctrl+w and then `h j k l` focuses the nearest panel in that direction: tree, properties, tasks, 3D view or spreadsheet. Ctrl+hjkl does the same in one step, also in insert mode, and where FreeCAD uses Ctrl+W.
- Going back prefers the panel you came from.
- When a dialog, a sketch or a tool closes, by OK or by Cancel, the focus goes back to where the user last pressed a key or clicked before it opened. The same happens after a visit to another program.
- A panel that the user moved into while editing also gets its plain keys back. Selecting an object in it does not end that.
- It does not go back if the document changed, if a dialog changed the tab, or if the user is in another panel by then.
- A ring in the accent colour surrounds the focused panel.

### Showing and hiding panels

This works like a file explorer in nvim, from the 3D view, the panels and an open sketch or tool.

| Keys | Panel |
|---|---|
| `<leader>e` | Model (tree and properties) |
| `<leader>tt` | Tasks |
| `<leader>tc` | Python console |
| `<leader>tr` | Report view |
| `<leader>ts` | Selection view |

- `<leader>e` outside the tree shows the Model panel if it is hidden, and focuses the selected object. `<leader>e` in the tree hides the panel and returns focus to the 3D view.
- `<leader>t…` shows a hidden panel without moving focus, and hides a visible one. If the hidden panel had focus, focus goes to the 3D view.
- A panel behind another tab counts as hidden: its key brings it to the front.
- Focus never ends up in a hidden panel, also not when a dialog or tool closes.
- Tree and properties share one FreeCAD panel, so they hide together.
- Panels in FreeCAD's overlay mode toggle too.
- Hiding Tasks never closes or cancels the tool that is open in it. The next tool that opens shows the panel again.

### Text fields

- This applies to text, number and formula fields: in the tree and the properties, in tool panels, and in FreeCAD's dialogs, such as the one for a dimension of a sketch.
- Fields open in insert mode. Esc switches to normal mode, and the field gets the accent colour, with black or white text, whichever is easier to read. Esc in normal mode cancels, so Esc twice always cancels. In visual mode, Esc returns to normal mode.
- Enter confirms from every mode.
- With another key for normal mode, such as `jj`, `vim.keymap.delete("i", "<Esc>", panel="text")` makes Esc cancel at once.
- Normal mode: `h l w b e W B E 0 ^ $ f F t T ; ,`, counts, `i a I A`, `x s r ~ D C S p P u Ctrl+r`, and `v`.
- Operators `d c y` take any motion, themselves (`dd`), or a text object: `iw aw iW aW`, brackets and quotes.
- Yank and delete use the system clipboard.
- In a number field, digits in normal mode are counts. Units, `=` for a formula, the arrow keys and the mouse wheel work as in FreeCAD; `=` only in insert mode. Letters of a mapping such as `jj` never appear in the field.
- In a field of a tool panel, a key that means nothing in normal mode belongs to the panel: `j` and `k` go on to the next or previous field, and `gg`, `G`, `:` and the leader work, too. The value is kept, and the panel then has the keys, as described under Tasks.
- FreeCAD's formula editor has several lines. The keys work on the current one. If its list of suggestions is open, the key for normal mode closes it, too. Without a mapping, `Esc` closes only the list, as in FreeCAD.
- In the search field of FreeCAD's preferences, the key for normal mode closes the list of results, too, and Esc in normal mode closes the window. Without a mapping, `Esc` in insert mode closes an open list first. The arrow keys and Enter choose in the list, as in FreeCAD.
- The fields next to the cursor, while drawing in a sketch, belong to FreeCAD: `Esc` does what it does without the addon, at once (it ends the drawing tool; FreeCAD 1.1 ignores it there), and Tab and Enter work as always. Only another key for normal mode, such as `jj`, changes the mode there. They always open in insert mode.
- Dropdown lists that also take text, and date fields, have no modes.

### Tree and properties

- `j k` move, `l` expands or enters, `h` collapses or goes to the parent, `gg G Ctrl+d Ctrl+u` jump.
- `o` opens, like a double-click. `cc` renames or edits the value. `Space` shows or hides, as FreeCAD does.
- In the tree, `Enter` expands a collapsed item and collapses an expanded one. The cursor stays where it is. On an item without children it does nothing.
- In properties, Enter still edits the value. A value with a dropdown list gets the list keys described under Tasks.
- In the field of a property, Enter keeps the new value. Cancelling with Esc brings the old one back and leaves no undo step. An expression accepted in its own dialog stays. In the View tab, Esc still keeps the typed value.
- `v` or `V` starts a range; `Esc`, `v` or `V` ends it. `Space` never selects.
- `m` marks the current item, or takes the mark away. The marks are FreeCAD's selection. While there are marks, the keys that move and `/ n N` move only the cursor, which has a frame, and the status bar shows MARK.
- With marks, `v` adds a range to them, and ending the range keeps it marked. `m` in a range marks the whole range.
- Copying, cutting, showing or hiding, `:s` and the leader keys act on all marked items. `o` and `cc` act on the item at the cursor.
- `Esc` takes all marks away and selects the current item. A command, a click, a selection in the 3D view and another document end marking, too. Without marks, `Esc` is FreeCAD's.
- `yy` copies, `dd` and `x` cut, `p` pastes. In a range, `y` and `d` are enough. `u` and `Ctrl+r` undo and redo.
- `p` pastes into the same folder, part or body as the selected object, directly below it. If a folder, part or body is selected, the copy goes into it, at the end. If the copy is not allowed there, the next outer container is used. Paste and move are one undo step, and the copies are selected afterwards.
- If a copy would break a body, or nothing around the selected object can hold it, the result is FreeCAD's own paste. At the top level of a document, copies always go to the bottom: FreeCAD offers no way to change that order.
- `/` searches forwards and `?` backwards, `n N` repeat. `g?` shows the help, also in the other panels.
- While the search field is open, the matching letters in the tree have the same colour as in the search dialogs.

### Tasks

- `hjkl gg G` move a visible cursor between controls. Enter presses, toggles or edits.
- In a field opened that way, Enter keeps the value and cancelling with Esc restores it. Both return to the cursor in the panel.
- In a field that a tool focused itself, Enter means OK, and cancelling with Esc cancels the tool. From normal mode, `j` and `k` keep the value and move on to the next or previous control. With `jj` mapped, `jjj` does it from insert mode.
- In an open dropdown list, also in dialogs: `j k gg G Ctrl+d Ctrl+u` move, Enter chooses, Esc closes the list and keeps the old value. `/` and then typing jumps to an entry; there, too, Enter chooses and Esc keeps the old value. A frame in the accent colour marks the current entry. Other letters search at once, as in Qt.

### Lists in dialogs

- In the lists, trees and tables of FreeCAD's own dialogs, such as the preferences, Customize, the parameter editor, Execute macro and Qt's file dialog: `j k gg G Ctrl+d Ctrl+u` move. Moving does what the arrow keys do, and the preferences show the page at once, also with the arrow keys. On a group of pages they show its first page. In a table, `gg` and `G` stay in the column.
- `h` and `l` do what Left and Right do: they close and open a branch of a tree, or move to the next cell of a table.
- `/` and then typing searches with all letters. Enter or Esc ends the search and leaves the dialog open; an arrow key or another field ends it, too. Other letters search at once, or start editing a cell, as in Qt.
- Ctrl+w and Ctrl+hjkl leave the list, as described below. Otherwise Enter, Esc and Space keep their meaning in the dialog, e.g. OK, Cancel and ticking a box.
- These are the keys of the panel `list`. Keys that are mapped for it in the config file work here, too, except for `Space` and the leader. Keys for everywhere do not work in a dialog that blocks the main window.
- A name or cell that is being edited, message boxes and the dialogs of the addon are not affected.

### Windows of FreeCAD

This applies to FreeCAD's own windows, such as the preferences, Customize, the document information and the units converter.

- Ctrl+w and then `h j k l`, or Ctrl+hjkl, moves from the control with the focus to the nearest one in that direction. That one gets the cursor of the tool panels, and their keys: `hjkl gg G` move, Enter presses, toggles or edits.
- In a text or number field in normal mode, a key that means nothing there does the same: `j` and `k` go on to the next or previous control, and the value is kept.
- If there is a list on that side, Ctrl+h and Ctrl+l go into it, e.g. into the list of pages in the preferences. From there, Ctrl+l goes to the page, to where the cursor was before. A list has the focus itself, so its own keys work. It can also be opened with Enter at the cursor; Esc then returns to the cursor.
- In a field opened with Enter, Enter keeps the value and cancelling with Esc restores it. Both return to the cursor, and the window stays open. In a text with several lines, Enter starts a new line, and Esc keeps the text.
- At the cursor, Enter presses OK only if the cursor is on OK. Esc has its usual meaning there and closes the window.
- Without the cursor, nothing changes: Enter presses the default button, Esc closes the window, `Space` ticks, and letters choose in a closed dropdown list. The cursor goes when another control gets the focus, e.g. by a click or Tab. When a second window on top closes, the cursor is back.
- The page scrolls with the cursor. Hidden pages and disabled controls are skipped.
- The leader, `:` and the other actions do not work at the cursor, because they belong to the main window.
- Message boxes, file dialogs (except for their lists) and the addon's own dialogs keep their keys. A field that records a shortcut, as in Customize, gets every key.

### Spreadsheets

- `hjkl 0 $ gg G` move, with counts. `i a Enter` edit, `s` and `cc` replace, `=` starts a formula.
- `v V` select cells or rows. `yy dd x p` copy, cut and paste.
- An emptied or replaced cell keeps its alias and format. Esc while replacing keeps the old value.

### Leader keys

| Keys | Action |
|---|---|
| `<leader><leader>` | open documents, most recently used first |
| `<leader>n`, `<leader>N` | next, previous open document, in the order they were opened |
| `<leader>/`, `<leader>sg`, `<leader>sw` | objects here, in all documents, named like the selection |
| `<leader>sf`, `<leader>s.` | find files, recent files |
| `<leader>se`, `<leader>sE` | constraints in the open or selected sketch, formulas in the document |
| `<leader>sc` | FreeCAD commands |
| `<leader>sd`, `<leader>q` | objects with errors |
| `<leader>sk`, `<leader>sh`, `<leader>sr`, `<leader>ss` | keys, help, resume, all searches |
| `<leader>m1…0`, `<leader>M1…0` | run, assign a macro slot |

- The possible next keys appear at once. An unknown key cancels.
- `<leader>n` and `<leader>N` start over at the end. From the 3D view, the focus goes to the view of the new document. A panel keeps the focus, and the cursor of the tree moves to the new document. If the panel is gone, the focus goes to the view. An open sketch or tool stays open in its document.
- Matching is fuzzy with smartcase.
- Results are a table without lines: name first, details dimmer. Files show name and folder; objects show name, type and, if several documents are searched, the document. The search matches the folder of a file, too.
- The column widths depend on all rows, so they stay while you type. Long text is shortened in the middle, the name last.
- The matched letters have the complementary colour of the accent colour, made lighter or darker where it would be hard to read.
- Enter opens the result: a file, a document, or an object as a double-click in the tree does. An object that cannot be opened is shown in the tree. `Shift+Enter` only shows an object or an open document in the tree. The search dialog names both keys.
- If a sketch is open, opening another object closes it and keeps its changes. Another open tool is cancelled, and the status bar says so. With `:set noautocancel` it stays open instead, and a message asks to finish it first.
- The formula searches match the formula, the name and the object, and show the value. `<leader>se` lists constraints that have a name, a formula or a value. `<leader>sE` lists formulas of constraints, properties and spreadsheet cells, constraints and cells that have only a name, and the properties that the user added to a VarSet.
- `Ctrl+Enter`, or `yy` in normal mode, copies the path of the value in a formula search, such as `Sketch.Constraints.Width`, `Pad.Length` or `Sheet.width`. The dialog closes, and the status bar shows what was copied. Paste it after `=` in a number field.
- The path has the object's internal name, because a label may not be unique. If FreeCAD cannot read the internal name, e.g. `S` or `mm`, it has the label: `<<My box>>.Length`. A constraint without a name, or with one that FreeCAD cannot read, has its number: `Sketch.Constraints[3]`. The numbers start at 0, so this is Constraint4. FreeCAD evaluates each path before it is copied.
- If no expression can refer to the row, e.g. a constraint without a value, the status bar says so, the dialog stays open and nothing is copied. In the other searches, both keys do nothing, and only the formula searches name the key.
- Enter on a constraint selects it and makes it visible in the 3D view. A sketch that is open stays open. Enter on a cell opens its spreadsheet there.
- File search starts in the first of these that applies: the `:cd` folder, the folder FreeCAD was started from (unless that is home), the active document's folder, the last used folder. Backspace on an empty query goes up one.

### Tool keys

The tools of the modelling workbenches start with the leader, from any workbench. Sketcher keeps FreeCAD's own keys, e.g. `G L` for a line.

**PartDesign**: `<leader>p` and

| Keys | Tool |
|---|---|
| directly | `b` new body, `s` new sketch, `p` pad, `k` pocket, `r` revolution, `g` groove, `h` hole, `f` fillet, `c` chamfer, `d` draft, `t` thickness, `m` mirrored, `l` linear pattern, `o` polar pattern, `M` multi-transform, `B` boolean operation, `S` sub-shape binder, `y` clone (copy), `T` set tip, `G` involute gear, `w` sprocket (wheel) |
| `a` additive | `al` additive loft, `ap` additive pipe (sweep), `ah` additive helix, `ab` additive box, `ac` additive cylinder, `as` additive sphere, `an` additive cone, `ae` additive ellipsoid, `at` additive torus, `ai` additive prism, `aw` additive wedge |
| `u` subtractive | `ul` subtractive loft, `up` subtractive pipe (sweep), `uh` subtractive helix, `ub` subtractive box, `uc` subtractive cylinder, `us` subtractive sphere, `un` subtractive cone, `ue` subtractive ellipsoid, `ut` subtractive torus, `ui` subtractive prism, `uw` subtractive wedge |
| `D` datum | `Dp` datum plane, `Dl` datum line, `Do` datum point, `Dc` local coordinate system |

**Part**: `<leader>b` and

| Keys | Tool |
|---|---|
| directly | `c` cut, `u` union (fuse), `i` intersection (common), `e` extrude, `r` revolve, `l` loft, `w` sweep, `m` mirror, `z` scale (size), `f` fillet, `h` chamfer, `t` thickness, `o` 3D offset, `O` 2D offset, `F` face from wires, `R` ruled surface, `s` section, `S` cross-sections, `P` projection on surface, `B` shape builder, `g` compound (group), `G` explode compound, `d` defeaturing, `v` check geometry (verify), `a` appearance per face, `y` simple copy |
| `p` primitive | `pb` box, `pc` cylinder, `ps` sphere, `pn` cone, `pt` torus, `pu` tube, `pp` any primitive ... |
| `j` join | `jc` join: connect, `je` join: embed, `jo` join: cutout |
| `x` split | `xf` split: boolean fragments, `xs` split: slice to compound, `xa` split: slice apart, `xx` split: XOR |

**Assembly**: `<leader>a` and

| Keys | Tool |
|---|---|
| directly | `a` new assembly, `o` activate (open) assembly, `i` insert component, `n` new part, `g` ground (toggle), `s` solve, `v` exploded view, `m` simulation (motion), `b` bill of materials |
| `j` joint | `jf` fixed joint, `jr` revolute joint, `jc` cylindrical joint, `js` slider joint, `jb` ball joint, `jd` distance joint, `jp` parallel joint, `jv` perpendicular (vertical) joint, `ja` angle joint, `jk` rack and pinion joint, `jw` screw joint, `jg` gears joint, `jt` belt joint |

**Draft**: `<leader>d` and

| Keys | Tool |
|---|---|
| directly | `l` line, `w` wire (polyline), `f` fillet, `a` arc, `A` arc by 3 points, `c` circle, `e` ellipse, `r` rectangle, `p` polygon, `b` B-spline, `B` Bézier curve, `.` point, `F` facebinder, `s` shape from text (string), `h` hatch, `t` text, `d` dimension, `L` label, `m` move, `R` rotate, `S` scale, `M` mirror, `o` offset, `x` trim or extend, `X` stretch, `y` clone (copy), `E` edit points, `j` join, `J` split (opposite of join), `u` upgrade, `U` downgrade, `W` wire to B-spline, and back, `k` to sketch, and back, `v` 2D view of a shape, `P` working plane, `G` grid on or off |
| `g` array | `gr` rectangular array, `gp` polar array, `gc` circular array, `gw` array along a path (wire), `g.` array on points |

**TechDraw**: `<leader>w` and

| Keys | Tool |
|---|---|
| directly | `p` new page, `P` new page from a template, `v` view, `g` projection group, `b` broken view, `a` image of the active 3D view, `s` section view, `S` complex section view, `z` detail view (zoom), `D` view of a Draft object, `x` spreadsheet view (cells), `c` clip group, `i` image, `y` symbol, `o` balloon, `h` hatch, `H` geometric hatch, `t` text, `T` rich text, `l` leader line, `L` cosmetic line, `k` cosmetic vertex (mark), `w` weld symbol, `f` surface finish, `F` hole or shaft fit, `r` redraw page, `V` view frames on or off, `e` export as SVG, `E` export as DXF |
| `d` dimension | `dd` dimension that fits the selection, `dl` length dimension, `dh` horizontal dimension, `dv` vertical dimension, `dr` radius dimension, `do` diameter dimension, `da` angle dimension, `d3` angle dimension from 3 points, `dA` area dimension |
| `m` centre line | `mf` centre line of a face, `ml` centre line between 2 lines, `mp` centre line between 2 points |

**View**: `<leader>v` and

| Keys | Tool |
|---|---|
| directly | `a` fit all, `s` fit the selection, `i` isometric, `h` home, `f` front, `b` back (rear), `t` top, `u` from under (bottom), `l` left, `r` right, `n` normal to the selection, `p` perspective camera, `o` orthographic camera, `c` clipping plane, `m` measure |

- The tool's workbench is activated first, and the selection is kept. The view keys change no workbench.
- If a sketch is open, it is closed with its changes, and the tool starts with it. A new sketch does not use the open one.
- Another open tool is cancelled, or stays with `:set noautocancel`, as in a search. The view keys leave a sketch or tool open. An active assembly stays active.
- If FreeCAD does not allow a tool, the status bar says what it needs, e.g. "Cut needs two selected shapes". It also says so if this version of FreeCAD lacks the tool. Tools that FreeCAD starts without a selection, such as Pad, ask for it in their own dialog.
- Every tool is an action for the config file: `fc.partdesign_pad`, `fc.part_cut`, `fc.assembly_fixed`, `fc.draft_line`, `fc.techdraw_page`, `fc.view_front`. `TOOLS` in `keys.py` lists them. Mapping a group's first keys alone, e.g. `<leader>p`, hides that whole group.
- Everything else is in `<leader>sc`.

### Command line

- `:w :wa :q :q! :wq :x :qa :e :enew :sav :b :bn :bp :bd :ls :u :red :cd :wb :py :s :macro :set :config :source :map :h`, and any FreeCAD command by name. The full list is `COMMANDS` in `vimcmd.py`.
- `:w name` saves a copy. With another file ending, it exports the selection, or everything visible.
- `:q` on unsaved changes asks Yes, No or Cancel. In a spreadsheet or drawing tab it closes only that tab.
- `:q` and `:wq` refuse while a tool such as Pad is open. An open sketch is closed first.
- `:s/old/new/` renames the selected objects and `:%s` all of them, with live preview and Python regex syntax.
- ` | ` chains commands. Tab completes, and the arrow keys recall history.

### Config file

Key mappings and options live in a Python file that reads like an nvim config. FreeCAD ships Python, so this needs no extra package.

```python
# ~/.config/freecad-vim/init.py
vim.g.mapleader = " "
vim.o.timeoutlen = 300
vim.o.ring = True
vim.o.accent = "#cba6f7"
vim.o.startmode = "insert"
vim.o.autocancel = True

map = vim.keymap.set

map("i", "jk", "<Esc>")
map("n", "<leader>sf", fc.find_files, desc="[S]earch [F]iles")
map("n", "<leader>p", "<cmd>PartDesign_Pad<CR>", desc="[P]ad")
map("n", "<leader>W", "<cmd>wa | qa<CR>", desc="[W]rite all and quit")
map("n", "o", fc.tree_open, panel="tree", desc="[O]pen")
vim.keymap.delete("n", "ZQ")
```

**File**
- It is `$XDG_CONFIG_HOME/freecad-vim/init.py`, by default in `~/.config`. On Windows it is `%LOCALAPPDATA%\freecad-vim\init.py`, next to nvim's own folder. It may be a symlink into a dotfiles repository.
- Without a file, the built-in keys apply. The addon never creates or changes the file unasked.
- `:config` opens it in the system's editor and offers to create a commented example if there is none. `:source` reloads it without a restart.

**Mappings**
- `vim` and `fc` are available without an import, like `vim` in nvim.
- `vim.keymap.set(mode, lhs, rhs, ...)` works as in nvim, with the options as keyword arguments. `vim.keymap.delete(mode, lhs)` replaces nvim's `del`, which is a reserved word in Python. `mode` is `n`, `i`, `v` or a list of them.
- `lhs` accepts nvim's notation: `<leader>`, `<C-h>`, `<S-h>`, `<Space>`, `<CR>`, `<Esc>`, `<F7>`, and sequences.
- `<A-…>` is not supported, because Alt opens menus.
- `rhs` is `<cmd>…<CR>` with anything the `:` line accepts, a built-in action from `fc`, a Python function, or `<Esc>` in insert mode.
- `desc` is shown in the which-key box, in `<leader>sk` and in `:h`. `panel` limits a mapping to one or a list of these: `tree`, `properties`, `tasks`, `list` (a list opened in the task panel, every open dropdown list, and the lists in dialogs), `sheet`, `view`, `text` (text fields), `picker` (search dialogs) and `cmdline` (the `:` line).
- Without `panel`, an action from `fc` works in its own panels. Anything else works everywhere except in `text`, `picker` and `cmdline`; in insert mode it works in `text`.
- `delete` without `panel` removes the key from all panels except those three; in insert mode from all.
- Every built-in key has a named action and is registered the same way, so each one can be moved or removed. `ACTIONS` in `keys.py` lists them. Counts, Enter and Esc in fields, and the `/` field are fixed.
- `<leader>` always means the final `mapleader`, also in the built-in keys.
- A mapping from the config file hides longer built-in keys that start with it, so `d` does not wait for `dd`. Between two mappings from the file, the shorter one runs after `timeoutlen`.
- `fc.group("<leader>w", "[W]orkbench")` names a group in the which-key box.

**Which key wins**
1. A mapping in the config file.
2. FreeCAD's own shortcut, in the 3D view and while editing.
3. A built-in key of the addon.

So a config file can override a Sketcher key, but only if the user maps it for `panel="view"`. A mapping without `panel` never takes a key from FreeCAD, except for `Space` as the leader.

**Errors**
- A broken file never blocks FreeCAD or the built-in keys. The message names the file and line.
- An error during startup keeps the built-in keys only. An error during `:source` keeps the mappings from before.
- Unknown options and actions are reported, not ignored.

**Limits**
- `vim.o` has the same options as `:set`.
- This is not Neovim: only the parts of `vim.*` named here exist. Using another one gives a clear error.
- The file is the user's own code and runs with their rights. The addon loads it only from the path above, never from a project folder or a document.

### Settings

`:set ring`, `:set noring` and `:set accent=#cba6f7`. Without an accent, the theme's colour is used, made lighter or darker where it would be hard to see on the theme's background. Settings and macro slots survive updates.

`:set timeoutlen=300` sets the milliseconds for `jj` and similar keys, and `:set startmode=normal` lets text fields open in normal mode. `:set noautocancel` keeps an open tool when a search would open another object.

An option in the config file wins over a stored `:set` value at startup and on `:source`. `:set` still changes it until then.

#### Keys page

*Edit > Preferences > Vim Bindings > Keys* lists every action with its panel, mode and key, and where the key comes from: `default`, `init.py` or `changed here`. It is for people who do not want to write an `init.py`. Actions without a key are listed, too. A search field filters the list.

- *Change...* gives the action another key, *Add...* one more, and *Remove* takes the key away. *Reset* undoes what was changed here for one key, *Reset all* for all of them; the defaults and the keys from `init.py` then apply again.
- A new key is recorded by pressing it, also as a sequence such as `Space p p`. Every key counts, also Esc, Enter and Tab, and neither the addon nor FreeCAD acts on it. A click on a button finishes or cancels; so do Alt+U and Alt+C, because a mapping cannot have Alt.
- *Add...* also asks for the mode, and whether the key works in only one of the action's panels.
- A warning says if the key is used already, starts a longer key or starts with a shorter one, or if FreeCAD keeps it in the 3D view. It can still be used. As in the config file, a key takes a FreeCAD shortcut in the 3D view only if it was added for that panel alone.
- Changes work after *Apply* or *OK*, without a restart. *Cancel* discards them.

**Together with `init.py`**
- The changes are stored in FreeCAD's settings. The addon never writes to `init.py`.
- If both set the same key, the later change wins. The time of each change is compared with the time `init.py` was last saved. So saving `init.py` again, or restoring it from a backup, makes all its keys the later ones.
- Changes from the page survive `:source`, and count like mappings from the config file.
- A key that runs a Python function from `init.py` can only be removed on the page.
- A stored change that is broken, or whose action no longer exists, is reported and skipped. It never keeps the addon from starting.

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2027-01-01 | In a dialog, Enter and Esc end a `/` search without pressing OK or Cancel | As in vim. After a search in the preferences, the page should stay open. |
| 2026-12-30 | `Space` never selects in the tree | `v` already selects ranges. |
| 2026-12-31 | `m` marks single items in the tree, and the marks are FreeCAD's selection | `m` marks files in vim's netrw. Without a second list, every command works on the marks. |
| 2026-12-30 | The defaults are vim's own keys | Personal keys belong in the config file, and FreeCAD keeps `Space`. |
| 2026-12-30 | Esc leaves insert mode first and cancels second | It is vim's key. A mapping can restore cancelling at once. |
| 2026-12-30 | `Space` may be the leader everywhere, also in sketches | The searches are needed there, and showing or hiding objects is not. |
| 2026-12-30 | Ctrl+hjkl stays next to Ctrl+w | It works in insert mode, and Ctrl+W may close the window on Linux. |
| 2026-12-30 | The config file is Python with nvim's names, not Lua | FreeCAD has no Lua, and the addon should have no dependencies. Python keeps the nvim style, loops and functions. |
| 2026-12-30 | The config file can name the panels `list`, `text`, `picker` and `cmdline` | Otherwise their keys could not be moved. |
| 2026-12-30 | `<leader>e` and `<leader>t` toggle panels | `\` is the leader. `<leader>e` is the file explorer in many nvim setups, and `<leader>t` the "[T]oggle" group in kickstart.nvim. |
| 2026-12-30 | Enter expands or collapses in the tree, `o` opens | Enter is for moving through the tree, `o` for opening. |
| 2026-12-30 | Require FreeCAD 1.1.1 | It is the oldest version that is tested. |
| 2026-12-31 | A copied path has the internal name of the object, not its label | FreeCAD finds nothing if two objects share the label. |
| 2026-12-31 | Require FreeCAD 1.1.0, not 1.0 | All tests pass in 1.1.0. In 1.0.0 a third of them fail. Among other things, Tasks and Model share one tabbed panel there, and an opened spreadsheet does not get the focus. The official 1.0.2 uses Qt 5, which is untested. |
| 2027-01-01 | In a window, the cursor appears only after Ctrl+hjkl, or `j` and the like in normal mode | Enter, Esc, Space and letters already have a meaning in every window. |
| 2026-12-31 | Number fields have modes, too, and `j k` in normal mode move on in the panel | One rule for every field. A number has one line, so `j k` are free. |

Add a row when a decision changes what users see or how the code is built.
