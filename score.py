"""Original instrumental score. Musical phrases end at narration cuts."""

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
# Diatonic voicings sharing common tones keep changes connected.
D = (38, 57, 62, 65, 69, 76)
Bb = (34, 53, 57, 62, 65, 72)
F = (41, 57, 60, 65, 69, 79)
C = (36, 55, 60, 64, 67, 74)
G = (43, 58, 62, 65, 70, 74)
A = (33, 55, 60, 64, 69, 76)
CHORDS = dict(
    wonder=[F, C, D, Bb],
    flow=[Bb, F, G, C],
    build=[D, Bb, G, A],
    alert=[D, D, Bb, A],
    warm=[Bb, C, F, F],
    space=[D, A, Bb, F],
)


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


def phrase(m, count, index=0, last=False):
    out = np.zeros(count, np.float32)
    if m == "quiet":
        return out
    seconds = count / SR
    bars = max(1, round(seconds * BPM[m] / 240))
    beat = seconds / (bars * 4)

    def play(at, inst, key, gain, span=8):
        pos = round(at * beat * SR)
        wave = note(inst, key)
        n = min(count - pos, len(wave), int(span * beat * SR))
        if n < 2:
            return
        chunk = out[pos : pos + n]
        part = wave[:n] * gain
        if n < len(wave):
            k = min(int(SR * 0.12), n)
            part[-k:] *= np.linspace(1, 0, k)
        chunk += part

    for b in range(bars):
        start = b * 4
        finish = last and b == bars - 1
        c = F if finish and m not in ("build", "alert") else CHORDS[m][b % 4]
        play(start, "bass", c[0], 0.48, 3.9)
        if m in ("warm", "space", "build", "alert"):
            for k in (1, 2, 3):
                play(
                    start + 0.035 * k,
                    "strings",
                    c[k],
                    0.25 if m != "alert" else 0.16,
                    4.22,
                )
        if m in ("build", "flow", "wonder") and not finish:
            for j in range(8):
                if m == "wonder" and j % 2 == 0:
                    continue
                play(
                    start + j * 0.5 + 0.021 * (j % 2),
                    "hat",
                    0,
                    0.16 if j % 2 else 0.076,
                )
            for j in [0, 1.5, 2, 3.5] if m == "build" else [0, 2.5]:
                play(start + j, "kick", 0, 0.33)
            play(start + 3, "rim", 0, 0.115)
        if m == "alert":
            for j in [0, 2]:
                play(start + j, "kick", 0, 0.62)
                play(start + j + 0.32, "kick", 0, 0.28)
            if b % 2 == 0:
                play(start + 0.5, "keys", c[3], 0.17)
        elif m == "build":
            for j, k in enumerate([1, 2, 3, 2, 1, 3, 2, 4]):
                if b or j % 2 == 0:
                    play(
                        start + j * 0.5,
                        "pluck",
                        c[k],
                        (0.29 + 0.10 * b / bars) * (0.8 if j % 2 else 1),
                        0.49,
                    )
                if b == bars - 1 and not finish:
                    play(start + j * 0.5, "bass", c[0], 0.24, 0.49)
        else:
            for j, k in enumerate([1, 2, 3, 4] if finish else [1, 2, 3]):
                play(start + j * 0.054, "keys", c[k], 0.23 if m != "warm" else 0.31, 4)
            if finish:
                continue
            if m == "wonder":
                for j, k in enumerate([1, 3, 2, 4]):
                    play(start + [0, 0.76, 2, 2.77][j], "pluck", c[k], 0.38)
            if m == "flow":
                play(start + 1.5, "bass", c[0] + 12, 0.21, 1)
                for j in (1, 2.75):
                    play(start + j, "pluck", c[2], 0.23)
            motif = (
                [(0, 4), (0.75, 5), (1.5, 4), (2.5, 3)]
                if (b + index) % 2 == 0
                else [(0.5, 3), (1, 4), (2.25, 2), (3.5, 3)]
            )
            if m in ("warm", "space"):
                motif = (
                    [(0, 4), (1.65, 3), (2.5, 2)] if b % 2 == 0 else [(0.54, 3), (2, 4)]
                )
            for j, k in motif:
                play(
                    start + j,
                    dict(warm="keys", wonder="wood", flow="keys", space="bell")[m],
                    c[k] + (12 if m in ("wonder", "space") else 0),
                    0.34 if m != "flow" else 0.23,
                )
    # Two short reflections leave the foreground clear.
    for delay, gain in ((0.113, 0.118), (0.231, 0.085)):
        k = int(SR * delay)
        out[k:] += out[:-k] * gain
    n = min(count // 2, int(0.035 * SR))
    out[:n] *= np.linspace(0, 1, n)
    n = min(count // 2, int((1.12 if last else 0.33) * SR))
    out[-n:] *= np.linspace(1, 0, n)
    return (
        out
        * (0.034 / max(0.05, np.sqrt(np.mean(out**2))))
        * (0.72 if m == "alert" else 1)
    )


def mix(d, voice, cuts, fps=24, progress=None):
    if not d.get("music"):
        return voice
    volume = max(0, min(2, float(d.get("musicLevel", 100)) / 100))
    bed = np.zeros_like(voice)
    for i, sc in enumerate(d["scenes"]):
        if progress:
            progress(30, f"混合配乐 · {i + 1}/{len(d['scenes'])}")
        a, b = [round(k * SR / fps) for k in cuts[i : i + 2]]
        m = mood(sc, i, len(d["scenes"]))
        bed[a:b] = phrase(m, b - a, i, i == len(d["scenes"]) - 1)
    # Look ahead 80 ms. Release slowly to avoid pumping between words.
    step = SR // 50
    levels = np.sqrt(
        (np.pad(voice**2, (0, (-len(voice)) % step))).reshape(-1, step).mean(axis=1)
    )
    rms = np.sqrt(np.mean(voice**2))
    target = min(0.040, max(0.013, rms * 0.26)) if rms > 0.001 else 0.058
    env = np.minimum(1, levels / max(0.004, rms * 0.45))
    for j in range(1, len(env)):
        env[j] = max(env[j], env[j - 1] * 0.968)
    for j in range(len(env) - 2, -1, -1):
        env[j] = max(env[j], env[j + 1] * 0.92)
    gain = target / 0.034 * volume * (1 - 0.44 * env)
    for start in range(0, len(bed), SR * 20):
        stop = min(len(bed), start + SR * 20)
        bed[start:stop] *= np.interp(
            np.arange(start, stop) / step, np.arange(len(env)), gain
        )
    result = voice + bed
    return result / max(1, np.max(np.abs(result)) / 0.985)
