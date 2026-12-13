"""Measures how sharp the backdrop is behind the settings window in a screenshot.

    python3 blur_metric.py SHOT.png X Y W H      ->  prints the mean absolute colour step between neighbouring pixels

A sharp stripe pattern behind a glass window gives a high number; a blurred one gives a low number. Only the
region inside the window is looked at, so what differs between two screenshots is the glass.
"""
import sys

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402


def sharpness(path, x, y, w, h):
    pb = GdkPixbuf.Pixbuf.new_from_file(path)
    n, stride, px = pb.get_n_channels(), pb.get_rowstride(), pb.get_pixels()
    total = count = 0
    for row in range(y, min(y + h, pb.get_height()), 2):
        base = row * stride
        for col in range(x, min(x + w - 1, pb.get_width() - 1), 2):
            i = base + col * n
            j = i + n
            total += abs(px[i] - px[j]) + abs(px[i + 1] - px[j + 1]) + abs(px[i + 2] - px[j + 2])
            count += 1
    return total / max(1, count)


if __name__ == "__main__":
    path, *box = sys.argv[1:6]
    print("%.3f" % sharpness(path, *map(int, box)))
