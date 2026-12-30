# SPDX-License-Identifier: MIT
"""Import the package without FreeCAD, and without its `freecad` namespace."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "freecad"))
