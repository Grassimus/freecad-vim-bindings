# SPDX-License-Identifier: MIT
from vim_bindings.table import cells, complement, contrast, fit, moved, readable


def test_cells():
    assert cells("Pad") == [(0, 3)]
    assert cells("Save\tStd_Save") == [(0, 4), (5, 13)]
    assert cells("a/b/lid.step", True) == [(4, 12), (0, 3)]
    assert cells("lid.step", True) == [(0, 8), (0, 0)]


def test_columns_that_fit_stay():
    assert fit([100, 50], 200) == [100, 50]


def test_details_shrink_before_the_name():
    assert fit([100, 300], 200) == [100, 100]
    assert fit([100, 30, 300], 200) == [100, 30, 70]


def test_a_long_name_leaves_some_details():
    assert fit([900, 300, 10], 500) == [390, 100, 10]


def test_places_in_a_shortened_text():
    assert moved([0, 4, 9], "0123456789", "01\u202689") == [0, 4]
    assert moved([0, 4, 7, 9], "0123456789", "01...789") == [0, 5, 7]
    assert moved([1, 2], "abc", "abc") == [1, 2]
    assert moved([0, 1], "abc", "\u2026") == []


def test_readable_keeps_or_changes_the_lightness():
    orange, blue = (1, 0.6, 0), (0.1, 0.4, 0.9)
    assert readable(orange, (0, 0, 0)) == orange
    for back in ((1, 1, 1), (0.1, 0.1, 0.1), (0.5, 0.5, 0.5), blue):
        assert contrast(readable(orange, back), back) >= 4.5


def test_complement():
    red, green, blue = complement((0, 0, 1))
    assert (round(red), round(green), round(blue)) == (1, 1, 0)
    red, _, blue = complement((0.5, 0.5, 0.5))
    assert red > blue
