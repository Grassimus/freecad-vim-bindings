# SPDX-License-Identifier: MIT
"""package.xml, pyproject.toml and CHANGELOG.md must agree."""

import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NS = {"p": "https://wiki.freecad.org/Package_Metadata"}
PACKAGE = ET.parse(ROOT / "package.xml").getroot()


def text(tag):
    return PACKAGE.findtext(f"p:{tag}", namespaces=NS)


def test_versions_agree():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert text("version") == project["version"]
    assert f"## [{text('version')}]" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_referenced_files_exist():
    assert (ROOT / text("icon")).is_file()
    assert (ROOT / PACKAGE.find("p:license", NS).get("file")).is_file()


def test_namespace_package():
    # An __init__.py here would hide every other addon in this namespace.
    assert not (ROOT / "freecad/__init__.py").exists()
