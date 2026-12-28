"""Local cache for individual online narration takes, before music or padding."""

import hashlib
import json
import tempfile
import threading
import warnings
import zipfile
from pathlib import Path

import numpy as np

# Bound the lock count, even for a long-running ThreadingHTTPServer. A preview
# and a render asking for the same take must not both pay for a cache miss.
_locks = [threading.Lock() for _ in range(64)]
_MAX_PCM = 44100 * 110 * 4  # 110 seconds of mono float32 at the render rate
_MAX_WORDS = 1024 * 1024


def _read(path):
    # A single uncompressed ZIP keeps audio and timing data together, with CRCs.
    with zipfile.ZipFile(path) as archive:
        pcm = archive.getinfo("audio.f32le")
        words = archive.getinfo("words.json")
        if (
            pcm.compress_type != zipfile.ZIP_STORED
            or words.compress_type != zipfile.ZIP_STORED
            or not 0 < pcm.file_size <= _MAX_PCM
            or words.file_size > _MAX_WORDS
        ):
            raise ValueError
        audio = np.frombuffer(archive.read(pcm), dtype="<f4")
        marks = json.loads(archive.read(words))
    if not np.isfinite(audio).all() or np.max(np.abs(audio)) < 0.002:
        raise ValueError
    if not isinstance(marks, list) or not all(
        isinstance(m, dict)
        and isinstance(m.get("text"), str)
        and isinstance(m.get("offset"), int)
        and m["offset"] >= 0
        and isinstance(m.get("duration", 0), int)
        and m.get("duration", 0) >= 0
        for m in marks
    ):
        raise ValueError
    return audio, marks


def _write(path, audio, marks):
    # Store only WordBoundary fields, never a provider response or request object.
    fields = ("type", "offset", "duration", "text")
    words = [{k: m[k] for k in fields if k in m} for m in marks]
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        partial = Path(tmp) / "take.zip"
        with zipfile.ZipFile(partial, "w") as archive:
            archive.writestr("audio.f32le", audio.astype("<f4", copy=False).tobytes())
            archive.writestr("words.json", json.dumps(words, ensure_ascii=False))
        partial.chmod(0o600)
        partial.replace(path)


def _digest(identity):
    encoded = json.dumps(
        ["tts-v1", *identity], ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def digest(identity):
    """Cache filename stem for an identity, for project packaging."""
    return _digest(identity)


def get_or_create(folder, identity, synthesize, *, legacy_identity=None):
    digest = _digest(identity)
    path = folder / (digest + ".zip")
    with _locks[int(digest[:2], 16) % len(_locks)]:
        candidates = [path]
        if legacy_identity is not None:
            candidates.append(folder / (_digest(legacy_identity) + ".zip"))
        for candidate in candidates:
            try:
                take = _read(candidate)
            except (OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError):
                continue  # missing or damaged take
            if candidate != path:
                try:
                    candidate.replace(path)
                except OSError:
                    pass  # A read-only legacy cache is still usable.
            return take
        audio, marks = synthesize()
        if audio.nbytes <= _MAX_PCM:
            try:
                _write(path, audio, marks)
            except OSError:
                warnings.warn(
                    "无法写入配音缓存，本次合成仍可使用，重启后可能需要重新配音。"
                )
        return audio, marks
