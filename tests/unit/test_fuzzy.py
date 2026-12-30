# SPDX-License-Identifier: MIT
from vim_bindings.fuzzy import fuzzy

FILES = ["gear_housing.FCStd", "sub/motor_bracket.FCStd", "sub/deep/Lid.FCStd"]


def matches(query):
    scored = [(fuzzy(query, f), f) for f in FILES]
    return [f for score, f in sorted(scored, key=lambda x: -(x[0] or 0)) if score is not None]


def test_letters_in_order():
    assert matches("mobr") == ["sub/motor_bracket.FCStd"]


def test_every_term_must_match():
    assert matches("sub lid") == ["sub/deep/Lid.FCStd"]
    assert matches("gear lid") == []


def test_smartcase():
    assert matches("lid") == ["sub/deep/Lid.FCStd"]
    assert matches("LID") == []


def test_exact_text_beats_scattered_letters():
    assert fuzzy("pad", "Pad") > fuzzy("pad", "Part and body")
