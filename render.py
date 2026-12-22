from pathlib import Path
import re, tempfile, subprocess, wave, bisect
from functools import lru_cache
import numpy as np
import skia as sk
from art import draw, size
import speech, media, film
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
    return speech.build(d, progress, FPS)


def generate(d, output, progress=lambda *_: None):
    check(d)
    output = Path(output)
    width = d.get("width", 1920)
    if width not in (1280, 1920) or d.get("speed", 1) not in (0.85, 1, 1.15):
        raise ValueError("请检查画质和语速。")
    outw, outh = size(d, width)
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

        changes = [
            film.marks(
                [a - start / FPS for a in starts if start / FPS < a < end / FPS],
                (end - start) / FPS,
                len(s.get("photos") or [None]),
            )
            for s, start, end in zip(d["scenes"], cuts, cuts[1:])
        ]

        def scene(t, frame):
            update(frame)
            i = bisect.bisect_right(cuts, frame) - 1
            n = cuts[i + 1] - cuts[i]
            p = (frame - cuts[i]) / n
            a, b, caption = subs[max(0, bisect.bisect_right(starts, t) - 1)]
            level = (
                float(np.abs(audio[int(t * SR) : int(t * SR) + 1300]).mean())
                if d.get("host")
                else 0
            )
            im = draw(
                d,
                i,
                p,
                width,
                n / FPS,
                caption if a - 0.01 <= t <= b else "",
                level=level,
                breaks=changes[i],
                media=media.frame(d["scenes"][i].get("asset"), (frame - cuts[i]) / FPS),
            )
            return np.ascontiguousarray(
                im.toarray(colorType=sk.ColorType.kRGB_888x_ColorType)[:, :, :3]
            )

        def update(frame):
            progress(
                30 + int(66 * frame / cuts[-1]),
                "绘制动画 · "
                + str(bisect.bisect_right(cuts, frame))
                + "/"
                + str(len(cuts) - 1),
            )

        stage.render(
            scene,
            picture,
            cuts[-1] / FPS,
            outw,
            outh,
            FPS,
            cuts=cuts,
            threads=5,
            crf=18,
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
        progress(98, "合成音轨与字幕")
        output.with_suffix(".srt").write_text(
            "".join(
                f"{i + 1}\n{stamp(a)} --> {stamp(b)}\n{s}\n\n"
                for i, (a, b, s) in enumerate(subs)
            ),
            encoding="utf-8",
        )
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-i",
                str(root / "final.mp4"),
                "-vn",
                "-c:a",
                "copy",
                str(root / "audio.m4a"),
            ],
            check=True,
        )
        (root / "audio.m4a").replace(output.with_suffix(".m4a"))
        (root / "final.mp4").replace(output)
        return [i / FPS for i in cuts]
