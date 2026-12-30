# SPDX-License-Identifier: MIT
"""Vim motions and text objects on plain strings. No Qt or FreeCAD imports."""

import re


def _tokens(text, big=False):
    """Vim words; big=True for WORDS (separated by spaces only)."""
    pattern = r"\S+" if big else r"\w+|[^\w\s]+"
    return [m.span() for m in re.finditer(pattern, text)]


def motion(key, text, pos, count=1, change=False):
    """(target, inclusive) for a motion, or None if key is not one."""
    n, inclusive = len(text), False
    if key == "h":
        return max(0, pos - count), False
    if key == "l":
        return min(n, pos + count), False
    if key == "0":
        return 0, False
    if key == "^":
        return n - len(text.lstrip()), False
    if key == "$":
        return n, False
    if key[0] in "fFtT" and len(key) == 2:
        at = pos
        for turn in range(count):
            # t and T start one further, so that ; does not get stuck
            skip = 1 if key[0] in "tT" and turn == 0 else 0
            if key[0] in "ft":
                at = text.find(key[1], at + 1 + skip)
            else:
                at = text.rfind(key[1], 0, max(0, at - skip))
            if at < 0:
                return None
        if key[0] == "t":
            at -= 1
        elif key[0] == "T":
            at += 1
        return at, key[0] in "ft"
    if key not in "wbeWBE":
        return None
    tokens = _tokens(text, key.isupper())
    kind = key.lower()
    if kind == "w" and change and text[pos : pos + 1].strip():
        kind = "e"  # like vim, cw leaves the following space alone
        pos -= 1
    for _ in range(count):
        if kind == "w":
            pos = next((s for s, _ in tokens if s > pos), n)
        elif kind == "b":
            pos = next((s for s, _ in reversed(tokens) if s < pos), 0)
        else:
            pos = next((e - 1 for _, e in tokens if e - 1 > pos), max(0, n - 1))
            inclusive = True
    return pos, inclusive


PAIRS = {
    "(": "()",
    ")": "()",
    "b": "()",
    "[": "[]",
    "]": "[]",
    "{": "{}",
    "}": "{}",
    "B": "{}",
    "<": "<>",
    ">": "<>",
}


def text_object(key, text, pos):
    """(start, end) of iw, aw, i(, a", ... or None."""
    around, what = key[0] == "a", key[1]
    if what in "wW":
        for s, e in _tokens(text, what == "W"):
            if s <= pos < e or e == len(text) == pos:
                if around:
                    after = len(text[e:]) - len(text[e:].lstrip())
                    if after:
                        e += after
                    else:
                        s = len(text[:s].rstrip())
                return s, e
        return None
    if what in PAIRS:
        left, right = PAIRS[what]
        depth, s = 0, min(pos, len(text) - 1)
        while s >= 0:
            if text[s] == right and s != pos:
                depth += 1
            elif text[s] == left:
                if not depth:
                    break
                depth -= 1
            s -= 1
        if s < 0:  # like mini.ai: otherwise take the next one
            s = text.find(left, pos)
            if s < 0:
                return None
        depth = 0
        for e in range(s, len(text)):
            depth += (text[e] == left) - (text[e] == right)
            if not depth:
                return (s, e + 1) if around else (s + 1, e)
        return None
    if what in "\"'`":
        marks = [i for i, c in enumerate(text) if c == what]
        for s, e in zip(marks[::2], marks[1::2]):
            if pos <= e:
                return (s, e + 1) if around else (s + 1, e)
    return None


# [count] [operator] [count] command
COMMAND = re.compile(r"^([1-9]\d*)?([dcy])?([1-9]\d*)?(.*)$", re.S)
