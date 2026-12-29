"""Yingzhi studio. Parametric drawings, diagram templates and format-safe layouts."""

import random, re, film
import cue_timeline
import speech
from functools import lru_cache
from math import pi, sin, cos
import numpy as np
import skia as sk
from visual import (
    circ,
    txt,
    pen,
    glow,
    line,
    box,
    path,
    arrow,
    color,
    flight,
    sky,
    sound,
    moon,
    spectrum,
    ground,
    font,
    stage,
    AQUA,
    INK,
    GOLD,
)
from speech import subtitle_lines


def size(d, width=None):
    w = width or d.get("width", 1280)
    return {
        "16:9": (w, w * 9 // 16),
        "9:16": (w * 9 // 16, w),
        "1:1": (w * 9 // 16, w * 9 // 16),
    }[d.get("ratio", "16:9")]


@lru_cache(None)
def cosmic_space():
    surf = sk.Surface(1280, 720)
    c = surf.getCanvas()
    c.clear(color("070913"))
    glow(c, 1025, 135, 516, "372974", 0.44)
    glow(c, 162, 636, 493, "294c7d", 0.47)
    rng = random.Random(83)
    for j in range(1600):
        x = rng.uniform(0, 1280)
        y = rng.uniform(0, 720)
        r = rng.random() ** 6 * 1.5 + 0.3
        circ(c, x, y, r, "c5d6fe", rng.uniform(0.18, 0.89))
        if r > 1.74:
            glow(c, x, y, 9, "a9c8ff", 0.55)
    return surf.makeImageSnapshot()


@lru_cache(None)
def disk():
    # Curved luminous bands around an occluding shadow. Illustrative, not a ray tracer.
    y, x = np.mgrid[-390:390, -762:762].astype(np.float32)
    r = np.hypot(x, y)
    theta = np.arctan2(y, x)
    rng = np.random.default_rng(726)
    a = rng.normal(0, 0.085, r.shape)
    halo = np.exp(-np.abs(r - 151) / 54) * 0.32
    rim = np.exp(-np.abs(r - 145) / 2.8) * 2.7 + np.exp(-np.abs(r - 148) / 11) * 0.85
    u = np.hypot(x, y * 5.95)
    z = np.hypot(x, y * 1.22)
    flow = (
        np.sin(u * 0.83 + 0.7 * np.sin(theta * 16)) * 0.14
        + np.sin(u * 0.113 + theta * 9) * 0.07
        + 0.77
        + a
    )
    disk = (
        np.exp(-abs(u - 257) / 168)
        * flow
        * np.clip((u - 170) / 48, 0, 1)
        * np.clip((703 - u) / 220, 0, 1)
    )
    disk *= np.where(y > 0, 1.8, 0.76)
    arc = np.exp(-np.abs(z - 207) / 27) * (
        0.8 + 0.13 * np.sin(z * 0.67 + theta * 4) + a
    )
    arc *= np.clip((abs(y) - 32) / 100, 0, 1)
    k = (
        (halo + rim + arc) * np.clip((r - 138) / 6, 0, 1)
        + disk * np.where((y > 0) | (r > 145), 1.0, 0.0)
    ) * (1.13 - x * 0.00135)
    k += np.exp(-np.abs(y) / 23) * np.exp(-abs(x) / 510) * 0.36
    k = np.maximum(0, k)
    rgb = np.stack([k * 1.6, k**1.24 * 0.83, k**1.63 * 0.42], -1)
    im = np.clip(rgb * 255, 0, 255).astype(np.uint8)
    return sk.Image.fromarray(
        np.dstack((im, np.full(r.shape, 255, np.uint8))),
        colorType=sk.ColorType.kRGBA_8888_ColorType,
    )


def hole(c, i, p, t, cover=False):
    c.drawImage(cosmic_space(), 0, 0)
    if i in [0, 2, 5]:
        c.save()
        c.translate(640, 363)
        z = (1.05 if cover else 0.94) + 0.08 * p
        c.scale(z, z)
        c.rotate(-11 + (p - 0.5) * 4)
        circ(c, 0, 0, 146, "02040b")
        paint = sk.Paint(AntiAlias=True)
        paint.setBlendMode(sk.BlendMode.kScreen)
        c.drawImage(
            disk(), -762, -390, sk.SamplingOptions(sk.FilterMode.kLinear), paint
        )
        for j in range(54):
            a = t * (0.35 + (j % 9) * 0.04) + j * 2.387
            r = 218 + ((j * 99) % 337)
            if sin(a) < 0 and abs(r * cos(a)) < 154:
                continue
            line(
                c,
                r * cos(a),
                r * 0.169 * sin(a),
                r * cos(a + 0.034),
                r * 0.169 * sin(a + 0.034),
                "ffeed6",
                0.6,
                1.45,
            )
        c.restore()
        if i == 2:
            x = 894
            y = 313
            line(c, x, y, 984, 208, AQUA, 0.95)
            circ(c, x, y, 6, AQUA)
            txt(c, "边界之外", 1001, 207, 26, AQUA, True)
    elif i == 1:
        circ(c, 640, 357, 145, "020308")
        for j in range(20):
            circ(c, 640, 357, 145 + j * 0.86, GOLD, 0.3 / (j + 1), 3)
        circ(c, 640, 357, 145, GOLD, 0.95, 2)
        for j in range(10):
            a = j * pi * 0.2
            v = (t * 0.5 + j * 0.12) % 1
            r = 317 - v * 250
            if r > 146:
                line(
                    c,
                    640 + cos(a) * r,
                    357 + sin(a) * r,
                    640 + cos(a) * (r + 35),
                    357 + sin(a) * (r + 35),
                    AQUA,
                    0.86,
                    3,
                )
                circ(c, 640 + cos(a) * r, 357 + sin(a) * r, 4, INK)
        line(c, 740, 252, 936, 179, GOLD)
        txt(c, "事件视界", 954, 186, 26, GOLD, True)
        txt(
            c,
            "光无法逃出",
            640,
            366,
            27,
            INK,
            True,
            "center",
            stage.arrive(t, 0.6, 1.4),
        )
    elif i == 3:
        c.save()
        c.translate(640, 352)
        c.scale(1, 0.57)
        c.rotate(-14)
        for j in range(52):
            r = 110 + j * 6
            circ(c, 0, 0, r, GOLD, 0.09 + 0.09 * sin(j), 4)
        for j in range(385):
            r = 114 + (j * 1297) % 321
            a = j * 2.39996 + t * 2.6 * (117 / r) ** 1.5
            line(
                c,
                r * cos(a),
                r * sin(a),
                r * cos(a + 0.062),
                r * sin(a + 0.062),
                GOLD if j % 3 else INK,
                0.86,
                3,
            )
        c.restore()
        glow(c, 640, 352, 178, "ff7931", 0.77)
        circ(c, 640, 352, 81, "03050c")
        circ(c, 640, 352, 83, GOLD, 1, 3)
        txt(c, "气体绕转 · 逐渐升温", 955, 552, 26, GOLD, True, "center")
    else:
        glow(c, 640, 356, 207, "ff8d5e", 0.72)
        circ(c, 640, 355, 109, "02040a")
        for side in [-1, 1]:

            def xy(u):
                return 172 + u * 932, 355 + side * 179 * sin(pi * u) ** 1.24

            path(c, [xy(j / 90) for j in range(91)], GOLD, 0.72, 3)
            for j in range(6):
                x, y = xy((t * 0.24 + j / 6) % 1)
                glow(c, x, y, 21, GOLD, 0.79)
                circ(c, x, y, 5, INK)
        for x, tag in [(172, "发光气体"), (1104, "观察者")]:
            circ(c, x, 355, 12, INK)
            txt(c, tag, x, 417, 26, AQUA, True, "center")
        txt(c, "光路示意", 640, 363, 24, INK, True, "center")


def diagram(c, s, t, p, style, cue=None, portrait=False):
    labels = (
        s.get("labels")
        or [
            x.strip()
            for x in re.split("[，,。！？；：]", s["text"])
            if len(x.strip()) >= 2
        ][:3]
    )
    labels = [str(v)[:14] + ("…" if len(str(v)) > 14 else "") for v in labels[:3]]
    if not labels:
        labels = [s["title"]]
    kind = s.get("diagram", "flow" if len(labels) > 1 else "focus")
    theme = {
        "chalk": ("c5f4c3", "ffda83"),
        "flat": ("ffbd83", "73ebe1"),
        "clean": ("c9d6f9", "f0f1fa"),
        "cinema": ("ffc58b", "ff805a"),
        "3d": ("a59bff", "76eafa"),
    }.get(style, (AQUA, GOLD))
    a, b = theme
    # Slow drifting dust behind every diagram: the frame should never be
    # literally frozen while narration is still playing.
    for j in range(26):
        x = (j * 173 + t * (6 + j % 5 * 2)) % 1280
        y = 120 + (j * 97) % 470 + 9 * sin(t * 0.7 + j)
        circ(c, x, y, 1.6 + (j % 3), a, 0.10 + 0.05 * sin(t + j * 1.7))
    if kind == "wave":
        for j in range(7):
            pts = [
                (
                    x,
                    348
                    + sin(x * 0.014 - 3 * t + j * 0.22)
                    * 90
                    * sin((x - 130) / 1020 * pi)
                    + j * 6,
                )
                for x in range(130, 1151, 5)
            ]
            path(c, pts, b if j == 3 else a, 1 if j == 3 else 0.35, 3)
        # A bright pulse travels the wave so the eye follows the signal.
        hx = 130 + (t * 190) % 1020
        hy = 348 + sin(hx * 0.014 - 3 * t + 0.66) * 90 * sin((hx - 130) / 1020 * pi) + 18
        glow(c, hx, hy, 34, b, 0.8)
        circ(c, hx, hy, 7, INK)
        txt(c, labels[0], 640, 540, 32, a, True, "center")
    elif kind == "orbit" or (style == "3d" and kind not in ("flow", "compare")):
        c.save()
        c.translate(640, 350)
        c.rotate(-12)
        for j in range(3):
            c.drawOval(
                sk.Rect.MakeLTRB(
                    -350 - j * 42, -95 - j * 22, 350 + j * 42, 95 + j * 22
                ),
                pen(a, 0.45, 1.3),
            )
        c.restore()
        glow(c, 640, 350, 187, b, 0.52)
        circ(c, 640, 350, 78, b)
        glow(c, 620, 325, 55, INK, 0.67)
        for j, l in enumerate(labels):
            ang = 0.34 * t + j * pi * 2 / len(labels)
            r = 375
            x = 640 + r * cos(ang)
            y = 350 + 120 * sin(ang) - 65 * cos(ang)
            circ(c, x, y, 22 + 5 * sin(ang), a)
            glow(c, x - 7, y - 6, 13, INK, 0.85)
            txt(c, l, x, y + 61, 23, INK, True, "center", 1, 294)
    elif kind == "compare" or kind == "flow":
        if kind == "compare":
            labels = labels[:2]
        span = 1050 / len(labels)
        timed = cue and len(cue["steps"]) == len(labels)
        if timed:
            active, fraction = cue_timeline.step(cue, t)
        else:
            active = min(len(labels)-1, int(max(0, p) * len(labels)))
            fraction = min(1, max(0, p*len(labels) - active))
        if style == "clean":
            b = "79e5d3"
        if portrait:
            # Portrait is drawn within a 1180-unit wide canvas. Stack the
            # steps so the text stays readable rather than shrinking a row.
            for j, label in enumerate(labels):
                y = 360 + (j - (len(labels)-1)/2) * 314
                reveal = j <= active or not timed
                ink = b if j == active else a
                dim = 1 if j == active else .62 if reveal else .25
                if j:
                    arrow(c, 640, y-198, 640, y-118, ink, dim, 6)
                box(c, 186, y-98, 908, 196, 26, ink, .17 * dim)
                box(c, 186, y-98, 908, 196, 26, ink, dim, 5 if j == active else 2)
                circ(c, 292, y, 51, ink, dim)
                txt(c, str(j+1), 292, y+16, 48, "112139", True, "center")
                txt(c, label if reveal else "···", 706, y+22, 64, INK, True, "center", dim, 650)
                fill = 1 if j < active else fraction if j == active else 0
                box(c, 410, y+65, 600 * fill, 7, 3, b, .95)
            return
        for j, l in enumerate(labels):
            x = 640 + (j - (len(labels) - 1) / 2) * span
            alpha = stage.arrive(t, 0.25 * j, 0.25 * j + 0.53)
            bob = 5 * sin(t * 1.6 + j * 2.1)
            lift = -10 if j == active else 0
            pending = timed and j > active
            dim = 1 if j == active else .28 if pending else .62
            if pending:
                l = "···"
            if j and kind == "flow":
                arrow(c, x - span * 0.61, 355, x - span * 0.39, 355, b, alpha, 4)
                # Energy dots stream along the connector toward the next node.
                for k in range(3):
                    u = (t * 0.55 + k / 3) % 1
                    circ(
                        c,
                        x - span * 0.61 + u * span * 0.22,
                        355,
                        4.5,
                        INK,
                        alpha * (0.35 + 0.65 * u),
                    )
            if j == active:
                glow(c, x, 353 + bob + lift, span * 0.42, b, 0.35 * alpha)
            box(
                c, x - span * 0.37, 257 + bob + lift, span * 0.74, 193, 22,
                a, (0.20 if j == active else 0.105) * alpha,
            )
            box(
                c, x - span * 0.37, 257 + bob + lift, span * 0.74, 193, 22,
                b if j == active else a, alpha * (0.95 if j == active else 0.45), 2.2,
            )
            pulse = 22 + (3.5 * sin(t * 3.2) if j == active else 0)
            circ(c, x, 307 + bob + lift, pulse, b, alpha * dim)
            txt(c, str(j + 1), x, 315 + bob + lift, 24, "16223c", True, "center", alpha)
            txt(
                c,
                l,
                x,
                388 + bob + lift + 16 * (1 - alpha),
                33 if j == active else 31,
                INK,
                True,
                "center",
                alpha * dim,
                span * 0.65,
            )
            # Underline fills while this node is being narrated.
            fill = 1 if j < active else fraction if j == active else 0
            box(c, x - span * 0.25, 421 + bob + lift, span * 0.5 * fill, 4, 2, b, alpha)
        if kind == "compare" and len(labels) == 2:
            # Pulsing VS badge between the two sides.
            r = 30 + 3 * sin(t * 2.6)
            glow(c, 640, 353, 58, b, 0.5)
            circ(c, 640, 353, r, b)
            txt(c, "VS", 640, 362, 24, "16223c", True, "center")
    else:
        for j in range(7):
            circ(
                c,
                640,
                354,
                96 + ((j * 31 + t * 32) % 216),
                a,
                0.23 * (1 - ((j * 31 + t * 32) % 216) / 216),
                2,
            )
        glow(c, 640, 354, 150 + 18 * sin(t * 1.8), b, 0.4)
        for j in range(10):
            ang = t * (0.5 + (j % 3) * 0.17) + j * pi / 5
            r = 175 + 42 * sin(t * 0.9 + j * 1.3)
            circ(c, 640 + r * cos(ang), 354 + r * 0.62 * sin(ang),
                 3.5 + (j % 3), b, 0.75)
        txt(
            c, labels[0], 640, 378 + 4 * sin(t * 1.8),
            60 + 2.5 * sin(t * 1.8), INK, True, "center", 1, 980,
        )


def host(c, t, level):
    # Original geometric guide. Jaw opening follows the amplitude envelope.
    c.save()
    c.translate(112, 528)
    circ(c, 0, 0, 77, "17253c")
    circ(c, 0, 0, 76, AQUA, 0.8, 2)
    box(c, -51, 32, 102, 30, 15, "8076f4")
    box(c, -45, -52, 90, 94, 36, "ffcc9b")
    path(
        c,
        [
            (-47, -2),
            (-70, -92, 45, -89, 50, -28),
            (48, 1),
            (29, -24),
            (14, -36),
            (-8, -12, -35, -17),
        ],
        "382746",
    )
    for x in [-19, 19]:
        if t % 3.4 < 0.15:
            line(c, x - 6, -4, x + 6, -4, "242238", 1, 3)
        else:
            circ(c, x, -5, 5, "242238")
    h = 4 + min(20, level * 200)
    box(c, -12, 15 - h / 2, 24, h, 7, "6f303b")
    c.restore()


def background(c, style, d):
    if style == "clean":
        c.clear(color("172034"))
    elif style == "chalk":
        c.clear(color("122f2b"))
        for i in range(140):
            y = (i * 313) % 720
            line(
                c,
                (i * 113) % 1280,
                y,
                (i * 113) % 1280 + 170,
                y - 16,
                "a5decc",
                0.035,
                1,
            )
    elif style == "flat":
        c.clear(color("2d2754"))
        circ(c, 1040, 130, 364, "8070fb", 0.16)
        circ(c, 120, 560, 380, "ffa676", 0.06)
    elif style == "cinema":
        c.clear(color("080e19"))
        glow(c, 660, 348, 553, "77472f", 0.6)
    elif style == "3d":
        c.drawImage(cosmic_space(), 0, 0)
        glow(c, 640, 364, 489, "302585", 0.52)
    else:
        ground(c, d.get("theme", "深海蓝"))


def insert_eligible(d, i, duration):
    s = d["scenes"][i]
    return (i > 0 and duration >= 6.5 and
            s.get("diagram") in ("flow", "compare", "orbit", "wave") and
            len([x for x in s.get("labels", []) if str(x).strip()]) >= 2)


def scene_cue(d, i, duration, track=None, has_media=False):
    s = d["scenes"][i]
    full = s.get("photos") or ((has_media or s.get("asset")) and not s.get("fit"))
    insert = bool(full and insert_eligible(d, i, duration) and
                  s.get("diagram") in ("flow", "compare") and d.get("kind") == "notes")
    rewrite = str if d.get("speaker") in ("original", "english", "mute") else speech.synth_text
    card = full or (d.get("kind") == "notes" and s.get("diagram") in ("flow", "compare"))
    figure = film.key_number(s.get("text")) if card and duration >= 4 else ""
    return cue_timeline.plan(s, track, duration, insert, figure, rewrite)


def diagram_insert_alpha(d, i, p, duration, cue=None):
    """Opacity of the diagram insert inside a photo/AI scene, 0..1.

    Photo scenes used to suppress the diagram engine entirely, so a
    narrated mechanism was only ever a moving still. Now the middle of
    a long-enough scene crossfades to the animated diagram (flow /
    compare / orbit / wave with real labels) and back to the picture
    for the landing line. The hook scene stays photographic: the first
    seconds sell the subject, not the schema.
    """
    if not insert_eligible(d, i, duration):
        return 0.0
    if cue and cue["insert"] and (cue["mode"] != "even" or d["scenes"][i].get("cueShift")):
        a, b = cue["window"]
        t = p * duration
        return max(0, min(1, 1 + (t-a)/.35, 1 + (b-t)/.35))
    start, end, fade = 0.40, 0.74, 0.07
    if p < start - fade or p > end + fade:
        return 0.0
    return max(
        0.0,
        min(1.0, (p - (start - fade)) / fade, ((end + fade) - p) / fade),
    )


def draw(
    d,
    i,
    p,
    width=1280,
    duration=7,
    caption=None,
    cover=False,
    level=0,
    media=None,
    breaks=None,
    caption_age=None,
    caption_span=None,
    cue=None,
):
    k = d["kind"]
    s = d["scenes"][i]
    t = p * duration
    if cue is None:
        cue = scene_cue(d, i, duration, has_media=media is not None)
    idx = s.get("shot", i)
    w, h = size(d, width)
    surf = sk.Surface(w, h)
    c = surf.getCanvas()
    fmt = d.get("ratio", "16:9")
    long = fmt != "16:9"
    ww, hh = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (900, 900)}[fmt]
    c.scale(w / ww, h / hh)
    if s.get("photos") or (media is not None and not s.get("fit")):
        film.draw(
            c, d, i, p, ww, hh, duration, caption, cover, media, breaks,
            host, level, caption_age, caption_span, cue,
        )
        alpha = 0.0 if cover else diagram_insert_alpha(d, i, p, duration, cue)
        if alpha > 0:
            # Same scene with the picture removed renders the diagram
            # path (background, diagram, title, caption, progress).
            scenes = [dict(x) for x in d["scenes"]]
            scenes[i].pop("photos", None)
            scenes[i].pop("asset", None)
            over = draw(
                {**d, "scenes": scenes}, i, p, width, duration, caption,
                cover, level, None, breaks, caption_age, caption_span, cue,
            )
            c.save()
            c.resetMatrix()
            c.saveLayerAlpha(None, round(255 * alpha))
            c.drawImage(over, 0, 0)
            c.restore()
            c.restore()
        return surf.makeImageSnapshot()
    style = d.get("style", "blue")
    if style == "auto":
        style = {
            "hole": "cinema",
            "sound": "chalk",
            "moon": "3d",
            "rain": "flat",
            "notes": "3d" if s.get("diagram") == "orbit" else "clean",
        }.get(k, "blue")
    c.clear(color("080c18"))
    c.save()
    if long and style == "3d":
        c.translate(ww / 2, hh / 2)
        c.scale(hh / 720, hh / 720)
        c.translate(-640, -360)
    else:
        c.scale(ww / 1280, hh / 720)
    background(c, style, d)
    c.restore()
    c.save()
    mult = ww / 1280 if not long else ww / 1180
    c.translate(ww / 2, hh * 0.5)
    c.scale(mult, mult)
    c.translate(-640, -360)
    if media:
        # "Fit" media must stay fully visible, so it only breathes:
        # a <=3% ease in or out (alternating by scene) inside its box.
        q = min(1, max(0, p))
        breathe = q * q * (3 - 2 * q)
        zoom = 0.97 + 0.03 * (breathe if i % 2 == 0 else 1 - breathe)
        scale = min(1150 / media.width(), 486 / media.height()) * zoom
        aw = media.width() * scale
        ah = media.height() * scale
        c.drawImageRect(
            media,
            sk.Rect.MakeXYWH(640 - aw / 2, 360 - ah / 2, aw, ah),
            sk.SamplingOptions(sk.FilterMode.kLinear),
        )
    elif k == "hole" and idx < 6:
        hole(c, idx, p, t, cover)
    elif k in ("flight", "moon", "rain", "sky", "sound") and idx < 5:
        {"flight": flight, "moon": moon, "rain": spectrum, "sky": sky, "sound": sound}[
            k
        ](c, idx, p, t)
    else:
        diagram(c, s, t, p, style, cue, fmt == "9:16")
    if d.get("host") and not cover:
        c.save()
        if long:
            c.translate(90, 70)
        host(c, t, level)
        c.restore()
    c.restore()
    # Same vignette/colour-wash pass as the photo path, under the words.
    film.texture(c, ww, hh, 0 if cover else t)
    if cover:
        for j in range(96):
            y = hh * 0.52 + j * hh * 0.48 / 96
            box(c, 0, y, ww, hh * 0.48 / 96 + 1, 0, "040613", 0.86 * (j / 96) ** 1.5)
        txt(c, "映 知    /    YINGZHI", ww * 0.06, hh * 0.113, 22, AQUA, True)
        box(c, ww * 0.06 + 2, hh * 0.135, 84, 5, 2, AQUA)
        txt(c, d["topic"], ww * 0.06, hh * 0.87, 64, INK, True, maxw=ww * 0.88)
        txt(
            c,
            f"科学讲解 · {len(d['scenes'])} 个镜头",
            ww * 0.06 + 2,
            hh * 0.925,
            22,
            INK,
            False,
            a=0.92,
        )
        return surf.makeImageSnapshot()
    if d.get("kind") == "notes" and s.get("diagram") in ("flow", "compare"):
        film.number_card(c, s, t, ww, hh, duration, GOLD, cue, diagram=True)
    subt = subtitle_lines(s["text"], 16 if long else 26)
    if caption is None:
        caption = subt[min(max(0, int(p * len(subt))), len(subt) - 1)]
    # Staggered title entrance, matching the photo path: eyebrow, then
    # title, then the accent rule draws itself underneath.
    brow = film.arrive(t, 0, 0.32)
    head = film.arrive(t, 0.1, 0.58)
    rule = film.arrive(t, 0.24, 0.68)
    txt(
        c,
        "映 知    /    " + d.get("topic", "")[:22],
        ww * 0.055,
        hh * 0.078 + 8 * (1 - brow),
        20,
        GOLD,
        True,
        a=brow,
        maxw=ww * 0.66,
    )
    title_y = hh * (0.205 if long else 0.162) + 14 * (1 - head)
    txt(
        c,
        s["title"],
        ww * 0.053,
        title_y,
        49 if long else 43,
        INK,
        True,
        a=head,
        maxw=ww * (.58 if cue["figure"] and not long else .89),
    )
    box(c, ww * 0.053 + 2, title_y + 16, 76 * rule, 4, 2, GOLD, 0.95)
    if d.get("captions", True) and caption:
        age = 9.0 if caption_age is None else caption_age
        shown = film.arrive(age, 0, 0.3)
        cy = hh * (0.807 if long else 0.91) + 12 * (1 - shown)
        cw = min(ww * 0.96, font(33, False).measureText(caption) + 54)
        box(c, ww / 2 - cw / 2, cy - 38, cw, 58, 14, "020714", 0.8 * shown)
        txt(c, caption, ww / 2, cy + 3, 33, INK, False, "center", shown, ww * 0.9)
        if caption_span:
            fill = min(1, max(0, age / caption_span))
            box(
                c, ww / 2 - cw / 2 + 14, cy + 14, (cw - 28) * fill, 3, 1,
                GOLD, 0.85 * shown,
            )
        if d.get("bilingual") and s.get("en"):
            parts = re.split("(?<=[.!?]) +", s["en"].strip())
            en = parts[min(max(0, int(p * len(parts))), len(parts) - 1)]
            txt(
                c, en, ww / 2, cy + 43, 23, "ddedff", False, "center",
                shown, ww * 0.94,
            )
    if d.get("mode") == "百科摘录" and d.get("sources"):
        via = " · ".join(
            d["sources"][j - 1].get("via", "")
            for j in s.get("refs", [])
            if 0 < j <= len(d["sources"])
        )
        if "维基" in via:
            via = "Wikipedia · CC BY-SA 4.0"
        txt(
            c,
            via,
            ww * 0.945,
            hh * 0.925 if long else hh * 0.844,
            15,
            INK,
            False,
            "right",
            0.85,
        )
    film.progress(c, ww, hh, i, len(d["scenes"]), p, GOLD)
    return surf.makeImageSnapshot()
