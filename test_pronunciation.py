import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pronunciation
import speech


class PronunciationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "pronunciation.json"
        self.old = pronunciation.STORE
        pronunciation.STORE = self.store
        pronunciation._cache.update(stamp=None, entries=None)

    def tearDown(self):
        pronunciation.STORE = self.old
        pronunciation._cache.update(stamp=None, entries=None)
        self.tmp.cleanup()

    def test_defaults_load_and_apply(self):
        entries = pronunciation.load()
        self.assertGreaterEqual(len(entries), 50)
        self.assertEqual(
            pronunciation.apply("这个实验可以重复，结论很重要。"),
            "这个实验可以虫复，结论很众要。",
        )

    def test_longest_match_first(self):
        entries = [
            {"word": "伽马", "reading": "嘎马"},
            {"word": "伽马射线", "reading": "嘎马射线"},
            {"word": "射线", "reading": "设线"},
        ]
        self.assertEqual(
            pronunciation.apply("伽马射线和伽马", entries), "嘎马射线和嘎马"
        )

    def test_no_rescan_of_replaced_text(self):
        entries = [
            {"word": "重复", "reading": "虫复"},
            {"word": "虫复", "reading": "重负"},
        ]
        # Replaced text is never rescanned, so this cannot chain or loop.
        self.assertEqual(pronunciation.apply("重复", entries), "虫复")

    def test_english_untouched(self):
        self.assertEqual(
            pronunciation.apply("The aurora repeats every night."),
            "The aurora repeats every night.",
        )

    def test_pinyin_readings_convert(self):
        self.assertEqual(pronunciation.pinyin_to_homophones("chong2 fu4"), "虫复")
        self.assertEqual(pronunciation.pinyin_to_homophones("chóng fù"), "虫复")
        entry = pronunciation.validate([{"word": "重复", "reading": "chong2 fu4"}])[0]
        self.assertEqual(entry["reading"], "虫复")
        self.assertEqual(entry["kind"], "pinyin")
        with self.assertRaises(ValueError):
            pronunciation.validate([{"word": "重复", "reading": "zzz9 qqq9"}])

    def test_persistence_round_trip(self):
        pronunciation.save([{"word": "重复", "reading": "虫复", "pinyin": "chóng fù"}])
        pronunciation._cache.update(stamp=None, entries=None)
        loaded = pronunciation.load()
        self.assertEqual([e["word"] for e in loaded], ["重复"])
        self.assertEqual(json.loads(self.store.read_text())["version"], 1)
        pronunciation.reset()
        self.assertGreaterEqual(len(pronunciation.load()), 50)

    def test_damaged_store_falls_back_to_defaults(self):
        self.store.write_text("{broken", encoding="utf-8")
        pronunciation._cache.update(stamp=None, entries=None)
        self.assertGreaterEqual(len(pronunciation.load()), 50)

    def test_merge_keeps_user_entries(self):
        pronunciation.save([{"word": "重复", "reading": "虫复"}])
        added = pronunciation.merge(
            [
                {"word": "重复", "reading": "重负"},
                {"word": "银行", "reading": "银航"},
            ]
        )
        self.assertEqual(added, 1)
        by_word = {e["word"]: e["reading"] for e in pronunciation.load()}
        self.assertEqual(by_word["重复"], "虫复")
        self.assertEqual(by_word["银行"], "银航")

    def test_cache_key_uses_replaced_text(self):
        project = {
            "speaker": "warm",
            "speed": 1,
            "scenes": [{"text": "这个实验可以重复。"}],
        }
        with mock.patch.object(speech.media, "folder", Path(self.tmp.name)):
            # No cache files exist; identity computation must not error and
            # must be based on the replaced text.
            self.assertEqual(speech.cache_files(project), [])
            identity = (
                speech.SR,
                "warm",
                speech.ONLINE["warm"],
                pronunciation.apply("这个实验可以重复。"),
                speech.STYLE,
                1.0,
            )
            import speech_cache

            take = Path(self.tmp.name) / "tts" / (speech_cache.digest(identity) + ".zip")
            take.parent.mkdir(parents=True, exist_ok=True)
            take.write_bytes(b"placeholder")
            self.assertEqual(speech.cache_files(project), [take])

    def test_subtitles_keep_original_wording(self):
        project = {
            "speaker": "mute",
            "speed": 1,
            "scenes": [{"title": "t", "text": "这个实验可以重复，结论很重要。"}],
        }
        _, _, subs = speech.build(project, lambda *_: None, 24)
        joined = "".join(line for _, _, line in subs)
        self.assertIn("重复", joined)
        self.assertNotIn("虫复", joined)

    def test_package_carries_dictionary(self):
        import project_package as pkg

        library = Path(self.tmp.name) / "library"
        library.mkdir()
        project = {
            "kind": "notes",
            "topic": "测试",
            "speaker": "local",
            "sources": [],
            "scenes": [{"title": "一", "text": "可以重复。"}],
        }
        out = Path(self.tmp.name) / "work.yingzhi"
        pkg.export_package(
            project,
            library,
            out,
            pronunciation=[{"word": "重复", "reading": "虫复", "pinyin": "chóng fù"}],
        )
        result = pkg.import_package(out, Path(self.tmp.name) / "other")
        self.assertEqual(result["pronunciation"][0]["word"], "重复")

    def test_sentence_applies_dictionary_before_synthesis(self):
        seen = {}

        def fake_natural(voice, text, speed):
            seen["text"] = text
            import numpy as np

            return np.zeros(4410, np.float32), []

        with mock.patch.object(speech, "natural", fake_natural):
            speech.sentence("warm", "可以重复吗", 1)
            self.assertEqual(seen["text"], "可以虫复吗")
            speech.sentence("english", "repeat it", 1)
            self.assertEqual(seen["text"], "repeat it")


if __name__ == "__main__":
    unittest.main()
