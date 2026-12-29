"""Offline regression cases from the production review."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import film
import render
import render_jobs
import research
import speech


class Production(unittest.TestCase):
    def test_numbers_are_whole_and_signed(self):
        for text in ("−18℃", "-18℃", "-0.5%", "3～5分钟", "1.5亿公里", "3至5厘米",
                     "1,200毫米", "−8～−3℃", "42°", "3.2万千克", "3~5mm"):
            self.assertEqual(film.key_number("读数为" + text + "。"), text)
        for text in ("p>0.05", "3×10⁸米", "比例1:2", "2/3", "2019-05-02"):
            self.assertEqual(film.key_number(text), "")

    def test_safe_spoken_math_and_titles(self):
        for x, y in [("若 p>0.05", "若 p大于0.05"), ("−18℃", "负18摄氏度"),
                     ("-0.5%", "负百分之0.5"), ("x≤3", "x小于等于3"), ("+4℃","正4摄氏度")]:
            self.assertEqual(speech.prepare(x), y)
        for title in ("质量为5千克", "化冰为水", "行为经济学", "大有作为"):
            self.assertEqual(research.clean_title(title), title)

    def test_budget_same_batches_as_writer(self):
        with patch.object(research, "MODEL", "deepseek-flash"):
            for seconds in range(15, 1801):
                _, batches = research.story_size(seconds)
                self.assertAlmostEqual(research._plan_estimate("zh",seconds,1),
                                       0.005 + batches * 0.116)
            self.assertEqual(research.story_size(180), (16, 2))
            self.assertEqual(research.story_size(60), (5, 1))

    def test_visible_attribution_changes_picture(self):
        d = dict(mode="百科摘录", sources=[dict(via="甲")])
        self.assertNotEqual(render_jobs.revision(d),
                            render_jobs.revision(dict(d,sources=[dict(via="乙")])))

    def test_final_never_sends_to_a_different_provider(self):
        fake = (np.ones(4410, np.float32) * .1, [])
        with patch.object(speech, "split_sentences", return_value=[("甲",0),("乙",0),("丙",0)]), \
             patch.object(speech, "_cached_take", side_effect=[fake,ValueError("未配置"),fake,fake]) as take:
            with self.assertRaisesRegex(ValueError, "第2段"):
                speech.natural("doubao", "甲乙丙", 1)
        self.assertEqual([x.args[0] for x in take.call_args_list], ["doubao","doubao"])

    def test_draft_fallback_never_becomes_a_final_soundtrack(self):
        d = dict(speaker="doubao", scenes=[dict(text="你好。")], music=False)
        events = []
        take = (np.ones(4410, np.float32) * .1, [])
        with tempfile.TemporaryDirectory() as folder, patch.object(
            speech, "_cached_take", side_effect=[ValueError("预算"),take,take]
        ) as synth:
            args = (d, lambda *_:None, Path(folder), "version")
            render._soundtrack_cached(*args, on_fallback=events.append)
            self.assertEqual(events, [{"scene":1,"part":1,"voice":"warm"}])
            self.assertFalse((Path(folder)/"soundtrack.json").exists())
            render._soundtrack_cached(*args)
            render._soundtrack_cached(*args)
            self.assertEqual([c.args[0] for c in synth.call_args_list], ["doubao","warm","doubao"])
