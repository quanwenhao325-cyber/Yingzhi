import json
import unittest
from collections import Counter
from unittest.mock import Mock, patch

import research


def chat_response(prompt=1000, completion=500):
    return Mock(
        json=Mock(
            return_value={
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": prompt, "completion_tokens": completion},
            }
        )
    )


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.saved = (
            research.KEY,
            research.BUDGET_YUAN,
            research.spent_yuan,
            research.reserved_yuan,
            research.usage,
        )
        research.KEY = "not-real-key"
        research.BUDGET_YUAN = 5.0
        research.spent_yuan = 0.0
        research.reserved_yuan = 0.0
        research.usage = Counter()

    def tearDown(self):
        (
            research.KEY,
            research.BUDGET_YUAN,
            research.spent_yuan,
            research.reserved_yuan,
            research.usage,
        ) = self.saved

    def test_under_budget_allowed_and_settled(self):
        body = {
            "model": "deepseek-flash",
            "max_tokens": 1000,
            "messages": [{"role": "user", "content": "极光" * 100}],
        }
        with patch("research.httpx.request", return_value=chat_response()) as req:
            research.request("chat/completions", body)
        req.assert_called_once()
        # Flash 口径：输入 ¥2/百万、输出 ¥8/百万 tokens。
        self.assertAlmostEqual(research.spent_yuan, (1000 * 2 + 500 * 8) / 1e6)
        self.assertEqual(research.reserved_yuan, 0.0)
        self.assertEqual(research.status()["budget_yuan"], 5.0)

    def test_over_budget_rejected_before_request(self):
        research.BUDGET_YUAN = 0.01
        body = {
            "model": "deepseek-v4-pro",
            "max_tokens": 9500,
            "messages": [{"role": "user", "content": "材料" * 5000}],
        }
        with patch("research.httpx.request") as req:
            with self.assertRaisesRegex(ValueError, "预算上限"):
                research.request("chat/completions", body)
        req.assert_not_called()
        self.assertEqual(research.reserved_yuan, 0.0)

    def test_reserved_counts_against_budget(self):
        # 并发请求已预留大部分预算时，新请求应被拒绝而不是超支。
        research.BUDGET_YUAN = 1.0
        research.reserved_yuan = 0.999
        with patch("research.httpx.request") as req:
            with self.assertRaisesRegex(ValueError, "预算上限"):
                research.request("v1/tools/search", {"query": "极光"})
        req.assert_not_called()

    def test_search_and_tts_estimates(self):
        research.BUDGET_YUAN = 0.001
        with patch("research.httpx.request") as req:
            with self.assertRaisesRegex(ValueError, "预算上限"):
                research.request("v1/tools/search", {"query": "极光"})
            with self.assertRaisesRegex(ValueError, "预算上限"):
                research.request("v1/tts", {"text": "极光" * 100})
        req.assert_not_called()

    def test_failure_releases_reservation(self):
        body = {
            "model": "deepseek-flash",
            "max_tokens": 1000,
            "messages": [{"role": "user", "content": "极光"}],
        }
        with patch("research.httpx.request", side_effect=ConnectionError):
            with self.assertRaises(ValueError):
                research.request("chat/completions", body)
        self.assertEqual(research.reserved_yuan, 0.0)
        self.assertEqual(research.spent_yuan, 0.0)

    def test_set_budget_validation_and_unlimited(self):
        self.assertEqual(research.set_budget({"budget_yuan": 2.5})["budget_yuan"], 2.5)
        research.set_budget({"budget_yuan": 0})
        research.spent_yuan = 999.0
        body = {
            "model": "deepseek-v4-pro",
            "max_tokens": 9500,
            "messages": [{"role": "user", "content": "材料" * 5000}],
        }
        with patch("research.httpx.request", return_value=chat_response()):
            research.request("chat/completions", body)  # 0 表示不限制
        for bad in (-1, 10001, "5", True, None):
            with self.assertRaises(ValueError):
                research.set_budget({"budget_yuan": bad})

    def _plan_mocks(self):
        search = Mock(json=Mock(return_value={"results": [{
            "title": "极光",
            "summary": "極光是高緯度地區夜晚的大氣發光現象，太陽風帶電粒子激發高層大氣分子發光，形成彩色光帶，常見於南北極附近的高緯度地區夜空之中。",
            "content": "",
            "url": "https://example.org/aurora",
        }]}))
        story = {"summary": "极光来自带电粒子。", "caveat": "", "quiz": [],
                 "scenes": [{"title": "极光", "text": "带电粒子激发大气分子发光。",
                             "en": "", "refs": [1], "photoQuery": "aurora",
                             "tone": "wonder", "diagram": "flow",
                             "labels": ["粒子", "发光"], "role": "answer"}]}
        chat = Mock(json=Mock(return_value={
            "choices": [{"message": {"content": json.dumps(story, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500}}))

        def fake(method, url, **kwargs):
            return search if "tools/search" in url else chat

        return fake

    def test_plan_precheck_rejects_whole_order_before_search(self):
        # 0.01 元预算：整单预检在检索之前拒绝，零请求发出、不产生费用。
        research.BUDGET_YUAN = 0.01
        with patch("research.httpx.request") as req:
            with self.assertRaisesRegex(ValueError, "整单预估"):
                research.source_plan({"topic": "为什么会有极光",
                                      "engine": "deepseek", "seconds": 60})
        req.assert_not_called()
        self.assertEqual(research.spent_yuan, 0.0)
        self.assertEqual(research.usage.get("search", 0), 0)

    def test_plan_precheck_allows_when_budget_sufficient(self):
        with patch("research.httpx.request", side_effect=self._plan_mocks()) as req:
            plan = research.source_plan({"topic": "为什么会有极光",
                                         "engine": "deepseek", "seconds": 60})
        self.assertEqual(len(plan["scenes"]), 1)
        self.assertEqual(req.call_count, 2)  # 检索 + 写稿
        # 繁体检索结果入库时转简体，避免证据重叠比对恒低误报。
        self.assertIn("极光", plan["sources"][0]["text"])
        self.assertNotIn("極", plan["sources"][0]["text"])

    def test_note_plan_precheck_before_writing(self):
        note = "天空为什么是蓝色。空气分子散射蓝光更强，所以白天天空看起来是蓝色的。" * 4
        research.BUDGET_YUAN = 0.01
        with patch("research.httpx.request") as req:
            with self.assertRaisesRegex(ValueError, "整单预估"):
                research.source_plan({"topic": "天空为什么是蓝色的", "note": note,
                                      "engine": "deepseek", "seconds": 60})
        req.assert_not_called()
        research.BUDGET_YUAN = 5.0
        with patch("research.httpx.request", side_effect=self._plan_mocks()) as req:
            plan = research.source_plan({"topic": "天空为什么是蓝色的", "note": note,
                                         "engine": "deepseek", "seconds": 60})
        self.assertEqual(len(plan["scenes"]), 1)
        self.assertEqual(req.call_count, 1)  # 本地资料无检索，只有写稿


if __name__ == "__main__":
    unittest.main()
