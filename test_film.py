import unittest
from unittest.mock import patch

import numpy as np

import art
import film
import photos
import score
import speech


def book():
    return dict(
        kind="notes",
        topic="猫咪到新家为什么会应激？",
        scenes=[
            dict(title=t, text="让它自由地观察周围。")
            for t in ("猫的嗅觉世界", "地盘没了", "压力叠加", "身体的警报", "帮猫适应")
        ],
    )


class FilmTests(unittest.TestCase):
    def test_offline(self):
        with patch("photos.getjson", side_effect=AssertionError):
            d = book()
            picks = photos.assign(d)
            self.assertEqual(
                15, len({x["id"] for group in picks.values() for x in group})
            )
            for group in picks.values():
                for photo in group:
                    self.assertGreaterEqual(photos.load(photo["id"]).width(), 1920)
                    self.assertEqual(photo["license"], "CC0")
                    self.assertTrue(
                        photo["url"].startswith("https://wordpress.org/photos/")
                    )
            self.assertEqual(
                {},
                photos.assign(
                    dict(topic="熊猫的食物", scenes=[dict(title="熊猫的习性")])
                ),
            )
            self.assertFalse(
                photos.assign(dict(topic="学习笔记", scenes=[dict(title="本地笔记")]))
            )

    def test_online_selection(self):
        rows = [dict(url="https://example.org/" + str(i)) for i in range(6)]
        d = book()
        d["topic"] = "为什么会有极光？"
        d["scenes"] = [dict(title="强度", text="光" * 62) for _ in range(4)]
        d["scenes"][1]["asset"] = "a" * 32
        d["scenes"][2]["diagramOnly"] = True
        with (
            patch("photos.search", return_value=rows) as query,
            patch("photos.download", side_effect=lambda a, b: a),
        ):
            result = photos.assign(d, online=True)
            self.assertEqual(set(result), {0, 3})
            self.assertEqual(query.call_args.args[0], "aurora")
            self.assertEqual(len({p["url"] for x in result.values() for p in x}), 6)

    def test_no_hit(self):
        with patch("photos.search", return_value=[]):
            self.assertEqual({}, photos.assign(book(), 2, "rainbow", True))

    def test_sources(self):
        self.assertTrue(photos.allowed("https://pd.w.org/2024/11/example.jpeg"))
        for src in (
            "http://pd.w.org/d.jpg",
            "https://pd.w.org.bad/d.jpg",
            "https://127.0.0.1/d.jpg",
            "https://pd.w.org/m.svg",
        ):
            self.assertFalse(photos.allowed(src))
        self.assertFalse(photos.valid((960, 540), "16:9"))
        self.assertTrue(photos.valid((1920, 1080), "16:9"))
        self.assertTrue(photos.valid((1440, 2160), "9:16"))
        self.assertFalse(photos.valid((8000, 5000), "16:9"))

    def test_cut(self):
        self.assertEqual(film.marks([0.4, 3.7, 8.2], 12, 3), [0, 3.7, 8.2, 12])
        self.assertEqual(film.marks([0.4, 1.1], 3, 3), [0, 3])

    def test_same_picture_independent_of_page(self):
        d = book()
        d["scenes"][0]["photos"] = photos.local(d["scenes"][0], 0)
        # Compare indices a full camera-move cycle apart (push/pull/pan/
        # diagonal), so the move is identical and only the page differs.
        d["scenes"] = [d["scenes"][0]] * 5
        for ratio in ["16:9", "9:16", "1:1"]:
            d["ratio"] = ratio
            for photo in (True, False):
                if not photo:
                    d["scenes"][0].pop("photos")
                a = art.draw(d, 0, 0.15, 320).toarray()
                b = art.draw(d, 4, 0.15, 320).toarray()
                np.testing.assert_array_equal(a[:32, -70:], b[:32, -70:])
                d["scenes"][0]["photos"] = photos.local(d["scenes"][0], 0)

    def test_moods(self):
        d = book()
        self.assertEqual(
            [score.mood(s, i, 5) for i, s in enumerate(d["scenes"])],
            ["wonder", "flow", "build", "alert", "warm"],
        )
        d["scenes"][2]["mood"] = "space"
        self.assertEqual(score.mood(d["scenes"][2], 2, 5), "space")
        for m in score.MOODS:
            x = score.phrase(m, score.SR * 3)
            self.assertTrue(np.isfinite(x).all())
            self.assertEqual(x.shape, (score.SR * 3, 2))
            self.assertFalse(x[0].any())
            self.assertFalse(x[-1].any())
            self.assertEqual(bool(x.any()), m != "quiet")

    def test_mix(self):
        d = book()
        d.update(speaker="mute", music=True)
        d["scenes"][1]["mood"] = "quiet"
        a, c, s = speech.build(d, lambda *_: None, 24)
        self.assertEqual(len(a), round(c[-1] * score.SR / 24))
        self.assertLessEqual(np.max(np.abs(a)), 1)
        self.assertFalse(
            a[round(c[1] * score.SR / 24) : round(c[2] * score.SR / 24)].any()
        )
        self.assertGreater(np.std(a), 0.02)
        d["music"] = False
        self.assertFalse(speech.build(d, lambda *_: None, 24)[0].any())

    def test_narration_mismatch(self):
        with self.assertRaises(ValueError):
            speech.sentence("original", "不一致。", 1, "not_an_id")
