# SPDX-License-Identifier: MIT
"""fzf-like matching for the pickers. No Qt or FreeCAD imports."""


def _score_term(term, text):
    """Score of term as a subsequence of text, or None. Higher is better."""
    at = text.find(term)
    if at >= 0:
        start = at == 0 or not text[at - 1].isalnum()
        return 20 * len(term) + (15 if start else 0)
    score, pos, last = 0, 0, -2
    for c in term:
        pos = text.find(c, pos)
        if pos < 0:
            return None
        if pos == last + 1:
            score += 8
        elif pos == 0 or not text[pos - 1].isalnum():
            score += 6
        else:
            score -= min(pos - last, 10) / 10
        last = pos
        pos += 1
    return score


def fuzzy(query, text):
    """fzf-like: all space-separated terms must match; smartcase."""
    total = 0
    for term in query.split():
        t = text.lower() if term == term.lower() else text
        whole = _score_term(term, t)
        if whole is None:
            return None
        name = _score_term(term, t.rsplit("/", 1)[-1])
        total += max(whole, name + 10 if name is not None else whole)
    return total - len(text) / 100


def occurrences(query, text):
    """Positions of the letters in text where query stands as it is; smartcase."""
    text = text.lower() if query == query.lower() else text
    found, at = [], text.find(query) if query else -1
    while at >= 0:
        found += range(at, at + len(query))
        at = text.find(query, at + len(query))
    return found


def _places(term, text):
    """Where the letters are that _score_term matched. term must match."""
    at = text.find(term)
    if at >= 0:
        return list(range(at, at + len(term)))
    found, pos = [], 0
    for c in term:
        pos = text.find(c, pos)
        found.append(pos)
        pos += 1
    return found


def matched(query, text):
    """Sorted positions of the letters in text that fuzzy(query, text) matched."""
    found = set()
    for term in query.split():
        t = text.lower() if term == term.lower() else text
        whole = _score_term(term, t)
        if whole is None:
            return []
        start = t.rfind("/") + 1
        name = _score_term(term, t[start:])
        if name is not None and name + 10 >= whole:
            found.update(start + p for p in _places(term, t[start:]))
        else:
            found.update(_places(term, t))
    return sorted(found)
