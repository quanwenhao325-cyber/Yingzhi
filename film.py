"""Full-bleed photography with caption-aligned inserts and animated annotations.

Every still -- photo, AI illustration or imported image -- gets a slow
Ken Burns move, a vignette/colour-wash texture pass and staggered title and
caption entrances, so no narrated scene is ever a frozen frame. Only the
cover stays perfectly still, because it doubles as the poster image.
"""

import re
from functools import lru_cache
from math import cos, pi, sin

import skia as sk

import photos
import cue_timeline
from speech import subtitle_lines
from visual import box, circ, color, font, line, txt

# Camera moves cycle by scene/insert order: push in, pull out, pan across,
# diagonal drift. Amplitudes stay small (<= ~8% zoom, <= 5% travel) so the
# subject is never cropped out and the move never feels like a slide show
# effect; smoothstep easing means the camera settles at both ends.
MOTIONS = ("push", "pull", "pan", "diagonal")


def _clamp(x, lo=0.0, hi=1.0):
    return min(hi, max(lo, x))


def _smooth(u):
    u = _clamp(u)
    return u * u * (3 - 2 * u)


def arrive(t, a, b):
    """Ease-out 0->1 between seconds a and b (safe for t outside)."""
    return 1 - (1 - _clamp((t - a) / (b - a))) ** 3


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


def panorama(c, im, w, h, u, pic, reverse, freeze=False, motion=None):
    """Draw im covering the canvas with a slow camera move.

    motion picks the move from MOTIONS (any int, taken mod 4); without it
    the legacy behaviour applies (push, or pull when reverse). reverse
    flips the travel direction of pan/diagonal so consecutive cycles do
    not repeat the exact same path. freeze (the cover) draws the plain
    cover-fit frame. u may stray slightly outside [0, 1] while a scene
    crossfade extrapolates it; the move simply continues a touch.
    """
    x, y = pic.get("x", 0.5), pic.get("y", 0.5)
    scale = max(w / im.width(), h / im.height())
    dx = dy = 0.0
    if not freeze:
        e = _smooth(u)
        kind = MOTIONS[motion % len(MOTIONS)] if motion is not None else (
            "pull" if reverse else "push"
        )
        sign = -1 if reverse else 1
        if kind == "push":
            zoom = 1.015 + 0.075 * e
        elif kind == "pull":
            zoom = 1.09 - 0.075 * e
        elif kind == "pan":
            zoom = 1.085
            dx = (e - 0.5) * 0.05 * w * sign
        else:  # diagonal
            zoom = 1.02 + 0.06 * e
            dx = (e - 0.5) * 0.036 * w * sign
            dy = (e - 0.5) * 0.03 * h * sign
        scale *= zoom
    aw, ah = scale * im.width(), scale * im.height()
    # Anchor the focal point near screen centre, then clamp so the image
    # always covers the canvas: travel can never reveal an empty edge.
    left = min(0, max(w - aw, w * 0.5 - aw * x + dx))
    top = min(0, max(h - ah, h * 0.46 - ah * y + dy))
    c.drawImageRect(
        im,
        sk.Rect.MakeXYWH(left, top, aw, ah),
        sk.SamplingOptions(sk.FilterMode.kLinear),
    )
    return left + aw*x, top + ah*y


@lru_cache(maxsize=8)
def _vignette(w, h):
    """Precomputed vignette + faint warm/cool wash, one per canvas shape."""
    surf = sk.Surface(w, h)
    c = surf.getCanvas()
    paint = sk.Paint()
    paint.setShader(
        sk.GradientShader.MakeLinear(
            [(0, 0), (w, h)],
            [color("ffb37a", 0.05), color("ffb37a", 0), color("5a8cff", 0.06)],
        )
    )
    c.drawRect(sk.Rect.MakeWH(w, h), paint)
    paint = sk.Paint()
    paint.setShader(
        sk.GradientShader.MakeRadial(
            (w * 0.5, h * 0.46),
            max(w, h) * 0.72,
            [color("04080f", 0), color("04080f", 0), color("04080f", 0.36)],
        )
    )
    c.drawRect(sk.Rect.MakeWH(w, h), paint)
    return surf.makeImageSnapshot()


def texture(c, w, h, t):
    """Vignette and colour wash over the picture, under the words.

    One blend of a precomputed image, so the cost is negligible next to
    drawing the picture itself. Deliberately no animated film grain:
    measured on a real scene it multiplied the encoded file size by
    3-11x at the export quality setting, because per-frame noise
    defeats the encoder's motion prediction -- far too expensive for
    the subtlety it adds. t is accepted for call-site symmetry with
    the other animated layers and future texture work.
    """
    c.drawImage(_vignette(w, h), 0, 0)


def progress(c, w, h, i, count, p, accent):
    """Hairline progress bar with chapter ticks along the bottom edge.

    Sits below the caption safe area; the ticks mark scene boundaries so
    viewers can feel where they are without a page number competing
    with the picture.
    """
    if count <= 1:
        return
    y = h - 5
    box(c, 0, y, w, 5, 0, "04070d", 0.42)
    box(c, 0, y, w * _clamp((i + _clamp(p)) / count), 5, 0, accent, 0.92)
    for k in range(1, count):
        box(c, w * k / count - 1, y, 2, 5, 0, "04070d", 0.55)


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


_VALUE = r"[+＋−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_NUMBER = re.compile(
    rf"{_VALUE}(?:\s*[~～至到—–]\s*{_VALUE})?\s*(?:万亿|亿|万)?"
    r"(?:%|‰|℃|℉|°[CF]?|度|倍|公里|千米|厘米|毫米|米|公斤|千克|毫克|克|"
    r"秒|分钟|小时|天|年|赫兹|km/h|m/s|mm|cm|km|kg|mg|Hz)?"
)


def key_number(text):
    """Skip expressions where taking just one token changes the meaning."""
    text = text or ""
    if re.search(r"[<>=≤≥≈×÷±⁰¹²³⁴⁵⁶⁷⁸⁹]|\d\s*[-−+:：/xX]\s*\d|\d[eE][+-]?\d", text):
        return ""
    found = [m[0].replace(" ", "").strip() for m in _NUMBER.finditer(text)]
    if not found:
        return ""
    with_unit = [x for x in found if not x[-1].isdigit()]
    return max(with_unit or found, key=len)


def annotate(c, s, pic, p, w, h, duration, accent, cue=None, point=None):
    """Point-at-it layer: focal ring + label leader, big key number.

    A moving still still reads as a slide; a pulsing ring on the focal
    point with the current label on a leader line, and the scene's key
    figure set large, give the eye a job that follows the narration.
    """
    t = p * duration
    labels = [str(x) for x in s.get("labels", []) if str(x).strip()]
    if cue and cue["steps"]:
        active, _ = cue_timeline.step(cue, t)
    else:
        active = min(len(labels)-1, int(max(0, p) * len(labels)))
    # A crop default is not evidence of where the subject is. Only draw
    # a pointer for an explicit focal point, projected through this frame.
    if (0 <= active < len(labels) and duration >= 4 and w >= h and
            point and "x" in pic and "y" in pic and not (cue and cue["insert"])):
        start = cue["steps"][active] if cue and cue["steps"] else .5
        shown = arrive(t, start, start+.25)
        fx, fy = point
        r = 54 + 7 * sin(t * 2.6)
        circ(c, fx, fy, r, accent, 0.85 * shown, 3)
        circ(c, fx, fy, r + 14, accent, 0.30 * shown, 1.6)
        circ(c, fx, fy, 5, accent, shown)
        # Leader to a label chip parked upper-right of the ring.
        chip = labels[active]
        cw = min(300, font(26, True).measureText(chip) + 44)
        cx = min(w - cw - 36, fx + r + 70)
        cy = max(40, fy - 120)
        line(c, fx + r * 0.72, fy - r * 0.72, cx + 14, cy + 30, accent,
             0.8 * shown, 2.2)
        box(c, cx, cy, cw, 52, 14, "071521", 0.72 * shown)
        box(c, cx, cy, cw, 52, 14, accent, 0.9 * shown, 1.8)
        txt(c, chip, cx + cw / 2, cy + 36, 26, "ffffff", True, "center",
            shown, cw - 24)
    number_card(c, s, t, w, h, duration, accent, cue)


def number_card(c, s, t, w, h, duration, accent, cue=None, diagram=False):
    figure = cue["figure"] if cue else key_number(s.get("text", ""))
    if not figure or duration < 4:
        return
    start = cue["number"] if cue else duration * .30
    shown = arrive(t, start, start+.2) * (1-arrive(t, start+2.4, start+2.8))
    if shown <= 0:
        return
    size = (40 if diagram else 62) if w < h else (46 if diagram else 70)
    max_width = w * (.24 if diagram else .42)
    fw = min(max_width, max(104, font(size, True).measureText(figure)))
    x = w - fw - 64
    y = h * (.102 if diagram and w < h else .16 if diagram else .20)
    box(c, x - 26, y-size-14, fw+52, size+58, 18, "071521", .84*shown)
    txt(c, "关键数字", x, y-size+16, 20, accent, True, a=shown)
    txt(c, figure, x, y+34, size, "ffffff", True, a=shown, maxw=max_width)


def draw(
    c,
    d,
    i,
    p,
    w,
    h,
    duration,
    caption,
    cover,
    media,
    breaks,
    host,
    level,
    caption_age=None,
    caption_span=None,
    cue=None,
):
    s = d["scenes"][i]
    roll = s.get("photos") or [{}]
    t = p * duration
    cuts = breaks or marks([], duration, len(roll))
    # t may be a hair negative while this scene fades in over the previous.
    j = max((j for j, a in enumerate(cuts[:-1]) if a <= t), default=0)
    pic = roll[j]
    dt = t - cuts[j]
    length = cuts[j + 1] - cuts[j]
    u = dt / length
    key = pic.get("id", "")
    im = media if media is not None else photos.load(key)
    # AI illustrations and imported stills move exactly like photos now;
    # only the cover/poster frame is frozen. The move cycles by scene and
    # insert, and its travel direction flips every full cycle.
    seq = i + j
    point = panorama(
        c, im, w, h, u, pic, (seq // len(MOTIONS)) % 2 == 1,
        freeze=cover, motion=seq,
    )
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
    # Texture sits under the words, so text stays crisp.
    texture(c, w, h, 0 if cover else t)
    if not cover:
        annotate(c, s, pic, p, w, h, duration, accent, cue, point)
    if cover:
        # A designed poster, distinct from the first scene: eyebrow,
        # accent rule, larger title and a scene-count meta line.
        txt(c, "映 知    /    YINGZHI", left, h * 0.7, 21, accent, True)
        box(c, left + 2, h * 0.722, 84, 5, 2, accent)
        topic = d["topic"].rstrip("。")
        txt(c, topic, left + 2, h * 0.845 + 3, 66, "080f19", True, a=0.55,
            maxw=w * 0.89)
        txt(c, topic, left, h * 0.845, 66, "ffffff", True, maxw=w * 0.89)
        txt(
            c,
            f"科学讲解 · {len(d['scenes'])} 个镜头",
            left + 2,
            h * 0.905,
            22,
            "f3f5f8",
            False,
            a=0.92,
        )
        return
    # An opening question followed by short, timed facts. Clear the picture between ideas.
    labels = s.get("labels", [])
    words = labels if s.get("phrases") and not (cue and cue["insert"]) else []
    headline = (
        words[j]
        if j < len(words)
        else (s["title"] if j == 0 or j > len(labels) else labels[j - 1])
    )
    if cue and cue["steps"] and (cue["insert"] or cue["mode"] != "even"):
        # A new photo may arrive before its keyword. Never reveal it early.
        active, _ = cue_timeline.step(cue, t)
        headline = labels[active] if 0 <= active < len(labels) and not cue["insert"] else s["title"]
    subtitle = "" if j == 0 else s["title"]
    if not subtitle or subtitle == headline:
        subtitle = "动物行为" if key in photos.PACK else "科学现场"
    # Staggered entrance: eyebrow first, headline a beat later, then the
    # accent rule draws itself under the headline. Everything still
    # clears out together before the next insert, as before.
    alpha = min(1, max(0, (length - dt) / 0.31))
    if not breaks:
        alpha = 1
    brow = arrive(dt, 0, 0.34)
    head = arrive(dt, 0.1, 0.58)
    rule = arrive(dt, 0.24, 0.68)
    y = h * (0.683 if tall else 0.765 if key in ("eyes", "scent") else 0.727)
    if d.get("host"):
        y = h * 0.29
    size = 58 if not tall else 52
    maximum = w * (0.84 if tall else 0.35 if flip else 0.47)
    label = "映 知   /   " + subtitle
    txt(
        c,
        label,
        left,
        y - 78 + 10 * (1 - brow),
        21,
        accent,
        True,
        a=brow * alpha,
        maxw=maximum - 120,
    )
    if key not in ("eyes", "scent"):
        c.saveLayerAlpha(None, round(255 * brow * alpha))
        motif(
            c,
            key,
            t,
            left + min(font(21, True).measureText(label), maximum - 120) + 23,
            y - 96 + 10 * (1 - brow),
            accent,
        )
        c.restore()
    hy = y + 18 * (1 - head)
    txt(
        c, headline, left + 1, hy + 3, size, "080f19", True,
        a=0.55 * head * alpha, maxw=maximum,
    )
    txt(c, headline, left, hy, size, "ffffff", True, a=head * alpha, maxw=maximum)
    box(c, left + 2, hy + 16, 76 * rule, 4, 2, accent, 0.95 * alpha)
    if d.get("host"):
        c.save()
        c.translate(0, h * 0.71 - 528)
        host(c, t, level)
        c.restore()
    if caption is None:
        lines = subtitle_lines(s["text"], 16 if tall else 26)
        caption = lines[min(len(lines) - 1, max(0, int(p * len(lines))))]
    if d.get("captions", True) and caption:
        # Each subtitle line fades in while rising a few pixels, and a
        # hairline under it fills across the line's spoken span, so the
        # eye can pace itself with the narration. Stills (no age given)
        # render fully arrived.
        age = 9.0 if caption_age is None else caption_age
        shown = arrive(age, 0, 0.3)
        y = h * (0.826 if tall else 0.9) + 12 * (1 - shown)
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
                0.61 * shown,
                w * 0.90,
            )
        txt(
            c, caption, w * 0.5, y, fs, "ffffff", True, "center",
            shown, w * 0.90,
        )
        if caption_span and not (d.get("bilingual") and s.get("en")):
            textw = min(font(fs, True).measureText(caption), w * 0.9)
            fill = _clamp(age / caption_span)
            box(
                c, w * 0.5 - textw / 2, y + 14, textw * fill, 3, 1,
                accent, 0.85 * shown,
            )
        if d.get("bilingual") and s.get("en"):
            import re

            lines = re.split("(?<=[.!?]) +", s["en"].strip())
            txt(
                c,
                lines[min(max(0, int(p * len(lines))), len(lines) - 1)],
                w * 0.5,
                y + 39,
                22,
                "f3f5f8",
                False,
                "center",
                shown,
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
    progress(c, w, h, i, len(d["scenes"]), p, accent)
