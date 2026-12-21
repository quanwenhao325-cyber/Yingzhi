import io, json, os, unittest
from unittest.mock import patch
from render import soundtrack, FPS, SR
from story import BOOK, plan, check, preset
from visual import chunks, draw


class Lab(unittest.TestCase):
    def test_presets(self):
        for k, (topic, _, _) in BOOK.items():
            p = check(plan(topic, ""))
            self.assertEqual(p, preset(k))
            for i, s in enumerate(p["scenes"]):
                self.assertEqual(draw(p, i, 0.52, 320).height(), 180)
                self.assertEqual("".join(chunks(s["text"])), s["text"])

    def test_notes(self):
        p = plan("", "水从液态变成气态。水蒸气遇冷又会凝结。")
        self.assertEqual(len(p["scenes"]), 2)
        self.assertEqual(draw(p, 0, 0.4, 320).width(), 320)
        p.update(voice=False, chime=False)
        audio, cuts, subs = soundtrack(p, lambda *_: None)
        self.assertEqual(len(audio), round(cuts[-1] * SR / FPS))
        self.assertLess(subs[-1][1], len(audio) / SR)
        self.assertFalse(audio.any())

    def test_ai_adapter(self):
        resp = dict(
            choices=[
                dict(
                    message=dict(
                        content=json.dumps(
                            dict(scenes=[dict(title="蒸发", text="水变成水蒸气。")])
                        )
                    )
                )
            ]
        )
        with (
            patch.dict(os.environ, {"CINETIC_API_KEY": "test-key"}),
            patch(
                "urllib.request.urlopen",
                return_value=io.BytesIO(json.dumps(resp).encode()),
            ) as mock,
        ):
            self.assertEqual(plan("蒸发", "", True)["scenes"][0]["title"], "蒸发")
            self.assertEqual(mock.call_count, 1)

    def test_blank_topic(self):
        with self.assertRaises(ValueError):
            plan("", "")

    def test_limits(self):
        with self.assertRaises(ValueError):
            check(dict(kind="notes", scenes=[]))
        self.assertLessEqual(len(plan("", "文字。" * 800)["scenes"]), 6)
