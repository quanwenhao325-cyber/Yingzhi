import unittest

import art
import film


def project(**scene):
    base = dict(
        title="机制", text="太阳升过约42度，主虹就消失了。",
        diagram="flow", labels=["折射", "反射", "再折射"],
        photos=[dict(id="x")],
    )
    base.update(scene)
    hook = dict(base, title="钩子")
    return dict(kind="notes", topic="彩虹", scenes=[hook, base])


class DiagramInsertTests(unittest.TestCase):
    def test_middle_of_long_scene_shows_diagram(self):
        d = project()
        self.assertEqual(art.diagram_insert_alpha(d, 1, 0.55, 10), 1.0)
        self.assertEqual(art.diagram_insert_alpha(d, 1, 0.1, 10), 0.0)
        self.assertEqual(art.diagram_insert_alpha(d, 1, 0.95, 10), 0.0)
        fade = art.diagram_insert_alpha(d, 1, 0.365, 10)
        self.assertTrue(0 < fade < 1)

    def test_hook_and_short_scenes_stay_photographic(self):
        d = project()
        self.assertEqual(art.diagram_insert_alpha(d, 0, 0.55, 10), 0.0)
        self.assertEqual(art.diagram_insert_alpha(d, 1, 0.55, 5), 0.0)

    def test_needs_real_diagram_and_labels(self):
        self.assertEqual(
            art.diagram_insert_alpha(project(diagram="focus"), 1, 0.55, 10), 0.0
        )
        self.assertEqual(
            art.diagram_insert_alpha(project(labels=["只有一个"]), 1, 0.55, 10),
            0.0,
        )


class AnnotationTests(unittest.TestCase):
    def test_key_number_prefers_unit(self):
        self.assertEqual(film.key_number("太阳升过约42度就看不见"), "42度")
        self.assertEqual(film.key_number("速度达到每秒300公里"), "300公里")
        self.assertEqual(film.key_number("没有数字的一句话"), "")

    def test_draw_with_annotations_renders(self):
        import skia as sk

        surf = sk.Surface(640, 360)
        c = surf.getCanvas()
        im = sk.Surface(320, 180).makeImageSnapshot()
        d = project()
        film.draw(c, d, 1, 0.55, 1280, 720, 10, "字幕", False, im,
                  [0, 10], lambda *a: None, 0)
        self.assertIsNotNone(surf.makeImageSnapshot())


if __name__ == "__main__":
    unittest.main()
