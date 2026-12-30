# Specification

## Goal

Neovim and yazi users can use FreeCAD without reaching for the mouse between modelling steps, and without relearning FreeCAD's own shortcuts.

The defaults are vim's own keys: Esc leaves insert mode, `\` is the leader, and Ctrl+w with `hjkl` moves between panels. Where vim has no key, they follow common plugins: searches use Telescope's keys. Personal keys, such as `jj` or `Space` as leader, belong in the config file.

**Not goals:** drawing sketch geometry by keyboard, replacing FreeCAD's shortcuts, vim keys in the Python console or multi-line editors, and a complete vim.

## Support

FreeCAD 26.3 on Linux and 1.1.1 on Windows are tested. Older versions and macOS are untested, so `package.xml` requires 1.1.1.

## Behaviour

**Planned** marks what is not built yet. Remove the mark in the pull request that builds it.

### 3D view and sketches

- FreeCAD's shortcuts behave as they do without the addon. This includes `Space`, which shows and hides objects.
- The leader, Ctrl+w, Ctrl+hjkl, `:`, `ZZ` and `ZQ` work only where no FreeCAD shortcut uses them.
- `Ctrl+q` leaves what is being edited and keeps the document open. A sketch keeps its changes; any other tool is cancelled. It works from every panel and from the tool's own fields. With nothing open it does nothing. It is a default only on Windows, because `Ctrl+Q` usually quits the program elsewhere; `fc.leave_editing` maps it.
- If the config file makes `Space` the leader, it is taken from FreeCAD in every workbench, also while a sketch or tool is open.

### Moving between panels

- Ctrl+w and then `h j k l` focuses the nearest panel in that direction: tree, properties, tasks, 3D view or spreadsheet. Ctrl+hjkl does the same in one step, also in insert mode, and where FreeCAD uses Ctrl+W.
- Going back prefers the panel you came from.
- When a dialog, a sketch or a tool closes, by OK or by Cancel, the focus goes back to where the user last pressed a key or clicked before it opened. The same happens after a visit to another program.
- A panel that the user moved into while editing also gets its plain keys back. Selecting an object in it does not end that.
- It does not go back if the document changed, if a dialog changed the tab, or if the user is in another panel by then.
- A ring in the accent colour surrounds the focused panel.
- `fc.toggle_tree` jumps to the selected object in the tree, and back. It has no default key. **Planned:** see "Showing and hiding panels".

### Showing and hiding panels

**Planned.** `\` is now the default leader, so the Model panel needs another default key; it is written as `\` here. It works like Neo-tree in kickstart.nvim, and the rest sits in its `<leader>t` "[T]oggle" group.

| Keys | Panel |
|---|---|
| `\` | Model (tree and properties) |
| `<leader>tt` | Tasks |
| `<leader>tc` | Python console |
| `<leader>tr` | Report view |
| `<leader>ts` | Selection view |

- `\` outside the tree shows the Model panel if it is hidden, and focuses the selected object. `\` in the tree hides the panel and returns focus to the 3D view.
- `<leader>t…` shows a hidden panel without moving focus, and hides a visible one. If the hidden panel had focus, focus goes to the 3D view.
- Tree and properties share one FreeCAD panel, so they hide together.
- Panels in FreeCAD's overlay mode toggle too.
- Hiding Tasks never closes or cancels the tool that is open in it.

### Text fields

- Fields open in insert mode. Esc switches to normal mode, and the field changes colour. Esc in normal mode cancels, so Esc twice always cancels. In visual mode, Esc returns to normal mode.
- Enter confirms from every mode.
- With another key for normal mode, such as `jj`, `vim.keymap.delete("i", "<Esc>", panel="text")` makes Esc cancel at once.
- Normal mode: `h l w b e W B E 0 ^ $ f F t T ; ,`, counts, `i a I A`, `x s r ~ D C S p P u Ctrl+r`, and `v`.
- Operators `d c y` take any motion, themselves (`dd`), or a text object: `iw aw iW aW`, brackets and quotes.
- Yank and delete use the system clipboard.

### Tree and properties

- `j k` move, `l` expands or enters, `h` collapses or goes to the parent, `gg G Ctrl+d Ctrl+u` jump.
- `o` opens, like a double-click. `cc` renames or edits the value. `Space` shows or hides, as FreeCAD does.
- `Enter` currently opens as well. **Planned:** in the tree, Enter expands a collapsed item and collapses an expanded one. The cursor stays where it is. On an item without children it does nothing.
- In properties, Enter still edits the value.
- `v` or `V` starts a range; `Esc`, `v` or `V` ends it. There is no other selection mode, and `Space` never selects.
- `yy` copies, `dd` and `x` cut, `p` pastes. In a range, `y` and `d` are enough. `u` and `Ctrl+r` undo and redo.
- `/` searches forwards and `?` backwards, `n N` repeat. `g?` shows the help, also in the other panels.

### Tasks

- `hjkl gg G` move a visible cursor between controls. Enter presses, toggles or edits.
- In a field opened that way, Enter keeps the value and Esc restores it.
- In a number field that a tool focused itself, Esc leaves the field and keeps the value; Esc again closes the tool. Enter still means OK.

### Spreadsheets

- `hjkl 0 $ gg G` move, with counts. `i a Enter` edit, `s` and `cc` replace, `=` starts a formula.
- `v V` select cells or rows. `yy dd x p` copy, cut and paste.
- An emptied or replaced cell keeps its alias and format. Esc while replacing keeps the old value.

### Leader keys

| Keys | Action |
|---|---|
| `<leader><leader>` | open documents, most recently used first |
| `<leader>/`, `<leader>sg`, `<leader>sw` | objects here, in all documents, named like the selection |
| `<leader>sf`, `<leader>s.` | find files, recent files |
| `<leader>sc` | FreeCAD commands |
| `<leader>sd`, `<leader>q` | objects with errors |
| `<leader>sk`, `<leader>sh`, `<leader>sr`, `<leader>ss` | keys, help, resume, all searches |
| `<leader>m1…0`, `<leader>M1…0` | run, assign a macro slot |

- The possible next keys appear at once. An unknown key cancels.
- Matching is fuzzy with smartcase.
- Enter opens the result: a file, a document, or an object as a double-click in the tree does. An object that cannot be opened is shown in the tree. `Shift+Enter` only shows an object or an open document in the tree. The search dialog names both keys.
- If a sketch is open, opening another object closes it and keeps its changes. Another open tool is cancelled, and the status bar says so. With `:set noautocancel` it stays open instead, and a message asks to finish it first.
- File search starts in the first of these that applies: the `:cd` folder, the folder FreeCAD was started from (unless that is home), the active document's folder, the last used folder. Backspace on an empty query goes up one.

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
- `desc` is shown in the which-key box, in `<leader>sk` and in `:h`. `panel` limits a mapping to one or a list of these: `tree`, `properties`, `tasks`, `list` (a list opened in the task panel), `sheet`, `view`, `text` (text fields), `picker` (search dialogs) and `cmdline` (the `:` line).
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

`:set ring`, `:set noring` and `:set accent=#cba6f7`. Without an accent, the theme's colour is used. Settings and macro slots survive updates.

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
| 2026-12-30 | `Space` never selects in the tree | `v` already selects ranges. |
| 2026-12-30 | The defaults are vim's own keys | Personal keys belong in the config file, and FreeCAD keeps `Space`. |
| 2026-12-30 | Esc leaves insert mode first and cancels second | It is vim's key. A mapping can restore cancelling at once. |
| 2026-12-30 | `Space` may be the leader everywhere, also in sketches | The searches are needed there, and showing or hiding objects is not. |
| 2026-12-30 | Ctrl+hjkl stays next to Ctrl+w | It works in insert mode, and Ctrl+W may close the window on Linux. |
| 2026-12-30 | The config file is Python with nvim's names, not Lua | FreeCAD has no Lua, and the addon should have no dependencies. Python keeps the nvim style, loops and functions. |
| 2026-12-30 | The config file can name the panels `list`, `text`, `picker` and `cmdline` | Otherwise their keys could not be moved. |
| 2026-12-30 | `\` and `Space t` toggle panels | Same as Neo-tree and the "[T]oggle" group in kickstart.nvim. |
| 2026-12-30 | Enter expands or collapses in the tree, `o` opens | Enter is for moving through the tree, `o` for opening. |
| 2026-12-30 | Require FreeCAD 1.1.1 | It is the oldest version that is tested. |

Add a row when a decision changes what users see or how the code is built.
