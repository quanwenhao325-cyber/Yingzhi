from pathlib import Path
import hashlib, json, os, re, tempfile, subprocess, wave, bisect
from functools import lru_cache
import numpy as np
import skia as sk
from art import draw, size, scene_cue
import speech, media, film, pronunciation
from core import stage
from story import check
from render_jobs import RenderCancelled
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
SR = 44100
FPS = 24

# Scene changes crossfade instead of hard-cutting: for ~0.42s centred on
# the cut both scenes are drawn (the outgoing one extrapolated a few
# frames past its end, the incoming one started a few frames early) and
# blended. Only those frames pay the double-draw cost (~3% of a film).
# The blend is a pure function of the frame number, so resumable chunk
# boundaries can fall anywhere; _CODE already hashes render/art/film,
# so cached chunks from before this change are never reused.
TRANSITION_SECONDS = 0.42
EDGE_FADE_SECONDS = 0.35


def _smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def transition(frame, cuts, half):
    """(incoming scene index, blend alpha) if frame is inside a crossfade.

    cuts are scene start frames (plus the final end frame); the window
    is [cut - half, cut + half) around each interior cut. Alpha runs
    smoothly 0 -> 1 across the window and is ~0.5 on the cut frame.
    Returns None outside every window.
    """
    for k in range(1, len(cuts) - 1):
        if cuts[k] - half <= frame < cuts[k] + half:
            return k, _smooth((frame - (cuts[k] - half) + 0.5) / (2 * half))
    return None


def crossfade(outgoing, incoming, alpha):
    """Blend two HxWx3 uint8 frames; alpha 0 is outgoing, 1 is incoming."""
    if alpha <= 0:
        return outgoing
    if alpha >= 1:
        return incoming
    mixed = outgoing.astype(np.float32) * (1 - alpha) + incoming * alpha
    return np.ascontiguousarray(np.rint(mixed).astype(np.uint8))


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


def soundtrack(d, progress, *, on_fallback=None, tracks=None):
    return speech.build(d, progress, FPS, on_fallback=on_fallback, tracks=tracks)


def _write_wav(path, audio):
    audio = np.asarray(audio, np.float32)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if audio.ndim == 1 else audio.shape[1])
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())


_CODE = (
    "render.py",
    "cue_timeline.py",
    "art.py",
    "visual.py",
    "cosmos.py",
    "film.py",
    "media.py",
    "speech.py",
    "score.py",
    "story.py",
    "photos.py",
)


def _inputs(d):
    """Files whose contents decide the picture; hashed into the chunk cache."""
    paths = [ROOT / name for name in _CODE if (ROOT / name).is_file()]
    ids = set(re.findall(r"[0-9a-f]{32}", json.dumps(d, ensure_ascii=False)))
    for key in ids:
        for suffix in (".jpg", ".wav"):
            asset = media.folder / (key + suffix)
            if asset.is_file():
                paths.append(asset)
    return paths


def _code_stamp():
    h = hashlib.sha256()
    for name in ("render.py", "speech.py", "score.py", "pronunciation.py", "cue_timeline.py"):
        h.update((ROOT / name).read_bytes())
    # A dictionary edit must not reuse a soundtrack recorded with old readings.
    h.update(pronunciation.stamp().encode())
    return h.hexdigest()[:16]


def _soundtrack_cached(d, progress, cache, revision, *, on_fallback=None, tracks=None):
    """Reuse a finished soundtrack from the revision cache when intact."""
    if tracks is None:
        tracks = []
    meta_path = cache / "soundtrack.json"
    wav_path = cache / "voice.wav"
    if meta_path.is_file() and wav_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("revision") == revision and meta.get("code") == _code_stamp():
                with wave.open(str(wav_path), "rb") as w:
                    frames = w.readframes(w.getnframes())
                    rate = w.getframerate()
                    channels = w.getnchannels()
                audio = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32767
                if channels > 1:
                    audio = audio.reshape(-1, channels)
                if rate == SR and len(audio) and len(meta.get("tracks", [])) == len(d["scenes"]):
                    subs = [tuple(s) for s in meta["subs"]]
                    tracks.extend(meta["tracks"])
                    progress(29, "复用已合成音轨")
                    return audio, meta["cuts"], subs
        except Exception:
            pass
    # Drafts may mix providers. Preserve valid individual takes, never that mix.
    if on_fallback is not None:
        return soundtrack(d, progress, on_fallback=on_fallback, tracks=tracks)
    audio, cuts, subs = soundtrack(d, progress, tracks=tracks)
    try:
        tmp = cache / "voice.tmp.wav"
        _write_wav(tmp, audio)
        os.replace(tmp, wav_path)
        meta_tmp = cache / "soundtrack.tmp.json"
        meta_tmp.write_text(
            json.dumps(
                {
                    "revision": revision,
                    "code": _code_stamp(),
                    "cuts": cuts,
                    "subs": subs,
                    "tracks": tracks,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(meta_tmp, meta_path)
    except Exception:
        pass
    return audio, cuts, subs


def generate(
    d,
    output,
    progress=lambda *_: None,
    cache=None,
    revision="",
    cancelled=lambda: False,
    on_fallback=None,
    on_cues=None,
):
    check(d)
    output = Path(output)
    width = d.get("width", 1920)
    if width not in (1280, 1920) or d.get("speed", 1) not in (0.85, 1, 1.15):
        raise ValueError("请检查画质和语速。")
    outw, outh = size(d, width)
    cache = Path(cache) if cache else None
    if cache:
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)

    def report(p, msg):
        if cancelled():
            raise RenderCancelled("渲染已取消")
        progress(p, msg)

    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        root = Path(temp)
        wav = root / "voice.wav"
        picture = root / "frames.mp4"
        tracks = []
        if cache and revision:
            audio, cuts, subs = _soundtrack_cached(
                d, report, cache, revision, on_fallback=on_fallback, tracks=tracks
            )
        else:
            audio, cuts, subs = soundtrack(d, report, on_fallback=on_fallback, tracks=tracks)
        if cancelled():
            raise RenderCancelled("渲染已取消")
        _write_wav(wav, audio)
        starts = [a for a, b, s in subs]

        changes = [
            film.marks(
                [a - start / FPS for a in starts if start / FPS < a < end / FPS],
                (end - start) / FPS,
                len(s.get("photos") or [None]),
            )
            for s, start, end in zip(d["scenes"], cuts, cuts[1:])
        ]

        cues = [
            scene_cue(d, i, (end-start)/FPS, tracks[i] if tracks else None)
            for i, (start, end) in enumerate(zip(cuts, cuts[1:]))
        ]
        if on_cues is not None:
            on_cues(cues)

        def draw_scene(i, frame):
            # frame may sit a few frames outside scene i while a crossfade
            # extrapolates it; p then strays slightly past 0/1, which the
            # drawing code tolerates (entrances clamp, camera continues).
            n = cuts[i + 1] - cuts[i]
            p = (frame - cuts[i]) / n
            t = frame / FPS
            a, b, caption = subs[max(0, bisect.bisect_right(starts, t) - 1)]
            shown = caption if a - 0.01 <= t <= b else ""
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
                shown,
                level=level,
                breaks=changes[i],
                cue=cues[i],
                media=media.frame(d["scenes"][i].get("asset"), p * n / FPS),
                caption_age=(t - a) if shown else None,
                caption_span=(b - a) if shown else None,
            )
            return np.ascontiguousarray(
                im.toarray(colorType=sk.ColorType.kRGB_888x_ColorType)[:, :, :3]
            )

        half = max(1, round(TRANSITION_SECONDS * FPS / 2))
        edge = max(1, round(EDGE_FADE_SECONDS * FPS))

        def scene(t, frame):
            blend = transition(frame, cuts, half)
            if blend is not None:
                k, alpha = blend
                return crossfade(
                    draw_scene(k - 1, frame), draw_scene(k, frame), alpha
                )
            i = bisect.bisect_right(cuts, frame) - 1
            image = draw_scene(i, frame)
            # Gentle fade from/to dark at the film edges (never fully
            # black, so the first frame still works as a poster).
            if frame < edge:
                gain = 0.25 + 0.75 * _smooth((frame + 0.5) / edge)
            elif frame >= cuts[-1] - edge:
                gain = 0.25 + 0.75 * _smooth((cuts[-1] - frame - 0.5) / edge)
            else:
                return image
            return np.ascontiguousarray(
                np.rint(image.astype(np.float32) * gain).astype(np.uint8)
            )

        def update(frame):
            report(
                30 + int(66 * frame / cuts[-1]),
                "绘制动画 · "
                + str(bisect.bisect_right(cuts, frame))
                + "/"
                + str(len(cuts) - 1),
            )

        if cancelled():
            raise RenderCancelled("渲染已取消")
        parts = stage.render(
            scene,
            picture,
            cuts[-1] / FPS,
            outw,
            outh,
            FPS,
            cuts=cuts,
            threads=5,
            crf=18,
            check=update,
            cache=cache,
            inputs=[*_inputs(d), wav] if cache else (),
            # Timing and host animation depend on the actual narration.
            revision=revision + hashlib.sha256(json.dumps([subs, cues]).encode()).hexdigest()[:16],
            chunk=120,
        )
        if cancelled():
            raise RenderCancelled("渲染已取消")
        reused = sum(1 for _, _, state in parts or [] if state == "reused")
        note = f"（复用已完成片段 {reused}/{len(parts)}）" if reused else ""
        progress(97, "合成音轨与字幕" + note)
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
        if cancelled():
            raise RenderCancelled("渲染已取消")
        (root / "audio.m4a").replace(output.with_suffix(".m4a"))
        (root / "final.mp4").replace(output)
        return [i / FPS for i in cuts]
