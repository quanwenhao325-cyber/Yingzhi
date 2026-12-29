"""Original instrumental score, composed as one arc across the film.

Scenes are not independent loops: harmony, motif rotation and bar count
carry across cuts, adjacent scenes crossfade, and intensity follows an
intro -> build -> climax -> resolve arc so the music breathes with the
story instead of sitting at one level. Output is stereo; narration stays
centered in mix() while instruments are placed across the field.
All synthesis is procedural (zero copyrighted material).
"""

import re
from functools import lru_cache

import numpy as np

SR = 44100
MOODS = {
    "wonder": "好奇 · 木琴拨弦",
    "flow": "讲解 · 律动琴键",
    "build": "紧张 · 弦乐渐强",
    "alert": "警示 · 低频脉冲",
    "warm": "舒缓 · 柔和钢琴",
    "space": "空灵 · 星光氛围",
    "quiet": "本镜留白",
}
BPM = dict(wonder=105, flow=94, build=118, alert=76, warm=76, space=65)
# Voicings share common tones so changes stay connected. Roots are low,
# indices 1..5 are chord tones for pad / arp / melody.
D = (38, 57, 62, 65, 69, 76)    # Dm
Bb = (34, 53, 57, 62, 65, 72)   # Bb
F = (41, 57, 60, 65, 69, 79)    # F
C = (36, 55, 60, 64, 67, 74)    # C (dominant of F)
G = (43, 58, 62, 65, 70, 74)    # Gm7
A = (33, 55, 60, 64, 69, 76)    # A (dominant of Dm)
Am = (45, 57, 60, 64, 69, 76)   # Am
Eb = (39, 55, 58, 63, 67, 75)   # Eb, borrowed: lifts the climax out of key
# Harmony changes with the arc section, not just the mood: the intro
# stays home, the build starts moving, the climax borrows Eb / leans on
# the dominant, and the resolve walks Bb -> C -> F home.
PROGRESSIONS = dict(
    wonder=dict(intro=[F, Am, Bb, F], build=[F, C, D, Bb],
                climax=[D, Bb, Eb, C], resolve=[Bb, C, F, F]),
    flow=dict(intro=[Bb, F, G, C], build=[F, G, Bb, C],
              climax=[G, Bb, Eb, C], resolve=[Bb, C, F, F]),
    build=dict(intro=[D, Bb, G, A], build=[D, Bb, G, A],
               climax=[D, Eb, G, A], resolve=[G, A, D, D]),
    alert=dict(intro=[D, D, Bb, A], build=[D, D, Bb, A],
               climax=[D, Eb, Bb, A], resolve=[Bb, A, D, D]),
    warm=dict(intro=[Bb, C, F, Am], build=[F, Am, Bb, C],
              climax=[G, Bb, Eb, C], resolve=[Bb, C, F, F]),
    space=dict(intro=[D, Am, Bb, F], build=[D, A, Bb, F],
               climax=[D, Eb, Am, A], resolve=[Bb, C, F, F]),
)
CHORDS = {m: p["build"] for m, p in PROGRESSIONS.items()}
# Six melodic motifs (beat, chord-tone index). Rotation order avoids
# repeating a shape in adjacent bars; notes always land on chord tones.
MOTIFS = [
    [(0, 4), (0.75, 5), (1.5, 4), (2.5, 3)],
    [(0.5, 3), (1, 4), (2.25, 5), (3.5, 4)],
    [(0, 5), (1, 4), (1.5, 3), (3, 4)],
    [(0, 3), (0.5, 4), (1.5, 5), (2, 4), (3.5, 3)],
    [(0.75, 4), (1.5, 3), (2, 2), (3, 3)],
    [(0, 4), (1.25, 3), (2, 4), (2.75, 5), (3.5, 4)],
]
MOTIF_ORDER = [0, 2, 1, 4, 3, 5]
# Arc intensity by normalized scene position: quiet open, peak around
# three quarters through, then settle for the resolve.
_ARC = [(0.0, 0.58), (0.5, 0.88), (0.78, 1.10), (1.0, 0.74)]
_MOOD_LEVEL = dict(alert=0.88, space=0.92)


def mood(scene, i, count):
    m = scene.get("mood")
    if m in MOODS:
        return m
    title = scene.get("title", "")
    text = title + scene.get("text", "")
    if re.search(
        "适应|放松|解决|缓解|安抚|安心|怎么办|如何做|应对|总结|恢复|守护", title
    ):
        return "warm"
    if re.search("警报|警示|危险|急救|预警|受伤|就医|紧急|不吃东西|呼吸困难", text):
        return "alert"
    if i == 0:
        return "wonder"
    if re.search("压力|恐惧|紧张|困境|危机|叠加|失去|冲突|爆炸|崩塌|挑战|失控", title):
        return "build"
    if i == count - 1:
        return "warm"
    if re.search("太空|宇宙|星系|月球|星际|星光|深海|银河|黑洞", text):
        return "space"
    if re.search("叠加|越来越|恐惧|压力增加|危机|风险", text):
        return "build"
    if scene.get("tone") in MOODS:
        return scene["tone"]
    return "flow"


def section(index, total):
    """Arc section for a scene: intro / build / climax / resolve."""
    if total <= 1:
        return "resolve"
    if index <= 0:
        return "intro"
    if index >= total - 1:
        return "resolve"
    return "build" if index / (total - 1) <= 0.5 else "climax"


def intensity(index, total):
    """Relative loudness/layering target for a scene on the arc."""
    if total <= 1:
        return 0.80
    p = index / (total - 1)
    for (x0, y0), (x1, y1) in zip(_ARC, _ARC[1:]):
        if p <= x1:
            return y0 + (y1 - y0) * (p - x0) / (x1 - x0)
    return _ARC[-1][1]


def bars_for(m, count):
    if m == "quiet":
        return 2
    return max(1, round(count / SR * BPM[m] / 240))


@lru_cache(maxsize=128)
def note(instrument, midi):
    length = {
        "hat": 0.14,
        "kick": 0.36,
        "rim": 0.24,
        "pluck": 1.38,
        "wood": 1.46,
        "keys": 3.3,
        "bass": 2.55,
        "strings": 4.4,
        "bell": 4.0,
    }[instrument]
    x = np.arange(int(length * SR), dtype=np.float32) / SR
    f = 440 * 2 ** ((midi - 69) / 12)
    a = x * 2 * np.pi * f
    rng = np.random.default_rng(117 + midi)

    def decay(n):
        return np.exp(-n * x)

    def attack(n):
        return 1 - decay(n)

    s = np.sin
    if instrument == "hat":
        z = np.diff(rng.standard_normal(len(x) + 1))
        y = z * decay(44) * attack(1200) * 0.38
    elif instrument == "kick":
        y = s(2 * np.pi * (52 * x + 1.24 * (1 - decay(32)))) * decay(12) * attack(460)
    elif instrument == "rim":
        y = (
            (s(x * 6200) + 0.5 * s(x * 10380) + 0.23 * rng.standard_normal(len(x)))
            * decay(32)
            * attack(630)
        )
    elif instrument == "wood":
        y = (
            s(a) * decay(4.6)
            + 0.47 * s(3.98 * a) * decay(15)
            + 0.26 * s(a * 9.1) * decay(30)
        ) * attack(410)
    elif instrument == "keys":
        y = (
            (
                0.62 * s(a)
                + 0.38 * s(1.0024 * a)
                + 0.48 * s(2.0007 * a) * decay(1.8)
                + 0.19 * s(3.002 * a) * decay(3.7)
                + 0.15 * s(5.01 * a) * decay(6)
            )
            * attack(175)
            * decay(1.5)
        )
    elif instrument == "pluck":
        y = sum(
            (
                s(a * k * (1 + k * 0.00017))
                * (1 if k == 1 else np.sin(k * 0.72) / k)
                * decay(3.5 + k * 0.63)
            )
            for k in range(1, 10)
        ) * attack(500)
    elif instrument == "strings":
        v = 0.048 * s(30 * x)
        y = (
            sum(
                (s(a * j + v) + s(a * j * 1.004 - v)) * (0.48 / j**1.6)
                for j in range(1, 6)
            )
            * attack(3.2)
            * decay(0.52)
        )
    elif instrument == "bell":
        y = (
            (s(a) + 0.26 * s(2.004 * a) + 0.14 * s(3.98 * a) * decay(2))
            * attack(46)
            * decay(1.22)
        )
    else:
        y = (s(a) + 0.36 * s(2 * a) + 0.09 * s(3 * a)) * attack(45) * decay(1.8)
    return np.asarray(y * np.minimum(1, (length - x) * 13), np.float32)


def phrase(m, count, index=0, last=False, total=None, bar_offset=0,
           tail=0, fade_in=None):
    """Stereo music for one scene, shaped by its place on the arc.

    ``tail`` extra samples are rendered past the scene end so mix() can
    crossfade into the next scene instead of cutting. ``bar_offset``
    keeps chord/motif rotation continuous across scenes.
    """
    total = total or (index + 2 if not last else index + 1)
    out = np.zeros((count + tail, 2), np.float32)
    if m == "quiet" or count < 2:
        return out
    sec = section(index, total)
    inten = intensity(index, total)
    seconds = count / SR
    bars = bars_for(m, count)
    beat = seconds / (bars * 4)
    prog = PROGRESSIONS[m][sec]
    minor_home = m in ("build", "alert")

    def play(at, inst, key, gain, span=8, pan=0.0):
        pos = round(at * beat * SR)
        if pos >= len(out):
            return
        wave = note(inst, key)
        n = min(len(out) - pos, len(wave), int(span * beat * SR))
        if n < 2:
            return
        part = wave[:n].astype(np.float32) * gain
        if n < len(wave):
            k = min(int(SR * 0.12), n)
            part[-k:] *= np.linspace(1, 0, k, dtype=np.float32)
        angle = (pan + 1) * np.pi / 4
        out[pos:pos + n, 0] += part * np.cos(angle)
        out[pos:pos + n, 1] += part * np.sin(angle)

    def pad(start, c, gain, span=4.22):
        for k, pan in ((1, -0.75), (2, 0.0), (3, 0.75)):
            play(start + 0.035 * k, "strings", c[k], gain, span, pan)

    def bass_line(start, c, nxt, finish=False):
        if finish:
            return
        if m == "alert":
            for j in (0, 2):
                play(start + j, "kick", 0, 0.62, pan=0)
                play(start + j + 0.32, "kick", 0, 0.28, pan=0)
            play(start, "bass", c[0], 0.52, 3.9)
            play(start + 2, "bass", c[0], 0.40, 1.9)
            if inten >= 0.95:
                play(start + 3.5, "bass", nxt[0] - 1, 0.30, 0.49)
        elif inten < 0.68:  # intro: one low root, lots of air
            play(start, "bass", c[0], 0.44, 3.9)
        elif inten < 0.95:  # build: root - fifth - approach note
            play(start, "bass", c[0], 0.48, 1.9)
            play(start + 2, "bass", c[0] + 7, 0.34, 0.95)
            play(start + 3, "bass", nxt[0] - 1, 0.30, 0.95)
        else:  # climax: eighth-note pulse, octave lifts
            for j in range(8):
                key = c[0] + (12 if j % 4 == 2 else 7 if j == 6 else 0)
                play(start + j * 0.5, "bass", key,
                     0.42 if j % 2 == 0 else 0.26, 0.49)

    def percussion(start, finish=False):
        if finish or m == "alert":
            return
        lively = m in ("build", "flow", "wonder")
        if lively and inten >= 0.68:
            for j in range(8):
                if m == "wonder" and j % 2 == 0:
                    continue
                play(start + j * 0.5 + 0.021 * (j % 2), "hat", 0,
                     (0.10 + 0.08 * inten) if j % 2 else 0.06,
                     pan=-0.65 if j % 4 < 2 else 0.65)
            for j in ([0, 1.5, 2, 3.5] if m == "build" and inten >= 0.95
                      else [0, 2.5]):
                play(start + j, "kick", 0, 0.30)
            play(start + 3, "rim", 0, 0.11, pan=0.3)
            if inten >= 0.95:
                play(start + 1, "rim", 0, 0.09, pan=-0.3)
        elif not lively and inten >= 0.95:
            # Even calm moods pick up a soft pulse at the peak.
            for j in (1, 3):
                play(start + j + 0.5, "hat", 0, 0.045,
                     pan=-0.4 if j == 1 else 0.4)
            play(start, "kick", 0, 0.16)

    melody_inst = dict(wonder="wood", flow="keys", warm="keys",
                       space="bell", build="pluck", alert="keys")[m]
    melody_oct = 12 if m in ("wonder", "space") else 0
    for b in range(bars):
        start = b * 4
        gbar = bar_offset + b
        finish = last and b == bars - 1
        c = prog[gbar % len(prog)]
        nxt = prog[(gbar + 1) % len(prog)]
        if finish:
            # Cadence: dominant for half a bar, then home, then decay.
            dom, home = (A, D) if minor_home else (C, F)
            play(start, "bass", dom[0], 0.42, 1.95)
            pad(start, dom, 0.20, 2.1)
            play(start + 2, "bass", home[0], 0.48, 6)
            pad(start + 2, home, 0.24, 6)
            for k, pan in ((1, -0.4), (2, 0.0), (3, 0.4), (4, 0.15)):
                play(start + 2 + 0.05 * k, "keys", home[k], 0.26, 6, pan)
            play(start + 1, melody_inst, dom[4] + melody_oct, 0.26, 2, -0.15)
            play(start + 2, melody_inst, home[3] + 12, 0.30, 6, 0.1)
            play(start + 2, "bell", home[3] + 24, 0.10, 6, -0.25)
            continue
        # Pad under everything; thinnest in the intro, fullest at peak.
        pad_gain = (0.10 + 0.13 * inten) * (0.7 if m == "alert" else 1)
        pad(start, c, pad_gain)
        bass_line(start, c, nxt)
        percussion(start)
        # Keys voicing: sparse stab when quiet, rolling arp as it builds.
        if inten < 0.68:
            for k, pan in ((1, -0.3), (3, 0.3)):
                play(start + 0.05 * k, "keys", c[k], 0.20, 4, pan)
        else:
            for j, k in enumerate([1, 2, 3, 4, 3, 2, 3, 4]):
                if j % 2 and inten < 0.95:
                    continue
                play(start + j * 0.5, "keys" if m == "build" else "pluck",
                     c[k], 0.10 + 0.05 * inten, 0.9,
                     pan=-0.7 + 0.2 * j)
        # Melody: rotating motif, chord tones only.
        motif = MOTIFS[MOTIF_ORDER[(gbar + index) % len(MOTIF_ORDER)]]
        sparse = m in ("warm", "space", "alert") and inten < 0.95
        for n_i, (j, k) in enumerate(motif):
            if sparse and n_i % 2 == 1:
                continue
            if m == "alert" and gbar % 2 == 1:
                continue
            play(start + j, melody_inst, c[k] + melody_oct,
                 0.24 + 0.14 * inten, 4,
                 pan=-0.35 if n_i % 2 == 0 else 0.35)
        # Counter-line mirrors the motif low and opposite at the peak.
        if inten >= 0.85 and m != "alert":
            for n_i, (j, k) in enumerate(motif):
                play(start + j + 0.25, "pluck", c[max(1, 6 - k)],
                     0.11, 1.2, pan=0.65 if n_i % 2 == 0 else -0.65)
    # Cross-fed reflections give width without washing the center.
    src = out.copy()
    for delay, gain in ((0.113, 0.13), (0.231, 0.09)):
        k = int(SR * delay)
        out[k:, 0] += src[:-k, 1] * gain
        out[k:, 1] += src[:-k, 0] * gain * 0.85
    # Within-scene dynamic shape on top of the arc level.
    shape = dict(intro=(0.72, 1.0), build=(0.86, 1.02),
                 climax=(0.94, 1.06), resolve=(1.0, 0.82))[sec]
    out *= np.linspace(shape[0], shape[1], len(out), dtype=np.float32)[:, None]
    if fade_in is None:
        fade_in = 0.25 if index == 0 else 0.035
    n = min(count // 2, int(fade_in * SR))
    if n > 1:
        out[:n] *= np.linspace(0, 1, n, dtype=np.float32)[:, None]
    if last:
        n = min(count, int(1.8 * SR))
        t = np.linspace(0, 1, n, dtype=np.float32)
        out[count - n:count] *= ((1 - t) ** 1.6)[:, None]
        out[count - 1] = 0
    elif not tail:
        n = min(count // 2, int(0.33 * SR))
        out[count - n:count] *= np.linspace(1, 0, n, dtype=np.float32)[:, None]
    # Master to the arc target (not one flat level): intro sits well
    # under the climax, resolve settles between them.
    rms = np.sqrt(np.mean(out[:count] ** 2))
    target = 0.034 * inten * _MOOD_LEVEL.get(m, 1.0)
    return out * (target / max(0.02, rms))


def mix(d, voice, cuts, fps=24):
    """Stereo mix: narration centered, score around it, ducked under voice."""
    voice = np.asarray(voice, np.float32)
    mono = voice if voice.ndim == 1 else voice.mean(axis=1)
    stereo_voice = np.repeat(mono[:, None], 2, axis=1)
    if not d.get("music"):
        return stereo_voice
    volume = max(0, min(2, float(d.get("musicLevel", 100)) / 100))
    scenes = d["scenes"]
    moods = [mood(sc, i, len(scenes)) for i, sc in enumerate(scenes)]
    bounds = [round(k * SR / fps) for k in cuts]
    bed = np.zeros((len(mono), 2), np.float32)
    bar_offset = 0
    prev_tail = 0
    for i in range(len(scenes)):
        a, b = bounds[i], bounds[i + 1]
        last = i == len(scenes) - 1
        # Ring into the next scene for a crossfade, but never bleed
        # into (or out of) a deliberate quiet scene.
        tail = 0
        if not last and moods[i] != "quiet" and moods[i + 1] != "quiet":
            tail = min(int(0.9 * SR), (b - a) // 4,
                       (bounds[i + 2] - b) // 4, len(bed) - b)
        seg = phrase(moods[i], b - a, i, last, total=len(scenes),
                     bar_offset=bar_offset, tail=max(0, tail),
                     fade_in=0.25 if i == 0 else 0.15 if prev_tail == 0 else 0.0)
        bar_offset += bars_for(moods[i], b - a)
        end = min(len(bed), a + len(seg))
        seg = seg[:end - a]
        if prev_tail:
            k = min(prev_tail, len(seg))
            seg[:k] *= np.sin(np.linspace(0, np.pi / 2, k,
                                           dtype=np.float32))[:, None]
        if tail and len(seg) > b - a:
            k = len(seg) - (b - a)
            seg[b - a:] *= np.cos(np.linspace(0, np.pi / 2, k,
                                               dtype=np.float32))[:, None]
        bed[a:end] += seg
        prev_tail = tail
    if volume == 0 or not bed.any():
        return stereo_voice
    # Look ahead 80 ms. Release slowly to avoid pumping between words.
    step = SR // 50
    levels = np.sqrt(
        (np.pad(mono**2, (0, (-len(mono)) % step))).reshape(-1, step).mean(axis=1)
    )
    rms = np.sqrt(np.mean(mono**2))
    target = min(0.040, max(0.013, rms * 0.26)) if rms > 0.001 else 0.058
    env = np.minimum(1, levels / max(0.004, rms * 0.45))
    for j in range(1, len(env)):
        env[j] = max(env[j], env[j - 1] * 0.968)
    for j in range(len(env) - 2, -1, -1):
        env[j] = max(env[j], env[j + 1] * 0.92)
    # Scale the whole bed once so arc ratios survive; ducking rides on top.
    sounding = bed.any(axis=1)
    bed_rms = np.sqrt(np.mean(bed[sounding] ** 2)) if sounding.any() else 0
    gain = min(3.0, target / max(1e-6, bed_rms)) * volume * (1 - 0.44 * env)
    for start in range(0, len(bed), SR * 20):
        stop = min(len(bed), start + SR * 20)
        bed[start:stop] *= np.interp(
            np.arange(start, stop) / step, np.arange(len(env)), gain
        )[:, None]
    result = stereo_voice + bed
    return result / max(1, np.max(np.abs(result)) / 0.985)
