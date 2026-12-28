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


if __name__ == "__main__":
    unittest.main()
