"""Full-bleed photography with caption-aligned inserts and animated annotations."""

from math import cos, pi, sin

import skia as sk

import photos
from speech import subtitle_lines
from visual import box, circ, color, font, line, txt


def marks(starts, duration, count):
    # Pick the nearest subtitle break without creating flashing inserts.
    n = min(count, max(1, int(duration / 2.4)), 3)
    cuts = [0.0]
    for i in range(1, n):
        want = duration * i / n
        options = [
            a
            for a in starts
            if cuts[-1] + 1.65 <= a <= duration - 1.65 * (n - i)
            and abs(a - want) < duration / n * 0.48
        ]
        cuts.append(min(options, key=lambda x: abs(x - want)) if options else want)
    return cuts + [duration]


def shade(c, w, h, points, opacity):
    paint = sk.Paint()
    paint.setShader(
        sk.GradientShader.MakeLinear(points, [color("080f19", a) for a in opacity])
    )
    c.drawRect(sk.Rect.MakeWH(w, h), paint)


def panorama(c, im, w, h, u, pic, reverse, freeze=False):
    x, y = pic.get("x", 0.5), pic.get("y", 0.5)
    scale = max(w / im.width(), h / im.height())
    if not freeze:
        u = u * u * (3 - 2 * u)
        if reverse:
            u = 1 - u
        scale *= 1.015 + 0.084 * u
    aw, ah = scale * im.width(), scale * im.height()
    left = min(0, max(w - aw, w * 0.5 - aw * x))
    top = min(0, max(h - ah, h * 0.46 - ah * y))
    c.drawImageRect(
        im,
        sk.Rect.MakeXYWH(left, top, aw, ah),
        sk.SamplingOptions(sk.FilterMode.kLinear),
    )


def motif(c, key, t, x, y, accent):
    c.save()
    c.translate(x, y)
    # Small scientific drawings appear beside the words, never on top of the subject.
    if key in ("nose", "scent", "sniff", "look"):
        for k in range(3):
            pts = [
                (j * 2, 7 * sin(j * 0.14 + t * 2.4 + k * 0.5) + k * 10)
                for j in range(54)
            ]
            for j, (a, b) in enumerate(zip(pts, pts[1:])):
                line(c, *a, *b, accent, 0.85 * sin(pi * j / 54) ** 0.6, 2.3)
            circ(c, *pts[int((t * 17 + k * 15) % 53)], 3, accent)
    elif key in ("up", "peek", "alert", "wide"):
        for j in range(16):
            h = 6 + (9 + 16 * (0.5 + 0.5 * sin(t * 2))) * abs(
                sin(t * 3 + j * 0.33) * sin(t * 2 + j * 0.62)
            )
            line(c, 4 + j * 6, 10 - h, 4 + j * 6, 10 + h, accent, 0.95, 3)
    elif key in ("blanket", "eyes", "rest"):
        pts = [
            (0, 10),
            (22, 10),
            (28, 1),
            (34, 19),
            (42, -17),
            (50, 32),
            (59, 4),
            (67, 10),
            (98, 10),
        ]
        for a, b in zip(pts, pts[1:]):
            line(c, *a, *b, accent, 0.91, 2.8)
        circ(c, 98, 10, 3 + 2 * sin(t * 6), accent)
    elif key in ("home", "sofa", "hide"):
        for j in range(3):
            r = (t * 0.57 + j / 3) % 1
            circ(c, 26, 7, r * 34, accent, 1 - r, 2.6)
        circ(c, 26, 7, 4, accent)
    elif key in ("room", "safe", "sleep"):
        for j in range(7):
            angle = pi * j / 6
            line(
                c,
                27 + 20 * cos(angle),
                14 - 20 * sin(angle),
                27 + 28 * cos(angle),
                14 - 28 * sin(angle),
                accent,
                0.96,
                2.5,
            )
        circ(c, 27, 14, 12 + sin(t * 2) * 2, accent, 0.95, 2.5)
        line(c, 0, 15, 54, 15, accent, 0.9, 2.6)
    else:
        box(c, 0, 8, 67 + 9 * sin(t * 1.6), 4, 2, accent)
    c.restore()


def draw(c, d, i, p, w, h, duration, caption, cover, media, breaks, host, level):
    s = d["scenes"][i]
    roll = s.get("photos") or [{}]
    t = p * duration
    cuts = breaks or marks([], duration, len(roll))
    j = max(j for j, a in enumerate(cuts[:-1]) if a <= t)
    pic = roll[j]
    dt = t - cuts[j]
    length = cuts[j + 1] - cuts[j]
    u = dt / length
    key = pic.get("id", "")
    im = media if media is not None else photos.load(key)
    panorama(c, im, w, h, u, pic, (i + j) % 2, media is not None or cover)
    tall = h > w
    flip = bool(pic.get("right")) and not tall and not cover
    left = w * 0.062 if not flip else w * 0.594
    accent = (
        "ffc389"
        if key in ("up", "peek", "wide", "alert", "hide", "sofa", "home")
        else "ff937d"
        if key in ("blanket", "eyes", "rest")
        else "ffe198"
        if key in ("room", "safe", "sleep", "paws")
        else "87f2d3"
    )
    shade(c, w, h, [(0, h * 0.38), (0, h)], [0, 0.11, 0.39, 0.88])
    shade(
        c,
        w,
        h,
        [(w if flip else 0, h * 0.7), (w * 0.44 if flip else w * 0.56, h * 0.7)],
        [0.49, 0.23, 0],
    )
    if cover:
        txt(c, "映 知    /    YINGZHI", left, h * 0.732, 21, accent, True)
        txt(
            c,
            d["topic"].rstrip("。"),
            left,
            h * 0.862,
            61,
            "ffffff",
            True,
            maxw=w * 0.89,
        )
        return
    # An opening question followed by short, timed facts. Clear the picture between ideas.
    labels = s.get("labels", [])
    words = labels if s.get("phrases") else []
    headline = (
        words[j]
        if j < len(words)
        else (s["title"] if j == 0 or j > len(labels) else labels[j - 1])
    )
    subtitle = "" if j == 0 else s["title"]
    if not subtitle or subtitle == headline:
        subtitle = "动物行为" if key in photos.PACK else "科学现场"
    alpha = min(1, max(0, (length - dt) / 0.31))
    if not breaks:
        alpha = 1
    slide = 14 * (1 - min(1, dt / 0.48)) ** 3
    c.saveLayerAlpha(None, round(255 * alpha))
    y = h * (0.683 if tall else 0.765 if key in ("eyes", "scent") else 0.727) + slide
    if d.get("host"):
        y = h * 0.29 + slide
    size = 58 if not tall else 52
    maximum = w * (0.84 if tall else 0.35 if flip else 0.47)
    label = "映 知   /   " + subtitle
    txt(c, label, left, y - 78, 21, accent, True, maxw=maximum - 120)
    if key not in ("eyes", "scent"):
        motif(
            c,
            key,
            t,
            left + min(font(21, True).measureText(label), maximum - 120) + 23,
            y - 96,
            accent,
        )
    txt(c, headline, left + 1, y + 3, size, "080f19", True, a=0.55, maxw=maximum)
    txt(c, headline, left, y, size, "ffffff", True, maxw=maximum)
    c.restore()
    if d.get("host"):
        c.save()
        c.translate(0, h * 0.71 - 528)
        host(c, t, level)
        c.restore()
    if caption is None:
        lines = subtitle_lines(s["text"], 16 if tall else 26)
        caption = lines[min(len(lines) - 1, int(p * len(lines)))]
    if d.get("captions", True) and caption:
        y = h * (0.826 if tall else 0.9)
        fs = 34 if not tall else 32
        for dx, dy in [(0, 2), (1, 1), (-1, 1), (0, -1)]:
            txt(
                c,
                caption,
                w * 0.5 + dx,
                y + dy,
                fs,
                "07121c",
                True,
                "center",
                0.61,
                w * 0.90,
            )
        txt(c, caption, w * 0.5, y, fs, "ffffff", True, "center", 1, w * 0.90)
        if d.get("bilingual") and s.get("en"):
            import re

            lines = re.split("(?<=[.!?]) +", s["en"].strip())
            txt(
                c,
                lines[min(int(p * len(lines)), len(lines) - 1)],
                w * 0.5,
                y + 39,
                22,
                "f3f5f8",
                False,
                "center",
                1,
                w * 0.91,
            )
    if d.get("mode") == "百科摘录":
        via = " · ".join(
            d["sources"][ref - 1].get("via", "")
            for ref in s.get("refs", [])
            if 0 < ref <= len(d.get("sources", []))
        )
        if "维基" in via:
            via = "Wikipedia · CC BY-SA 4.0"
        txt(c, via, w * 0.94, h * 0.79, 15, "ffffff", False, "right", 0.87, w * 0.4)
