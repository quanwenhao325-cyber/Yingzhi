import unittest
from unittest.mock import patch

import research


class PacingTargetTests(unittest.TestCase):
    def test_total_matches_measured_speech_rate(self):
        # 225 chars -> 50.8s on a real export (~4.4 chars/s incl. pauses).
        self.assertEqual(sum(research.pacing_targets(60, 5)), 264)
        self.assertEqual(sum(research.pacing_targets(30, 3)), 132)

    def test_hook_scene_shorter_closing_slightly_shorter(self):
        targets = research.pacing_targets(60, 6)
        self.assertLess(targets[0], targets[1])
        self.assertLess(targets[-1], targets[1])
        self.assertGreaterEqual(min(targets), 16)

    def test_single_scene(self):
        self.assertEqual(research.pacing_targets(20, 1), [88])


class HookPromptTests(unittest.TestCase):
    def test_prompt_demands_hook_suspense_and_callback(self):
        sources = [dict(title="来源", text="材料正文。", url="https://example.com")]
        scene = dict(
            title="钩子", text="第一句钩子。第二句推进。", en="", refs=[1],
            photoQuery="rainbow sky", tone="wonder", diagram="flow",
            labels=["要素"], role="answer",
        )
        reply = dict(summary="s", caveat="c", quiz=[], scenes=[scene] * 6)
        with patch.object(research, "ai", return_value=reply) as ai:
            research.write_story("彩虹为什么弯", sources, "通俗易懂", 60)
        prompt, payload = ai.call_args[0]
        for phrase in ("三秒", "禁止先下定义", "小悬念", "回扣开头钩子"):
            self.assertIn(phrase, prompt)
        self.assertEqual(len(payload["逐镜中文目标字数"]), 5)  # 60s / 11
        self.assertEqual(payload["全片中文目标总字数"], 264)


if __name__ == "__main__":
    unittest.main()
