import asyncio, edge_tts, io, wave, subprocess, re, math, time
import imageio_ffmpeg
import numpy as np
from functools import lru_cache
import research, score, media, speech_cache, pronunciation

SR = 44100
ONLINE = {
    "warm": ("zh-CN-XiaoxiaoNeural", -6),
    "bright": ("zh-CN-XiaoyiNeural", -3),
    "young": ("zh-CN-YunxiNeural", -4),
    "calm": ("zh-CN-YunyangNeural", -8),
    "english": ("en-US-JennyNeural", -5),
}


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


async def online(voice, text, rate):
    actor, extra = ONLINE[voice]
    engine = edge_tts.Communicate(
        text,
        actor,
        rate=f"{round(100 * (rate - 1)) + extra:+d}%",
        boundary="WordBoundary",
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
    if voice in ONLINE:
        return _cached_take(voice, text, float(speed))
    if voice not in ("stella", "tide"):
        raise ValueError("请选择可用音色。")
    # DeepSeek always returns the original take. Apply tempo outside both caches.
    audio, marks = _cached_take(voice, text)
    if speed != 1:
        audio = decode(audio.astype("<f4", copy=False).tobytes(), speed, pcm=True)
    return audio, marks


@lru_cache(maxsize=24)
def _cached_take(voice, text, server_speed=None):
    identity = (SR, voice, ONLINE.get(voice), text)
    if server_speed is None:
        # Only the old 1.0x entry is safe to reuse as a DeepSeek original.
        return speech_cache.get_or_create(
            media.folder / "tts",
            identity,
            lambda: _synthesize(voice, text, 1.0),
            legacy_identity=(*identity, 1.0),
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
            text = pronunciation.apply(text)
        if not text:
            continue
        identity = (SR, voice, ONLINE.get(voice), text)
        if voice in ONLINE:
            identities = [(*identity, float(speed))]
        elif voice in ("stella", "tide"):
            identities = [identity, (*identity, 1.0)]
        else:
            continue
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
    # Dictionary replacement feeds synthesis (and its cache key) only;
    # subtitles and scripts keep the original wording.  English, mute and
    # original-voice takes are never rewritten.
    if voice != "english":
        text = pronunciation.apply(text)
    if voice == "local":
        from render import speak

        return speak(text, 0.91 * speed), []
    return natural(voice, text, speed)


def raw_wav(a):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1)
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
        intro = 0.26 if i else 0.4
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
    return score.mix(d, np.concatenate(audio), cuts, fps), cuts, subs
