import unittest

import media
import research


class TitleGuardTests(unittest.TestCase):
    def test_repairs_dropped_interrogative(self):
        self.assertEqual(research.clean_title("颜色为分开"), "颜色为何分开")
        self.assertEqual(research.clean_title("天空为蓝色"), "天空为何蓝色")

    def test_keeps_legitimate_titles(self):
        for t in ("彩虹为什么弯", "何为折射", "颜色为何分开", "雨滴里的三步", "太阳高就看不见"):
            self.assertEqual(research.clean_title(t), t)

    def test_strips_and_caps(self):
        self.assertEqual(research.clean_title("  圆弧的中心。 "), "圆弧的中心")
        self.assertLessEqual(len(research.clean_title("题" * 40)), 24)


class ImageGuardTests(unittest.TestCase):
    def test_seedream_guard_forbids_stacked_phenomena(self):
        cfg = dict(model=media.SEEDREAM_MODEL)
        prompt = media._seedream_payload(cfg, "雨后彩虹")["prompt"]
        self.assertIn("只画一个主体现象", prompt)
        self.assertIn("只画一道彩虹", prompt)
        self.assertLessEqual(len(prompt), 300)


if __name__ == "__main__":
    unittest.main()
