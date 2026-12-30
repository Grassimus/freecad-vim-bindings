# SPDX-License-Identifier: MIT
import pytest
from vim_bindings.engine import motion, text_object

TEXT = "Main_Body pad-top end"


@pytest.mark.parametrize(
    "key, start, count, target",
    [
        ("h", 0, 1, 0),
        ("l", 3, 2, 5),
        ("0", 9, 1, 0),
        ("$", 0, 1, len(TEXT)),
        ("w", 0, 1, 10),
        ("w", 0, 2, 13),  # the hyphen is a word of its own
        ("W", 10, 1, 18),
        ("b", 18, 1, 14),
        ("e", 0, 1, 8),
        ("fp", 0, 1, 10),
        ("tp", 0, 1, 9),
        ("Fp", 18, 1, 16),
        ("fp", 0, 2, 16),
    ],
)
def test_motion(key, start, count, target):
    assert motion(key, TEXT, start, count)[0] == target


def test_missing_character_and_unknown_key():
    assert motion("fz", TEXT, 0) is None
    assert motion("q", TEXT, 0) is None


def test_cw_leaves_the_following_space():
    target, inclusive = motion("w", TEXT, 0, change=True)
    assert TEXT[: target + inclusive] == "Main_Body"


@pytest.mark.parametrize(
    "key, text, pos, expected",
    [
        ("iw", TEXT, 2, "Main_Body"),
        ("aw", TEXT, 2, "Main_Body "),
        ("i(", "a(b(c)d)e", 2, "b(c)d"),
        ("a(", "a(b(c)d)e", 4, "(c)"),
        ("i(", "x (later)", 0, "later"),
        ('i"', 'say "hi" now', 5, "hi"),
    ],
)
def test_text_object(key, text, pos, expected):
    start, end = text_object(key, text, pos)
    assert text[start:end] == expected


def test_text_object_without_match():
    assert text_object("i(", "none", 0) is None
