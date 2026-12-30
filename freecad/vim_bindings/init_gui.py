# SPDX-License-Identifier: MIT
"""FreeCAD runs this file once when its GUI starts. Keep it fast."""

from . import vimconfig, vimline, vimnav, vimprefs

vimconfig.start()
vimline.install()
vimnav.install()
vimprefs.install()
