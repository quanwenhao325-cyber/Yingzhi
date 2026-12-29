import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import media
import speech


class PrepareTests(unittest.TestCase):
    def test_symbols_become_spoken_chinese(self):
        self.assertEqual(speech.prepare("充电到80%以后变慢"), "充电到百分之80以后变慢")
        self.assertEqual(speech.prepare("气温是25°C"), "气温是25摄氏度")
        self.assertEqual(speech.prepare("时速60km/h"), "时速60公里每小时")
        self.assertEqual(speech.prepare("长5cm，宽3mm"), "长5厘米，宽3毫米")
        self.assertEqual(speech.prepare("3×4等于12"), "3乘4等于12")
        self.assertEqual(speech.prepare("范围在10~20之间"), "范围在10到20之间")

    def test_plain_text_untouched(self):
        text = "珠峰高8848.86米，GPS测量显示它在长高。"
        self.assertEqual(speech.prepare(text), text)


class SplitTests(unittest.TestCase):
    def test_short_scene_stays_one_take(self):
        self.assertEqual(speech.split_sentences("为什么会下雨？"), [("为什么会下雨？", 0.0)])

    def test_long_scene_breathes_by_punctuation(self):
        text = (
            "你知道吗？珠穆朗玛峰现在的高度是8848.86米，而且它还在以每年约4毫米的速度长高。"
            "这是因为印度板块正向北挤压欧亚板块。"
        )
        chunks = speech.split_sentences(text)
        self.assertEqual("".join(c for c, _ in chunks), text)
        self.assertGreater(chunks[0][1], chunks[-2][1])  # question pause > comma
        self.assertEqual(chunks[-1][1], 0.0)

    def test_long_clause_splits_at_commas(self):
        text = "挤压的力量把喜马拉雅山脉一点点抬升起来，就像把一块橡皮泥慢慢推挤出褶皱一样，这个过程已经持续了几千万年。"
        chunks = speech.split_sentences(text)
        self.assertGreater(len(chunks), 1)
        self.assertEqual("".join(c for c, _ in chunks), text)


class ExpressionTests(unittest.TestCase):
    def test_question_lifts_exclamation_brightens(self):
        self.assertEqual(speech.expression("彩虹为什么是弯的？"), (0, 4))
        self.assertEqual(speech.expression("它居然是个圆！"), (2, 3))

    def test_figure_lines_slow_down(self):
        self.assertEqual(speech.expression("太阳升过42度就看不见了。"), (-2, 0))
        self.assertEqual(speech.expression("普通的一句话。"), (0, 0))

    def test_bold_voice_available(self):
        self.assertEqual(speech.ONLINE["bold"][0], "zh-CN-YunjianNeural")


class PolishTests(unittest.TestCase):
    def tone(self, db):
        t = np.arange(speech.SR) / speech.SR
        return (10 ** (db / 20) * np.sqrt(2) * np.sin(2 * np.pi * 220 * t)).astype(np.float32)

    def test_quiet_and_loud_takes_converge(self):
        quiet = speech.polish(self.tone(-26))
        loud = speech.polish(self.tone(-12))
        for a in (quiet, loud):
            self.assertAlmostEqual(
                20 * np.log10(speech._voiced_rms(a)), -18.5, delta=0.6
            )
            self.assertLessEqual(np.max(np.abs(a)), 0.89)

    def test_trim_removes_dead_air_and_shifts_marks(self):
        a = np.concatenate(
            [np.zeros(speech.SR // 2, np.float32), self.tone(-18),
             np.zeros(speech.SR // 2, np.float32)]
        )
        marks = [{"offset": int(0.6 * 1e7), "duration": 1000000, "text": "x"}]
        trimmed, shifted = speech.trim(a, marks)
        self.assertLess(len(trimmed), len(a) - speech.SR // 2)
        self.assertLess(shifted[0]["offset"], marks[0]["offset"])


class SynthesisFlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target = patch.object(media, "folder", Path(temp.name) / ".library")
        target.start()
        self.addCleanup(target.stop)
        speech.natural.cache_clear()
        self.addCleanup(speech.natural.cache_clear)
        self.wav = speech.raw_wav(np.sin(np.arange(speech.SR) * 0.12) * 0.3)

    def test_long_scene_synthesizes_per_sentence_with_pauses(self):
        text = (
            "你知道吗？珠穆朗玛峰现在的高度是8848.86米，而且它还在以每年约4毫米的速度长高。"
            "这是因为印度板块正向北挤压欧亚板块，挤压的力量把山脉一点点抬升起来。"
        )
        with patch("speech.online", return_value=(self.wav, [])) as provider:
            audio, _ = speech.sentence("warm", text, 1)
        self.assertGreaterEqual(provider.await_count, 2)
        # Takes plus inserted breath pauses exceed the raw takes alone.
        self.assertGreater(len(audio), provider.await_count * speech.SR * 0.9)

    def test_style_change_invalidates_old_online_take(self):
        text = "旧版配音不要冒充新效果。"
        identity = (speech.SR, "warm", speech.ONLINE["warm"], text)
        import speech_cache

        speech_cache.get_or_create(
            media.folder / "tts", (*identity, 1.0), lambda: (np.zeros(4000, np.float32), [])
        )
        with patch("speech.online", return_value=(self.wav, [])) as provider:
            speech.sentence("warm", text, 1)
        provider.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
