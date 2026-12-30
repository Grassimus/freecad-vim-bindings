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
