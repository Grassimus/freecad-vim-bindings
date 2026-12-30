#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Link this repository into FreeCAD's Mod folder.

dev_install.py             create the link
dev_install.py --remove    delete the link
dev_install.py --mod-dir P use this Mod folder (Flatpak, AppImage, ...)
"""

import argparse
from pathlib import Path

from freecad_env import ROOT, is_link, make_link, mod_folder, remove_link

parser = argparse.ArgumentParser()
parser.add_argument("--remove", action="store_true")
parser.add_argument("--mod-dir", type=Path)
args = parser.parse_args()

mod = args.mod_dir or mod_folder()
link = mod / ROOT.name
if link.exists() and not is_link(link):
    raise SystemExit(f"{link} is a real folder, not a link. Move it away first.")
if is_link(link):
    remove_link(link)
if args.remove:
    print("Removed", link)
else:
    mod.mkdir(parents=True, exist_ok=True)
    make_link(link, ROOT)
    print("Linked", link, "->", ROOT)
    print("Restart FreeCAD to load it.")
