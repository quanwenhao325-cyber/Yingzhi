import asyncio, edge_tts, io, wave, subprocess, re, math, os, ssl, time
import imageio_ffmpeg
import numpy as np
from functools import lru_cache
import research, score, media, speech_cache, pronunciation

SR = 44100
# Bump when synthesis style changes so stale takes are not reused as if new.
STYLE = "natural3"
ONLINE = {
    # -6% measured draggy (~3.7 chars/s with long dead air); -3% keeps the
    # unhurried narration feel without the monotone drag.
    "warm": ("zh-CN-XiaoxiaoNeural", -3),
    "bright": ("zh-CN-XiaoyiNeural", -3),
    "young": ("zh-CN-YunxiNeural", -4),
    "calm": ("zh-CN-YunyangNeural", -8),
    # Yunjian is the punchy sports/novel voice: good for hooks and
    # high-energy topics where Xiaoxiao reads too gentle.
    "bold": ("zh-CN-YunjianNeural", -2),
    "english": ("en-US-JennyNeural", -5),
}


def expression(chunk):
    """Per-chunk (rate_delta_percent, pitch_delta_hz) for online voices.

    edge-tts only exposes global rate/pitch per request, but synthesis
    is already per breath group, so each group can carry its own small
    push: questions lift, exclamations brighten and hurry slightly,
    figure-bearing lines slow a touch so the number lands. Deltas stay
    small -- this is seasoning on a flat engine, not emotion control.
    """
    text = chunk.rstrip()
    rate = pitch = 0
    if text.endswith(("？", "?")):
        pitch += 4
    elif text.endswith(("！", "!")):
        pitch += 3
        rate += 2
    if re.search(r"\d", text):
        rate -= 2
    return rate, pitch


def voice_for(d, i):
    who = d.get("speaker", "local") if d.get("voice", True) else "mute"
    s = d["scenes"][i]
    if who == "duo":
        return (
            "warm"
            if s.get("role", "ask" if i % 2 == 0 else "answer") == "ask"
            else "young"
        )
    return who


_UNITS = [
    (r"km/h", "公里每小时"),
    (r"m/s", "米每秒"),
    (r"°C|℃", "摄氏度"),
    (r"°F|℉", "华氏度"),
    (r"km", "公里"),
    (r"cm", "厘米"),
    (r"mm", "毫米"),
    (r"kg", "公斤"),
    (r"mg", "毫克"),
    (r"m²", "平方米"),
    (r"m³", "立方米"),
]


def prepare(text):
    """Rewrite symbols TTS engines skip or misread into spoken Chinese.

    Synthesis only: subtitles and scripts keep the original wording, the
    same contract as the pronunciation dictionary.
    """
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"百分之\1", text)
    text = re.sub(r"(\d+(?:\.\d+)?)\s*‰", r"千分之\1", text)
    for pattern, spoken in _UNITS:
        text = re.sub(r"(?<=\d)\s*" + pattern + r"(?![a-zA-Z])", spoken, text)
    text = re.sub(r"(?<=\d)\s*[×x]\s*(?=\d)", "乘", text)
    text = re.sub(r"(?<=\d)\s*÷\s*(?=\d)", "除以", text)
    text = re.sub(r"(?<=\d)\s*[~～]\s*(?=\d)", "到", text)
    text = text.replace("≈", "约等于").replace("&", "和")
    text = re.sub(r"[*#`_>]+", "", text)
    text = re.sub(r"([。！？；，、])\1+", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def synth_text(text):
    """Exact text fed to a Chinese synthesizer (and its cache key)."""
    return pronunciation.apply(prepare(text))


_PAUSES = {"。": 0.32, "！": 0.34, "？": 0.38, "；": 0.24, "…": 0.4,
           "，": 0.15, "、": 0.12, "：": 0.18}


def split_sentences(text):
    """Split narration into (chunk, pause_after_seconds) breath groups.

    One long synthesis reads as a monotone run-on; synthesizing per
    sentence restores sentence-final intonation (questions lift, full
    stops settle) and lets pauses follow punctuation instead of the
    engine's fixed guess.  Short scenes stay a single take.
    """
    if len(text) <= 36:
        return [(text, 0.0)]
    chunks = []
    for part in re.findall(r"[^。！？；…]+[。！？；…]*", text):
        while len(part) > 34:
            cut = max(
                (i + 1 for i, ch in enumerate(part[:34]) if ch in "，、：" and i > 10),
                default=0,
            )
            if not cut:
                break
            chunks.append(part[:cut])
            part = part[cut:]
        if part:
            chunks.append(part)
    merged = []
    for chunk in chunks:
        # Merge tiny comma fragments, but never swallow a short question
        # or exclamation into the next sentence: its intonation is the point.
        if (
            merged
            and len(re.sub(r"\W", "", chunk)) < 6
            and merged[-1][-1] in "，、："
        ):
            merged[-1] += chunk
        else:
            merged.append(chunk)
    return [
        (chunk, _PAUSES.get(chunk[-1], 0.2) if i < len(merged) - 1 else 0.0)
        for i, chunk in enumerate(merged)
    ]


def _voiced_rms(a):
    frame = SR // 50
    n = len(a) // frame
    if not n:
        return 0.0
    levels = np.sqrt((a[: n * frame].reshape(n, frame).astype(np.float64) ** 2).mean(axis=1))
    voiced = levels[levels > 0.004]
    return float(np.sqrt(np.mean(voiced**2))) if len(voiced) else 0.0


def trim(a, marks):
    """Trim dead air at both ends; shift word marks to match."""
    frame = SR // 100
    n = len(a) // frame
    if not n:
        return a, marks
    levels = np.sqrt((a[: n * frame].reshape(n, frame).astype(np.float64) ** 2).mean(axis=1))
    voiced = np.flatnonzero(levels > 0.004)
    if not len(voiced):
        return a, marks
    start = max(0, voiced[0] * frame - int(0.04 * SR))
    end = min(len(a), (voiced[-1] + 1) * frame + int(0.06 * SR))
    if start:
        marks = [
            {**m, "offset": max(0, m["offset"] - int(start / SR * 1e7))}
            for m in marks
        ]
    return a[start:end], marks


def polish(a, target_db=-18.5):
    """Loudness-normalize one take and soften its edges.

    Peak normalization left scene loudness wandering by ~4 dB (measured);
    matching voiced RMS keeps narration level from scene to scene.
    """
    a = np.asarray(a, np.float32).copy()
    rms = _voiced_rms(a if a.ndim == 1 else a.mean(axis=1))
    if rms > 0:
        gain = min(3.0, max(0.5, 10 ** (target_db / 20) / rms))
        peak = np.max(np.abs(a))
        if peak:
            gain = min(gain, 0.89 / peak)
        a *= gain
    fade = min(int(0.006 * SR), len(a) // 2)
    if fade > 1:
        ramp = np.linspace(0, 1, fade, dtype=np.float32)
        if a.ndim == 2:
            ramp = ramp[:, None]
        a[:fade] *= ramp
        a[-fade:] *= ramp[::-1]
    return a


async def online(voice, text, rate, pitch=0):
    actor, extra = ONLINE[voice]
    drate, dpitch = expression(text) if voice != "english" else (0, 0)
    # edge-tts ignores proxy environment variables and verifies TLS against
    # certifi only; behind a VPN/proxy with its own CA (SSL_CERT_FILE) the
    # connection fails outright.  Honor both when the environment sets them.
    cafile = os.environ.get("SSL_CERT_FILE")
    if cafile and os.path.isfile(cafile):
        import edge_tts.communicate as _ec

        _ec.SSL_CTX = ssl.create_default_context(cafile=cafile)
    engine = edge_tts.Communicate(
        text,
        actor,
        rate=f"{round(100 * (rate - 1)) + extra + drate:+d}%",
        pitch=f"{pitch + dpitch:+d}Hz",
        boundary="WordBoundary",
        proxy=os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY"),
        connect_timeout=9,
        receive_timeout=24,
    )
    audio = bytearray()
    marks = []
    async for x in engine.stream():
        if x["type"] == "audio":
            audio.extend(x["data"])
        elif x["type"] == "WordBoundary":
            marks.append(x)
    return bytes(audio), marks


def decode(raw, speed=1.0, *, pcm=False):
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        *(["-f", "f32le", "-ac", "1", "-ar", str(SR)] if pcm else []),
        "-i",
        "pipe:0",
        "-ac",
        "1",
        "-ar",
        str(SR),
    ]
    if speed != 1:
        cmd += ["-af", f"atempo={speed}"]
    cmd += ["-f", "f32le", "pipe:1"]
    return np.frombuffer(
        subprocess.run(
            cmd, input=raw, stdout=subprocess.PIPE, check=True, timeout=25
        ).stdout,
        dtype="<f4",
    )


def natural(voice, text, speed):
    # Preview and export both arrive here after resolving the speaker and language.
    if voice not in ONLINE and voice not in ("stella", "tide"):
        raise ValueError("请选择可用音色。")
    parts, marks, offset = [], [], 0.0
    for chunk, pause in split_sentences(text):
        if voice in ONLINE:
            audio, found = _cached_take(voice, chunk, float(speed))
        else:
            # DeepSeek always returns the original take; tempo outside caches.
            audio, found = _cached_take(voice, chunk)
            if speed != 1:
                audio = decode(
                    audio.astype("<f4", copy=False).tobytes(), speed, pcm=True
                )
        audio, found = trim(audio, found)
        marks.extend(
            {**m, "offset": m["offset"] + int(offset * 1e7)} for m in found
        )
        parts.append(audio)
        offset += len(audio) / SR
        if pause:
            gap = pause / speed
            parts.append(np.zeros(int(gap * SR), np.float32))
            offset += gap
    return np.concatenate(parts), marks


@lru_cache(maxsize=24)
def _cached_take(voice, text, server_speed=None):
    identity = (SR, voice, ONLINE.get(voice), text, STYLE)
    if server_speed is None:
        # Only the old 1.0x entry is safe to reuse as a DeepSeek original;
        # reusing it also avoids re-paying for an unchanged scene.
        legacy = (SR, voice, ONLINE.get(voice), text, 1.0)
        return speech_cache.get_or_create(
            media.folder / "tts",
            identity,
            lambda: _synthesize(voice, text, 1.0),
            legacy_identity=legacy,
        )
    return speech_cache.get_or_create(
        media.folder / "tts",
        (*identity, server_speed),
        lambda: _synthesize(voice, text, server_speed),
    )


natural.cache_clear = _cached_take.cache_clear


def cache_files(d):
    """Existing narration cache takes this project would reuse."""
    speed = d.get("speed", 1)
    found = []
    for i, scene in enumerate(d.get("scenes", [])):
        voice = voice_for(d, i)
        text = scene.get("en") if voice == "english" else scene.get("text", "")
        if voice != "english" and text:
            text = synth_text(text)
        if not text:
            continue
        identities = []
        for chunk, _pause in split_sentences(text):
            identity = (SR, voice, ONLINE.get(voice), chunk, STYLE)
            if voice in ONLINE:
                identities.append((*identity, float(speed)))
            elif voice in ("stella", "tide"):
                identities += [identity, (SR, voice, None, chunk, 1.0)]
        for item in identities:
            path = media.folder / "tts" / (speech_cache.digest(item) + ".zip")
            if path.is_file() and path not in found:
                found.append(path)
    return found


def _synthesize(voice, text, speed):
    if voice in ONLINE:
        for attempt in range(2):
            try:
                raw, marks = asyncio.run(online(voice, text, speed))
                a = decode(raw)
                if len(a) < 3000:
                    raise ValueError()
                break
            except Exception:
                if attempt:
                    raise ValueError(
                        "在线配音暂时不可用，请稍后重试或切换本地配音。"
                    ) from None
                time.sleep(0.35)
    else:
        raw = research.request(
            "v1/tools/tts", dict(text=text, voice_id=voice, format="wav")
        )
        a = decode(raw)
        marks = []
    if not len(a) or not np.isfinite(a).all() or np.max(np.abs(a)) < 0.002:
        raise ValueError("配音为空，请调整文本。")
    return a * min(3, 0.83 / np.max(np.abs(a))), marks


def subtitle_lines(text, maxlen=23):
    out = []
    while len(text) > maxlen + 2:
        end = max(
            [
                i + 1
                for i, x in enumerate(text[: maxlen + 2])
                if x in "！？。，：、； ,." and i > 5
            ]
            or [maxlen]
        )
        if len(text) - end <= 4:
            end = max(7, len(text) // 2)
        out.append(text[:end])
        text = text[end:]
    if text:
        out.append(text)
    return out


def timings(lines, marks, length):
    # Approximate only when a synthesizer does not return word times.
    clean = lambda x: len(re.sub("[^a-zA-Z0-9一-鿿]", "", x))
    n = sum(clean(x) for x in lines) or 1
    words = []
    i = 0
    for m in marks:
        words.append((i, m["offset"] / 1e7))
        i += clean(m["text"])
    result = [0]
    j = 0
    for line in lines[:-1]:
        j += clean(line)
        t = length * j / n
        if words and abs(i - n) <= 2:
            closest = min(words, key=lambda x: abs(x[0] - j))
            if abs(closest[1] - t) < max(0.8, length * 0.15):
                t = closest[1]
        result.append(
            min(length - (len(lines) - len(result)) * 0.08, max(result[-1] + 0.08, t))
        )
    return result + [length]


def sentence(voice, text, speed, recording=None):
    if voice == "original":
        if not re.fullmatch("[0-9a-f]{32}", recording or ""):
            raise ValueError("该镜头没有本地原声，请切换旁白音色。")
        path = media.folder / (recording + ".wav")
        if not path.is_file() or path.with_suffix(".txt").read_text() != text:
            raise ValueError("原声与旁白不匹配或已丢失。请切换音色重新配音。")
        return decode(path.read_bytes(), speed), []
    if not re.search("[a-zA-Z0-9一-鿿]", text):
        raise ValueError("旁白需要包含可读文字。")
    if voice == "mute":
        return np.zeros(int(SR * max(1.5, len(text) / 4.4 / speed)), np.float32), []
    # Symbol/dictionary rewriting feeds synthesis (and its cache key) only;
    # subtitles and scripts keep the original wording.  English, mute and
    # original-voice takes are never rewritten.
    if voice != "english":
        text = synth_text(text)
    if voice == "local":
        from render import speak

        parts = []
        for chunk, pause in split_sentences(text):
            audio, _ = trim(speak(chunk, 0.95 * speed), [])
            parts.append(audio)
            if pause:
                parts.append(np.zeros(int(pause / speed * SR), np.float32))
        return polish(np.concatenate(parts)), []
    audio, marks = natural(voice, text, speed)
    return polish(audio), marks


def raw_wav(a):
    a = np.asarray(a, np.float32)
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1 if a.ndim == 1 else a.shape[1])
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a.clip(-1, 1) * 32767).astype("<i2").tobytes())
    return f.getvalue()


def build(d, progress, fps):
    audio = []
    cuts = [0]
    subs = []
    dur = 0
    speed = d.get("speed", 1)
    if speed not in (0.85, 1, 1.15):
        raise ValueError("语速无效")
    for i, s in enumerate(d["scenes"]):
        progress(
            int(30 * i / len(d["scenes"])), f"合成配音 · {i + 1}/{len(d['scenes'])}"
        )
        voice = voice_for(d, i)
        text = s.get("en") if voice == "english" else s["text"]
        if not text:
            raise ValueError("请先补充每个镜头的英文译文。")
        a, marks = sentence(voice, text, speed, s.get("recording"))
        if len(a) > SR * 110:
            raise ValueError("旁白过长，请拆分为多个镜头。")
        if i == 0:
            intro = 0.4
        else:
            # Breathe longer after a question or exclamation than a comma;
            # a fixed metronome gap is part of the robotic feel.
            prev = d["scenes"][i - 1]["text"].rstrip()
            intro = 0.36 if prev.endswith(("？", "！", "?")) else 0.26
        length = len(a) / SR
        lines = subtitle_lines(s["text"], 16 if d.get("ratio") == "9:16" else 26)
        times = timings(lines, marks if voice != "english" else [], length)
        if (
            voice == "original"
            and speed == 1
            and s.get("phrases")
            and d.get("ratio", "16:9") == "16:9"
        ):
            phrase = s["phrases"]
            if (
                "".join(x[1] for x in phrase) == text
                and all(0 <= x[0] < length for x in phrase)
                and all(x[0] < y[0] for x, y in zip(phrase, phrase[1:]))
            ):
                lines = [x[1] for x in phrase]
                times = [x[0] for x in phrase] + [length]
        for j, line in enumerate(lines):
            subs.append(
                (dur / SR + intro + times[j], dur / SR + intro + times[j + 1], line)
            )
        seconds = max(2.25, intro + length + 0.23) + float(s.get("hold", 0))
        frames = math.ceil(seconds * fps)
        cuts.append(cuts[-1] + frames)
        size = round(cuts[-1] * SR / fps) - dur
        pos = round(intro * SR)
        sound = np.pad(a, (pos, size - len(a) - pos))
        if d.get("chime", False):
            x = np.arange(SR) / SR
            sound[:SR] += (
                0.032
                * np.sin(
                    x * 2 * np.pi * [392, 494, 587, 659, 784, 587, 494, 392][i % 8]
                )
                * np.exp(-6 * x)
                * (1 - np.exp(-125 * x))
            )
        audio.append(sound)
        dur += size
    mixed = score.mix(d, np.concatenate(audio), cuts, fps)
    if any(voice_for(d, i) != "mute" for i in range(len(d["scenes"]))):
        # Whole-track loudness: measured exports sat at -21..-23 LUFS,
        # well under platform norms; lift toward -17 dBFS voiced RMS.
        mixed = polish(mixed, target_db=-17.0)
    return mixed, cuts, subs
