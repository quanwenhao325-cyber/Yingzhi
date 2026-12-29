"""Visual-motion regressions: AI stills used to be frozen for a whole
scene (frame diff ~0.001), scenes hard-cut, and titles/captions popped
in fully formed. These tests pin the camera moves, the crossfade, the
staggered entrances, the texture pass and the progress bar."""

import unittest

import numpy as np
import skia as sk

import art
import film
import render


def still(width=960, height=540):
    """A synthetic 'AI illustration': gradient plus shapes, so any camera
    move visibly shifts pixels."""
    y, x = np.mgrid[0:height, 0:width].astype(np.float32)
    rgb = np.dstack(
        [
            60 + 160 * x / width,
            80 + 120 * y / height,
            200 - 140 * x / width,
        ]
    )
    rgb[((x - 640) ** 2 + (y - 200) ** 2) < 90**2] = (255, 190, 90)
    rgb[((x - 260) ** 2 + (y - 380) ** 2) < 60**2] = (240, 245, 255)
    rgba = np.dstack([rgb, np.full((height, width), 255, np.float32)])
    return sk.Image.fromarray(
        rgba.astype(np.uint8), colorType=sk.ColorType.kRGBA_8888_ColorType
    )


def book():
    return {
        "kind": "notes",
        "topic": "彩虹为什么是弯的？",
        "ratio": "16:9",
        "scenes": [
            {"title": f"第{i + 1}镜", "text": "雨滴把阳光折射又反射回来。"}
            for i in range(5)
        ],
    }


def frame(d, i, p, **kw):
    kw.setdefault("duration", 10)
    kw.setdefault("caption", "雨滴把阳光折射又反射回来。")
    return art.draw(d, i, p, 640, **kw).toarray()[:, :, :3].astype(float)


def diff(a, b):
    return float(np.abs(a - b).mean())


class CameraMotionTests(unittest.TestCase):
    def test_ai_still_moves_in_every_scene(self):
        # Regression: media stills were freeze=True, diff ~0.001.
        d, im = book(), still()
        for i in range(5):
            with self.subTest(scene=i, move=film.MOTIONS[i % 4]):
                early = frame(d, i, 0.12, media=im)
                late = frame(d, i, 0.88, media=im)
                self.assertGreater(diff(early, late), 1.0)

    def test_moves_cycle_and_differ(self):
        im = still()
        shots = []
        for motion in range(4):
            surf = sk.Surface(640, 360)
            film.panorama(
                surf.getCanvas(), im, 640, 360, 0.85, {}, False, motion=motion
            )
            shots.append(surf.makeImageSnapshot().toarray().astype(float))
        for a in range(4):
            for b in range(a + 1, 4):
                self.assertGreater(diff(shots[a], shots[b]), 0.5)

    def test_cover_stays_frozen_and_designed(self):
        d, im = book(), still()
        a = frame(d, 0, 0.1, media=im, cover=True, caption="")
        b = frame(d, 0, 0.9, media=im, cover=True, caption="")
        np.testing.assert_array_equal(a, b)
        # ...but it is not just the first scene without a caption.
        scene = frame(d, 0, 0.5, media=im)
        self.assertGreater(diff(a, scene), 1.0)

    def test_fit_media_breathes_but_stays_in_box(self):
        d, im = book(), still()
        d["scenes"][0]["fit"] = True
        early = frame(d, 0, 0.05, media=im)
        late = frame(d, 0, 0.95, media=im)
        self.assertGreater(diff(early, late), 0.2)


class TransitionTests(unittest.TestCase):
    def test_window_and_alpha(self):
        cuts = [0, 240, 480, 720]
        half = 5
        self.assertIsNone(render.transition(100, cuts, half))
        self.assertIsNone(render.transition(240 - half - 1, cuts, half))
        self.assertIsNone(render.transition(240 + half, cuts, half))
        alphas = [render.transition(f, cuts, half)[1] for f in range(235, 245)]
        self.assertEqual(alphas, sorted(alphas))
        self.assertLess(alphas[0], 0.05)
        self.assertGreater(alphas[-1], 0.95)
        k, alpha = render.transition(240, cuts, half)
        self.assertEqual(k, 1)
        self.assertAlmostEqual(alpha, 0.5, delta=0.1)

    def test_boundary_frame_is_a_mixture(self):
        d, im = book(), still()
        outgoing = frame(d, 0, 0.99, media=im).astype(np.uint8)
        incoming = frame(d, 1, 0.01, media=im).astype(np.uint8)
        mixed = render.crossfade(outgoing, incoming, 0.5).astype(float)
        # Strictly between the two scenes, close to neither endpoint.
        self.assertGreater(diff(mixed, outgoing.astype(float)), 0.5)
        self.assertGreater(diff(mixed, incoming.astype(float)), 0.5)
        np.testing.assert_allclose(
            mixed, (outgoing.astype(float) + incoming) / 2, atol=1
        )
        np.testing.assert_array_equal(
            render.crossfade(outgoing, incoming, 0), outgoing
        )
        np.testing.assert_array_equal(
            render.crossfade(outgoing, incoming, 1), incoming
        )


class EntranceAndTextureTests(unittest.TestCase):
    def test_title_block_staggers_in(self):
        d, im = book(), still()
        # Headline lives lower-left; compare just after the cut with the
        # settled state. The picture also moves, so use the diagram path
        # where only the title block changes in that corner.
        d["scenes"][0]["diagram"] = "focus"
        d["scenes"][0]["labels"] = ["完整圆形"]
        early = frame(d, 0, 0.004, duration=10)  # t=0.04s
        settled = frame(d, 0, 0.12, duration=10)  # t=1.2s
        corner_e = early[:150, :420]
        corner_s = settled[:150, :420]
        self.assertGreater(diff(corner_e, corner_s), 0.3)

    def test_caption_fades_and_rises(self):
        d, im = book(), still()
        fresh = frame(d, 0, 0.5, media=im, caption_age=0.0, caption_span=3.0)
        settled = frame(d, 0, 0.5, media=im, caption_age=1.5, caption_span=3.0)
        strip = slice(-90, -10)  # caption band, above the progress bar
        self.assertGreater(diff(fresh[strip], settled[strip]), 0.3)

    def test_vignette_darkens_corners(self):
        grey = np.full((540, 960, 4), 180, np.uint8)
        grey[:, :, 3] = 255
        im = sk.Image.fromarray(
            grey, colorType=sk.ColorType.kRGBA_8888_ColorType
        )
        shot = frame(book(), 0, 0.5, media=im, caption="")
        corner = shot[:40, :40].mean()
        centre_top = shot[:40, 300:340].mean()
        self.assertLess(corner, centre_top - 8)

    def test_progress_bar_advances_with_chapters(self):
        d, im = book(), still()
        first = frame(d, 0, 0.02, media=im)
        last = frame(d, 4, 0.95, media=im)
        # Bottom 3 rows: filled accent vs dark track.
        self.assertGreater(
            last[-3:].mean(), first[-3:].mean() + 5
        )


if __name__ == "__main__":
    unittest.main()
