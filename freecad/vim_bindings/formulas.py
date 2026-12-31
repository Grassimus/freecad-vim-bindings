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


def constraint_paths(names, index):
    """Paths of a constraint, the best one first. FreeCAD cannot read every name."""
    name, found = names[index], ["Constraints[%d]" % index]
    if name.isidentifier() and names.index(name) == index:
        found.insert(0, "Constraints." + name)
    return found


def references(name, label, path):
    """Expressions that may mean this path of an object, the best one first.

    The internal name always means this object, but FreeCAD cannot read it if it is
    also a unit or a constant, such as S or pi. Then only the label is left. With a >
    in the label, FreeCAD would look for another object.
    """
    found = ["%s.%s" % (name, path)]
    if ">" not in label:
        for char, escaped in (("\\", "\\\\"), ("\n", "\\n"), ("\t", "\\t")):
            label = label.replace(char, escaped)
        found.append("<<%s>>.%s" % (label, path))
    return found


def row(formula, name, obj, shown, value):
    """A row for the search dialog. All but the shown value can be searched."""
    return "\t".join((name, formula or "", obj)), shown, value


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
