"""Original vector scenes on a 1280 x 720 logical canvas."""

import skia as sk, numpy as np, math, re, random
from functools import lru_cache
from core import stage, motion
from story import BOOK
from math import sin, cos, pi

INK = "f4f6f7"
AQUA = "78e3e2"
GOLD = "ffac61"
RED = "f26941"
BLUE = "7cbaff"
W = 1280
H = 720


def color(h, a=1):
    return int(h, 16) + (int(255 * max(0, min(1, a))) << 24)


def pen(h, a=1, w=0):
    p = sk.Paint(Color=color(h, a), AntiAlias=True)
    if w:
        p.setStyle(sk.Paint.kStroke_Style)
        p.setStrokeWidth(w)
        p.setStrokeCap(sk.Paint.kRound_Cap)
        p.setStrokeJoin(sk.Paint.kRound_Join)
    return p


# 中文字体回退链：Mac 的 PingFang、Windows 的微软雅黑、Linux 的 Noto
# 依次尝试。只认真正含中文字形的字体——某些系统对不存在的字体名会
# 静默返回一个无中文字形的默认字体，成片中文全变方框（豆腐块）还不报错。
CJK_FONT_FAMILIES = (
    "PingFang SC",
    "Hiragino Sans GB",
    "Microsoft YaHei",
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Source Han Sans SC",
    "Source Han Sans CN",
    "WenQuanYi Micro Hei",
    "WenQuanYi Zen Hei",
    "SimHei",
    "Heiti SC",
    "STHeiti",
    "Songti SC",
)


def _has_cjk(face):
    return face is not None and all(
        face.unicharToGlyph(ord(ch)) for ch in "中文"
    )


def _pick_face(b, mgr=None):
    mgr = mgr or sk.FontMgr.RefDefault()
    style = sk.FontStyle.Bold() if b else sk.FontStyle.Normal()
    for family in CJK_FONT_FAMILIES:
        face = mgr.matchFamilyStyle(family, style)
        if _has_cjk(face):
            return face
    # 回退链没命中时，再扫一遍本机已装字体里名字像 CJK 的。
    for i in range(mgr.countFamilies()):
        name = mgr.getFamilyName(i)
        if re.search(r"CJK|Hei|YaHei|PingFang|Songti|Han Sans|WenQuanYi", name, re.I):
            face = mgr.matchFamilyStyle(name, style)
            if _has_cjk(face):
                return face
    raise RuntimeError(
        "未找到可用的中文字体（已尝试 PingFang SC、Microsoft YaHei、"
        "Noto Sans CJK SC 等），继续渲染成片中文会变成方框，已停止。"
        "请安装中文字体后重试：macOS 自带 PingFang SC，Windows 自带"
        "微软雅黑，Linux 可安装 fonts-noto-cjk。"
    )


@lru_cache(None)
def _face(b):
    return _pick_face(b)


def font(size, b):
    return sk.Font(_face(b), size)


def fit(s, size, maxw, b=True):
    f = font(size, b)
    if f.measureText(s) > maxw:
        f = font(int(size * maxw / f.measureText(s)), b)
    return f


def txt(c, s, x, y, size, h=INK, b=False, align="left", a=1, maxw=1120):
    f = fit(s, size, maxw, b)
    x -= f.measureText(s) * {"left": 0, "center": 0.5, "right": 1}[align]
    c.drawString(s, x, y, f, pen(h, a))


def line(c, x, y, u, v, h=INK, a=1, w=2):
    c.drawLine(x, y, u, v, pen(h, a, w))


def circ(c, x, y, r, h, a=1, w=0):
    if r > 0:
        c.drawCircle(x, y, r, pen(h, a, w))


def box(c, x, y, w, h, r, ink, a=1, stroke=0):
    c.drawRoundRect(sk.Rect.MakeXYWH(x, y, w, h), r, r, pen(ink, a, stroke))


def path(c, pts, h, a=1, w=0):
    p = sk.Path()
    p.moveTo(*pts[0])
    for point in pts[1:]:
        {2: p.lineTo, 4: p.quadTo, 6: p.cubicTo}[len(point)](*point)
    if not w:
        p.close()
    c.drawPath(p, pen(h, a, w))


def arrow(c, x, y, u, v, h, a=1, w=4):
    ang = math.atan2(v - y, u - x)
    line(c, x, y, u, v, h, a, w)
    for z in [-0.56, 0.56]:
        line(c, u, v, u - 3.4 * w * cos(ang + z), v - 3.4 * w * sin(ang + z), h, a, w)


def label(c, s, x, y, h=AQUA):
    txt(c, s, x, y, 23, h, True, "center")


def glow(c, x, y, r, h, a):
    p = sk.Paint()
    p.setShader(sk.GradientShader.MakeRadial((x, y), r, [color(h, a), color(h, 0)]))
    c.drawCircle(x, y, r, p)


def ground(c, theme):
    bg, shade = {
        "深海蓝": ("0b172c", "176392"),
        "松石绿": ("072322", "16867d"),
        "星云紫": ("1d1431", "633d9d"),
    }[theme]
    c.clear(color(bg))
    glow(c, 834, 300, 840, shade, 0.55)
    for x in range(0, W, 48):
        line(c, x, 0, x, H, BLUE, 0.065, 1)
    for y in range(0, H, 48):
        line(c, 0, y, W, y, BLUE, 0.065, 1)
    for x in range(64, 1280, 144):
        for y in range(52, 620, 144):
            circ(c, x, y, 1.6, INK, 0.24)


def cloud(c, x, y, k):
    c.save()
    c.translate(x, y)
    c.scale(k, k)
    path(
        c,
        [
            (0, 0),
            (5, -42, 53, -55, 82, -39),
            (106, -126, 220, -106, 231, -43),
            (269, -62, 302, -31, 311, 0),
        ],
        "abd2ed",
        0.12,
    )
    line(c, -32, 0, 348, 0, "c2ecff", 0.24, 1.5)
    line(c, 74, 12, 270, 12, "c2ecff", 0.17, 1)
    c.restore()


def plane(c, x, y, k, angle):
    c.save()
    c.translate(x, y)
    c.scale(k, k)
    c.rotate(angle)
    # Far wing and vertical tail
    path(c, [(-66, 5), (-273, -142), (-214, -142), (115, -14)], "93b8d0")
    path(c, [(-355, -10), (-439, -146), (-398, -146), (-245, -20)], RED)
    path(c, [(-388, -63), (-359, -92), (-340, -74), (-378, -48)], GOLD)
    path(
        c,
        [
            (-405, -22),
            (-320, -30),
            (-268, -54, 165, -62, 256, -52),
            (304, -48, 319, -35, 345, -13),
            (395, 4, 389, 33, 337, 41),
            (271, 52, -119, 46, -202, 38),
            (-315, 26, -396, 0, -405, -22),
        ],
        "f7f8f2",
    )
    path(
        c,
        [
            (-369, -1),
            (10, 25, 303, 17, 379, 12),
            (379, 38, 351, 43, 281, 46),
            (-84, 53, -266, 43, -369, -1),
        ],
        "a8cbdf",
    )
    path(
        c,
        [(285, -40), (317, -33, 324, -24, 340, -12), (286, -14), (276, -32)],
        "143953",
    )
    path(c, [(308, -37), (315, -34), (312, -12), (307, -12)], INK)
    for j in range(22):
        box(c, -237 + j * 22, -28, 11, 15, 5, "203951")
    box(c, 244, -32, 20, 46, 5, "6b98ab", 1, 2)
    path(c, [(-340, -4), (-455, -39), (-405, -43), (-283, -11)], "d6e5f6")
    path(c, [(92, 5), (-85, 8), (-303, 157), (-245, 157)], "d7e9f3")
    path(c, [(-305, 157), (-244, 157), (-191, 133), (-260, 133)], RED)
    path(c, [(-260, 133), (38, 16), (-191, 133)], "abcada")
    path(c, [(38, 26), (124, 16), (107, 76), (38, 68)], "9bb7cb")
    path(
        c,
        [
            (19, 56),
            (29, 36, 106, 37, 136, 40),
            (155, 41, 155, 105, 135, 109),
            (94, 111, 45, 102, 20, 92),
        ],
        RED,
    )
    path(
        c,
        [
            (20, 80),
            (82, 103, 134, 89, 146, 86),
            (146, 109, 137, 111, 126, 109),
            (65, 108, 36, 99, 20, 92),
        ],
        "ba432d",
    )
    c.drawOval(sk.Rect.MakeXYWH(121, 39, 34, 71), pen("dce9ec"))
    c.drawOval(sk.Rect.MakeXYWH(127, 45, 25, 58), pen("20354a"))
    c.restore()


def flight(c, i, p, t):
    if i in [0, 4]:
        for j in range(4):
            cloud(
                c,
                ((j * 450 - 72 * t + 200) % 1800) - 330,
                228 + j % 3 * 162,
                0.56 + j * 0.14,
            )
        x = 665 if i else 624 + 86 * p
        y = 366 + 8 * sin(2 * t) if i == 0 else 366
        for r in (210, 238):
            circ(c, x, y, r, AQUA, 0.18, 1.4)
        for j in range(72):
            a = j * pi / 36
            line(
                c,
                x + 238 * cos(a),
                y + 238 * sin(a),
                x + (249 if j % 3 == 0 else 243) * cos(a),
                y + (249 if j % 3 == 0 else 243) * sin(a),
                AQUA,
                0.44,
                1.6,
            )
        if i == 0:
            for j in range(12):
                u = 45 + ((108 * j - 350 * t) % 1160)
                v = 302 + j * 27
                line(c, u, v, u + 55, v - 9, INK, 0.29, 1.5)
            plane(c, x, y, 1.02, -10)
        else:
            plane(c, x, y, 0.78, 0)
            for n, (dx, dy, s, h) in enumerate(
                [
                    (0, -1, "升力", AQUA),
                    (0, 1, "重力", GOLD),
                    (1, 0, "推力", AQUA),
                    (-1, 0, "阻力", GOLD),
                ]
            ):
                q = stage.arrive(t, 0.13 * n, 0.13 * n + 0.6)
                d = 152 if dy else 346
                arrow(
                    c,
                    x + d * dx,
                    y + dy * 65,
                    x + (d + q * 110) * dx,
                    y + dy * (65 + 104 * q),
                    h,
                    q,
                    6,
                )
                txt(c, s, x + dx * 503, y + dy * 203 + 8, 27, h, True, "center", q)
        return
    c.save()
    c.translate(640, 355)
    c.rotate(4)
    for j in range(-5, 6):

        def pos(u):
            z = math.exp(-(((u + 100) / 322) ** 2))
            return (
                40 * j
                + (-133 if j <= 0 else 33) * z * math.exp(-abs(j) * 0.16)
                + max(0, u - 200) * (0.18 if i >= 2 else 0.05)
            )

        pts = [(a, pos(a)) for a in range(-578, 580, 12)]
        path(c, pts, AQUA, 0.35, 2)
        for n in range(5):
            u = ((t * (156 if j > 0 else 216) + n * 242 + j * 77) % 1200) - 600
            line(c, u, pos(u), u + 24, pos(u + 24), AQUA, 0.95, 4)
    path(
        c,
        [
            (-320, 0),
            (-310, -110, -126, -118, 59, -77),
            (154, -57, 252, -31, 337, 0),
            (69, -16, -129, 47, -267, 33),
            (-304, 28, -320, 18, -320, 0),
        ],
        "ddeef3",
    )
    path(
        c,
        [
            (-319, 0),
            (-110, 8, 40, -21, 337, 0),
            (69, -16, -129, 47, -267, 33),
            (-304, 28, -320, 18, -319, 0),
        ],
        "9bbaca",
    )
    line(c, -302, 0, 316, 0, "2d7589", 0.76, 1.7)
    c.restore()
    q = stage.arrive(t, 0.1, 1.1)
    if i == 1:
        for x, y, dx, dy, s in [
            (323, 333, -90, -102, "前缘"),
            (970, 379, 86, 108, "后缘"),
        ]:
            line(c, x, y, x + dx, y + dy, GOLD, 1, 2)
            circ(c, x, y, 5, GOLD)
            label(c, s, x + dx, y + dy - 10, GOLD)
        label(c, "机翼横截面", 637, 544)
    elif i == 2:
        arrow(c, 620, 304, 620, 304 - 141 * q, GOLD, 1, 7)
        label(c, "升力", 693, 196, GOLD)
        arrow(c, 919, 436, 919 + 191 * q, 436 + 83 * q, AQUA, 1, 7)
        label(c, "气流向下", 1028, 566)
    else:
        for n in range(5):
            x = 427 + 96 * n
            y = 232 + 10 * n
            arrow(c, x, y - 33 * q, x, y, GOLD, 1, 4)
            arrow(c, x, 411 + 93 * q, x, 411, AQUA, 1, 5)
        label(c, "上方气压较低", 636, 176, GOLD)
        label(c, "下方气压较高", 636, 555)


def stars(c, t):
    rng = random.Random(27)
    for j in range(115):
        x = rng.random() * 1280
        y = rng.random() * 584
        circ(c, x, y, 1 + rng.random() * 1.6, INK, 0.5 + 0.4 * sin(t + j))


def moon(c, i, p, t):
    stars(c, t)
    phases = [p, 0.25, 0.03 + 0.22 * p, 0.46 + 0.04 * p, 0.5 + 0.5 * p]
    phase = phases[i]
    a = phase * 2 * pi
    x = 640
    y = 355
    r = 163
    glow(c, x, y, 258, "aaceef", 0.24)
    circ(c, x, y, r, "233b55")
    c.save()
    clip = sk.Path()
    clip.addCircle(x, y, r)
    c.clipPath(clip, doAntiAlias=True)
    c.save()
    c.translate(x, y)
    if phase > 0.5:
        c.scale(-1, 1)
    ys = np.linspace(-r, r, 110)
    xx = np.sqrt(np.maximum(0, r * r - ys * ys))
    path(c, list(zip(xx, ys)) + list(zip((xx * cos(a))[::-1], ys[::-1])), "fff2d6")
    c.restore()
    rng = random.Random(42)
    for j in range(58):
        circ(
            c,
            x + r * rng.uniform(-1, 1),
            y + r * rng.uniform(-1, 1),
            rng.uniform(3, 26),
            "637594",
            0.18,
        )
    c.restore()
    circ(c, x, y, r, INK, 0.5, 1.5)
    for j, s in enumerate(["新月", "上弦月", "满月", "下弦月", "新月"]):
        cx = 244 + 198 * j
        if j < 4:
            line(c, cx, 554, cx + 198, 554, INK, 0.3, 2)
        circ(c, cx, 554, 5, INK)
        txt(c, s, cx, 594, 21, INK, False, "center")
    circ(c, 244 + 792 * phase, 554, 10, GOLD)
    if i == 1:
        for j in range(4):
            arrow(c, 1155, 260 + 64 * j, 874, 260 + 64 * j, GOLD, 0.9, 4)
        label(c, "太阳光", 1010, 197, GOLD)


def spectrum(c, i, p, t):
    colors = ["ff7265", "ff984d", "fdda75", "91da86", "62ccec", "7b89ff", "bf92ff"]
    if i in (0, 4):
        for n, h in enumerate(colors):
            a = stage.arrive(p, 0, 0.72)
            path(
                c,
                [
                    (
                        640 + (455 - n * 24) * cos(u),
                        581 - (455 - n * 24) * sin(u) * 0.88,
                    )
                    for u in np.linspace(pi, pi * (1 - a), 100)
                ],
                h,
                0.97,
                22,
            )
        for j in range(6):
            cloud(c, j * 210 - 75 - 11 * t, 542 + j % 2 * 43, 1.1)
        for j in range(36):
            x = (j * 193) % 1160 + 70
            y = (j * 29 + 220 * t) % 370 + 196
            line(c, x, y, x - 5, y + 13, INK, 0.31, 2)
        return
    x, y, r = 680, 347, 201
    glow(c, x, y, 250, BLUE, 0.3)
    circ(c, x, y, r, BLUE, 0.14)
    circ(c, x, y, r, AQUA, 0.9, 3)
    line(c, 97, 199, 544, 199, INK, 1, 6)
    arrow(c, 176, 199, 386, 199, INK, 1, 4)
    label(c, "白光", 267, 175, INK)
    for j, h in enumerate(colors):
        pts = [
            (544, 199),
            (880, 331 + j * 5),
            (562 + j * 6, 510 + j * 4),
            (195, 337 + j * 15),
        ][: i + 1]
        path(c, pts, h, 0.95, 4)
        m = (t * 0.8) % len(pts[:-1])
        n = int(m)
        circ(c, *[stage.mix(a, b, m - n) for a, b in zip(pts[n], pts[n + 1])], 5, h)
    label(c, "水滴", 683, 600)
    label(c, ["", "不同波长", "折射", "内反射"][i], 1000, 330, GOLD)


def sound(c, i, p, t):
    for j in range(58):
        freq = 2.9 if i != 3 else 2 + 3 * p
        x = 164 + 16 * j + 19 * sin(j / 57 * 2 * pi * freq - 5 * t)
        for k in range(11):
            circ(
                c,
                x,
                215 + 26 * k,
                4.3,
                GOLD if j == 22 else AQUA,
                0.87 if j == 22 else 0.65,
            )
    box(c, 110 + 12 * sin(t * 5), 194, 18, 310, 9, GOLD)
    if i == 4:
        box(c, 1120 + 7 * sin(t * 5 - 1), 194, 12, 310, 6, INK)
    arrow(c, 456, 547, 833, 547, INK, 0.9, 4)
    label(c, "声音传播方向", 645, 590, INK)


def sky(c, i, p, t):
    stars(c, t)
    sunx = 298 + 40 * p
    suny = 213 if i != 4 else 408
    glow(c, sunx, suny, 178, GOLD, 0.66)
    circ(c, sunx, suny, 60, "ffdd93")
    circ(c, 735, 1167, 741, BLUE, 0.18)
    circ(c, 735, 1167, 741, AQUA, 0.64, 2)
    circ(c, 735, 1167, 646, "38849c")
    circ(c, 735, 1167, 640, "1c5468")
    for j in range(5):
        sx = sunx + 67
        sy = suny + j * 12 - 24
        u = 657 + j * 62
        v = 493 + j * 5
        line(c, sx, sy, u, v, GOLD if i == 4 else INK, 0.75, 2)
        a = t * 0.17 + j * 1.8
        for k in range(4):
            angle = a + k * pi / 2
            arrow(c, u, v, u + 92 * cos(angle), v + 92 * sin(angle), BLUE, 0.95, 3)
        circ(c, u, v, 6, INK)
    label(c, "大气层", 1058, 490)
    label(c, "地球", 657, 596, INK)


def notes(c, i, p, t, scenes):
    n = len(scenes)
    for j, q in enumerate(motion.sweep(t, [0.4 + 0.09 * j for j in range(n)], 0.4)):
        x = 640 + (j - (n - 1) / 2) * min(175, 980 / n)
        if j:
            line(c, x - min(175, 980 / n), 306, x, 306, INK, 0.23, 2)
        circ(c, x, 306, (42 if j == i else 24) * q, GOLD if j == i else "295676")
        txt(c, str(j + 1), x, 316, 28, "10233b" if i == j else INK, True, "center", q)
        if i == j:
            circ(c, x, 306, 56 + 6 * sin(t * 3), GOLD, 0.53, 2)
    s = scenes[i]["title"]
    txt(c, s, 640, 469, 62, INK, True, "center", stage.arrive(t, 0, 0.5), 1050)
    box(c, 640 - 100 * p, 500, 200 * p, 5, 2, GOLD)


def chunks(s, size=31):
    parts = re.findall(r".+?[。！？；，、,！?；]|.+$", s.strip().replace("\n", " "))
    rows = []
    for part in parts:
        if (
            rows
            and len(rows[-1]) + len(part) <= 26
            and (len(rows[-1]) < 8 or rows[-1][-1] not in "。！？")
        ):
            rows[-1] += part
        else:
            rows.append(part)
    out = []
    for row in rows:
        n = math.ceil(len(row) / 29)
        out.extend(row[len(row) * i // n : len(row) * (i + 1) // n] for i in range(n))
    return [s.strip() for s in out if s.strip()] or [""]


def draw(d, i, p, width=1280, duration=7, caption=None):
    k = d["kind"]
    ss = d["scenes"]
    s = ss[i]
    n = len(ss)
    t = p * duration
    surface = sk.Surface(width, width * 9 // 16)
    c = surface.getCanvas()
    c.scale(width / W, width / W)
    ground(c, d.get("theme", "深海蓝"))
    c.save()
    c.translate(0, 18 * (1 - stage.arrive(t, 0, 0.55)))
    if k == "notes":
        notes(c, i, p, t, ss)
    else:
        {"flight": flight, "moon": moon, "rain": spectrum, "sky": sky, "sound": sound}[
            k
        ](c, i, p, t)
    c.restore()
    name = BOOK[k][1] if k != "notes" else d.get("topic", "知识讲解")
    box(c, 68, 46, 29, 6, 3, GOLD)
    txt(c, name[:22], 110, 59, 21, GOLD, True, maxw=865)
    txt(
        c,
        s["title"] if k != "notes" else "知识讲解",
        66,
        126 - 12 * stage.arrive(t, 0, 0.5),
        46,
        INK,
        True,
        maxw=994,
    )
    subs = chunks(s["text"])
    if caption is None:
        caption = subs[min(int(p * len(subs)), len(subs) - 1)]
    if d.get("captions", True) and caption:
        w = min(1170, font(31, False).measureText(caption) + 62)
        box(c, 640 - w / 2, 625, w, 65, 16, "020e1c", 0.74)
        txt(c, caption, 640, 668, 31, INK, False, "center", 1, 1115)
    box(c, 0, 716, (i + p) * 1280 / n, 4, 1, GOLD)
    if t < 0.18 and i:
        c.drawColor(color("071521", 0.72 * (1 - stage.arrive(t, 0, 0.18))))
    return surface.makeImageSnapshot()
