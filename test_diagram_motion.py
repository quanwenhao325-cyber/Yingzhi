import unittest

import numpy as np

import art


def frame(kind, labels, p):
    d = {
        "kind": "notes",
        "topic": "测试",
        "style": "clean",
        "scenes": [
            {"title": "图解", "text": "第一步，第二步，第三步。",
             "diagram": kind, "labels": labels}
        ],
    }
    return np.frombuffer(art.draw(d, 0, p, duration=8).tobytes(), np.uint8)


class DiagramMotionTests(unittest.TestCase):
    def test_diagrams_keep_moving_after_arrival(self):
        # Regression: flow/compare used to be pixel-identical (diff 0.0)
        # once the entrance animation finished.
        for kind, labels in [
            ("flow", ["第一步", "第二步", "第三步"]),
            ("compare", ["说法一", "说法二"]),
            ("focus", ["8848.86米"]),
            ("wave", ["声波"]),
        ]:
            with self.subTest(kind=kind):
                diff = np.abs(
                    frame(kind, labels, 0.6).astype(float)
                    - frame(kind, labels, 0.9).astype(float)
                ).mean()
                self.assertGreater(diff, 0.3)


if __name__ == "__main__":
    unittest.main()
