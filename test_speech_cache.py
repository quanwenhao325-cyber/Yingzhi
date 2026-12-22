import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import numpy as np

import media
import speech


class SpeechCacheTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / ".library"
        self.cache = self.folder / "tts"
        target = patch.object(media, "folder", self.folder)
        target.start()
        self.addCleanup(target.stop)
        speech.natural.cache_clear()
        self.addCleanup(speech.natural.cache_clear)
        self.wav = speech.raw_wav(np.sin(np.arange(speech.SR) * 0.12) * 0.3)

    def test_restart_and_change_one_scene(self):
        project = {
            "speaker": "duo",
            "scenes": [
                {"text": "为什么会下雨？", "role": "ask"},
                {"text": "先从蒸发讲起。", "role": "answer"},
                {"text": "那云又是什么？", "role": "ask"},
            ],
        }
        with patch("speech.online", return_value=(self.wav, [])) as provider:
            first = speech.build(project, lambda *_: None, 24)
            self.assertEqual(provider.await_count, 3)
            provider.reset_mock()
            speech.natural.cache_clear()
            project["speed"] = 1.0  # JSON may encode the default as either 1 or 1.0
            second = speech.build(project, lambda *_: None, 24)
            provider.assert_not_awaited()
            np.testing.assert_array_equal(first[0], second[0])
            self.assertEqual(first[1:], second[1:])
            speech.natural.cache_clear()
            project["scenes"][1]["text"] = "我们从水汽说起。"
            speech.build(project, lambda *_: None, 24)
            provider.assert_awaited_once_with("young", "我们从水汽说起。", 1.0)

    def test_preview_preserves_words_for_render(self):
        left, right = "这是第一句话的内容。", "这是下一句话的内容。"
        text = left + right
        words = [
            {"type": "WordBoundary", "offset": 0, "duration": 3000000, "text": left},
            {
                "type": "WordBoundary",
                "offset": 6500000,
                "duration": 3500000,
                "text": right,
            },
        ]
        with patch("speech.online", return_value=(self.wav, words)) as provider:
            original, _ = speech.sentence("warm", text, 1)
            speech.natural.cache_clear()
            audio, marks = speech.sentence("warm", text, 1)
            np.testing.assert_array_equal(original, audio)
            self.assertEqual(marks, words)
            speech.natural.cache_clear()
            project = {"speaker": "warm", "ratio": "9:16", "scenes": [{"text": text}]}
            _, _, subs = speech.build(project, lambda *_: None, 24)
            self.assertEqual(subs[1][2], right)
            self.assertAlmostEqual(subs[1][0], 0.4 + 0.65)
            provider.assert_awaited_once()

    def test_deepseek_identity_and_no_credentials(self):
        text = "试一下。"
        with patch("research.request", return_value=self.wav) as provider:
            speech.sentence("stella", text, 1)
            speech.sentence("stella", text, 1.15)
            speech.sentence("tide", text, 1)
            speech.sentence("tide", text + "再试一次。", 1)
            self.assertEqual(provider.call_count, 4)
        speech.natural.cache_clear()
        with (
            patch("research.KEY", ""),
            patch("research.request", side_effect=AssertionError),
        ):
            audio, marks = speech.sentence("stella", text, 1)
            self.assertEqual(len(audio), speech.SR)
            self.assertEqual(marks, [])
        files = list(self.cache.iterdir())
        self.assertEqual(len(files), 4)
        for path in files:
            self.assertRegex(path.name, r"^[0-9a-f]{64}\.zip$")
            with zipfile.ZipFile(path) as z:
                self.assertEqual(set(z.namelist()), {"audio.f32le", "words.json"})
                self.assertEqual(z.read("words.json"), b"[]")

    def test_fresh_process_reuses_cached_deepseek_without_key(self):
        with patch("research.request", return_value=self.wav):
            speech.sentence("tide", "重启后再读。", 1)
        # No inherited LRU, model configuration or network fallback.
        subprocess.run(
            [
                sys.executable,
                "-c",
                """
import sys
from pathlib import Path
from unittest.mock import patch
import media, speech
media.folder = Path(sys.argv[1])
with patch("research.KEY", ""), patch("research.request", side_effect=AssertionError):
    audio, words = speech.sentence("tide", "重启后再读。", 1)
    assert len(audio) == speech.SR and not words
""",
                str(self.folder),
            ],
            cwd=Path(__file__).resolve().parent,
            check=True,
            timeout=20,
        )

    def test_unwritable_cache_still_plays_audio(self):
        with (
            patch("research.request", return_value=self.wav),
            patch("speech_cache._write", side_effect=PermissionError),
            self.assertWarnsRegex(UserWarning, "无法写入配音缓存"),
        ):
            audio, _ = speech.sentence("stella", "磁盘不可写。", 1)
            self.assertEqual(len(audio), speech.SR)

    def test_failed_and_damaged_takes(self):
        args = ("stella", "只重做损坏的镜头。", 1)
        with patch("research.request", side_effect=ValueError("配音失败")):
            with self.assertRaises(ValueError):
                speech.sentence(*args)
        self.assertFalse(list(self.cache.glob("*.zip")))
        with patch("research.request", return_value=self.wav) as provider:
            speech.sentence(*args)
            (path,) = self.cache.glob("*.zip")
            path.write_bytes(b"truncated")
            speech.natural.cache_clear()
            speech.sentence(*args)
            speech.natural.cache_clear()
            speech.sentence(*args)
            self.assertEqual(provider.call_count, 2)
            self.assertEqual(list(self.cache.iterdir()), [path])

    def test_simultaneous_preview_and_render(self):
        start = threading.Barrier(2)

        def read():
            start.wait(timeout=5)
            return speech.sentence("tide", "同时请求。", 1)[0]

        with patch("research.request", return_value=self.wav) as provider:
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(read) for _ in range(2)]
                np.testing.assert_array_equal(*(f.result(timeout=10) for f in futures))
            provider.assert_called_once()

    def test_no_cache_for_offline_voices(self):
        with patch("render.speak", return_value=np.zeros(4000)):
            speech.sentence("local", "离线旁白。", 1)
            speech.sentence("mute", "静音。", 1)
        self.assertFalse(self.cache.exists())
