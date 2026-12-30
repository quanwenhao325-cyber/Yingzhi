import json, unittest
from unittest.mock import patch, Mock
import research, speech, cosmos, art, story
import numpy as np


class StudioTests(unittest.TestCase):
    def test_free_question_uses_the_topic_and_no_paid_requests(self):
        for event, verb in (("日食", "出现"), ("地震", "发生")):
            q = f"为什么会{verb}{event}？"
            item = dict(title=event, via="科普中国", text="这是一段用于检验检索关键词提取的示例材料。")
            with (patch("research.wiki", return_value=[]),
                  patch("sources_cn.kepu", return_value=[item]) as search,
                  patch("sources_cn.baike", return_value=[]),
                  patch("research.request", side_effect=AssertionError) as paid):
                result = research.source_plan(dict(topic=q, engine="public", scope="zh"))
                search.assert_called_once_with(event)
                self.assertEqual(result["topic"], q)
                self.assertEqual(result["scenes"][0]["refs"], [1])
                paid.assert_not_called()

    def test_no_unrelated_fallback(self):
        with (
            patch(
                "research.wiki",
                return_value=[dict(title="无关人物", text="不相关" * 20)],
            ),
            patch("sources_cn.kepu", return_value=[]),
            patch("sources_cn.baike", return_value=[]),
        ):
            with self.assertRaises(ValueError):
                research.public("为什么会有极光？", "global")

    def test_backup_source(self):
        rec = dict(
            title="极光",
            url="https://www.kepuchina.cn/",
            via="科普中国",
            text="极光是高纬度地区夜晚常见的一种大气发光现象。",
        )
        with (
            patch("research.wiki", side_effect=TimeoutError),
            patch("sources_cn.kepu", return_value=[rec]),
            patch("sources_cn.baike", return_value=[]),
        ):
            p = research.source_plan(dict(topic="为什么会有极光？"))
        self.assertEqual(p["scenes"][0]["refs"], [1])
        self.assertEqual(p["sources"][0], rec)

    def test_private_import(self):
        with (
            patch("research.httpx.request", side_effect=AssertionError),
            patch("research.httpx.get", side_effect=AssertionError),
        ):
            p = research.source_plan(
                {"engine": "local", "note": "一颗行星。一片星空。"}
            )
            self.assertEqual(len(p["scenes"]), 2)

    def test_api_contract(self):
        row = dict(title="术语介绍", text="解释一个概念。", refs=[1, 3])
        raw = {
            "results": [
                dict(
                    title="资料",
                    url="https://example.org/1",
                    summary="这是一段演示文字。" * 6,
                )
            ]
        }
        result = {
            "choices": [
                {"message": {"content": json.dumps(dict(scenes=[row], summary="介绍"))}}
            ]
        }
        responses = [
            Mock(json=Mock(return_value=obj))
            for obj in [dict(data=[dict(id="deepseek-flash")]), raw, result]
        ]
        with (
            patch("research.httpx.request", side_effect=responses) as req,
            patch("research.KEY", ""),
            patch("research.MODEL", "deepseek-flash"),
        ):
            research.connect({"key": "not-real-key"})
            p = research.source_plan(dict(engine="deepseek", topic="术语"))
            self.assertNotIn("not-real-key", json.dumps([research.status(), p]))
            self.assertEqual(p["scenes"][0]["refs"], [1])
            self.assertTrue(req.call_args_list[1].args[1].endswith("/v1/tools/search"))
            self.assertTrue(req.call_args_list[2].args[1].endswith("/chat/completions"))
            self.assertFalse(research.connect(dict(clear=True))["connected"])

    def test_missing_citation(self):
        with patch(
            "research.ai",
            return_value={"scenes": [{"title": "题目", "text": "正文", "refs": [999]}]},
        ):
            with self.assertRaises(ValueError):
                research.write_story("题目", [], "简短", 60)

    def test_shapes(self):
        d = cosmos.demo()
        for fmt, dims in [
            ("9:16", (180, 320)),
            ("16:9", (320, 180)),
            ("1:1", (180, 180)),
        ]:
            d["ratio"] = fmt
            img = art.draw(d, 3, 0.5, 320)
            self.assertEqual((img.width(), img.height()), dims)
        d["scenes"].append(dict(shot=99, title="加镜", text="下一镜。"))
        art.draw(story.check(d), 6, 0.5, 320)

    def test_duo(self):
        d = cosmos.demo()
        self.assertEqual(
            [speech.voice_for(d, i) for i in range(4)], ["warm", "young"] * 2
        )
        with patch("speech.natural", return_value=(np.zeros(44100), [])):
            a, c, s = speech.build(d, lambda *_: None, 24)
            self.assertEqual(len(a), round(c[-1] * 44100 / 24))
            self.assertTrue(all(a < b for a, b, x in s))
            self.assertTrue(all(a[1] <= b[0] for a, b in zip(s, s[1:])))

    def test_audio(self):
        with patch(
            "research.request",
            return_value=speech.raw_wav(np.sin(np.arange(44100) * 0.12) * 0.45),
        ):
            a, m = speech._synthesize("tide", "语音协议测试。", 1)
            self.assertEqual(len(a), 44100)
            self.assertEqual(m, [])
