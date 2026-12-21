from pathlib import Path
import re, tempfile, subprocess, wave, bisect, math
from functools import lru_cache
import numpy as np
import skia as sk
from visual import draw, chunks
from core import stage
from story import check
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
SR = 44100
FPS = 24


@lru_cache(maxsize=1)
def model():
    import sherpa_onnx as so

    folder = ROOT / "melo"
    v = so.OfflineTtsVitsModelConfig(
        model=str(folder / "model.int8.onnx"),
        lexicon=str(folder / "lexicon.txt"),
        tokens=str(folder / "tokens.txt"),
    )
    m = so.OfflineTtsModelConfig(vits=v, num_threads=3)
    return so.OfflineTts(
        so.OfflineTtsConfig(model=m, rule_fsts=str(folder / "number.fst"))
    )


@lru_cache(maxsize=64)
def speak(text, rate):
    if not re.search("[a-zA-Z0-9一-鿿]", text):
        return np.zeros(SR // 2, np.float32)
    data = model().generate(text, sid=0, speed=rate)
    a = np.array(data.samples, np.float32)
    if not len(a) or data.sample_rate != SR or np.max(np.abs(a)) < 0.002:
        raise ValueError("语音为空，请将旁白改写为中文。")
    return a * min(2.2, 0.85 / np.max(np.abs(a)))


def stamp(seconds):
    s = round(seconds * 1000)
    return f"{s // 3600000:02}:{s // 60000 % 60:02}:{s // 1000 % 60:02},{s % 1000:03}"


def soundtrack(d, progress):
    audio = []
    cuts = [0]
    subs = []
    dur = 0
    speed = d.get("speed", 1)
    rate = 0.91 * speed
    for i, s in enumerate(d["scenes"]):
        progress(
            int(24 * i / len(d["scenes"])), f"准备旁白 · {i + 1}/{len(d['scenes'])}"
        )
        parts = [np.zeros(int(SR * 0.33), np.float32)]
        for line in chunks(s["text"]):
            a = (
                speak(line, rate)
                if d.get("voice", True)
                else np.zeros(int(SR * max(1.35, len(line) / 5 / speed)), np.float32)
            )
            start = (dur + sum(map(len, parts))) / SR
            subs.append((start, start + len(a) / SR + 0.1, line))
            parts.extend([a, np.zeros(int(SR * 0.19), np.float32)])
        seq = np.concatenate(parts)
        frames = math.ceil(max(2.5, len(seq) / SR + 0.36) * FPS)
        cuts.append(cuts[-1] + frames)
        size = round(cuts[-1] * SR / FPS) - dur
        sound = np.pad(seq, (0, size - len(seq)))
        if d.get("chime", True):
            # Original bell notes, with a soft attack and no external assets.
            for j, f in enumerate([1, 1.5]):
                x = np.arange(SR) / SR
                v = (
                    0.057
                    * np.sin(
                        x * 2 * np.pi * [392, 494, 587, 659, 784, 587, 494, 392][i] * f
                    )
                    * np.exp(-6 * x)
                    * (1 - np.exp(-125 * x))
                )
                ofs = j * 4900
                sound[ofs : ofs + SR] += v
        audio.append(sound)
        dur += size
    return np.concatenate(audio), cuts, subs


def generate(d, output, progress=lambda *_: None):
    check(d)
    output = Path(output)
    width = d.get("width", 1280)
    if width not in (1280, 1920) or d.get("speed", 1) not in (0.85, 1, 1.15):
        raise ValueError("请检查画质和语速。")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        root = Path(temp)
        wav = root / "voice.wav"
        picture = root / "frames.mp4"
        audio, cuts, subs = soundtrack(d, progress)
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
        starts = [a for a, b, s in subs]

        def scene(t, frame):
            i = bisect.bisect_right(cuts, frame) - 1
            n = cuts[i + 1] - cuts[i]
            p = (frame - cuts[i]) / n
            a, b, caption = subs[max(0, bisect.bisect_right(starts, t) - 1)]
            im = draw(d, i, p, width, n / FPS, caption if a - 0.01 <= t <= b else "")
            return np.ascontiguousarray(
                im.toarray(colorType=sk.ColorType.kRGB_888x_ColorType)[:, :, :3]
            )

        def update(frame):
            progress(
                24 + int(72 * frame / cuts[-1]),
                "绘制动画 · "
                + str(bisect.bisect_right(cuts, frame))
                + "/"
                + str(len(cuts) - 1),
            )

        stage.render(
            scene,
            picture,
            cuts[-1] / FPS,
            width,
            width * 9 // 16,
            FPS,
            cuts=cuts,
            threads=5,
            crf=18,
            check=update,
        )
        progress(97, "合成音轨与字幕")
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-i",
            str(picture),
            "-i",
            str(wav),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(root / "final.mp4"),
        ]
        subprocess.run(cmd, check=True)
        output.with_suffix(".srt").write_text(
            "".join(
                f"{i + 1}\n{stamp(a)} --> {stamp(b)}\n{s}\n\n"
                for i, (a, b, s) in enumerate(subs)
            ),
            encoding="utf-8",
        )
        (root / "final.mp4").replace(output)
        return [i / FPS for i in cuts]
