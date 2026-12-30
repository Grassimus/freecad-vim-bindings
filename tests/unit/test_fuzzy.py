# SPDX-License-Identifier: MIT
from vim_bindings.fuzzy import fuzzy, matched, occurrences

FILES = ["gear_housing.FCStd", "sub/motor_bracket.FCStd", "sub/deep/Lid.FCStd"]


def matches(query):
    scored = [(fuzzy(query, f), f) for f in FILES]
    return [f for score, f in sorted(scored, key=lambda x: -(x[0] or 0)) if score is not None]


def test_occurrences():
    assert occurrences("ar", "Bar Arm") == [1, 2, 4, 5]
    assert occurrences("Ar", "Bar Arm") == [4, 5]
    assert occurrences("aa", "aaa") == [0, 1]
    assert occurrences("br", "Bar") == occurrences("", "Bar") == []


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


def letters(query, text):
    return "".join(c.upper() if i in matched(query, text) else "." for i, c in enumerate(text))


def test_matched_letters():
    assert letters("pad", "my pad") == "...PAD"
    assert letters("mobr", "motor_bracket") == "MO....BR....."
    assert matched("PD", "pad") == matched("x", "pad") == matched("", "pad") == []


def test_matched_letters_of_several_terms():
    assert letters("ket mot", "motor_bracket") == "MOT.......KET"


def test_matched_letters_prefer_the_file_name():
    assert matched("lid", "lid/lid.FCStd") == [4, 5, 6]
    assert matched("sub", "sub/s_u_b.FCStd") == [0, 1, 2]  # a whole word scores more
    assert matched("sl", "sub/lid.FCStd") == [0, 4]
