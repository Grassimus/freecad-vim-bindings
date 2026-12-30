# SPDX-License-Identifier: MIT
"""Rows for the formula searches, from plain data. No Qt or FreeCAD imports."""

import re

CONSTRAINT = re.compile(r"\.?Constraints(?:\[(\d+)\]|\.(?:<<(.+)>>|(.+)))$")


def constraint_index(path, names):
    """Which constraint an expression path such as Constraints[3] means, or None."""
    found = CONSTRAINT.match(path)
    if found is None:
        return None
    number, quoted, name = found.groups()
    if number is not None:
        return int(number) if int(number) < len(names) else None
    name = quoted or name
    return names.index(name) if name in names else None


def row(formula, name, obj, shown, value):
    """A row for the search dialog. All but the shown value can be searched."""
    text = "%s  %s" % (obj, name)
    return (text + "  = " + formula if formula else text, shown, value)


def constraint_rows(obj, constraints, expressions, everything):
    """Rows with the constraint's index as value.

    constraints: (name, value or None if it has none) of each.
    expressions: (path, formula) of the sketch.
    everything: also those with neither name nor formula, if they have a value.
    """
    names, formulas = [name for name, _shown in constraints], {}
    for path, formula in expressions:
        formulas[constraint_index(path, names)] = formula
    return [
        row(formulas.get(n), name or "Constraint%d" % (n + 1), obj, shown or "", n)
        for n, (name, shown) in enumerate(constraints)
        if name or n in formulas or (everything and shown is not None)
    ]


def cell_rows(obj, cells):
    """Rows with the address as value. cells: (address, alias, content, value)."""
    return [
        row(
            content[1:].strip() if content.startswith("=") else None,
            "%s %s" % (address, alias) if alias else address,
            obj,
            shown,
            address,
        )
        for address, alias, content, shown in cells
        if alias or content.startswith("=")
    ]
