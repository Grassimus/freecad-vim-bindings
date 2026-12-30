# SPDX-License-Identifier: MIT
import pytest
from vim_bindings.formulas import cell_rows, constraint_index, constraint_rows
from vim_bindings.fuzzy import fuzzy


@pytest.mark.parametrize(
    "path, index",
    [
        ("Constraints[2]", 2),
        ("Constraints[9]", None),
        (".Constraints.width", 1),
        ("Constraints.width", 1),
        (".Constraints.<<my width>>", 2),
        (".Constraints.gone", None),
        ("Placement.Base.z", None),
        ("Length", None),
    ],
)
def test_constraint_index(path, index):
    assert constraint_index(path, ["", "width", "my width"]) == index


SKETCH = [("", None), ("width", "10 mm"), ("", "5 mm"), ("", "7 mm"), ("level", None)]
FORMULAS = [("Constraints[2]", "Sheet.width / 2"), (".AttachmentOffset.Base.z", "3 mm")]


def test_constraint_rows():
    assert constraint_rows("S", SKETCH, FORMULAS, False) == [
        ("width\t\tS", "10 mm", 1),
        ("Constraint3\tSheet.width / 2\tS", "5 mm", 2),
        ("level\t\tS", "", 4),
    ]
    found = [r[2] for r in constraint_rows("S", SKETCH, FORMULAS, True)]
    assert found == [1, 2, 3, 4]


def test_cell_rows():
    cells = [("A1", "width", "20", "20"), ("B2", None, "=A1 / 2", "10"), ("C3", None, "x", "x")]
    assert cell_rows("Sheet", cells) == [
        ("A1 width\t\tSheet", "20", "A1"),
        ("B2\tA1 / 2\tSheet", "10", "B2"),
    ]


@pytest.mark.parametrize("query", ["width / 2", "width/2", "Sheet.width", "S Constraint3"])
def test_typing_finds_formula_name_and_object(query):
    text = constraint_rows("S", SKETCH, FORMULAS, False)[1][0]
    assert fuzzy(query, text) is not None
