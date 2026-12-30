# SPDX-License-Identifier: MIT
"""FreeCAD runs this file once when its GUI starts. Keep it fast."""

from . import vimline, vimnav

vimline.install()
vimnav.install()
