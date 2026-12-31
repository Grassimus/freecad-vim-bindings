# SPDX-License-Identifier: MIT
"""Columns and colours of the search results. No Qt or FreeCAD imports."""

import colorsys


def cells(text, path=False):
    """(start, end) of each column in a searched text.

    Columns are separated by tabs. A path has two: the file name, then its folder.
    """
    if path:
        slash = text.rfind("/")
        return [(slash + 1, len(text)), (0, max(slash, 0))]
    found, start = [], 0
    for part in text.split("\t"):
        found.append((start, start + len(part)))
        start += len(part) + 1
    return found


def fit(widths, room):
    """Column widths that fit into room. The first column gives way last."""
    if sum(widths) <= room or not widths:
        return list(widths)
    name, details = widths[0], widths[1:]
    left = max(room - name, sum(min(w, room // 5) for w in details))
    fitted = [0] * len(details)
    order = sorted(range(len(details)), key=lambda i: details[i])
    for n, i in enumerate(order):  # what narrow columns leave over goes to the wide ones
        fitted[i] = min(details[i], left // (len(order) - n))
        left -= fitted[i]
    return [min(name, room - sum(fitted))] + fitted


def moved(places, text, elided):
    """The places of letters of text in its shortened form; hidden ones are left out."""
    if text == elided:
        return places
    head = 0
    while head < len(elided) and head < len(text) and elided[head] == text[head]:
        head += 1
    end = 0  # letters after the ellipsis, which is "..." in some fonts
    while end < len(elided) - head and elided[-1 - end] == text[-1 - end]:
        end += 1
    cut, tail = len(text) - len(elided), len(text) - end
    return [p if p < head else p - cut for p in places if p < head or p >= tail]


def contrast(one, other):
    """WCAG contrast of two (r, g, b) with values from 0 to 1: 1 is none, 21 the most."""

    def light(rgb):
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    a, b = sorted((light(one), light(other)))
    return (b + 0.05) / (a + 0.05)


def readable(rgb, back, least=4.5):
    """rgb, made just as much lighter or darker as it takes to be readable on back."""
    hue, light, saturation = colorsys.rgb_to_hls(*rgb)
    for step in range(101):
        for new in (light + step / 100, light - step / 100):
            colour = colorsys.hls_to_rgb(hue, min(1, max(0, new)), saturation)
            if contrast(colour, back) >= least:
                return colour
    return max(((0, 0, 0), (1, 1, 1)), key=lambda c: contrast(c, back))


def complement(rgb):
    """The complementary colour. Greys have none, so they get orange."""
    hue, light, saturation = colorsys.rgb_to_hls(*rgb)
    if saturation < 0.15:
        return colorsys.hls_to_rgb(0.08, 0.5, 1)
    return colorsys.hls_to_rgb((hue + 0.5) % 1, light, saturation)
